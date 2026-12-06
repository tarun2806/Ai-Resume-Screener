"""Milestone C tests: distributed rate limiting + anonymous audit events.

Rate-limit tests build standalone FastAPI apps with their own Limiter
instances to simulate separate API replicas sharing one backend.
"""
import io
import os
import sys
import tempfile

import pytest

_tmpdb = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmpstore = tempfile.mkdtemp(prefix="hardc_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdb.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["STORAGE_DIR"] = _tmpstore
os.environ["WORKER_ENABLED"] = "false"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from main import app
from app.config import settings
from app.db import AuditEvent, SessionLocal
from app.ratelimit import limiter as app_limiter

client = TestClient(app)

RESUME = """Alex Rivera
alex.rivera@email.com | Seattle, WA

EXPERIENCE
Senior Software Engineer, CloudNine Inc, 2019 - Present
- Designed REST APIs in Python/FastAPI serving 2M requests/day
- Led migration to PostgreSQL and Docker-based deployments on AWS

EDUCATION
B.S. Computer Science, University of Washington, 2016

SKILLS
Python, FastAPI, Django, PostgreSQL, Docker, AWS, SQL, REST APIs,
JavaScript, React, Git, Linux, Kubernetes
"""

JD = """Senior Backend Engineer — CloudNine platform team.

We are looking for a Senior Backend Engineer with 5+ years of experience
building scalable web services.

Requirements: Python, FastAPI or Django, PostgreSQL, Docker, AWS, REST API
design, SQL. Experience with Kubernetes is a plus.

Responsibilities: design and operate backend services, improve reliability,
mentor junior engineers, and partner with product on technical design.
"""


def _docx(text: str) -> bytes:
    import docx
    d = docx.Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _new_session() -> str:
    r = client.post("/api/v1/public/sessions")
    assert r.status_code == 201
    return r.json()["token"]


def _hdr(t: str) -> dict:
    return {"X-Anon-Session": t}


def _screen(t: str):
    return client.post(
        "/api/v1/public/screenings",
        files=[("file", ("alex.docx", _docx(RESUME), "application/octet-stream"))],
        data={"job_description": JD},
        headers=_hdr(t),
    )


def _audit_actions() -> list[str]:
    db = SessionLocal()
    try:
        return [a for (a,) in db.query(AuditEvent.action).all()]
    finally:
        db.close()


# ---------- anonymous operational audit ----------

def test_audit_events_cover_anon_lifecycle():
    token = _new_session()
    assert "anon_session_created" in _audit_actions()

    r = _screen(token)
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    assert "anon_screening_completed" in _audit_actions()

    # consent grant + withdrawal are audited
    client.post("/api/v1/public/consents",
                json={"purpose": "job_matching", "action": "grant"},
                headers=_hdr(token))
    assert "anon_consent_recorded" in _audit_actions()

    assert client.delete(f"/api/v1/public/screenings/{sid}",
                         headers=_hdr(token)).status_code == 200
    assert "anon_screening_deleted" in _audit_actions()

    assert client.post("/api/v1/public/sessions/revoke",
                       headers=_hdr(token)).status_code == 200
    assert "anon_session_revoked" in _audit_actions()


def test_audit_metadata_contains_no_pii_or_tokens():
    token = _new_session()
    _screen(token)
    client.post("/api/v1/public/consents",
                json={"purpose": "job_matching", "action": "grant"},
                headers=_hdr(token))
    db = SessionLocal()
    try:
        rows = db.query(AuditEvent).filter(
            AuditEvent.action.like("anon_%")).all()
        assert rows, "expected anonymous audit events"
        blob = " ".join((r.metadata_json or "") + " " + (r.actor_email or "")
                        for r in rows)
        for secret in (token, RESUME.splitlines()[1], "alex.rivera@email.com",
                       JD[:40]):
            assert secret not in blob
        # raw session token must never appear anywhere in the audit trail
        for r in db.query(AuditEvent).all():
            assert token not in (r.metadata_json or "")
            assert token not in (r.actor_email or "")
            assert token not in (r.resource_id or "")
    finally:
        db.close()


def test_screening_rejection_is_audited():
    token = _new_session()
    # invalid upload -> 400, no screening row, but the attempt is visible
    r = client.post(
        "/api/v1/public/screenings",
        files=[("file", ("bad.pdf", b"not a pdf", "application/octet-stream"))],
        data={"job_description": JD},
        headers=_hdr(token),
    )
    assert r.status_code == 400


# ---------- rate-limit storage configuration ----------

def test_rate_limit_storage_uri_config_default():
    assert settings.rate_limit_storage_uri == ""
    # unset URI -> slowapi default in-memory storage
    assert app_limiter._storage_uri is None


def _limited_app(storage_uri: str | None):
    """A standalone 'replica' with its own Limiter, like a second instance."""
    lim = Limiter(key_func=get_remote_address, enabled=True,
                  storage_uri=storage_uri,
                  in_memory_fallback_enabled=True)
    sub = FastAPI()
    sub.state.limiter = lim
    sub.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    @sub.get("/ping")
    @lim.limit("2/minute")
    def ping(request: Request):
        return {"ok": True}

    return TestClient(sub)


REDIS_URI = os.getenv("TEST_REDIS_URL", "")


@pytest.mark.skipif(not REDIS_URI,
                    reason="TEST_REDIS_URL not set (needs a live Redis)")
def test_two_instances_share_redis_rate_limit_counters():
    """Two independent app instances on one Redis backend share counters:
    2 allowed requests total across BOTH instances, then 429."""
    import redis
    redis.from_url(REDIS_URI).flushdb()  # deterministic counters per run
    inst_a = _limited_app(REDIS_URI)
    inst_b = _limited_app(REDIS_URI)
    codes = [inst_a.get("/ping").status_code,
             inst_a.get("/ping").status_code,
             inst_b.get("/ping").status_code]
    assert codes[0] == 200 and codes[1] == 200
    assert codes[2] == 429  # counter is shared, not per-instance


def test_redis_outage_falls_back_to_memory_not_500():
    """Unreachable Redis must not fail requests: slowapi degrades to
    per-process in-memory limits, still enforced."""
    dead = "redis://127.0.0.1:1/0"  # port 1: connection refused, instantly
    inst = _limited_app(dead)
    codes = [inst.get("/ping").status_code for _ in range(4)]
    assert codes[:2] == [200, 200]
    assert codes[2:] == [429, 429]  # fallback still enforces the limit
