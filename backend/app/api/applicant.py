"""Authenticated applicant API: resume library, JD analyses, resume
documents (editor/PDF versions) and account deletion.

Every resource is owned by the JWT-authenticated user; all lookups
filter on ``user_id`` so IDs alone grant nothing. Uploads go through
the same validate -> mandatory ClamAV scan -> private storage pipeline
as before; generated files live under ``user/{id}/`` keys and are
deleted with the account.
"""

import asyncio
import hashlib
import json
import logging
import re
import uuid
from typing import Any, Optional

from fastapi import (APIRouter, Depends, File, Form, HTTPException, Request,
                     Response, UploadFile, status)
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..config import SCORING_VERSION, settings
from ..db import (User, UserAnalysis, UserProfile, UserResume,
                  UserResumeDocument, get_db, utcnow)
from ..ratelimit import limiter
from ..services import retention
from ..services import storage as storage_mod
from ..services.analysis import run_analysis
from ..services.audit import record as audit_record
from ..services.parser_guard import ParserTimeout, run_cpu_task
from ..services.resume_document import build_document
from ..services.resume_improver import generate_suggestions
from ..services.resume_pdf import (TEMPLATES as RESUME_TEMPLATES,
                                   build_html, render_resume_pdf)
from ..services.scanner import MalwareDetected, ScannerUnavailable, scan_bytes
from ..services.storage import delete_with_retry
from ..utils.parser import extract_text
from ..utils.uploads import UploadValidationError, ensure_uploads_enabled, read_and_validate

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/applicant", tags=["applicant"])

MAX_RESUMES_PER_USER = 50
MAX_DOCUMENTS_PER_USER = 200
MAX_DOCUMENT_JSON = 200_000
MAX_JD_CHARS = settings.max_jd_chars
MIN_JD_CHARS = 50
MIN_EXTRACTED_CHARS = 50
DOCUMENT_KINDS = ("manual", "ai_improved", "export")


def _safe_filename(name: Optional[str], fallback: str = "resume") -> str:
    safe = (name or fallback).replace('"', "").replace("\\", "/").split("/")[-1]
    return safe[:255] or fallback


def _owned_resume(db: Session, user: User, resume_id: int) -> UserResume:
    row = db.query(UserResume).filter(
        UserResume.id == resume_id, UserResume.user_id == user.id).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Resume not found")
    return row


def _owned_analysis(db: Session, user: User, analysis_id: int) -> UserAnalysis:
    row = db.query(UserAnalysis).filter(
        UserAnalysis.id == analysis_id,
        UserAnalysis.user_id == user.id).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Analysis not found")
    return row


def _owned_document(db: Session, user: User, doc_id: int) -> UserResumeDocument:
    row = db.query(UserResumeDocument).filter(
        UserResumeDocument.id == doc_id,
        UserResumeDocument.user_id == user.id).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Resume document not found")
    return row


