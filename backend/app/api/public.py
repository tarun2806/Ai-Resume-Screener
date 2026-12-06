"""Public anonymous screening API.

Visitors get a session via POST /sessions, then upload a resume + job
description to /screenings. Sessions are authorized by an opaque bearer
token sent in the `X-Anon-Session` header; only its SHA-256 hash is
stored server-side. Every screening row is bound to its session, and all
resource lookups verify session ownership — IDs alone grant nothing.

This router is fully separate from the authenticated API: no JWT, no
user accounts, no org tenancy. `ensure_uploads_enabled()` still gates
uploads so demo/degraded mode stays safe.
"""

import asyncio
import hashlib
import json
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from ..config import settings
from ..db import (AnonymousSession, LearningContribution, PublicScreening,
                  get_db, utcnow)
from ..ratelimit import limiter
from ..services import storage as storage_mod
from ..services import retention
from ..services.analysis import run_analysis
from ..services.audit import record as audit_record
from ..services import demo_data, learning
from ..services.parser_guard import ParserTimeout, run_cpu_task
from ..services.scanner import MalwareDetected, ScannerUnavailable, scan_bytes
from ..services.storage import delete_with_retry
from ..utils.parser import extract_text
from ..utils.uploads import UploadValidationError, ensure_uploads_enabled, read_and_validate

log = logging.getLogger(__name__)

router = APIRouter(prefix="/public", tags=["public"])

ANON_HEADER = "x-anon-session"


def _aware(dt: datetime | None) -> datetime:
    """SQLite returns naive datetimes; Postgres returns aware. Normalize."""
    if dt is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _session_payload(sess: AnonymousSession, db: Session) -> dict:
    count = db.query(PublicScreening).filter(
        PublicScreening.session_id == sess.id).count()
    return {
        "session_id": sess.id,
        "created_at": sess.created_at.isoformat() if sess.created_at else None,
        "expires_at": _aware(sess.expires_at).isoformat(),
        "screenings_count": count,
    }


def get_anon_session(request: Request, db: Session = Depends(get_db)) -> AnonymousSession:
    """Resolve the X-Anon-Session bearer token to a live session."""
    token = request.headers.get(ANON_HEADER, "")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Anonymous session required")
    sess = db.query(AnonymousSession).filter(
        AnonymousSession.token_hash == _hash_token(token)).first()
    if sess is None or sess.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Invalid or revoked anonymous session")
    if _aware(sess.expires_at) <= utcnow():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Anonymous session expired")
    # Throttled activity touch (at most once per minute).
    last = _aware(sess.last_activity_at)
    if last < utcnow() - timedelta(seconds=60):
        sess.last_activity_at = utcnow()
        db.commit()
    return sess


def _owned_screening(db: Session, session: AnonymousSession, screening_id: int) -> PublicScreening:
    row = db.query(PublicScreening).filter(
        PublicScreening.id == screening_id,
        PublicScreening.session_id == session.id).first()
    if row is None:
        # Same 404 for missing and foreign-owned rows: no existence leak.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Screening not found")
    return row


def _screening_payload(row: PublicScreening) -> dict:
    result = {}
    try:
        result = json.loads(row.match_result or "{}")
    except (ValueError, TypeError):
        pass
    # Strip the resume text echo from stored results; return curated fields.
    result.pop("_resume_text", None)
    return {
        "id": row.id,
        "filename": row.resume_filename,
        "score": row.score,
        "verdict": row.verdict or result.get("verdict"),
        "job_description": row.job_description,
        "analysis": result,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "expires_at": _aware(row.expires_at).isoformat(),
    }


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
@limiter.limit("30/hour")
async def create_session(request: Request, db: Session = Depends(get_db)):
    """Issue a new anonymous session. The raw token is returned exactly
    once and is never stored or logged server-side."""
    token = secrets.token_urlsafe(32)
    now = utcnow()
    sess = AnonymousSession(
        token_hash=_hash_token(token),
        created_at=now,
        expires_at=now + timedelta(days=settings.anon_session_ttl_days),
        last_activity_at=now,
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)
    audit_record(db, action="anon_session_created",
                 resource_type="anonymous_session", resource_id=sess.id,
                 metadata={"ttl_days": settings.anon_session_ttl_days})
    db.commit()
    # Opportunistic retention sweep: when no worker is running (e.g. a
    # sleeping/free-tier deploy), session creation is a low-frequency,
    # natural maintenance point. maybe_sweep is interval-guarded and
    # never raises.
    await asyncio.to_thread(retention.maybe_sweep)
    return {
        "token": token,
        "expires_at": _aware(sess.expires_at).isoformat(),
        "ttl_days": settings.anon_session_ttl_days,
    }


