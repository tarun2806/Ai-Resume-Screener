"""Consent-based learning contribution.

Lifecycle: grant/decline/withdraw per purpose -> de-identified feature
snapshots -> eligibility tracking -> withdrawal quarantine -> deletion.

Privacy-by-design rules:
- Contributions contain ONLY derived features (skills, experience years,
  score components, matched/missing skills). Never raw resume text, names,
  emails, filenames, or free-text education.
- Consent is scoped to the anonymous session = the uploader's own session.
  Recruiter/authenticated uploads have no consent path, so they can never
  become learning data.
- Withdrawal quarantines (status='withdrawn') rather than deletes, so the
  audit trail of consent remains; 'deleted' removes the record entirely.
"""
import hashlib
import json
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.db import (AnonymousSession, LearningConsent, LearningContribution,
                    PublicScreening, utcnow)
from app.config import settings, SCORING_VERSION

log = logging.getLogger(__name__)

PURPOSES = ("resume_parsing", "job_matching")
ACTIONS = ("grant", "decline", "withdraw")

CONSENT_TEXT = {
    "resume_parsing": "Help improve resume parsing accuracy "
                      "(which sections and fields were detected).",
    "job_matching": "Help improve job-resume matching "
                    "(skill coverage and score signals vs. the job description).",
}


def _aware(dt):
    if dt is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def active_purposes(db: Session, session_id: int) -> list[str]:
    """Purposes whose LATEST consent record is 'granted'."""
    rows = (db.query(LearningConsent)
            .filter(LearningConsent.session_id == session_id)
            .order_by(LearningConsent.created_at.desc(),
                      LearningConsent.id.desc()).all())
    latest: dict[str, str] = {}
    for r in rows:
        latest.setdefault(r.purpose, r.status)
    return sorted(p for p, s in latest.items()
                  if s == "granted" and p in PURPOSES)


def consent_state(db: Session, session_id: int) -> dict:
    "Latest status per purpose for UI display."""
    rows = (db.query(LearningConsent)
            .filter(LearningConsent.session_id == session_id)
            .order_by(LearningConsent.created_at.desc()).all())
    state = {}
    for r in rows:
        if r.purpose not in state:
            state[r.purpose] = {
                "status": r.status,
                "consent_version": r.consent_version,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "withdrawn_at": r.withdrawn_at.isoformat() if r.withdrawn_at else None,
            }
    return {"purposes": {p: CONSENT_TEXT[p] for p in PURPOSES},
            "consents": state,
            "consent_version": LearningConsent.CONSENT_VERSION}


def record_consent(db: Session, session: AnonymousSession,
                   purpose: str, action: str) -> dict:
    """Record a consent action. Returns the updated consent state."""
    if purpose not in PURPOSES:
        raise ValueError("invalid purpose")
    if action not in ACTIONS:
        raise ValueError("invalid action")

    now = utcnow()
    if action in ("withdraw", "decline"):
        # A decline/withdraw after a grant revokes it: close the open grant
        # and quarantine contributions that relied on this purpose.
        revoked_status = "withdrawn" if action == "withdraw" else "declined"
        open_grant = (db.query(LearningConsent)
                      .filter(LearningConsent.session_id == session.id,
                              LearningConsent.purpose == purpose,
                              LearningConsent.status == "granted")
                      .order_by(LearningConsent.created_at.desc()).first())
        if open_grant:
            open_grant.status = revoked_status
            open_grant.withdrawn_at = now
        # Quarantine contributions that relied on this purpose.
        contribs = (db.query(LearningContribution)
                    .filter(LearningContribution.session_id == session.id,
                            LearningContribution.status == "eligible")
                    .all())
        for c in contribs:
            try:
                purposes = json.loads(c.purposes or "[]")
            except (ValueError, TypeError):
                purposes = []
            if purpose in purposes:
                purposes.remove(purpose)
                c.purposes = json.dumps(purposes)
                if not purposes:
                    c.status = "withdrawn"
                c.updated_at = now
        db.add(LearningConsent(
            session_id=session.id, purpose=purpose, status=revoked_status,
            consent_version=LearningConsent.CONSENT_VERSION,
            created_at=now, withdrawn_at=now))
    else:
        db.add(LearningConsent(
            session_id=session.id, purpose=purpose, status="granted",
            consent_version=LearningConsent.CONSENT_VERSION,
            created_at=now))
        db.flush()  # SessionLocal has autoflush=False; make the grant visible
        if action == "grant":
            # Retroactively snapshot the session's existing screenings.
            for scr in db.query(PublicScreening).filter(
                    PublicScreening.session_id == session.id).all():
                maybe_contribute(db, scr)
    db.commit()
    return consent_state(db, session.id)


