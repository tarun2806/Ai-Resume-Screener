"""Private resume storage tests: keys, traversal, download auth, deletion."""
import os
import sys
import tempfile

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_storage = tempfile.mkdtemp(prefix="resumes-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["STORAGE_DIR"] = _storage
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from main import app
from app.services.storage import (
    LocalStorage, StorageError, generate_key, get_storage, validate_key,
)

client = TestClient(app)

DOCX_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "frontend", "e2e", "fixtures", "strong.docx")
DOCX_BYTES = open(DOCX_PATH, "rb").read() if os.path.exists(DOCX_PATH) else None
MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _register(email):
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": "password123",
        "name": email.split("@")[0]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


# ---------- unit: keys & traversal ----------

def test_key_generation_is_opaque_and_tenant_namespaced():
    k1 = generate_key(7, ".pdf")
    k2 = generate_key(7, ".pdf")
    assert k1 != k2
    assert k1.startswith("7/")
    assert "@" not in k1 and " " not in k1
    assert "stor" not in k1.lower()


def test_validate_key_rejects_traversal():
    for bad in ["../etc/passwd", "a/../../b.pdf", "/abs/path.pdf", "x.exe",
                "noext", "", "a b.pdf", "..%2f.pdf"]:
        with pytest.raises(StorageError):
            validate_key(bad)
    assert validate_key("3/abc123.pdf") == "3/abc123.pdf"


def test_local_storage_roundtrip_and_delete():
    st = LocalStorage(tempfile.mkdtemp())
    key = generate_key(1, ".docx")
    payload = b"PK\x03\x04fake"
    st.put(key, payload)
    assert st.get(key) == payload
    assert st.exists(key)
    st.delete(key)
    assert not st.exists(key)
    st.delete(key)  # idempotent


# ---------- API: resume library storage ----------

def test_resume_stores_original_and_download_authorized():
    assert DOCX_BYTES, "missing strong.docx fixture"
    a = _register("stor-a@t.com")
    b = _register("stor-b@t.com")

    r = client.post("/api/v1/applicant/resumes",
                    files={"file": ("alice-cv.docx", DOCX_BYTES, MIME)},
                    headers=a)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]

    # owner can download the original bytes
    r = client.get(f"/api/v1/applicant/resumes/{rid}/download", headers=a)
    assert r.status_code == 200
    assert r.content[:2] == b"PK"
    assert "alice-cv.docx" in r.headers.get("content-disposition", "")

    # another user gets 404 — no existence leak
    assert client.get(f"/api/v1/applicant/resumes/{rid}", headers=b).status_code == 404
    assert client.get(f"/api/v1/applicant/resumes/{rid}/download",
                      headers=b).status_code == 404

    # storage key is opaque and namespaced under the user id
    from app.db import SessionLocal, UserResume
    db = SessionLocal()
    row = db.query(UserResume).filter(UserResume.id == rid).first()
    key = row.storage_key
    assert key and key.startswith(f"user/")
    assert key.split("/")[-1] != "alice-cv.docx"
    db.close()
    assert get_storage().exists(key)


def test_account_deletion_removes_stored_files():
    assert DOCX_BYTES, "missing strong.docx fixture"
    a = _register("stor-del@t.com")
    r = client.post("/api/v1/applicant/resumes",
                    files={"file": ("doomed.docx", DOCX_BYTES, MIME)},
                    headers=a)
    assert r.status_code == 201, r.text

    from app.db import SessionLocal, UserResume
    db = SessionLocal()
    row = db.query(UserResume).filter(UserResume.filename == "doomed.docx").first()
    key = row.storage_key
    db.close()
    assert get_storage().exists(key)

    r = client.delete("/api/v1/applicant/account", headers=a)
    assert r.status_code == 200, r.text
    assert r.json()["deleted"] is True
    assert not get_storage().exists(key)

    # token is now useless — user row is gone
    assert client.get("/api/v1/applicant/resumes", headers=a).status_code == 401
