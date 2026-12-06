"""Career profile endpoints for authenticated applicants.

One profile per user. Sections are allow-listed JSON values; incomplete
profiles are valid (any subset of sections may be present)."""
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import User, UserProfile, UserResume, get_db, utcnow

router = APIRouter(prefix="/profile", tags=["profile"])

PROFILE_SECTIONS = (
    "personal", "contact", "links", "education", "experience",
    "internships", "skills", "projects", "certifications",
    "achievements", "languages", "preferences",
)

MAX_SECTION_BYTES = 32 * 1024   # per-section serialized cap
MAX_PROFILE_BYTES = 256 * 1024  # whole-document serialized cap


def _empty_profile() -> Dict[str, Any]:
    return {name: {} for name in PROFILE_SECTIONS}


def _completion(data: Dict[str, Any]) -> float:
    filled = sum(1 for name in PROFILE_SECTIONS if data.get(name))
    return round(filled / len(PROFILE_SECTIONS) * 100, 1)


def _serialize(profile: Optional[UserProfile]) -> Dict[str, Any]:
    data = _empty_profile()
    if profile is not None:
        try:
            stored = json.loads(profile.data or "{}")
            if isinstance(stored, dict):
                for key, value in stored.items():
                    if key in PROFILE_SECTIONS:
                        data[key] = value
        except (ValueError, TypeError):
            pass
    return {
        "sections": data,
        "completion_pct": _completion(data),
        "updated_at": profile.updated_at.isoformat() if profile and profile.updated_at else None,
    }


def _get_or_create(db: Session, user: User) -> UserProfile:
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if profile is None:
        profile = UserProfile(user_id=user.id, data=json.dumps(_empty_profile()))
        db.add(profile)
        db.flush()
    return profile


class ProfileUpdate(BaseModel):
    # Partial update: only provided sections are replaced; others preserved.
    sections: Dict[str, Any] = Field(default_factory=dict)


@router.get("")
async def get_profile(user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    return _serialize(profile)


@router.put("")
async def update_profile(body: ProfileUpdate,
                         user: User = Depends(get_current_user),
                         db: Session = Depends(get_db)):
    unknown = set(body.sections) - set(PROFILE_SECTIONS)
    if unknown:
        raise HTTPException(status_code=422,
                            detail=f"Unknown profile sections: {sorted(unknown)}")
    for name, value in body.sections.items():
        if not isinstance(value, (dict, list, str, int, float, bool)) and value is not None:
            raise HTTPException(status_code=422,
                                detail=f"Section '{name}' must be a JSON value")
        try:
            if len(json.dumps(value, default=str)) > MAX_SECTION_BYTES:
                raise HTTPException(status_code=413,
                                    detail=f"Section '{name}' exceeds size limit")
        except (TypeError, ValueError):
            raise HTTPException(status_code=422,
                                detail=f"Section '{name}' is not JSON-serializable")

    profile = _get_or_create(db, user)
    data = json.loads(profile.data or "{}")
    if not isinstance(data, dict):
        data = {}
    data.update(body.sections)
    if len(json.dumps(data, default=str)) > MAX_PROFILE_BYTES:
        raise HTTPException(status_code=413, detail="Profile exceeds size limit")

    profile.data = json.dumps(data, default=str)
    profile.updated_at = utcnow()
    db.commit()
    db.refresh(profile)
    return _serialize(profile)


# ---------- resume -> profile import ----------

def _nonempty(value: Any) -> bool:
    return value not in (None, "", [], {})


def _document_to_sections(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Map a parsed ResumeDocument onto profile sections. Only verified,
    extracted fields are carried over — nothing is invented."""
    out: Dict[str, Any] = {}

    personal = {k: doc.get(k) for k in ("name", "location") if _nonempty(doc.get(k))}
    if _nonempty(doc.get("summary")):
        personal["summary"] = doc["summary"]
    if personal:
        out["personal"] = personal

    contact = {k: doc.get(k) for k in ("email", "phone") if _nonempty(doc.get(k))}
    if contact:
        out["contact"] = contact

    if _nonempty(doc.get("links")):
        out["links"] = {"items": doc["links"]}
    if _nonempty(doc.get("skills")):
        out["skills"] = {"items": doc["skills"]}
    if _nonempty(doc.get("experience")):
        out["experience"] = {"items": doc["experience"]}
    if _nonempty(doc.get("education")):
        out["education"] = {"items": doc["education"]}
    if _nonempty(doc.get("projects")):
        out["projects"] = {"items": doc["projects"]}
    if _nonempty(doc.get("certifications")):
        out["certifications"] = {"items": doc["certifications"]}
    return out


class ImportResumeRequest(BaseModel):
    resume_id: int = Field(gt=0)


@router.post("/import-resume")
async def import_resume(body: ImportResumeRequest,
                        user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    """Return profile sections pre-filled from a library resume's cached
    parse. Read-only — the client reviews and saves via PUT /profile so
    nothing overwrites existing profile data silently."""
    resume = (db.query(UserResume)
              .filter(UserResume.id == body.resume_id,
                      UserResume.user_id == user.id)
              .first())
    if resume is None:
        raise HTTPException(status_code=404, detail="Resume not found")
    try:
        doc = json.loads(resume.parsed_document or "{}")
    except (ValueError, TypeError):
        doc = {}
    if not isinstance(doc, dict) or not doc:
        raise HTTPException(status_code=422,
                            detail="Resume has no parsed content to import")
    return {
        "resume_id": resume.id,
        "filename": resume.filename,
        "sections": _document_to_sections(doc),
    }
