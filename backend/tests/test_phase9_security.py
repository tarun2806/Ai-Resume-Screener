"""Phase 9: application security & abuse-prevention tests.

Covers rate limiting (enabled at runtime), request-size guards, security
headers, authorization boundaries (auth/IDOR), input safety, and abuse
scenarios. Runs with RATE_LIMIT_ENABLED=false by default; the
rate-limit test enables the limiter explicitly and restores state.
"""
import io
import os
import sys
import tempfile

_tmpdb = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmpstore = tempfile.mkdtemp(prefix="sec9_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdb.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["STORAGE_DIR"] = _tmpstore
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from main import app
from app.config import settings
from app.ratelimit import limiter

client = TestClient(app)

RESUME = """Jane Doe
jane.doe@example.com

Experience
Engineer at Corp, 2020 - Present
- Built Python services

Skills
Python, SQL, Docker
"""
JD = "Software Engineer role. Requirements: Python, SQL, Docker, 2+ years experience."


def _docx(text: str = RESUME) -> bytes:
    import docx
    d = docx.Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _register(email: str) -> dict:
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": "password123", "name": "T"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _upload(auth: dict, name: str = "cv.docx") -> dict:
    r = client.post("/api/v1/applicant/resumes",
                    files=[("file", (name, _docx(), "application/octet-stream"))],
                    headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


# ---------- request-size guards ----------

def test_oversized_declared_body_rejected_413(monkeypatch):
    monkeypatch.setattr(settings, "max_request_bytes", 200)
    r = client.post("/api/v1/auth/login",
                    json={"email": "a" * 500, "password": "b" * 500})
    assert r.status_code == 413


def test_oversized_job_description_rejected():
    auth = _register("jd-big@t.com")
    resume = _upload(auth)
    r = client.post("/api/v1/applicant/analyses",
                    data={"resume_id": str(resume["id"]),
                          "job_description": "x" * (settings.max_jd_chars + 1)},
                    headers=auth)
    assert r.status_code == 413


# ---------- security headers ----------

def test_security_headers_on_api():
    r = client.get("/api/v1/config")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "no-store" in r.headers.get("cache-control", "")


# ---------- authorization boundaries ----------

def test_protected_routes_reject_unauthenticated():
    for method, path in (
        ("get", "/api/v1/profile"),
        ("get", "/api/v1/applicant/resumes"),
        ("get", "/api/v1/applicant/analyses"),
        ("get", "/api/v1/applicant/documents"),
        ("post", "/api/v1/applicant/resumes"),
        ("post", "/api/v1/applicant/analyses"),
        ("post", "/api/v1/applicant/documents"),
    ):
        r = getattr(client, method)(path)
        assert r.status_code == 401, (method, path, r.status_code)


def test_forged_token_rejected():
    r = client.get("/api/v1/applicant/resumes",
                   headers={"Authorization": "Bearer forged.token.here"})
    assert r.status_code == 401


def test_resume_idor_cross_user():
    """Sequential resume IDs must not leak across users."""
    a = _register("idor-a@t.com")
    b = _register("idor-b@t.com")
    ra = _upload(a)
    rid = ra["id"]
    for probe in (rid, rid + 1, rid - 1, 1, 99999):
        r = client.get(f"/api/v1/applicant/resumes/{probe}", headers=b)
        assert r.status_code == 404, probe
        r = client.get(f"/api/v1/applicant/resumes/{probe}/download", headers=b)
        assert r.status_code == 404, probe
        r = client.delete(f"/api/v1/applicant/resumes/{probe}", headers=b)
        assert r.status_code == 404, probe


def test_analysis_idor_cross_user():
    a = _register("idor2-a@t.com")
    b = _register("idor2-b@t.com")
    ra = _upload(a)
    r = client.post("/api/v1/applicant/analyses",
                    data={"resume_id": str(ra["id"]), "job_description": JD},
                    headers=a)
    assert r.status_code == 201, r.text
    aid = r.json()["id"]
    for probe in (aid, aid + 1, 1, 99999):
        assert client.get(f"/api/v1/applicant/analyses/{probe}",
                          headers=b).status_code == 404
        assert client.delete(f"/api/v1/applicant/analyses/{probe}",
                             headers=b).status_code == 404


def test_document_idor_cross_user():
    a = _register("idor3-a@t.com")
    b = _register("idor3-b@t.com")
    ra = _upload(a)
    doc = {"name": "T", "sections": {"summary": {"text": "hi"}}}
    r = client.post("/api/v1/applicant/documents",
                    json={"document": doc, "resume_id": ra["id"]}, headers=a)
    assert r.status_code == 201, r.text
    did = r.json()["id"]
    for probe in (did, did + 1, 1, 99999):
        assert client.get(f"/api/v1/applicant/documents/{probe}",
                          headers=b).status_code == 404
        assert client.get(f"/api/v1/applicant/documents/{probe}/download",
                          headers=b).status_code == 404
        assert client.delete(f"/api/v1/applicant/documents/{probe}",
                             headers=b).status_code == 404


def test_removed_recruiter_routes_are_gone():
    """HR/ATS surfaces must not exist anymore."""
    auth = _register("gone@t.com")
    for path in ("/api/v1/ats/jobs", "/api/v1/orgs", "/api/v1/jobs/analyze",
                 "/api/v1/matches/", "/api/v1/public/screenings",
                 "/api/v1/public/sessions", "/api/v1/public/demo/jobs"):
        assert client.get(path, headers=auth).status_code == 404, path
        assert client.post(path, headers=auth).status_code == 404, path


# ---------- input safety ----------

def test_xss_payload_in_jd_stored_as_inert_data():
    auth = _register("xss@t.com")
    resume = _upload(auth)
    evil_jd = JD + " <script>alert('xss')</script> " + "padding " * 20
    r = client.post("/api/v1/applicant/analyses",
                    data={"resume_id": str(resume["id"]),
                          "job_description": evil_jd},
                    headers=auth)
    assert r.status_code == 201, r.text
    body = r.json()
    assert isinstance(body["analysis"]["overall_score"], float)


def test_malicious_filename_sanitized():
    auth = _register("fname@t.com")
    r = client.post(
        "/api/v1/applicant/resumes",
        files=[("file", ("../../etc/passwd.docx", _docx(),
                         "application/octet-stream"))],
        headers=auth)
    assert r.status_code == 201, r.text
    fname = r.json()["filename"]
    assert ".." not in fname and "/" not in fname and "\\" not in fname


def test_invalid_json_rejected_not_500():
    auth = _register("badjson@t.com")
    r = client.post("/api/v1/applicant/resume/suggestions",
                    content=b"{not json",
                    headers={**auth, "Content-Type": "application/json"})
    assert r.status_code in (400, 401, 422)


# ---------- rate limiting (enabled at runtime) ----------

def test_register_rate_limited():
    """Register is 10/minute per IP: the 11th attempt must 429."""
    limiter.enabled = True
    try:
        limiter.reset()
        codes = []
        for i in range(11):
            codes.append(client.post("/api/v1/auth/register", json={
                "email": f"rl-{i}@t.com", "password": "password123",
                "name": "RL"}).status_code)
        assert 429 in codes
    finally:
        limiter.enabled = False
        limiter.reset()
