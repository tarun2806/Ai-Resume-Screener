"""Orphaned resume-object detection and cleanup.

A storage object is an orphan when no Application or PublicScreening row
references its key (e.g. a DB delete succeeded while the object delete
failed, or a crash between put() and commit()).

Only objects older than ``min_age_seconds`` are eligible, which avoids
deleting files whose DB row is still being created (put happens before
commit in the upload paths).
"""
import logging
import time

from sqlalchemy.orm import Session

from app.db import Application, PublicScreening
from app.services.storage import get_storage

log = logging.getLogger(__name__)


def referenced_keys(db: Session) -> set[str]:
    keys = set()
    for model in (Application, PublicScreening):
        for (k,) in db.query(model.resume_storage_key).filter(
                model.resume_storage_key != ""):
            keys.add(k)
    return keys


def find_orphans(db: Session, min_age_seconds: float = 86400.0) -> list[str]:
    """Storage keys with no DB reference and older than min_age_seconds."""
    cutoff = time.time() - min_age_seconds
    referenced = referenced_keys(db)
    orphans = []
    try:
        objects = get_storage().list_objects()
    except Exception as exc:  # noqa: BLE001 — backend may not support listing
        log.warning("storage listing unavailable: %s", type(exc).__name__)
        return []
    for key, mtime in objects:
        if key not in referenced and mtime and mtime < cutoff:
            orphans.append(key)
        elif key not in referenced and not mtime:
            # Unknown mtime (e.g. S3 without LastModified) — be conservative.
            continue
    return orphans


def gc_orphans(db: Session, min_age_seconds: float = 86400.0,
               dry_run: bool = True, delete_fn=None) -> dict:
    """Delete orphaned objects. dry_run=True only reports them."""
    from app.services.storage import delete_with_retry
    delete_fn = delete_fn or delete_with_retry
    orphans = find_orphans(db, min_age_seconds)
    deleted, failed = [], []
    if not dry_run:
        for key in orphans:
            if delete_fn(key):
                deleted.append(key)
            else:
                failed.append(key)
    return {
        "orphan_count": len(orphans),
        "deleted_count": len(deleted),
        "failed_count": len(failed),
        "dry_run": dry_run,
        "orphans": orphans[:200],
    }
