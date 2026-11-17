"""Regression tests: legacy endpoints must require auth; demo upload
restrictions must hold regardless of authentication."""
import os
import sys
import tempfile

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["JWT_SECRET"] = "test-secret-key-that-is-long-enough-32chars"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from main import app
from app.config import settings

client = TestClient(app)


def _register(email, role="candidate", password="password123"):
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": password, "name": email.split("@")[0], "role": role,
    })
    assert r.status_code == 200, r.text
    return r.json()


def _docx(text: str) -> bytes:
    import docx, io
    d = docx.Document()
    for line in text.split("\n"):
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


RESUME_TEXT = "\n".join(["Test User", "t@e.com"] + ["Experience line %d" % i for i in range(10)])
JD = "We need an engineer. Requirements: Python, SQL, 2+ years experience building backend services."

_token = None


def _auth():
    global _token
    if _token is None:
        _token = _register("legacy-auth@t.com", "candidate")["token"]
    return {"Authorization": f"Bearer {_token}"}


def test_unauthenticated_rejected():
    assert client.post("/api/v1/resumes/parse", files={
        "file": ("r.docx", _docx(RESUME_TEXT), "application/octet-stream")}).status_code == 401
    assert client.post("/api/v1/jobs/analyze", json={"description": JD}).status_code == 401
    assert client.post("/api/v1/matches/", json={
        "resume_data": {}, "job_data": {}}).status_code == 401
    assert client.post("/api/v1/matches/analyze", files={
        "file": ("r.docx", _docx(RESUME_TEXT), "application/octet-stream")},
        data={"job_description": JD}).status_code == 401


def test_authenticated_allowed():
    h = _auth()
    r = client.post("/api/v1/jobs/analyze", headers=h, json={"description": JD})
    assert r.status_code == 200, r.text
    r = client.post("/api/v1/matches/analyze", headers=h, files={
        "file": ("r.docx", _docx(RESUME_TEXT), "application/octet-stream")},
        data={"job_description": JD})
    assert r.status_code == 200, r.text
    r = client.post("/api/v1/resumes/parse", headers=h, files={
        "file": ("r.docx", _docx(RESUME_TEXT), "application/octet-stream")})
    assert r.status_code == 200, r.text


def test_uploads_disabled_blocks_even_authenticated():
    h = _auth()
    old = settings.uploads_enabled
    settings.uploads_enabled = False
    try:
        for path, kw in [
            ("/api/v1/resumes/parse", {"files": {"file": ("r.docx", _docx(RESUME_TEXT), "application/octet-stream")}}),
            ("/api/v1/matches/analyze", {"files": {"file": ("r.docx", _docx(RESUME_TEXT), "application/octet-stream")}, "data": {"job_description": JD}}),  # noqa
        ]:
            assert client.post(path, headers=h, **kw).status_code == 403, path
    finally:
        settings.uploads_enabled = old