@router.get("/sessions/current")
@limiter.limit(settings.rate_limit_public_read)
def current_session(request: Request,
                    session: AnonymousSession = Depends(get_anon_session),
                    db: Session = Depends(get_db)):
    return _session_payload(session, db)


@router.post("/sessions/revoke")
@limiter.limit("10/minute")
def revoke_session(request: Request,
                   session: AnonymousSession = Depends(get_anon_session),
                   db: Session = Depends(get_db)):
    """Revoke this session and delete all of its screening data."""
    rows = db.query(PublicScreening).filter(
        PublicScreening.session_id == session.id).all()
    storage_failures = 0
    for row in rows:
        if row.resume_storage_key and not delete_with_retry(row.resume_storage_key):
            storage_failures += 1
        db.delete(row)
    session.revoked_at = utcnow()
    learning.purge_session_learning(db, session.id)
    db.commit()
    audit_record(db, action="anon_session_revoked",
                 resource_type="anonymous_session", resource_id=session.id,
                 outcome="success" if not storage_failures else "partial",
                 metadata={"screenings_deleted": len(rows),
                           "storage_failures": storage_failures})
    db.commit()
    return {"revoked": True}


@router.post("/screenings", status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
@limiter.limit("30/day")
async def create_screening(
    request: Request,
    session: AnonymousSession = Depends(get_anon_session),
    file: UploadFile = File(...),
    job_description: str = Form(...),
    db: Session = Depends(get_db),
):
    """Upload a resume and a job description; returns the screening result.
    The record is owned exclusively by this anonymous session."""
    ensure_uploads_enabled()
    count = db.query(PublicScreening).filter(
        PublicScreening.session_id == session.id).count()
    if count >= settings.anon_max_screenings_per_session:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail=f"Anonymous session limit reached "
                                   f"({settings.anon_max_screenings_per_session} screenings). "
                                   "Create a new session or sign in.")
    if len(job_description.strip()) < 50:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Job description must be at least 50 characters")
    if len(job_description) > settings.max_jd_chars:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            detail=f"Job description exceeds {settings.max_jd_chars} characters")

    try:
        data = await read_and_validate(file)
    except UploadValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=str(exc)) from exc
    try:
        scan_bytes(data)
    except MalwareDetected as exc:
        audit_record(db, action="malware_detected",
                     resource_type="anonymous_session", resource_id=session.id,
                     outcome="failure", metadata={"surface": "public_screening"})
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Uploaded file failed the malware scan") from exc
    except ScannerUnavailable as exc:
        audit_record(db, action="anon_screening_rejected",
                     resource_type="anonymous_session", resource_id=session.id,
                     outcome="failure",
                     metadata={"reason": "scanner_unavailable"})
        db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="File scanning is temporarily unavailable; please retry") from exc

    # Parse + score on the bounded parser pool: a hostile/corrupt document
    # cannot exhaust web-server threads, and runaway CPU is time-capped.
    def _parse_and_score() -> tuple[str, dict]:
        t = extract_text(data, file.filename or "")
        if len(t) > settings.max_extracted_chars:
            t = t[:settings.max_extracted_chars]
        return t, run_analysis(t, job_description)

    try:
        text, analysis = run_cpu_task(_parse_and_score)
    except ParserTimeout as exc:
        audit_record(db, action="anon_screening_rejected",
                     resource_type="anonymous_session", resource_id=session.id,
                     outcome="failure", metadata={"reason": "parser_timeout"})
        db.commit()
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                            detail="Document processing timed out; please try a simpler file") from exc
    except Exception as exc:  # noqa: BLE001 — parser errors are client-facing
        log.info("anonymous resume parse failed: %s", type(exc).__name__)
        audit_record(db, action="anon_screening_rejected",
                     resource_type="anonymous_session", resource_id=session.id,
                     outcome="failure", metadata={"reason": "parse_error"})
        db.commit()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Could not parse the uploaded document") from exc
    if len(text.strip()) < 50:
        audit_record(db, action="anon_screening_rejected",
                     resource_type="anonymous_session", resource_id=session.id,
                     outcome="failure", metadata={"reason": "insufficient_text"})
        db.commit()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Could not extract enough text from the resume")
    analysis.pop("_resume_text", None)

    storage_backend = storage_mod.get_storage()
    ext = file.filename.rsplit(".", 1)[-1].lower() if file.filename and "." in file.filename else "bin"
    if ext not in ("pdf", "docx", "bin"):
        ext = "bin"
    key = f"anon/{session.id}/{uuid.uuid4().hex}.{ext}"
    try:
        storage_backend.put(key, data)
    except Exception as exc:  # noqa: BLE001
        log.error("anonymous resume storage failed: %s", type(exc).__name__)
        audit_record(db, action="anon_screening_rejected",
                     resource_type="anonymous_session", resource_id=session.id,
                     outcome="failure", metadata={"reason": "storage_error"})
        db.commit()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Failed to store resume") from exc

    expires_at = _aware(session.expires_at)
    safe_name = (file.filename or "resume").replace('"', "").replace("\\", "/").split("/")[-1] or "resume"
    row = PublicScreening(
        session_id=session.id,
        resume_filename=safe_name[:255],
        resume_storage_key=key,
        content_hash=hashlib.sha256(data).hexdigest(),
        job_description=job_description.strip(),
        resume_text=text,
        parsed_profile=json.dumps(analysis.get("candidate") or {}, default=str),
        match_result=json.dumps(analysis, default=str),
        score=float(analysis.get("overall_score") or 0.0),
        verdict=str(analysis.get("verdict") or ""),
        expires_at=expires_at,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    audit_record(db, action="anon_screening_completed",
                 resource_type="public_screening", resource_id=row.id,
                 metadata={"score": row.score, "verdict": row.verdict,
                           "extension": ext})
    # Voluntary learning contribution — only if the session actively
    # consented; creates a de-identified feature snapshot.
    learning.maybe_contribute(db, row)
    db.commit()
    return _screening_payload(row)


@router.get("/screenings")
@limiter.limit(settings.rate_limit_public_read)
def list_screenings(request: Request,
                    session: AnonymousSession = Depends(get_anon_session),
                    db: Session = Depends(get_db), limit: int = 100):
    rows = (db.query(PublicScreening)
            .filter(PublicScreening.session_id == session.id)
            .order_by(PublicScreening.created_at.desc())
            .limit(min(limit, 200)).all())
    return {"screenings": [
        {"id": r.id, "filename": r.resume_filename, "score": r.score,
         "verdict": r.verdict, "created_at": r.created_at.isoformat() if r.created_at else None}
        for r in rows]}


@router.get("/screenings/{screening_id}")
@limiter.limit(settings.rate_limit_public_read)
def get_screening(request: Request, screening_id: int,
                  session: AnonymousSession = Depends(get_anon_session),
                  db: Session = Depends(get_db)):
    row = _owned_screening(db, session, screening_id)
    return _screening_payload(row)


@router.delete("/screenings/{screening_id}", status_code=status.HTTP_200_OK)
@limiter.limit(settings.rate_limit_public_write)
def delete_screening(request: Request, screening_id: int,
                     session: AnonymousSession = Depends(get_anon_session),
                     db: Session = Depends(get_db)):
    row = _owned_screening(db, session, screening_id)
    storage_failed = bool(row.resume_storage_key) and not delete_with_retry(
        row.resume_storage_key)
    db.query(LearningContribution).filter(
        LearningContribution.screening_id == row.id).delete()
    db.delete(row)
    db.commit()
    audit_record(db, action="anon_screening_deleted",
                 resource_type="public_screening", resource_id=screening_id,
                 outcome="success" if not storage_failed else "partial",
                 metadata={"storage_delete_failed": storage_failed})
    db.commit()
    return {"deleted": True}


# ---------- learning consent (optional, session-scoped) ----------

@router.get("/consents")
@limiter.limit(settings.rate_limit_public_read)
def get_consents(request: Request,
                 session: AnonymousSession = Depends(get_anon_session),
                 db: Session = Depends(get_db)):
    return learning.consent_state(db, session.id)


@router.post("/consents")
@limiter.limit(settings.rate_limit_public_write)
def post_consent(request: Request, body: dict,
                 session: AnonymousSession = Depends(get_anon_session),
                 db: Session = Depends(get_db)):
    purpose = str(body.get("purpose") or "")
    action = str(body.get("action") or "")
    try:
        result = learning.record_consent(db, session, purpose, action)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=str(exc)) from exc
    audit_record(db, action="anon_consent_recorded",
                 resource_type="anonymous_session", resource_id=session.id,
                 metadata={"purpose": purpose, "consent_action": action})
    db.commit()
    return result