def _resume_payload(row: UserResume) -> dict:
    doc = {}
    try:
        doc = json.loads(row.parsed_document or "{}")
    except (ValueError, TypeError):
        pass
    return {
        "id": row.id,
        "filename": row.filename,
        "size_bytes": row.size_bytes,
        "content_type": row.content_type,
        "is_default": bool(row.is_default),
        "has_parsed_document": bool(doc),
        "document": doc or None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _analysis_payload(row: UserAnalysis) -> dict:
    result = {}
    try:
        result = json.loads(row.match_result or "{}")
    except (ValueError, TypeError):
        pass
    result.pop("_resume_text", None)
    return {
        "id": row.id,
        "resume_id": row.resume_id,
        "document_id": row.document_id,
        "filename": (row.resume.filename if row.resume else None),
        "score": row.score,
        "verdict": row.verdict or result.get("verdict"),
        "job_description": row.job_description,
        "analysis": result,
        "scoring_version": row.scoring_version,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _doc_payload(row: UserResumeDocument) -> dict:
    try:
        doc = json.loads(row.document_json or "{}")
    except (ValueError, TypeError):
        doc = {}
    return {
        "id": row.id,
        "resume_id": row.resume_id,
        "source_analysis_id": row.source_analysis_id,
        "kind": row.kind,
        "filename": row.filename,
        "template": row.template,
        "document": doc,
        "has_pdf": bool(row.storage_key),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


async def _validated_upload(file: UploadFile, db: Session, user: User,
                            surface: str) -> bytes:
    """Shared upload gate: size/type validation then mandatory ClamAV."""
    ensure_uploads_enabled()
    try:
        data = await read_and_validate(file)
    except UploadValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=str(exc)) from exc
    try:
        scan_bytes(data)
    except MalwareDetected as exc:
        audit_record(db, action="malware_detected",
                     resource_type="user", resource_id=user.id,
                     outcome="failure", metadata={"surface": surface})
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Uploaded file failed the malware scan") from exc
    except ScannerUnavailable as exc:
        audit_record(db, action="upload_rejected",
                     resource_type="user", resource_id=user.id,
                     outcome="failure",
                     metadata={"reason": "scanner_unavailable", "surface": surface})
        db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="File scanning is temporarily unavailable; please retry") from exc
    return data


def _extract_text(data: bytes, filename: str) -> str:
    text = extract_text(data, filename or "")
    if len(text) > settings.max_extracted_chars:
        text = text[:settings.max_extracted_chars]
    return text


# ---------- resume library ----------

@router.post("/resumes", status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
async def upload_resume(request: Request, file: UploadFile = File(...),
                        user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    """Upload an original resume: validate -> scan -> store privately ->
    parse into a cached ResumeDocument for the editor/preview."""
    count = db.query(UserResume).filter(UserResume.user_id == user.id).count()
    if count >= MAX_RESUMES_PER_USER:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail=f"Resume limit reached ({MAX_RESUMES_PER_USER})")

    data = await _validated_upload(file, db, user, "resume_library")

    def _parse() -> dict:
        text = _extract_text(data, file.filename or "")
        if len(text.strip()) < MIN_EXTRACTED_CHARS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Could not extract enough text from the resume")
        return build_document(text)

    try:
        document = await asyncio.to_thread(run_cpu_task, _parse)
    except ParserTimeout as exc:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                            detail="Document processing timed out; please try a simpler file") from exc
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Could not parse the uploaded document") from None

    ext = file.filename.rsplit(".", 1)[-1].lower() if file.filename and "." in file.filename else "bin"
    if ext not in ("pdf", "docx", "bin"):
        ext = "bin"
    key = f"user/{user.id}/{uuid.uuid4().hex}.{ext}"
    try:
        storage_mod.get_storage().put(key, data)
    except Exception:
        log.error("resume storage failed for user %s", user.id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Failed to store resume") from None

    is_first = count == 0
    row = UserResume(
        user_id=user.id,
        filename=_safe_filename(file.filename),
        storage_key=key,
        content_hash=hashlib.sha256(data).hexdigest(),
        size_bytes=len(data),
        content_type=(file.content_type or "")[:120],
        is_default=1 if is_first else 0,
        parsed_document=json.dumps(document, default=str),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    audit_record(db, action="resume_uploaded",
                 resource_type="user_resume", resource_id=row.id,
                 metadata={"size_bytes": len(data), "extension": ext})
    db.commit()
    # Opportunistic orphaned-object GC — interval guarded, never raises.
    await asyncio.to_thread(retention.maybe_sweep)
    return _resume_payload(row)


@router.get("/resumes")
@limiter.limit(settings.rate_limit_public_read)
def list_resumes(request: Request, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    rows = (db.query(UserResume).filter(UserResume.user_id == user.id)
            .order_by(UserResume.is_default.desc(), UserResume.created_at.desc())
            .all())
    return {"resumes": [
        {k: v for k, v in _resume_payload(r).items() if k != "document"}
        for r in rows]}


@router.get("/resumes/{resume_id}")
@limiter.limit(settings.rate_limit_public_read)
def get_resume(request: Request, resume_id: int, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    return _resume_payload(_owned_resume(db, user, resume_id))


@router.get("/resumes/{resume_id}/download")
@limiter.limit(settings.rate_limit_public_read)
def download_resume(request: Request, resume_id: int, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """Stream the original uploaded bytes. Authenticated + owner-only —
    never a public URL."""
    row = _owned_resume(db, user, resume_id)
    if not row.storage_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Stored file unavailable")
    try:
        content = storage_mod.get_storage().get(row.storage_key)
    except Exception:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Stored file unavailable") from None
    audit_record(db, action="resume_downloaded",
                 resource_type="user_resume", resource_id=row.id)
    db.commit()
    safe = row.filename.replace('"', "").replace("\\", "_") or "resume"
    media = row.content_type or "application/octet-stream"
    return Response(content=content, media_type=media,
                    headers={"Content-Disposition": f'inline; filename="{safe}"'})


class ResumePatch(BaseModel):
    filename: Optional[str] = None
    is_default: Optional[bool] = None


@router.patch("/resumes/{resume_id}")
@limiter.limit(settings.rate_limit_public_write)
def patch_resume(request: Request, resume_id: int, body: ResumePatch,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    row = _owned_resume(db, user, resume_id)
    if body.filename is not None:
        name = _safe_filename(body.filename)
        if not name:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                                detail="Invalid filename")
        row.filename = name
    if body.is_default is not None:
        if body.is_default:
            db.query(UserResume).filter(
                UserResume.user_id == user.id,
                UserResume.id != row.id).update({"is_default": 0})
        row.is_default = 1 if body.is_default else 0
    row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return _resume_payload(row)


@router.delete("/resumes/{resume_id}", status_code=status.HTTP_200_OK)
@limiter.limit(settings.rate_limit_public_write)
def delete_resume(request: Request, resume_id: int, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """Delete a library resume. Historical analyses keep their full
    result snapshots; only the resume link is detached."""
    row = _owned_resume(db, user, resume_id)
    storage_failed = bool(row.storage_key) and not delete_with_retry(row.storage_key)
    db.query(UserAnalysis).filter(UserAnalysis.resume_id == row.id).update(
        {"resume_id": None})
    db.query(UserResumeDocument).filter(
        UserResumeDocument.resume_id == row.id).update({"resume_id": None})
    db.delete(row)
    db.commit()
    audit_record(db, action="resume_deleted",
                 resource_type="user_resume", resource_id=resume_id,
                 outcome="success" if not storage_failed else "partial",
                 metadata={"storage_delete_failed": storage_failed})
    db.commit()
    return {"deleted": True}


# ---------- analyses ----------

def _validate_jd(job_description: str) -> str:
    jd = (job_description or "").strip()
    if len(jd) < MIN_JD_CHARS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"Job description must be at least {MIN_JD_CHARS} characters")
    if len(jd) > MAX_JD_CHARS:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            detail=f"Job description exceeds {MAX_JD_CHARS} characters")
    return jd


@router.post("/analyses", status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
@limiter.limit("60/day")
async def create_analysis(request: Request,
                          resume_id: Optional[int] = Form(None),
                          document_id: Optional[int] = Form(None),
                          job_description: str = Form(...),
                          user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    """Analyse a library resume (``resume_id``) or a generated document
    version (``document_id``) against a job description. Exactly one
    source must be provided."""
    jd = _validate_jd(job_description)
    if (resume_id is None) == (document_id is None):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Provide exactly one of resume_id or document_id")

    if resume_id is not None:
        resume = _owned_resume(db, user, resume_id)
        if not resume.storage_key:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                detail="Stored file unavailable")
        try:
            data = storage_mod.get_storage().get(resume.storage_key)
        except Exception:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                detail="Stored file unavailable") from None
        filename = resume.filename or "resume"
    else:
        doc = _owned_document(db, user, document_id)  # type: ignore[arg-type]
        try:
            document = json.loads(doc.document_json or "{}")
        except (ValueError, TypeError):
            document = {}
        if not document:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                                detail="Document has no editable content")
        # Round-trip the edited document through the PDF renderer so the
        # analysis engine sees exactly what the applicant would download.
        def _render() -> bytes:
            return render_resume_pdf(document, doc.template or "ats")
        try:
            data = await asyncio.to_thread(_render)
        except Exception:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                                detail="Failed to render document for analysis") from None
        filename = "resume.pdf"
        resume = doc.resume  # may be None

    def _parse_and_score() -> tuple[str, dict]:
        text = _extract_text(data, filename)
        if len(text.strip()) < MIN_EXTRACTED_CHARS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Could not extract enough text from the resume")
        return text, run_analysis(text, jd)

    try:
        text, analysis = await asyncio.to_thread(run_cpu_task, _parse_and_score)
    except ParserTimeout as exc:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                            detail="Document processing timed out; please try a simpler file") from exc
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Could not parse the resume document") from None

    analysis.pop("_resume_text", None)
    row = UserAnalysis(
        user_id=user.id,
        resume_id=resume.id if resume else None,
        document_id=document_id,
        job_description=jd,
        resume_text=text,
        parsed_profile=json.dumps(analysis.get("candidate") or {}, default=str),
        match_result=json.dumps(analysis, default=str),
        score=float(analysis.get("overall_score") or 0.0),
        verdict=str(analysis.get("verdict") or ""),
        scoring_version=str(analysis.get("scoring_version") or SCORING_VERSION),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    audit_record(db, action="analysis_completed",
                 resource_type="user_analysis", resource_id=row.id,
                 metadata={"score": row.score, "verdict": row.verdict,
                           "resume_id": row.resume_id,
                           "document_id": row.document_id})
    db.commit()
    return _analysis_payload(row)


@router.get("/analyses")
@limiter.limit(settings.rate_limit_public_read)
def list_analyses(request: Request, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db), limit: int = 100):
    rows = (db.query(UserAnalysis).filter(UserAnalysis.user_id == user.id)
            .order_by(UserAnalysis.created_at.desc())
            .limit(min(limit, 200)).all())
    return {"analyses": [
        {"id": r.id, "resume_id": r.resume_id, "document_id": r.document_id,
         "filename": r.resume.filename if r.resume else None,
         "score": r.score, "verdict": r.verdict,
         "scoring_version": r.scoring_version,
         "created_at": r.created_at.isoformat() if r.created_at else None}
        for r in rows]}


@router.get("/analyses/{analysis_id}")
@limiter.limit(settings.rate_limit_public_read)
def get_analysis(request: Request, analysis_id: int, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    return _analysis_payload(_owned_analysis(db, user, analysis_id))


@router.delete("/analyses/{analysis_id}", status_code=status.HTTP_200_OK)
@limiter.limit(settings.rate_limit_public_write)
def delete_analysis(request: Request, analysis_id: int, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    row = _owned_analysis(db, user, analysis_id)
    db.query(UserResumeDocument).filter(
        UserResumeDocument.source_analysis_id == row.id).update(
        {"source_analysis_id": None})
    db.delete(row)
    db.commit()
    audit_record(db, action="analysis_deleted",
                 resource_type="user_analysis", resource_id=analysis_id)
    db.commit()
    return {"deleted": True}


# ---------- resume documents (editor output / PDF versions) ----------

def _clean_document(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="document must be an object")
    if len(json.dumps(raw, default=str)) > MAX_DOCUMENT_JSON:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            detail="Resume document is too large")
    return raw


def _clean_analysis_context(raw: Any) -> Optional[dict]:
    """Only the skill lists the suggestion engine reads are trusted."""
    if not isinstance(raw, dict):
        return None

    def _strs(key: str) -> list:
        v = raw.get(key)
        if not isinstance(v, list):
            return []
        return [str(s)[:100] for s in v[:50] if isinstance(s, (str, int, float))]

    return {
        "matched_skills": _strs("matched_skills"),
        "missing_skills": _strs("missing_skills"),
        "preferred_skills": _strs("preferred_skills"),
    }


class DocumentCreate(BaseModel):
    document: dict
    template: str = "ats"
    resume_id: Optional[int] = None
    source_analysis_id: Optional[int] = None
    kind: str = "manual"


@router.post("/resume/parse", status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
async def parse_resume_document(request: Request, file: UploadFile = File(...),
                                user: User = Depends(get_current_user),
                                db: Session = Depends(get_db)):
    """Parse an uploaded resume into an editable ResumeDocument
    (stateless — nothing persisted)."""
    data = await _validated_upload(file, db, user, "resume_parse")

    def _parse() -> dict:
        text = _extract_text(data, file.filename or "")
        if len(text.strip()) < MIN_EXTRACTED_CHARS:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                                detail="Could not extract enough text from the resume")
        return build_document(text)

    try:
        document = await asyncio.to_thread(run_cpu_task, _parse)
    except ParserTimeout as exc:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                            detail="Document processing timed out; please try a simpler file") from exc
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Could not parse the uploaded document") from None
    return {"document": document}


@router.post("/resume/suggestions")
@limiter.limit(settings.rate_limit_public_write)
def resume_suggestions(request: Request, body: dict,
                       user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    """Deterministic improvement suggestions for an edited document."""
    document = _clean_document(body.get("document"))
    analysis = _clean_analysis_context(body.get("analysis"))
    profile = body.get("profile")
    if profile is not None:
        if not isinstance(profile, dict):
            raise HTTPException(status_code=422,
                                detail="profile must be an object")
        if len(json.dumps(profile, default=str)) > 128 * 1024:
            raise HTTPException(status_code=413,
                                detail="profile context too large")
    return {"suggestions": generate_suggestions(document, analysis, profile)}


@router.post("/resume/preview")
@limiter.limit("600/minute")  # debounced live-preview calls while typing
def resume_preview(request: Request, body: dict,
                   user: User = Depends(get_current_user)):
    """Render the editor's ResumeDocument to HTML for the live preview
    pane. No PDF render, no storage write — same templates as export."""
    document = _clean_document(body.get("document"))
    template = body.get("template")
    if template not in RESUME_TEMPLATES:
        template = "ats"
    return {"html": build_html(document, template),
            "template": template}


@router.post("/documents", status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
async def render_resume_document(request: Request, body: DocumentCreate,
                                 user: User = Depends(get_current_user),
                                 db: Session = Depends(get_db)):
    """Render the reviewed document to PDF and store it privately under
    ``user/{id}/``. Every render creates a new version row — originals
    are never overwritten."""
    document = _clean_document(body.document)
    template = body.template if body.template in RESUME_TEMPLATES else "ats"
    kind = body.kind if body.kind in DOCUMENT_KINDS else "manual"

    resume = None
    if body.resume_id is not None:
        resume = _owned_resume(db, user, body.resume_id)
    if body.source_analysis_id is not None:
        _owned_analysis(db, user, body.source_analysis_id)

    count = db.query(UserResumeDocument).filter(
        UserResumeDocument.user_id == user.id).count()
    if count >= MAX_DOCUMENTS_PER_USER:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail="Document limit reached")

    def _render_and_store() -> tuple:
        pdf = render_resume_pdf(document, template)
        key = f"user/{user.id}/doc-{uuid.uuid4().hex}.pdf"
        storage_mod.get_storage().put(key, pdf)
        return pdf, key

    try:
        pdf_bytes, storage_key = await asyncio.to_thread(_render_and_store)
    except Exception:
        log.exception("resume PDF render/store failed for user %s", user.id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Failed to generate the resume PDF") from None

    name = re.sub(r"[^A-Za-z0-9 _-]", "",
                  str(document.get("name") or "resume"))[:60].strip() or "resume"
    row = UserResumeDocument(
        user_id=user.id,
        resume_id=resume.id if resume else None,
        source_analysis_id=body.source_analysis_id,
        kind=kind,
        filename=f"{name}-resume.pdf",
        template=template,
        document_json=json.dumps(document, default=str),
        storage_key=storage_key,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    audit_record(db, action="resume_document_created",
                 resource_type="user_resume_document", resource_id=row.id,
                 metadata={"template": template, "kind": kind,
                           "size_bytes": len(pdf_bytes)})
    db.commit()
    return _doc_payload(row)


@router.get("/documents")
@limiter.limit(settings.rate_limit_public_read)
def list_documents(request: Request, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    rows = (db.query(UserResumeDocument)
            .filter(UserResumeDocument.user_id == user.id)
            .order_by(UserResumeDocument.id.desc()).limit(200).all())
    return {"documents": [_doc_payload(r) for r in rows]}


@router.get("/documents/{doc_id}")
@limiter.limit(settings.rate_limit_public_read)
def get_document(request: Request, doc_id: int, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    return _doc_payload(_owned_document(db, user, doc_id))


@router.get("/documents/{doc_id}/download")
@limiter.limit(settings.rate_limit_public_read)
def download_document(request: Request, doc_id: int, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    row = _owned_document(db, user, doc_id)
    if not row.storage_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="No PDF stored for this document")
    try:
        content = storage_mod.get_storage().get(row.storage_key)
    except Exception:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Stored PDF unavailable") from None
    audit_record(db, action="resume_document_downloaded",
                 resource_type="user_resume_document", resource_id=row.id)
    db.commit()
    safe = row.filename.replace('"', "").replace("\\", "_") or "resume.pdf"
    return Response(content=content, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{safe}"'})


@router.delete("/documents/{doc_id}", status_code=status.HTTP_200_OK)
@limiter.limit(settings.rate_limit_public_write)
def delete_document(request: Request, doc_id: int, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    row = _owned_document(db, user, doc_id)
    storage_failed = bool(row.storage_key) and not delete_with_retry(row.storage_key)
    db.delete(row)
    db.commit()
    audit_record(db, action="resume_document_deleted",
                 resource_type="user_resume_document", resource_id=doc_id,
                 outcome="success" if not storage_failed else "partial",
                 metadata={"storage_delete_failed": storage_failed})
    db.commit()
    return {"deleted": True}


# ---------- account deletion ----------

@router.delete("/account", status_code=status.HTTP_200_OK)
@limiter.limit("5/hour")
def delete_account(request: Request, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """Permanently delete the account and all owned data: resumes,
    analyses, generated documents, profile, and every stored file."""
    resumes = db.query(UserResume).filter(UserResume.user_id == user.id).all()
    docs = db.query(UserResumeDocument).filter(
        UserResumeDocument.user_id == user.id).all()

    storage_failures = 0
    for row in resumes + docs:
        if row.storage_key and not delete_with_retry(row.storage_key):
            storage_failures += 1

    db.query(UserResumeDocument).filter(
        UserResumeDocument.user_id == user.id).delete()
    db.query(UserAnalysis).filter(UserAnalysis.user_id == user.id).delete()
    db.query(UserResume).filter(UserResume.user_id == user.id).delete()
    db.query(UserProfile).filter(UserProfile.user_id == user.id).delete()
    # Audit rows keep history but must not FK-reference the deleted user.
    from ..db import AuditEvent
    db.query(AuditEvent).filter(AuditEvent.actor_id == user.id).update(
        {"actor_id": None, "actor_email": "deleted-user"})
    # actor=None: the audit row must not keep a FK reference to the
    # user being deleted (actor_id is a FK to users.id).
    audit_record(db, action="account_deleted",
                 resource_type="user", resource_id=user.id,
                 outcome="success" if not storage_failures else "partial",
                 metadata={"resumes": len(resumes), "documents": len(docs),
                           "storage_failures": storage_failures})
    db.delete(user)
    db.commit()
    return {"deleted": True,
            "storage_failures": storage_failures}
