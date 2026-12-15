from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer


@dataclass(frozen=True, slots=True)
class QuestionPaperItem:
    """Single ordered question entry rendered into a question paper PDF."""

    question_order: int
    question_text: str
    marks: int | float
    question_type: str


class PdfService:
    """Pure-Python PDF generator using ReportLab."""

    @staticmethod
    def generate_question_paper_pdf(
        test_name: str,
        questions: Sequence[QuestionPaperItem],
        *,
        description: str | None = None,
        test_type: str | None = None,
    ) -> bytes:
        """Render an ordered question paper to PDF bytes."""
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=18 * mm,
            bottomMargin=18 * mm,
            title=test_name,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "PaperTitle",
            parent=styles["Heading1"],
            fontSize=16,
            spaceAfter=4,
        )
        meta_style = ParagraphStyle(
            "PaperMeta",
            parent=styles["Normal"],
            fontSize=10,
            textColor=colors.HexColor("#4B5563"),
            spaceAfter=6,
        )
        question_header_style = ParagraphStyle(
            "QuestionHeader",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            spaceBefore=8,
            spaceAfter=3,
        )
        question_body_style = ParagraphStyle(
            "QuestionBody",
            parent=styles["Normal"],
            fontSize=10.5,
            leading=14,
            spaceAfter=6,
        )

        total_marks = sum(q.marks for q in questions)
        story: list = [Paragraph(escape(test_name), title_style)]

        meta_parts: list[str] = []
        if test_type:
            meta_parts.append(f"Type: {escape(test_type)}")
        meta_parts.append(f"Questions: {len(questions)}")
        meta_parts.append(f"Total Marks: {total_marks}")
        story.append(Paragraph(" | ".join(meta_parts), meta_style))

        if description:
            story.append(Paragraph(escape(description), meta_style))

        story.append(Spacer(1, 4))
        story.append(HRFlowable(width="100%", thickness=0.8, color=colors.HexColor("#D1D5DB")))
        story.append(Spacer(1, 8))

        for item in sorted(questions, key=lambda q: q.question_order):
            header = (
                f"Q{item.question_order}. "
                f"[{escape(item.question_type)} | {item.marks} marks]"
            )
            story.append(Paragraph(header, question_header_style))
            body = escape(item.question_text).replace("\n", "<br/>")
            story.append(Paragraph(body, question_body_style))

        doc.build(story)
        return buffer.getvalue()


pdf_service = PdfService()
