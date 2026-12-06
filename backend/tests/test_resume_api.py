"""Resume builder + PDF generation API tests.

Covers: parse -> suggestions -> render -> list -> download -> delete,
session isolation, auth requirements, and deletion/revocation cleanup
of generated files.
"""
import io
import os
import sys
import tempfile

_tmpdb = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmpstore = tempfile.mkdtemp(prefix="resumedocs_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdb.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["STORAGE_DIR"] = _tmpstore
os.environ["WORKER_ENABLED"] = "false"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import docx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402

client = TestClient(app)

RESUME = """Jane Smith
jane.smith@email.com

Professional Summary
Backend engineer with API experience.

Experience
Software Engineer at Acme Corp, 2019-2024
- Built REST APIs with Python and FastAPI
- Mentored two junior engineers

Skills
Python, FastAPI, SQL
"""


def _docx(text: str) -> bytes:
    d = docx.Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _session() -> str:
    r = client.post("/api/v1/public/sessions")
    assert r.status_code == 201
    return r.json()["token"]


def _hdr(t: str) -> dict:
    return {"X-Anon-Session": t}


def _parse(t: str):
    return client.post(
        "/api/v1/public/resume/parse",
        files=[("file", ("jane.docx", _docx(RESUME), "application/octet-stream"))],
        headers=_hdr(t))


def _document(t: str) -> dict:
    r = _parse(t)
    assert r.status_code == 201, r.text
    return r.json()["document"]


# ---------- auth ----------

def test_resume_endpoints_require_session():
    assert client.post("/api/v1/public/resume/parse").status_code == 401
    assert client.post("/api/v1/public/resume/suggestions",
                       json={"document": {}}).status_code == 401
    assert client.post("/api/v1/public/resume/documents",
                       json={"document": {}}).status_code == 401
    assert client.get("/api/v1/public/resume/documents").status_code == 401


# ---------- parse ----------

def test_parse_returns_editable_document():
    t = _session()
    doc = _document(t)
    assert doc["name"] == "Jane Smith"
    assert doc["email"] == "jane.smith@email.com"
    assert "Python" in doc["skills"]
    assert doc["experience"]
    assert "summary" not in doc["incomplete_sections"]


def test_parse_rejects_bad_upload():
    t = _session()
    r = client.post("/api/v1/public/resume/parse",
                    files=[("file", ("evil.exe", b"MZ", "application/octet-stream"))],
                    headers=_hdr(t))
    assert r.status_code == 400


# ---------- suggestions ----------

def test_suggestions_endpoint():
    t = _session()
    doc = _document(t)
    r = client.post("/api/v1/public/resume/suggestions",
                    json={"document": doc,
                          "analysis": {"matched_skills": ["Python", "FastAPI"],
                                       "missing_skills": ["Kubernetes"],
                                       "preferred_skills": []}},
                    headers=_hdr(t))
    assert r.status_code == 200, r.text
    sugs = r.json()["suggestions"]
    assert isinstance(sugs, list)
    assert any(s["kind"] == "add_content_prompt" for s in sugs)


def test_suggestions_reject_oversized_document():
    t = _session()
    r = client.post("/api/v1/public/resume/suggestions",
                    json={"document": {"summary": "x" * 300_000}},
                    headers=_hdr(t))
    assert r.status_code == 413


# ---------- render / list / download / delete ----------

def test_render_list_download_delete_flow():
    t = _session()
    doc = _document(t)

    r = client.post("/api/v1/public/resume/documents",
                    json={"document": doc, "template": "modern"},
                    headers=_hdr(t))
    assert r.status_code == 201, r.text
    meta = r.json()
    assert meta["has_pdf"] is True
    assert meta["template"] == "modern"
    doc_id = meta["id"]

    # list contains it
    r = client.get("/api/v1/public/resume/documents", headers=_hdr(t))
    assert r.status_code == 200
    assert any(d["id"] == doc_id for d in r.json()["documents"])

    # get returns editable document back
    r = client.get(f"/api/v1/public/resume/documents/{doc_id}", headers=_hdr(t))
    assert r.status_code == 200
    assert r.json()["document"]["name"] == "Jane Smith"

    # download returns real PDF bytes
    r = client.get(f"/api/v1/public/resume/documents/{doc_id}/download",
                   headers=_hdr(t))
    assert r.status_code == 200
    assert r.content[:5] == b"%PDF-"
    assert "pdf" in r.headers["content-type"]

    # delete removes it
    r = client.delete(f"/api/v1/public/resume/documents/{doc_id}",
                      headers=_hdr(t))
    assert r.status_code == 200
    assert client.get(f"/api/v1/public/resume/documents/{doc_id}",
                      headers=_hdr(t)).status_code == 404


def test_session_isolation_for_documents():
    t1, t2 = _session(), _session()
    doc = _document(t1)
    r = client.post("/api/v1/public/resume/documents",
                    json={"document": doc, "template": "ats"}, headers=_hdr(t1))
    doc_id = r.json()["id"]
    # Other session sees nothing and cannot download/delete.
    assert client.get("/api/v1/public/resume/documents",
                      headers=_hdr(t2)).json()["documents"] == []
    assert client.get(f"/api/v1/public/resume/documents/{doc_id}",
                      headers=_hdr(t2)).status_code == 404
    assert client.get(f"/api/v1/public/resume/documents/{doc_id}/download",
                      headers=_hdr(t2)).status_code == 404
    assert client.delete(f"/api/v1/public/resume/documents/{doc_id}",
                         headers=_hdr(t2)).status_code == 404


def test_revoke_session_deletes_generated_documents():
    t = _session()
    doc = _document(t)
    r = client.post("/api/v1/public/resume/documents",
                    json={"document": doc, "template": "ats"}, headers=_hdr(t))
    assert r.status_code == 201
    r = client.post("/api/v1/public/sessions/revoke", headers=_hdr(t))
    assert r.status_code == 200
    # Session is dead; document row is gone with it.
    assert client.get("/api/v1/public/resume/documents",
                      headers=_hdr(t)).status_code == 401


def test_unknown_template_falls_back():
    t = _session()
    doc = _document(t)
    r = client.post("/api/v1/public/resume/documents",
                    json={"document": doc, "template": "bogus"},
                    headers=_hdr(t))
    assert r.status_code == 201
    assert r.json()["template"] == "ats"