def _deidentified_features(screening: PublicScreening) -> dict:
    """Extract ONLY derived, non-identifying features for learning."""
    try:
        match = json.loads(screening.match_result or "{}")
        parsed = json.loads(screening.parsed_profile or "{}")
    except (ValueError, TypeError):
        match, parsed = {}, {}
    skills = parsed.get("skills") or []
    if not isinstance(skills, list):
        skills = []
    return {
        "overall_score": match.get("overall_score"),
        "verdict": match.get("verdict"),
        "score_breakdown": match.get("score_breakdown"),
        "matched_skills": match.get("matched_skills", []),
        "missing_skills": match.get("missing_skills", []),
        "preferred_skills": match.get("preferred_skills", []),
        "preferred_skills_matched": match.get("preferred_skills_matched", []),
        "confidence": match.get("confidence"),
        "required_years": match.get("required_years"),
        "required_degree": match.get("required_degree"),
        "resume_skills": [s for s in skills if isinstance(s, str)][:50],
        "experience_years": parsed.get("experience_years"),
        "has_email": bool(parsed.get("email")),       # boolean only — never the value
        "has_name": bool(parsed.get("name")),          # boolean only — never the value
        "education_present": bool(parsed.get("education")),
        "scoring_version": SCORING_VERSION,
        "weights": settings.scoring_weights_json or "default",
    }


def maybe_contribute(db: Session, screening: PublicScreening) -> None:
    """Create a contribution snapshot iff the session has active consent
    and no contribution exists for this screening yet."""
    purposes = active_purposes(db, screening.session_id)
    if not purposes:
        return
    exists = db.query(LearningContribution).filter(
        LearningContribution.screening_id == screening.id).first()
    features = _deidentified_features(screening)
    if exists and exists.status == "eligible":
        return
    if exists:
        # Re-consent after withdrawal/deletion: reactivate the snapshot.
        exists.purposes = json.dumps(purposes)
        exists.features = json.dumps(features, default=str)
        exists.dataset_version = _dataset_version(db, features)
        exists.status = "eligible"
        exists.updated_at = utcnow()
        return
    db.add(LearningContribution(
        session_id=screening.session_id,
        screening_id=screening.id,
        purposes=json.dumps(purposes),
        features=json.dumps(features, default=str),
        dataset_version=_dataset_version(db, features),
        status="eligible",
    ))


def _dataset_version(db: Session, features: dict) -> str:
    """Reproducible content fingerprint for the contribution dataset.

    Hash-chains each contribution's de-identified feature snapshot onto the
    previous eligible dataset version. Deterministic for a given insertion
    sequence (same data -> same versions), O(1), and the fingerprint input
    contains no PII — features are already de-identified (canonical skill
    names, counts, and booleans only). The chain preserves provenance: any
    later change to the eligible set alters subsequent versions.
    """
    prev = (db.query(LearningContribution.dataset_version)
            .filter(LearningContribution.status == "eligible")
            .order_by(LearningContribution.id.desc())
            .limit(1).scalar())
    canonical = json.dumps(features, sort_keys=True, separators=(",", ":"),
                           default=str)
    feat_hash = hashlib.sha256(canonical.encode()).hexdigest()
    material = f"{prev or 'genesis'}|{feat_hash}"
    return "ds-" + hashlib.sha256(material.encode()).hexdigest()[:24]


def list_contributions(db: Session, session_id: int) -> list[dict]:
    rows = (db.query(LearningContribution)
            .filter(LearningContribution.session_id == session_id)
            .order_by(LearningContribution.created_at.desc()).all())
    return [{"id": r.id, "screening_id": r.screening_id,
             "purposes": json.loads(r.purposes or "[]"),
             "status": r.status,
             "dataset_version": r.dataset_version,
             "created_at": r.created_at.isoformat() if r.created_at else None}
            for r in rows]


def delete_contribution(db: Session, session_id: int,
                        contribution_id: int) -> bool:
    row = db.query(LearningContribution).filter(
        LearningContribution.id == contribution_id,
        LearningContribution.session_id == session_id).first()
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def purge_session_learning(db: Session, session_id: int) -> int:
    """Remove all learning records tied to a session (revoke/retention)."""
    n = db.query(LearningContribution).filter(
        LearningContribution.session_id == session_id).delete()
    db.query(LearningConsent).filter(
        LearningConsent.session_id == session_id).delete()
    return n


def eligible_contributions(db: Session) -> list[dict]:
    """Dataset export: only eligible contributions, de-identified features
    with provenance. Withdrawn/deleted records are excluded."""
    rows = (db.query(LearningContribution)
            .filter(LearningContribution.status == "eligible")
            .order_by(LearningContribution.id).all())
    return [{
        "contribution_id": r.id,
        "session_id": r.session_id,
        "screening_id": r.screening_id,
        "consent_id": r.consent_id,
        "purposes": json.loads(r.purposes or "[]"),
        "dataset_version": r.dataset_version,
        "features": json.loads(r.features or "{}"),
        "created_at": r.created_at.isoformat() if r.created_at else None,
    } for r in rows]
