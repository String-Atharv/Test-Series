Teacher-Side Implementation Plan — CA Test Series Backend

This plan covers all Teacher functional requirements from functional_requirements, engineered according to project_context and backend.

Following the Golden Rule in those skills, every module follows: Invariants & Schema Constraints → Alembic Migration → Pydantic Schemas → Repository → Service (transactions & authz) → Thin Router → Unit / Integration / API Tests.

1. Current State vs. Required Gaps

Reviewing the current repository reveals several schema, infrastructure, and foundation gaps that must be addressed before implementing teacher endpoints:

Authentication & Authorization (deps.py):
get_current_user_from_jwt does not reject inactive users (is_active == False, FR-006).
No role-guard dependency (require_roles(UserRole.TEACHER, ...) / get_current_teacher, FR-007, FR-079) exists yet.
Domain Exceptions & API Error Mapping (exceptions.py, main.py):
exceptions.py is currently empty. Services currently raise HTTPException directly instead of domain exceptions (ResourceNotFoundError, PermissionDeniedError, ConflictError, InvalidStateTransitionError, ValidationError) mapped at the FastAPI boundary.
ORM Model & Constraint Gaps:
Questions.py: Missing explanation (Text | None, FR-015).
enums.py: QuestionType lacks DESCRIPTIVE and TRUE_FALSE (FR-014); TestType lacks REVISION and PREVIOUS_YEAR (FR-021).
Test.py:
Missing description (Text | None, FR-020), evaluation_window (Interval, FR-020 / FR-052), and published_at (DateTime(timezone=True) | None, FR-020).
price should be nullable (Numeric(10, 2) | None, FR-020).
test_questions (test_questions_table) is missing UniqueConstraint("test_id", "question_order") (FR-025).
Evaluation.py: Missing evaluation_deadline_at (DateTime(timezone=True) | None) required for FR-052, FR-053, and FR-054 (overdue filtering).
Filename casing note: app/schemas/ currently has user.py while references/open editors sometimes show User.py; standardize imports to lowercase app.schemas.user so Linux/Docker deployments don't break on case-sensitive filesystems.
Object Storage & PDF Generation (compose.yaml, config.py, requirements.txt):
aioboto3==13.2.0 and reportlab are configured in requirements.txt, MinIO is configured in compose.yaml and .env.example, and storage settings (MINIO_ENDPOINT, MINIO_EXTERNAL_ENDPOINT, MINIO_BUCKET, MINIO_ACCESS_KEY, MINIO_SECRET_KEY, MINIO_SECURE, MAX_PDF_SIZE_BYTES) are in Settings.
StorageService, file validation, and PdfService (for FR-027 QuestionPaper PDF generation) remain to be implemented in Phase 0 / Phase 4.

2. Phased Implementation Plan
Phase 0 — Foundation, Schema Alignment & Infrastructure

Goal: Establish domain exceptions, role/active-user guards, MinIO object storage, PDF generation utility, and an Alembic migration closing all model gaps.

Domain Exceptions & Handlers:
Implement AppError, ResourceNotFoundError (404), PermissionDeniedError (403), ConflictError (409), InvalidStateTransitionError (409), and DomainValidationError (422) in app/core/exceptions.py.

Register global FastAPI exception handlers in app/main.py and structured logging context (request_id, user_id, route, duration).
Add /health/live and /health/ready endpoints.
Auth Dependencies:
Update get_current_user_from_jwt in app/api/deps.py to enforce user.is_active (FR-006).
Add require_roles(*roles: UserRole) and convenience dependencies get_current_teacher (TEACHER, optionally ADMIN where FR allows) in app/api/deps.py.
Database Schema & Alembic Migration:
Update enums.py, Questions.py, Test.py, and Evaluation.py for the missing columns and UniqueConstraint("test_id", "question_order").
Generate, manually review, and test a new Alembic migration against PostgreSQL.

Object Storage & File Validation:
(Configured) MinIO service is in compose.yaml and storage config is in app/core/config.py and .env.example.
Create app/services/storage_service.py wrapping aioboto3 with controlled key builders (question-papers/{test_id}/paper.pdf, evaluations/{evaluation_id}/checked-answer.pdf), upload, delete, and authorized streaming / presigned URL generation (FR-081, FR-082).

Create app/core/file_validation.py to validate PDF uploads by byte size, %PDF- magic header, and sanitized filename (FR-039, FR-065).

Create app/services/pdf_service.py using reportlab (added to requirements.txt) for FR-027.

Phase 1 — Curriculum Read Access & Pagination Helpers

Goal: Give teachers read/filter access to the curriculum hierarchy (Course → Subject → Chapter → Topic) so they can tag questions with valid topic_ids, plus shared pagination schemas.

Shared Pagination: app/schemas/pagination.py (PageParams with bounded limit <= 100 & offset, PaginatedResponse[T]) per FR-086.
Curriculum Hierarchy: Ensure teachers (and admins) have read endpoints to browse courses, subjects, chapters, and topics (or at minimum list/filter topics by course/subject/chapter) so question tagging is usable end-to-end.
Phase 2 — Question Bank (FR-014 to FR-019, FR-083, FR-086)

