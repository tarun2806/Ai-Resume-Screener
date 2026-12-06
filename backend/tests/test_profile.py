"""Career profile endpoints: auth required, section validation,
partial updates, per-user isolation."""
import os
import sys
import tempfile

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["JWT_SECRET"] = "test-secret-key-that-is-long-enough-32chars"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def _register(email, password="password123"):
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": password,
        "name": email.split("@")[0], "role": "candidate",
    })
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_profile_requires_auth():
    assert client.get("/api/v1/profile").status_code == 401
    assert client.put("/api/v1/profile", json={"sections": {}}).status_code == 401


def test_empty_profile_shape():
    token = _register("prof-empty@t.com")
    r = client.get("/api/v1/profile", headers=_auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    for section in ("personal", "contact", "skills", "experience",
                    "education", "projects", "preferences"):
        assert section in body["sections"]
    assert body["completion_pct"] == 0.0


def test_partial_update_and_completion():
    token = _register("prof-update@t.com")
    r = client.put("/api/v1/profile", headers=_auth(token), json={
        "sections": {
            "personal": {"full_name": "Ada Lovelace"},
            "skills": ["Python", "SQL"],
        }})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["sections"]["personal"]["full_name"] == "Ada Lovelace"
    assert body["sections"]["skills"] == ["Python", "SQL"]
    assert body["completion_pct"] > 0

    # Second update preserves earlier sections
    r = client.put("/api/v1/profile", headers=_auth(token), json={
        "sections": {"contact": {"email": "ada@x.com"}}})
    body = r.json()
    assert body["sections"]["personal"]["full_name"] == "Ada Lovelace"
    assert body["sections"]["contact"]["email"] == "ada@x.com"

    # GET reflects persisted state
    r = client.get("/api/v1/profile", headers=_auth(token))
    assert r.json()["sections"]["contact"]["email"] == "ada@x.com"


def test_unknown_section_rejected():
    token = _register("prof-unknown@t.com")
    r = client.put("/api/v1/profile", headers=_auth(token), json={
        "sections": {"ssn": "000-00-0000"}})
    assert r.status_code == 422


def test_oversized_section_rejected():
    token = _register("prof-big@t.com")
    r = client.put("/api/v1/profile", headers=_auth(token), json={
        "sections": {"personal": {"bio": "x" * 40000}}})
    assert r.status_code == 413


def test_profile_isolated_per_user():
    t1 = _register("prof-a@t.com")
    t2 = _register("prof-b@t.com")
    client.put("/api/v1/profile", headers=_auth(t1), json={
        "sections": {"personal": {"full_name": "User A"}}})
    r = client.get("/api/v1/profile", headers=_auth(t2))
    assert r.json()["sections"]["personal"] == {}
    assert r.json()["completion_pct"] == 0.0


def _insert_resume_for(email, name="cv.docx", parsed=None):
    import json as _json
    from app.db import SessionLocal, User, UserResume
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        row = UserResume(
            user_id=user.id, filename=name,
            storage_key=f"user/{user.id}/test-{name}",
            content_hash="x" * 64, size_bytes=10,
            content_type="application/octet-stream",
            is_default=0,
            parsed_document=_json.dumps(parsed or {}),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row.id
    finally:
        db.close()


def test_import_from_resume_maps_sections():
    token = _register("prof-import@t.com")
    rid = _insert_resume_for("prof-import@t.com", parsed={
        "name": "Ada Lovelace", "email": "ada@x.com",
        "phone": "+1 555", "location": "London",
        "summary": "Engineer",
        "skills": ["Python"], "links": ["https://github.com/a"],
        "experience": [{"title": "Dev"}], "education": [{"school": "MIT"}],
    })

    r = client.post("/api/v1/profile/import-resume",
                    headers=_auth(token), json={"resume_id": rid})
    assert r.status_code == 200, r.text
    secs = r.json()["sections"]
    assert secs["personal"]["name"] == "Ada Lovelace"
    assert secs["contact"]["email"] == "ada@x.com"
    assert secs["skills"]["items"] == ["Python"]
    assert secs["experience"]["items"][0]["title"] == "Dev"

    # Read-only: profile itself unchanged until PUT
    assert client.get("/api/v1/profile", headers=_auth(token)).json()["completion_pct"] == 0.0


def test_import_from_resume_rejects_foreign_and_empty():
    t1 = _register("prof-own@t.com")
    t2 = _register("prof-other@t.com")
    rid = _insert_resume_for("prof-own@t.com")  # empty parsed doc
    # Cross-user -> 404
    r = client.post("/api/v1/profile/import-resume",
                    headers=_auth(t2), json={"resume_id": rid})
    assert r.status_code == 404
    # No parsed document -> 422
    r = client.post("/api/v1/profile/import-resume",
                    headers=_auth(t1), json={"resume_id": rid})
    assert r.status_code == 422
