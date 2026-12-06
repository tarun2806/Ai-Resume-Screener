"""Orphaned storage-object garbage collection.

Storage objects become orphans when a DB delete succeeds while the object
delete fails, or a crash lands between put() and commit() — including
objects left behind by the removed anonymous/HR features. This module
runs ``storage_gc.gc_orphans`` on an interval; only objects older than
``min_age_seconds`` are eligible, which protects files whose DB row is
still being created (put happens before commit in the upload paths).

Orphan detection requires the storage backend to support listing; when it
doesn't, the sweep is a no-op rather than risking data loss.
"""
import logging
import time

from app.db import SessionLocal
from app.services import storage_gc

log = logging.getLogger(__name__)

MIN_AGE_SECONDS = 86400.0  # 24h — in-flight uploads are never eligible

_last_sweep = 0.0
_sweep_interval = 300.0


def _interval() -> float:
    try:
        from app.config import settings
        return max(60.0, float(
            getattr(settings, "gc_sweep_interval_seconds", 300) or 300))
    except Exception:
        return 300.0


def maybe_sweep() -> dict | None:
    """Run the orphan GC at most once per sweep interval. Called from the
    resume-upload path; returns stats when a sweep ran, else None."""
    global _last_sweep, _sweep_interval
    _sweep_interval = _interval()
    now = time.time()
    if now - _last_sweep < _sweep_interval:
        return None
    _last_sweep = now
    db = SessionLocal()
    try:
        stats = storage_gc.gc_orphans(db, min_age_seconds=MIN_AGE_SECONDS,
                                      dry_run=False)
        if stats["deleted_count"] or stats["failed_count"]:
            log.info("storage orphan sweep: %s", stats)
        return stats
    except Exception:
        log.exception("scheduled storage orphan sweep failed")
        return None
    finally:
        db.close()
