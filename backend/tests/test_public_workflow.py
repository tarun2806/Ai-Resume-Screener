"""End-to-end public screening workflow tests.

Exercises the complete visitor journey against real endpoints:
session -> upload -> JD -> structured result -> retrieve -> history -> delete.
"""
import hashlib
import io
import os
import sys
import tempfile
from datetime import timedelta

import pytest

_tmpdb = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmpstore = tempfile.mkdtemp(prefix="journey_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdb.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["STORAGE_DIR"] = _tmpstore
os.environ["WORKER_ENABLED"] = "false"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from main import app
from app.db import AnonymousSession, SessionLocal, utcnow

client = TestClient(app)

RESUME = """Alex Rivera
alex.rivera@email.com | Seattle, WA

EXPERIENCE
Senior Software Engineer, CloudNine Inc, 2019 - Present
- Designed REST APIs in Python/FastAPI serving 2M requests/day
- Led migration to PostgreSQL and Docker-based deployments on AWS
- Mentored 4 engineers; owned CI/CD pipelines

Software Engineer, DataWorks LLC, 2016 - 2019
- Built Django web applications with PostgreSQL

EDUCATION
B.S. Computer Science, University of Washington, 2016

SKILLS
Python, FastAPI, Django, PostgreSQL, Docker, AWS, SQL, REST APIs,
JavaScript, React, Git, Linux, Kubernetes

CERTIFICATIONS
AWS Certified Solutions Architect
"""

JD = """Senior Backend Engineer — CloudNine platform team.

We are looking for a Senior Backend Engineer with 5+ years of experience
building scalable web services.

Requirements: Python, FastAPI or Django, PostgreSQL, Docker, AWS, REST API
design, SQL. Experience with Kubernetes is a plus.

Responsibilities: design and operate backend services, improve reliability,
mentor junior engineers, and partner with product on technical design.

Nice to have: Kubernetes, React, CI/CD experience.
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


def _screen(t: str, resume: str = RESUME, jd: str = JD):
    return client.post(
        "/api/v1/public/screenings",
        files=[("file", ("alex.docx", _docx(resume), "application/octet-stream"))],
        data={"job_description": jd},
        headers=_hdr(t),
    )


# ---------- full journey ----------

def test_complete_visitor_journey():
    token = _new_session()

    # Step: session validates
    r = client.get("/api/v1/public/sessions/current", headers=_hdr(token))
    assert r.status_code == 200
    assert r.json()["screenings_count"] == 0

    # Step: upload + JD -> structured result (no login anywhere)
    r = _screen(token)
    assert r.status_code == 201, r.text
    body = r.json()

    # Structured result contract
    assert 0 <= body["score"] <= 100
    assert body["verdict"]
    analysis = body["analysis"]
    for key in ("overall_score", "score_breakdown", "matched_skills",
                "missing_skills", "suggestions", "explanation",
                "extraction_limitations", "confidence"):
        assert key in analysis, f"missing analysis key: {key}"

    # Score breakdown shows real weights summing to ~1
    weights = {b["key"]: b["weight"] for b in analysis["score_breakdown"]}
    assert abs(sum(weights.values()) - 1.0) < 0.01
    assert weights["skill_overlap"] == pytest.approx(0.45, abs=0.01)

    # Extracted fields present and honest (name was in the resume)
    cand = analysis["candidate"]
    assert cand["name"]
    assert cand["skills"]

    # No raw resume text or internal fields leak in the payload
    assert "_resume_text" not in analysis
    assert "raw_text" not in cand

    # Result retrievable by id within the session
    r = client.get(f"/api/v1/public/screenings/{body['id']}", headers=_hdr(token))
    assert r.status_code == 200
    assert r.json()["score"] == body["score"]

    # Appears in session history
    r = client.get("/api/v1/public/screenings", headers=_hdr(token))
    assert [s["id"] for s in r.json()["screenings"]] == [body["id"]]

    # Delete works and removes it everywhere
    assert client.delete(f"/api/v1/public/screenings/{body['id']}",
                         headers=_hdr(token)).status_code == 200
    assert client.get(f"/api/v1/public/screenings/{body['id']}",
                      headers=_hdr(token)).status_code == 404
    assert client.get("/api/v1/public/screenings",
                      headers=_hdr(token)).json()["screenings"] == []


def test_result_persists_across_requests():
    token = _new_session()
    r1 = _screen(token).json()
    r2 = _screen(token).json()
    ids = {s["id"] for s in client.get("/api/v1/public/screenings",
                                     headers=_hdr(token)).json()["screenings"]}
    assert {r1["id"], r2["id"]} <= ids
    # Both retrievable independently
    for rid in (r1["id"], r2["id"]):
        assert client.get(f"/api/v1/public/screenings/{rid}",
                          headers=_hdr(token)).status_code == 200


# ---------- failure handling ----------

def test_empty_job_description_rejected():
    r = _screen(_new_session(), jd="")
    assert r.status_code == 422


def test_short_job_description_rejected():
    r = _screen(_new_session(), jd="Need a developer")
    assert r.status_code == 422


def test_invalid_resume_rejected():
    r = client.post(
        "/api/v1/public/screenings",
        files=[("file", ("bad.pdf", b"not a pdf", "application/octet-stream"))],
        data={"job_description": JD},
        headers=_hdr(_new_session()),
    )
    assert r.status_code == 400


def test_resume_with_no_extractable_text_rejected():
    # Valid docx structure but almost no text.
    import docx
    d = docx.Document()
    d.add_paragraph("hi")
    buf = io.BytesIO(); d.save(buf)
    r = client.post(
        "/api/v1/public/screenings",
        files=[("file", ("tiny.docx", buf.getvalue(), "application/octet-stream"))],
        data={"job_description": JD},
        headers=_hdr(_new_session()),
    )
    assert r.status_code == 422


def test_session_expiry_between_create_and_read():
    token = _new_session()
    scr = _screen(token).json()
    # Expire the session server-side; stored result must become unreachable.
    db = SessionLocal()
    try:
        sess = db.query(AnonymousSession).filter(
            AnonymousSession.token_hash == hashlib.sha256(token.encode()).hexdigest()
        ).first()
        sess.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    finally:
        db.close()
    assert client.get(f"/api/v1/public/screenings/{scr['id']}",
                      headers=_hdr(token)).status_code == 401


def test_session_isolation_on_journey():
    tok_a, tok_b = _new_session(), _new_session()
    scr_a = _screen(tok_a).json()
    _screen(tok_b)
    # B sees only their own record
    b_ids = {s["id"] for s in client.get("/api/v1/public/screenings",
                                       headers=_hdr(tok_b)).json()["screenings"]}
    assert scr_a["id"] not in b_ids
    assert client.get(f"/api/v1/public/screenings/{scr_a['id']}",
                      headers=_hdr(tok_b)).status_code == 404
