"""Anonymous data retention & deletion lifecycle tests.

Covers: 30-day expiry enforcement, scheduled purge correctness, idempotency,
storage-failure handling, revoked-session cleanup, and post-purge access.
"""
import hashlib
import io
import os
import sys
import tempfile
import time
from datetime import timedelta

_tmpdb = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmpstore = tempfile.mkdtemp(prefix="retention_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdb.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["STORAGE_DIR"] = _tmpstore
os.environ["WORKER_ENABLED"] = "false"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from main import app
from app.config import settings
from app.db import (AnonymousSession, PublicScreening, SessionLocal, utcnow)
from app.services import retention
from app.services.storage import get_storage

client = TestClient(app)

RESUME = """Test Person
test@example.com

Experience
Engineer at Corp, 2020 - Present
- Built things with Python

Skills
Python, SQL, Docker
"""

JD = """Software Engineer role. Requirements: Python, SQL, Docker, 2+ years experience."""


def _docx(text: str = RESUME) -> bytes:
    import docx
    d = docx.Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _new_session() -> str:
    return client.post("/api/v1/public/sessions").json()["token"]


def _screen(token: str):
    r = client.post(
        "/api/v1/public/screenings",
        files=[("file", ("cv.docx", _docx(), "application/octet-stream"))],
        data={"job_description": JD},
        headers={"X-Anon-Session": token})
    assert r.status_code == 201, r.text
    return r.json()


def _expire(token: str):
    db = SessionLocal()
    try:
        sess = db.query(AnonymousSession).filter(
            AnonymousSession.token_hash == hashlib.sha256(token.encode()).hexdigest()
        ).first()
        sess.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
        return sess.id
    finally:
        db.close()


def _screening_key(screening_id: int) -> str:
    db = SessionLocal()
    try:
        row = db.query(PublicScreening).filter(
            PublicScreening.id == screening_id).first()
        return row.resume_storage_key if row else ""
    finally:
        db.close()


# ---------- retention policy ----------

def test_default_ttl_is_30_days():
    assert settings.anon_session_ttl_days == 30
    token = _new_session()
    db = SessionLocal()
    try:
        sess = db.query(AnonymousSession).filter(
            AnonymousSession.token_hash == hashlib.sha256(token.encode()).hexdigest()
        ).first()
        delta = sess.expires_at - sess.created_at
        assert timedelta(days=29) < delta <= timedelta(days=31)
    finally:
        db.close()


# ---------- purge correctness ----------

def test_purge_removes_expired_session_screening_and_object():
    token = _new_session()
    scr = _screen(token)
    sid = _expire(token)
    key = _screening_key(scr["id"])
    assert key and get_storage().exists(key), "expected stored resume object"

    stats = retention.purge_expired_anonymous()
    assert stats["sessions_deleted"] >= 1
    assert stats["screenings_deleted"] >= 1
    assert stats["storage_failures"] == 0

    db = SessionLocal()
    try:
        assert db.query(AnonymousSession).filter(
            AnonymousSession.id == sid).first() is None
        assert db.query(PublicScreening).filter(
            PublicScreening.id == scr["id"]).first() is None
    finally:
        db.close()
    assert not get_storage().exists(key), "resume object should be deleted"
    # Access is dead: token resolves to nothing.
    assert client.get("/api/v1/public/sessions/current",
                      headers={"X-Anon-Session": token}).status_code == 401


def test_purge_is_idempotent():
    token = _new_session()
    _screen(token)
    _expire(token)
    first = retention.purge_expired_anonymous()
    second = retention.purge_expired_anonymous()
    assert first["sessions_deleted"] >= 1
    assert second["sessions_deleted"] == 0
    assert second["screenings_deleted"] == 0


def test_purge_leaves_live_sessions_alone():
    live = _new_session()
    scr = _screen(live)
    dead = _new_session()
    _expire(dead)
    retention.purge_expired_anonymous()
    # Live session + its data untouched.
    assert client.get("/api/v1/public/sessions/current",
                      headers={"X-Anon-Session": live}).status_code == 200
    assert client.get(f"/api/v1/public/screenings/{scr['id']}",
                      headers={"X-Anon-Session": live}).status_code == 200


def test_purge_removes_revoked_sessions():
    token = _new_session()
    _screen(token)
    assert client.post("/api/v1/public/sessions/revoke",
                       headers={"X-Anon-Session": token}).status_code == 200
    stats = retention.purge_expired_anonymous()
    assert stats["sessions_deleted"] >= 1


# ---------- storage failure handling ----------

def test_purge_reports_storage_failures_but_deletes_pii(monkeypatch):
    token = _new_session()
    scr = _screen(token)
    _expire(token)

    monkeypatch.setattr(retention, "delete_with_retry", lambda k: False)
    stats = retention.purge_expired_anonymous()
    assert stats["storage_failures"] >= 1

    db = SessionLocal()
    try:
        # PII rows are gone even though the object delete failed —
        # the leftover object is an orphan for storage_gc to collect.
        assert db.query(PublicScreening).filter(
            PublicScreening.id == scr["id"]).first() is None
    finally:
        db.close()


def test_maybe_sweep_respects_interval(monkeypatch):
    monkeypatch.setattr(retention, "_last_sweep", time.time())
    assert retention.maybe_sweep() is None
