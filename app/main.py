import time
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.courses import router as course_router
from app.api.v1.users import router as user_router
from app.core.config import setting
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx, user_id_ctx
from app.database.session import get_db

logger = configure_logging()

# create the fastapi app
app = FastAPI(
    title=setting.PROJECT_NAME,
)

register_exception_handlers(app)

@app.middleware("http") #registers below function as middleware for HTTP requests
async def request_context_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    token_req = request_id_ctx.set(request_id)
    token_user = user_id_ctx.set(None)
    start = time.perf_counter()
    try:
        response = await call_next(request)
    finally:
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        user_id = getattr(request.state, "user_id", None) or user_id_ctx.get()
        logger.info(
            "request_id=%s user_id=%s method=%s route=%s duration_ms=%s",
            request_id,
            user_id,
            request.method,
            request.url.path,
            duration_ms,
        )
        request_id_ctx.reset(token_req)
        user_id_ctx.reset(token_user)
    response.headers["X-Request-ID"] = request_id
    return response


@app.middleware("http")
async def request_context_middleware(request:Request,call_next):
    request_id=request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id=request_id

    # when request is received , store the request_id and user_id in context for this particular request
    req_token=request_id_ctx.set(request_id)
    user_token=user_id_ctx.set(None)

    start=time.perf_counter()
    try:
        response=await call_next(request)
    finally:
        duration_ms=round((time.perf_counter()-start)*1000,2)
        user_id=getattr(request.state,"user_id",None) or user_id_ctx.get()
        logger.info("request_id=%s user_id=%s method=%s route=%s duration_ms=%s",
        request_id,
        user_id,
        request.method,
        request.url.path,
        duration_ms)
        request_id_ctx.reset(req_token)
        user_id_ctx.reset(user_token)
    response.headers["X-Request-ID"]=request_id
    return response




# include the routers
app.include_router(user_router, prefix="/api/v1", tags=["users"])
app.include_router(course_router, prefix="/api/v1", tags=["courses"])


# simple health check endpoint
@app.get("/")
async def health_check():
    return {"status": "ok"}


@app.get("/health/live", tags=["health"])
async def health_live():
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
async def health_ready(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
        return {"status": "ready"}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "unavailable"})