@router.get("/contributions")
@limiter.limit(settings.rate_limit_public_read)
def get_contributions(request: Request,
                      session: AnonymousSession = Depends(get_anon_session),
                      db: Session = Depends(get_db)):
    return {"contributions": learning.list_contributions(db, session.id)}


@router.delete("/contributions/{contribution_id}")
@limiter.limit(settings.rate_limit_public_write)
def delete_contribution(request: Request, contribution_id: int,
                        session: AnonymousSession = Depends(get_anon_session),
                        db: Session = Depends(get_db)):
    if not learning.delete_contribution(db, session.id, contribution_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Contribution not found")
    audit_record(db, action="anon_contribution_deleted",
                 resource_type="learning_contribution",
                 resource_id=contribution_id)
    db.commit()
    return {"deleted": True}


# ---------- read-only recruiter demo (synthetic data, GET only) ----------
#
# These endpoints serve an isolated synthetic fixture scored live through
# the real analysis engine. There are intentionally NO write routes here:
# visitors cannot create/edit/delete jobs, upload resumes into recruiter
# storage, export data, or reach any authenticated/org/admin surface.

@router.get("/demo/jobs")
@limiter.limit(settings.rate_limit_demo)
def demo_jobs(request: Request):
    return {"jobs": demo_data.list_jobs(), "demo": True, "synthetic": True}


@router.get("/demo/jobs/{job_slug}")
@limiter.limit(settings.rate_limit_demo)
def demo_job(request: Request, job_slug: str):
    job = demo_data.get_job(job_slug)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Demo job not found")
    return job


@router.get("/demo/jobs/{job_slug}/candidates")
@limiter.limit(settings.rate_limit_demo)
def demo_candidates(request: Request, job_slug: str):
    ranked = demo_data.list_candidates(job_slug)
    if ranked is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Demo job not found")
    return {"job_id": job_slug, "candidates": ranked,
            "demo": True, "synthetic": True}


@router.get("/demo/jobs/{job_slug}/candidates/{candidate_slug}")
@limiter.limit(settings.rate_limit_demo)
def demo_candidate(request: Request, job_slug: str, candidate_slug: str):
    detail = demo_data.get_candidate(candidate_slug, job_slug)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Demo candidate not found")
    return detail


@router.get("/demo/analytics")
@limiter.limit(settings.rate_limit_demo)
def demo_analytics(request: Request):
    return demo_data.analytics()
