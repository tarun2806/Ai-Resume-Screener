"""Anonymous-data retention enforcement.

Anonymous screening records (public_screenings + anonymous_sessions) expire
ANON_SESSION_TTL_DAYS (default 30) days after creation. This module deletes
them — resume objects from storage, parsed text, match results, PII — in
batches. It is idempotent and safe to run repeatedly; storage delete
failures are retried, counted, and reported (never silently swallowed),
while DB rows are still removed so personal data does not outlive policy.
Orphaned objects left by storage failures are caught by storage_gc.
"""
import json
import logging
import time

from sqlalchemy.orm import Session

from app.config import settings
from app.db import (AnonymousSession, AuditEvent, PublicResumeDocument,
                    PublicScreening, SessionLocal, utcnow)
from app.services import learning
from app.services.storage import delete_with_retry

log = logging.getLogger(__name__)

DEFAULT_BATCH = 100


def purge_expired_anonymous(db: Session | None = None,
                            batch_size: int = DEFAULT_BATCH) -> dict:
    """Delete expired/revoked anonymous sessions and all their data.

    Returns counts for monitoring. Safe to call repeatedly.
    """
    own_db = db is None
    db = db or SessionLocal()
    stats = {"sessions_deleted": 0, "screenings_deleted": 0,
             "storage_failures": 0, "dry_run": False}
    try:
        now = utcnow()
        expired = (db.query(AnonymousSession)
                   .filter((AnonymousSession.expires_at < now) |
                           (AnonymousSession.revoked_at.isnot(None)))
                   .order_by(AnonymousSession.expires_at)
                   .limit(batch_size)
                   .all())
        for sess in expired:
            rows = db.query(PublicScreening).filter(
                PublicScreening.session_id == sess.id).all()
            for row in rows:
                if row.resume_storage_key:
                    if not delete_with_retry(row.resume_storage_key):
                        stats["storage_failures"] += 1
            stats["screenings_deleted"] += len(rows)
            docs = db.query(PublicResumeDocument).filter(
                PublicResumeDocument.session_id == sess.id).all()
            for doc in docs:
                if doc.storage_key:
                    if not delete_with_retry(doc.storage_key):
                        stats["storage_failures"] += 1
            stats["resume_documents_deleted"] = stats.get(
                "resume_documents_deleted", 0) + len(docs)
            # Remove consent/contribution records too (FK safety + privacy).
            learning.purge_session_learning(db, sess.id)
            db.delete(sess)  # cascade removes public_screenings rows
            stats["sessions_deleted"] += 1
        db.commit()

        if stats["sessions_deleted"] or stats["storage_failures"]:
            log.info("anonymous retention purge: %s", stats)
            db.add(AuditEvent(
                actor_id=None, actor_email="system",
                action="anon_retention_purge", resource_type="anonymous_session",
                resource_id="*", outcome="success" if not stats["storage_failures"] else "partial",
                metadata_json=json.dumps(stats)))
            db.commit()
        return stats
    except Exception:
        db.rollback()
        log.exception("anonymous retention purge failed")
        raise
    finally:
        if own_db:
            db.close()


# ------------------------------------------------------------- scheduler --

_last_sweep = 0.0
_sweep_interval = max(
    60.0,
    float(getattr(settings, "anon_sweep_interval_seconds", 300) or 300))


def maybe_sweep() -> dict | None:
    """Run the purge at most once per sweep interval. Called from the
    worker loop; returns stats when a sweep ran, else None."""
    global _last_sweep
    now = time.time()
    if now - _last_sweep < _sweep_interval:
        return None
    _last_sweep = now
    try:
        return purge_expired_anonymous()
    except Exception:
        log.exception("scheduled anonymous retention sweep failed")
        return None
