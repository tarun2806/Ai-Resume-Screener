"""Security tests for the anonymous public screening API.

Covers: session issuance/validation/expiry/revocation, session-scoped
resource isolation (Visitor A vs Visitor B), rejection of private API
access via anonymous credentials, and input validation.
"""
import io
import os
import sys
import tempfile
from datetime import timedelta

_tmpdb = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmpstore = tempfile.mkdtemp(prefix="anonstore_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdb.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["STORAGE_DIR"] = _tmpstore
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import hashlib

import pytest
from fastapi.testclient import TestClient

from main import app
from app.db import AnonymousSession, PublicScreening, SessionLocal, utcnow

client = TestClient(app)

RESUME_TEXT = """Jane Smith
jane@email.com

Experience
Software Engineer at TechCo, 2020 - Present
- Built APIs with Python and Django
- Worked with PostgreSQL and Docker on AWS

Education
B.Tech Computer Science, 2020

Skills
Python, Django, PostgreSQL, Docker, AWS, SQL
"""

JD = """We need a Software Engineer with 3+ years of experience.
Requirements: Python, Django, PostgreSQL, Docker, AWS, SQL, REST API.
Nice to have: Kubernetes, Machine Learning.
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
    assert r.status_code == 201, r.text
    return r.json()["token"]


def _hdr(token: str) -> dict:
    return {"X-Anon-Session": token}


def _db_session_for(token: str) -> AnonymousSession:
    db = SessionLocal()
    sess = db.query(AnonymousSession).filter(
        AnonymousSession.token_hash == hashlib.sha256(token.encode()).hexdigest()
    ).first()
    assert sess is not None
    return sess, db


def _screen(token: str, name: str = "jane.docx") -> dict:
    data = _docx(RESUME_TEXT)
    r = client.post(
        "/api/v1/public/screenings",
        files=[("file", (name, data, "application/octet-stream"))],
        data={"job_description": JD},
        headers=_hdr(token),
    )
    assert r.status_code == 201, r.text
    return r.json()


# ---------- session lifecycle ----------

def test_session_create_returns_token_once_and_hash_only():
    r = client.post("/api/v1/public/sessions")
    assert r.status_code == 201
    body = r.json()
    assert body["token"] and len(body["token"]) > 20
    assert "expires_at" in body

    sess, db = _db_session_for(body["token"])
    try:
        assert sess.token_hash != body["token"]
        assert len(sess.token_hash) == 64  # sha256 hex
        assert sess.revoked_at is None
    finally:
        db.close()


def test_session_current_and_invalid_token():
    token = _new_session()
    r = client.get("/api/v1/public/sessions/current", headers=_hdr(token))
    assert r.status_code == 200
    assert r.json()["screenings_count"] == 0

    r = client.get("/api/v1/public/sessions/current",
                   headers=_hdr("bogus-token"))
    assert r.status_code == 401

    r = client.get("/api/v1/public/sessions/current")
    assert r.status_code == 401


def test_session_expiry_rejected():
    token = _new_session()
    sess, db = _db_session_for(token)
    try:
        sess.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    finally:
        db.close()
    r = client.get("/api/v1/public/sessions/current", headers=_hdr(token))
    assert r.status_code == 401


def test_session_revocation_rejected_and_deletes_data():
    token = _new_session()
    scr = _screen(token)
    r = client.post("/api/v1/public/sessions/revoke", headers=_hdr(token))
    assert r.status_code == 200
    assert r.json()["revoked"] is True

    # Token is dead for everything afterwards.
    assert client.get("/api/v1/public/sessions/current",
                      headers=_hdr(token)).status_code == 401
    assert client.get(f"/api/v1/public/screenings/{scr['id']}",
                      headers=_hdr(token)).status_code == 401

    sess, db = _db_session_for(token)
    try:
        db.expire(sess)  # revoke committed in another session; reload
        assert db.query(PublicScreening).filter(
            PublicScreening.session_id == sess.id).count() == 0
        assert sess.revoked_at is not None
    finally:
        db.close()


# ---------- screening isolation ----------

def test_screening_create_and_own_access():
    token = _new_session()
    scr = _screen(token)
    assert scr["score"] > 0
    assert scr["filename"] == "jane.docx"
    assert "analysis" in scr
    assert "_resume_text" not in scr.get("analysis", {})

    r = client.get(f"/api/v1/public/screenings/{scr['id']}", headers=_hdr(token))
    assert r.status_code == 200
    assert r.json()["id"] == scr["id"]


def test_cross_session_access_denied():
    token_a = _new_session()
    token_b = _new_session()
    scr_a = _screen(token_a, "alice.docx")
    scr_b = _screen(token_b, "bob.docx")

    # B cannot read A's screening (404 — no existence leak).
    r = client.get(f"/api/v1/public/screenings/{scr_a['id']}", headers=_hdr(token_b))
    assert r.status_code == 404
    # B cannot delete A's screening.
    r = client.delete(f"/api/v1/public/screenings/{scr_a['id']}", headers=_hdr(token_b))
    assert r.status_code == 404
    # B's own screening still works.
    assert client.get(f"/api/v1/public/screenings/{scr_b['id']}",
                      headers=_hdr(token_b)).status_code == 200


def test_screening_list_scoped_to_session():
    token_a = _new_session()
    token_b = _new_session()
    _screen(token_a)
    _screen(token_a)
    _screen(token_b)

    la = client.get("/api/v1/public/screenings", headers=_hdr(token_a)).json()["screenings"]
    lb = client.get("/api/v1/public/screenings", headers=_hdr(token_b)).json()["screenings"]
    assert len(la) == 2 and len(lb) == 1
    assert {s["id"] for s in la}.isdisjoint({s["id"] for s in lb})


def test_delete_own_screening():
    token = _new_session()
    scr = _screen(token)
    r = client.delete(f"/api/v1/public/screenings/{scr['id']}", headers=_hdr(token))
    assert r.status_code == 200
    assert client.get(f"/api/v1/public/screenings/{scr['id']}",
                      headers=_hdr(token)).status_code == 404


def test_nonexistent_screening_404():
    token = _new_session()
    r = client.get("/api/v1/public/screenings/99999", headers=_hdr(token))
    assert r.status_code == 404


# ---------- input validation ----------

def test_short_job_description_rejected():
    token = _new_session()
    data = _docx(RESUME_TEXT)
    r = client.post(
        "/api/v1/public/screenings",
        files=[("file", ("jane.docx", data, "application/octet-stream"))],
        data={"job_description": "too short"},
        headers=_hdr(token),
    )
    assert r.status_code == 422


def test_bad_file_type_rejected():
    token = _new_session()
    r = client.post(
        "/api/v1/public/screenings",
        files=[("file", ("evil.exe", b"MZ\x90\x00", "application/octet-stream"))],
        data={"job_description": JD},
        headers=_hdr(token),
    )
    assert r.status_code == 400


def test_unscanned_text_rejected():
    token = _new_session()
    r = client.post(
        "/api/v1/public/screenings",
        files=[("file", ("empty.docx", b"not a docx", "application/octet-stream"))],
        data={"job_description": JD},
        headers=_hdr(token),
    )
    assert r.status_code == 400


# ---------- private API isolation ----------

def test_anon_token_does_not_unlock_private_api():
    token = _new_session()
    h = _hdr(token)
    # Anonymous header alone must not satisfy JWT-protected routes.
    assert client.get("/api/v1/ats/jobs", headers=h).status_code == 401
    assert client.get("/api/v1/ats/analytics", headers=h).status_code == 401
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401
    assert client.get("/api/v1/orgs", headers=h).status_code == 401


def test_screening_requires_session():
    data = _docx(RESUME_TEXT)
    r = client.post(
        "/api/v1/public/screenings",
        files=[("file", ("jane.docx", data, "application/octet-stream"))],
        data={"job_description": JD},
    )
    assert r.status_code == 401
