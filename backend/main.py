from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import json
import logging
import os
import time
import uvicorn


from app.logging_setup import configure_logging
configure_logging()
log = logging.getLogger("ai-screenx")

# Import Routers
from app.api.resumes import router as resumes_router
from app.api.jobs import router as jobs_router
from app.api.matches import router as matches_router
from app.api.auth import router as auth_router
from app.api.ats import router as ats_router
from app.api.orgs import router as orgs_router
from app.api.public import router as public_router
from app.config import settings
from app.db import init_db

init_db()


def _run_migrations_on_start() -> None:
    """Optional startup migration for single-instance hosts (e.g. Render free).
    Disabled by default; enable with RUN_MIGRATIONS_ON_START=true. Only safe
    when a single API instance runs migrations."""
    if os.getenv("RUN_MIGRATIONS_ON_START", "").lower() != "true":
        return
    from alembic import command
    from alembic.config import Config

    here = os.path.dirname(os.path.abspath(__file__))
    cfg = Config(os.path.join(here, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(here, "alembic"))
    log.info("RUN_MIGRATIONS_ON_START: applying alembic upgrade head")
    command.upgrade(cfg, "head")


_run_migrations_on_start()

from app.services.processing import ensure_worker_started
ensure_worker_started()

settings.validate_production()


def _seed_admin():
    """Create an admin user from env vars if provided and none exists."""
    admin_email = settings.admin_email
    admin_password = settings.admin_password
    if not admin_email or not admin_password:
        return
    from app.db import SessionLocal, User
    from app.auth import hash_password

    db = SessionLocal()
    try:
        if not db.query(User).filter(User.email == admin_email.lower()).first():
            db.add(User(
                email=admin_email.lower(),
                password_hash=hash_password(admin_password),
                name="Admin",
                role="admin",
            ))
            db.commit()
    finally:
        db.close()


_seed_admin()

# Initialize FastAPI App
app = FastAPI(
    title="AI ScreenX | Advanced AI Resume Screener",
    description="A production-ready NLP system for explainable resume-job matching using a deterministic skill ontology and TF-IDF semantic similarity.",
    version="2.0.0",
    docs_url=None if settings.is_production else "/api/docs",
    redoc_url=None if settings.is_production else "/api/redoc",
    openapi_url=None if settings.is_production else "/api/openapi.json",
)

from app.ratelimit import limiter
from slowapi.errors import RateLimitExceeded
from slowapi import _rate_limit_exceeded_handler
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# 🚦 Middleware: CORS & Timing
# In production, set ALLOWED_ORIGINS to your frontend origin(s), comma-separated.
# Fail closed: when unset we only allow local development origins.
raw_origins = settings.allowed_origins
allowed_origins = settings.origins_list


class MaxBodySizeMiddleware:
    """Enforce MAX_REQUEST_BYTES on the bytes actually received.

    The Content-Length header is only a declaration — chunked transfer
    encoding or a missing/incorrect header could bypass a header-only
    check. This ASGI middleware counts real body bytes as they stream in
    and rejects with 413 once the cap is exceeded. Bodies are buffered up
    to the limit (bounded by MAX_REQUEST_BYTES) and replayed to the app,
    so downstream handlers see an identical request.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        max_bytes = settings.max_request_bytes
        body = bytearray()
        while True:
            message = await receive()
            mtype = message["type"]
            if mtype == "http.disconnect":
                return
            if mtype != "http.request":
                continue
            body.extend(message.get("body", b""))
            if len(body) > max_bytes:
                response = JSONResponse(
                    status_code=413,
                    content={"error": True, "message": "Request too large",
                             "type": "PayloadTooLarge"},
                )
                await response(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        sent = False

        async def replay_receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request",
                        "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay_receive, send)


# Registered before CORSMiddleware so CORS stays outermost and can add
# headers to the 413 response for cross-origin clients.
app.add_middleware(MaxBodySizeMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False, # Set to False for wildcard support
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    from app.request_context import new_request_id, set_request_id
    from app import metrics as app_metrics
    rid = request.headers.get("x-request-id") or new_request_id()
    set_request_id(rid[:64])

    # Reject oversized declared bodies before they reach handlers.
    # (Chunked bodies without Content-Length are still bounded by the
    # per-upload MAX_UPLOAD_MB validation inside the endpoints.)
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > settings.max_request_bytes:
        return JSONResponse(
            status_code=413,
            content={"error": True, "message": "Request too large", "type": "PayloadTooLarge"},
        )

    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    app_metrics.record_request(process_time, response.status_code, request.url.path)
    response.headers["X-Process-Time"] = str(process_time)
    response.headers["X-Request-ID"] = rid[:64]
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.url.path.startswith("/api/"):
        # API responses may contain PII/session data — never cache them.
        response.headers["Cache-Control"] = "no-store"

    # Audit denied access to API endpoints (no PII, path template only)
    if response.status_code in (401, 403) and request.url.path.startswith("/api/v1/"):
        try:
            from app.db import AuditEvent, SessionLocal
            from app.request_context import user_id_var, user_email_var
            db = SessionLocal()
            try:
                db.add(AuditEvent(
                    actor_id=user_id_var.get(),
                    actor_email=(user_email_var.get() or "")[:255],
                    action="access_denied",
                    resource_type="endpoint",
                    resource_id=request.url.path[:64],
                    outcome="denied",
                    request_id=rid[:64],
                    metadata_json="{}",
                ))
                db.commit()
            finally:
                db.close()
        except Exception:
            pass
    return response

# 🚨 Global Error Handling
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": True, "message": exc.detail, "type": "HTTPException"}
    )

@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    import logging
    logging.getLogger("ai-screenx").exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"error": True, "message": "An unexpected error occurred", "type": "InternalServerError"}
    )

# 🛣 Routes
app.include_router(resumes_router, prefix="/api/v1/resumes", tags=["Resumes"])
app.include_router(jobs_router, prefix="/api/v1/jobs", tags=["Jobs"])
app.include_router(matches_router, prefix="/api/v1/matches", tags=["Matching Engine"])
app.include_router(auth_router, prefix="/api/v1/auth", tags=["Auth"])
app.include_router(ats_router, prefix="/api/v1/ats", tags=["ATS"])
app.include_router(orgs_router, prefix="/api/v1", tags=["Organizations"])
app.include_router(public_router, prefix="/api/v1", tags=["Public"])

@app.get("/", tags=["Health"])
async def health_check():
    """Liveness probe — process is up."""
    return {
        "status": "online",
        "service": "AI ScreenX API",
        "version": "2.0.0",
        "timestamp": time.time()
    }


@app.get("/api/v1/config", tags=["Config"])
async def public_config():
    """Public runtime flags consumed by the frontend (no secrets)."""
    if settings.clamav_host:
        scan_state = "required" if settings.clamav_required else "optional"
    else:
        scan_state = "unavailable_required" if settings.clamav_required else "disabled"
    return {
        "uploads_enabled": settings.uploads_enabled,
        "demo_mode": not settings.uploads_enabled,
        "malware_scanning": scan_state,
    }


@app.get("/health", tags=["Health"])
async def health_deep():
    """Readiness probe — verifies database connectivity."""
    from sqlalchemy import text
    from app.db import SessionLocal

    checks = {"api": "ok"}
    try:
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            checks["database"] = "ok"
        finally:
            db.close()
    except Exception as exc:
        log.error("health check db failure: %s", exc)
        checks["database"] = "error"
        return JSONResponse(status_code=503, content={"status": "degraded", "checks": checks})
    return {"status": "ok", "checks": checks}

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