Goal: Full teacher question authoring, multi-topic tagging, search/filtering, and lifecycle management.

Invariants:
marks > 0; topic_ids (when provided) must all exist in topics.
Only DRAFT or ACTIVE questions can be edited; ARCHIVED questions cannot be added to new tests (FR-016).
Historical protection (FR-019): Prevent mutating core question content (question_text, marks, correct_answer, question_type) if the question is already linked to a PUBLISHED or CLOSED test (or reject with ConflictError prompting creation of a new question).
Authorization: Only the creator (question.created_by == teacher.id) or an ADMIN can edit/transition a question (FR-019).
Schemas (app/schemas/question.py):
QuestionCreateRequest, QuestionUpdateRequest, QuestionFilterParams, QuestionResponse (including topics).
Repository (app/repositories/question_repo.py):
CRUD, batch topic lookup, filtered + paginated query (by question_type, difficulty, status, topic_id, created_by, case-insensitive text search on question_text) using selectinload(Questions.topics) to prevent N+1 queries.
Service (app/services/question_service.py):
create_question, list_questions, get_question, update_question, activate_question (DRAFT → ACTIVE), archive_question (DRAFT/ACTIVE → ARCHIVED).
Router (app/api/v1/teacher/questions.py under /api/v1/teacher/questions):
POST "" (create)
GET "" (paginated search/filter)
GET "/{question_id}" (detail)
PUT "/{question_id}" (update)
POST "/{question_id}/activate"
POST "/{question_id}/archive"
Phase 3 — Test Management & Teacher Collaboration (FR-020 to FR-026, FR-084, FR-086)

Goal: Allow teachers to create tests, collaborate via test_creators, assign & order ACTIVE questions, and transition tests (DRAFT → PUBLISHED → CLOSED).

Invariants:
Creating a test starts it in DRAFT and inserts (test.id, current_teacher.id) into test_creators.
Modifying test metadata, collaborators, or questions requires current_teacher to be in test_creators (or ADMIN) AND test.status == DRAFT.
Assigning questions (test_questions) only accepts ACTIVE questions (FR-016), ensures no duplicate question_id or question_order (1-based sequential or strictly positive unique integers), and enforces UNIQUE(test_id, question_order) in PostgreSQL (FR-025).
Publish (DRAFT → PUBLISHED, FR-026):
Test must have >= 1 assigned question.
Test must have a generated QuestionPaper (test.question_paper is not None).
Sets status = PUBLISHED and published_at = now(UTC).
Close (PUBLISHED → CLOSED, FR-022):
Rejects invalid transitions (DRAFT → CLOSED or CLOSED → PUBLISHED).
Schemas (app/schemas/test.py):
TestCreateRequest, TestUpdateRequest, TestQuestionAssignRequest (list of {question_id, question_order}), TestTeacherAssignRequest, TestFilterParams, TestResponse, TestDetailResponse.
Repository (app/repositories/test_repo.py):
Test CRUD, test_creators add/remove/check, test_questions replace/add/remove/reorder, paginated filter by type, status, name, teacher_id.
Service (app/services/test_service.py):
create_test, list_teacher_tests, get_test_detail, update_test, add_teacher, remove_teacher (prevent removing the last teacher), set_test_questions / add_test_question / remove_test_question, publish_test, close_test.
Router (app/api/v1/teacher/tests.py under /api/v1/teacher/tests):
POST "" / GET "" / GET "/{test_id}" / PATCH "/{test_id}"
POST "/{test_id}/teachers" & DELETE "/{test_id}/teachers/{teacher_id}"
PUT "/{test_id}/questions" & DELETE "/{test_id}/questions/{question_id}"
POST "/{test_id}/publish" & POST "/{test_id}/close"
Phase 4 — Question Paper Generation & Secure Retrieval (FR-027 to FR-029, FR-081, FR-082)

Goal: Generate an ordered PDF from a test's questions, store it in MinIO/S3, record metadata in question_papers, and keep published papers immutable.

Invariants:
Only an assigned teacher (test_creators) may generate a paper.
Paper generation/regeneration is allowed only while test.status == DRAFT (once PUBLISHED, the issued question paper is immutable per FR-029).
Test must have at least 1 question ordered by question_order.
Object storage happens before DB metadata commit; if DB commit fails, clean up newly uploaded object (never delete an existing valid object before commit succeeds).
Service (app/services/question_paper_service.py):
generate_question_paper(db, test_id, teacher): loads ordered questions (question_order, question_text, marks, question_type), renders PDF via PdfService, uploads to question-papers/{test_id}/paper.pdf via StorageService, upserts QuestionPaper row (storage_key, file_name, file_type, file_size).
get_question_paper_download(db, test_id, teacher): authorizes assigned teacher and streams PDF (or generates presigned URL).
Router (app/api/v1/teacher/tests.py or question_papers.py):
POST "/{test_id}/question-paper/generate"
GET "/{test_id}/question-paper" (authorized download/view)
Phase 5 — Teacher Evaluation Queue & Grading Workflow (FR-049 to FR-067, FR-079, FR-081, FR-082, FR-085, FR-086)

