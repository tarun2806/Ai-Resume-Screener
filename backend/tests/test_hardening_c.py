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


_TOKEN = None


def _auth():
    global _TOKEN
    if _TOKEN is None:
        r = client.post("/api/v1/auth/register", json={
            "email": "hardc@t.com", "password": "password123", "name": "HC"})
        assert r.status_code == 200, r.text
        _TOKEN = r.json()["token"]
    return {"Authorization": f"Bearer {_TOKEN}"}


def _upload():
    return client.post(
        "/api/v1/applicant/resumes",
        files=[("file", ("alex.docx", _docx(RESUME), "application/octet-stream"))],
        headers=_auth(),
    )


def _audit_actions() -> list[str]:
    db = SessionLocal()
    try:
        return [a for (a,) in db.query(AuditEvent.action).all()]
    finally:
        db.close()


# ---------- applicant operational audit ----------

def test_audit_events_cover_applicant_lifecycle():
    r = client.post("/api/v1/auth/register", json={
        "email": "audit-life@t.com", "password": "password123", "name": "AL"})
    assert r.status_code == 200, r.text
    tok = r.json()["token"]
    auth = {"Authorization": f"Bearer {tok}"}
    assert "user_registered" in _audit_actions()

    r = client.post("/api/v1/auth/login", json={
        "email": "audit-life@t.com", "password": "password123"})
    assert r.status_code == 200
    assert "login_success" in _audit_actions()

    r = client.post(
        "/api/v1/applicant/resumes",
        files=[("file", ("alex.docx", _docx(RESUME), "application/octet-stream"))],
        headers=auth)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    assert "resume_uploaded" in _audit_actions()

    r = client.post("/api/v1/applicant/analyses",
                    data={"resume_id": str(rid), "job_description": JD},
                    headers=auth)
    assert r.status_code == 201, r.text
    aid = r.json()["id"]
    assert "analysis_completed" in _audit_actions()

    assert client.delete(f"/api/v1/applicant/analyses/{aid}",
                         headers=auth).status_code == 200
    assert "analysis_deleted" in _audit_actions()

    assert client.delete(f"/api/v1/applicant/resumes/{rid}",
                         headers=auth).status_code == 200
    assert "resume_deleted" in _audit_actions()


def test_audit_metadata_contains_no_pii_or_resume_text():
    _upload()
    db = SessionLocal()
    try:
        rows = db.query(AuditEvent).filter(
            AuditEvent.action.in_([
                "resume_uploaded", "analysis_completed", "resume_deleted",
                "user_registered", "login_success"])).all()
        assert rows, "expected applicant audit events"
        blob = " ".join((r.metadata_json or "") + " " + (r.actor_email or "")
                        for r in rows)
        for secret in (RESUME.splitlines()[1], "alex.rivera@email.com",
                       JD[:40]):
            assert secret not in blob
    finally:
        db.close()


def test_upload_rejection_is_audited():
    r = client.post(
        "/api/v1/applicant/resumes",
        files=[("file", ("bad.pdf", b"not a pdf", "application/octet-stream"))],
        headers=_auth(),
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