Goal: Enable teachers to view/filter their assigned evaluation queue, review student answer sheets, score individual questions, upload checked PDFs, and complete evaluations.

Invariants:
Strict Ownership (FR-079): Every teacher evaluation action verifies evaluation.teacher_id == current_teacher.id.
State Machine: PENDING → IN_PROGRESS → COMPLETED.
Cannot edit question marks, overall_feedback, or checked answer sheet once evaluation_status == COMPLETED.
Explicit start_evaluation() transitions PENDING → IN_PROGRESS (or transitions cleanly on start).
Explicit complete_evaluation() requires evaluation_status == IN_PROGRESS, verifies every question in the test has a QuestionEvaluation record (or marks entered), sets evaluation_status = COMPLETED and evaluated_at = now(UTC), and locks the record.
Question-Level Scoring (FR-060, FR-061):
question_id must belong to the test (test_questions) of evaluation.submission.test_attempt.test_id.
0 <= marks_obtained <= question.marks.
UNIQUE(evaluation_id, question_id) enforced in DB; upserting updates marks/feedback cleanly.
Total marks derived via SUM(question_evaluations.marks_obtained) and total possible marks from the test's questions (FR-064).
Checked Answer Sheet Upload (FR-065 to FR-067):
PDF-only validation (size + magic bytes).
Uploaded to evaluations/{evaluation_id}/checked-answer.pdf.
DB stores checked_storage_key, checked_file_name, checked_file_size, checked_file_type, checked_file_uploaded_at.
Overdue Derivation (FR-053, FR-054):
Overdue = evaluation_status != COMPLETED AND evaluation_deadline_at < now(UTC) (using server UTC time).
Assignment Hook (for Student Submission flow):
Implement EvaluationService.assign_submission_for_evaluation(db, submission_id, test_id) with row-level fairness/round-robin or least-loaded teacher selection from test_creators (setting evaluation_deadline_at = now(UTC) + test.evaluation_window) so the upcoming student submission endpoint plugs straight into it.
Schemas (app/schemas/evaluation.py):
EvaluationFilterParams (status, overdue: bool | None, test_id, pagination)
EvaluationQueueItemResponse, EvaluationDetailResponse (with question list, existing QuestionEvaluations, derived total_marks_obtained / max_marks, submission metadata)
QuestionEvaluationUpsertRequest, EvaluationFeedbackUpdateRequest, EvaluationCompleteResponse
Repository (app/repositories/evaluation_repo.py):
Queue listing with joins (Evaluation → Submission → TestAttempt → Test) and filters (status, overdue, test_id, sorted by evaluation_deadline_at ASC).
Detail query with selectinload / joinedload (avoiding N+1).
upsert_question_evaluation, SELECT ... FOR UPDATE on Evaluation during status transitions (start, complete) to prevent race conditions.
Service (app/services/evaluation_service.py):
list_teacher_evaluations, get_evaluation_detail, get_student_answer_sheet, start_evaluation, upsert_question_evaluation, update_overall_feedback, upload_checked_answer_sheet, get_checked_answer_sheet, complete_evaluation.
Router (app/api/v1/teacher/evaluations.py under /api/v1/teacher/evaluations):
GET "" (teacher work queue with filters & pagination)
GET "/{evaluation_id}" (evaluation detail + derived totals)
GET "/{evaluation_id}/answer-sheet" (authorized stream/download of student's answer PDF)
POST "/{evaluation_id}/start"
PUT "/{evaluation_id}/questions/{question_id}" (score & feedback per question)
PATCH "/{evaluation_id}" (update overall_feedback)
PUT "/{evaluation_id}/checked-answer-sheet" (upload checked PDF)
GET "/{evaluation_id}/checked-answer-sheet" (authorized stream/download of checked PDF)
POST "/{evaluation_id}/complete"
3. Verification & Testing Strategy

Following backend §Testing Strategy:

Unit Tests: State transitions (DRAFT → PUBLISHED → CLOSED, PENDING → IN_PROGRESS → COMPLETED), invalid transitions, overdue calculation, marks bounds (0 <= marks <= question.marks), PDF validation, storage key generation.
Integration / API Tests (PostgreSQL test_series_test + mocked/local MinIO StorageService):
Role enforcement (Student gets 403, unauthenticated gets 401, inactive Teacher gets 401/403, unassigned Teacher gets 403).
Unique constraints (uq_test_question_order, uq_evaluation_question).
Historical integrity (cannot edit a question in a PUBLISHED test; cannot regenerate paper after PUBLISHED).
Concurrent complete_evaluation / duplicate upsert_question_evaluation.
Complete teacher journey test: create topics → create & activate questions → create test → assign & order questions → generate question paper → publish test → (seeded submission/evaluation) → start evaluation → download answer sheet → grade questions → upload checked PDF → complete evaluation.
Quality Gates: pytest full suite + alembic upgrade head verification.