"""Milestone B hardening tests.

Covers: actual-byte request-size enforcement (chunked/missing
Content-Length), DOCX decompression-bomb archive validation, malware-scan
ordering before parsing, and bounded parser execution on the authenticated
ATS screening paths.
"""
import asyncio
import io
import os
import sys
import tempfile
import zipfile

_tmpdb = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmpstore = tempfile.mkdtemp(prefix="hardb_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdb.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["STORAGE_DIR"] = _tmpstore
os.environ["WORKER_ENABLED"] = "false"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from main import app, MaxBodySizeMiddleware
from app.config import settings
from app.utils.uploads import validate_upload, UploadValidationError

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


def _session() -> str:
    r = client.post("/api/v1/public/sessions")
    assert r.status_code == 201
    return r.json()["token"]


def _hdr(t: str) -> dict:
    return {"X-Anon-Session": t}


# ---------- request-size middleware: actual bytes, not Content-Length ----------

def _run_middleware(messages, inner_calls):
    """Drive MaxBodySizeMiddleware with a scripted ASGI receive channel."""
    sent = []

    async def receive():
        if messages:
            return messages.pop(0)
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    async def inner(scope, receive, send):
        inner_calls.append(scope)
        body = b""
        while True:
            m = await receive()
            if m["type"] == "http.request":
                body += m.get("body", b"")
                if not m.get("more_body", False):
                    break
            else:
                break
        response = {"type": "http.response.start", "status": 200,
                    "headers": [(b"content-length", str(len(body)).encode())]}
        await send(response)
        await send({"type": "http.response.body", "body": body})

    scope = {"type": "http", "method": "POST", "path": "/x",
             "headers": [], "query_string": b""}
    mw = MaxBodySizeMiddleware(inner)
    asyncio.run(mw(scope, receive, send))
    return sent


def _status_of(sent):
    for m in sent:
        if m["type"] == "http.response.start":
            return m["status"]
    return None


def test_chunked_body_over_limit_rejected_413(monkeypatch):
    """No Content-Length at all (chunked): actual bytes still counted."""
    monkeypatch.setattr(settings, "max_request_bytes", 100)
    calls = []
    msgs = [
        {"type": "http.request", "body": b"x" * 80, "more_body": True},
        {"type": "http.request", "body": b"x" * 80, "more_body": False},
    ]
    sent = _run_middleware(msgs, calls)
    assert _status_of(sent) == 413
    assert calls == []  # inner app never invoked


def test_chunked_body_under_limit_passes_and_replays(monkeypatch):
    monkeypatch.setattr(settings, "max_request_bytes", 1000)
    calls = []
    body = b"hello world"
    msgs = [
        {"type": "http.request", "body": body[:5], "more_body": True},
        {"type": "http.request", "body": body[5:], "more_body": False},
    ]
    sent = _run_middleware(msgs, calls)
    assert _status_of(sent) == 200
    assert len(calls) == 1
    # inner app saw the complete reassembled body
    assert any(m.get("body") == body for m in sent
               if m["type"] == "http.response.body")


def test_empty_body_request_passes(monkeypatch):
    monkeypatch.setattr(settings, "max_request_bytes", 10)
    calls = []
    msgs = [{"type": "http.request", "body": b"", "more_body": False}]
    sent = _run_middleware(msgs, calls)
    assert _status_of(sent) == 200


def test_disconnect_mid_body_aborts_silently(monkeypatch):
    monkeypatch.setattr(settings, "max_request_bytes", 1000)
    calls = []
    msgs = [
        {"type": "http.request", "body": b"x" * 50, "more_body": True},
        {"type": "http.disconnect"},
    ]
    sent = _run_middleware(msgs, calls)
    assert _status_of(sent) is None
    assert calls == []


def test_oversized_via_testclient_still_413(monkeypatch):
    """End-to-end: declared Content-Length path still works alongside."""
    monkeypatch.setattr(settings, "max_request_bytes", 200)
    r = client.post("/api/v1/auth/login",
                    json={"email": "a" * 500, "password": "b" * 500})
    assert r.status_code == 413


# ---------- DOCX archive (decompression-bomb) validation ----------

def _zip_bytes(entries: dict, compress: int = zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compress) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_valid_docx_still_accepted():
    assert validate_upload("cv.docx", _docx()) == ".docx"


def test_docx_too_many_entries_rejected(monkeypatch):
    monkeypatch.setattr(settings, "max_zip_entries", 5)
    entries = {"word/document.xml": "<x/>"}
    entries.update({f"f{i}.txt": "x" for i in range(10)})
    with pytest.raises(UploadValidationError, match="too many entries"):
        validate_upload("cv.docx", _zip_bytes(entries))


def test_docx_duplicate_entries_rejected():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", "<a/>")
        zf.writestr("word/document.xml", "<b/>")
    with pytest.raises(UploadValidationError, match="duplicate"):
        validate_upload("cv.docx", buf.getvalue())


def test_docx_nested_archive_rejected():
    data = _zip_bytes({"word/document.xml": "<x/>", "evil.zip": b"PK\x03\x04fake"})
    with pytest.raises(UploadValidationError, match="nested archive"):
        validate_upload("cv.docx", data)


def test_docx_uncompressed_size_limit_rejected(monkeypatch):
    # Normal docx decompresses to >1 KB; shrink the cap below that.
    monkeypatch.setattr(settings, "max_zip_uncompressed_mb", 0)
    with pytest.raises(UploadValidationError, match="safe size limit"):
        validate_upload("cv.docx", _docx())


def test_docx_compression_ratio_bomb_rejected(monkeypatch):
    # Highly compressible document.xml → extreme ratio on a >1 MB payload.
    big = "A" * (2 * 1024 * 1024)
    data = _zip_bytes({"word/document.xml": big})
    monkeypatch.setattr(settings, "max_zip_ratio", 50)
    with pytest.raises(UploadValidationError, match="compression ratio"):
        validate_upload("cv.docx", data)


def test_docx_small_file_high_ratio_allowed(monkeypatch):
    # Tiny archives legitimately exceed any ratio — the >1MB guard must
    # not reject them even with an absurdly low ratio cap.
    data = _zip_bytes({"word/document.xml": "A" * 5000})
    monkeypatch.setattr(settings, "max_zip_ratio", 1)
    assert validate_upload("cv.docx", data) == ".docx"


# ---------- malware scan runs before parsing ----------

def test_scan_precedes_parse_in_public_screening(monkeypatch):
    order = []
    monkeypatch.setattr("app.api.public.scan_bytes",
                        lambda b: order.append("scan") or "clean")
    monkeypatch.setattr("app.api.public.extract_text",
                        lambda b, f: order.append("parse") or RESUME)
    token = _session()
    r = client.post(
        "/api/v1/public/screenings",
        files=[("file", ("cv.docx", _docx(), "application/octet-stream"))],
        data={"job_description": JD},
        headers=_hdr(token))
    assert r.status_code == 201, r.text
    assert order[:2] == ["scan", "parse"]


# ---------- authenticated ATS screening is parser-bounded ----------

def _register(email, role="recruiter", password="password123"):
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": password, "name": email.split("@")[0],
        "role": role})
    assert r.status_code == 200, r.text
    return r.json()


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_screen_one_uses_bounded_parser_pool(monkeypatch):
    """_screen_one must route through run_cpu_task (timeout + pool)."""
    import app.api.ats as ats
    calls = []

    def fake_run(fn, *a, **k):
        calls.append(fn)
        return fn()

    monkeypatch.setattr(ats, "run_cpu_task", fake_run)
    job = type("J", (), {"description": JD})()
    out = ats._screen_one(_docx(), "cv.docx", job)
    assert calls, "run_cpu_task was not used"
    assert out["_resume_text"]


def test_bulk_screen_parser_timeout_is_per_file_error(monkeypatch):
    import app.api.ats as ats
    from app.services.parser_guard import ParserTimeout
    tok = _register("bulk-to@t.com", "recruiter")
    auth = _auth(tok["token"])
    job = client.post("/api/v1/ats/jobs", json={
        "title": "Eng", "description": JD}, headers=auth).json()

    def boom(fn, *a, **k):
        raise ParserTimeout("Document processing timed out after 30s")

    monkeypatch.setattr(ats, "run_cpu_task", boom)
    r = client.post(f"/api/v1/ats/jobs/{job['id']}/screen",
                    files=[("files", ("a.docx", _docx(), "application/octet-stream"))],
                    headers=auth)
    assert r.status_code == 200
    data = r.json()
    assert data["screened"] == 0
    assert any("timed out" in e["error"] for e in data["errors"])


def test_apply_parser_timeout_returns_504(monkeypatch):
    import app.api.ats as ats
    from app.services.parser_guard import ParserTimeout
    rec = _register("apply-to@t.com", "recruiter")
    cand = _register("apply-cand@t.com", "candidate")
    auth_r = _auth(rec["token"])
    job = client.post("/api/v1/ats/jobs", json={
        "title": "Eng2", "description": JD}, headers=auth_r).json()

    def boom(fn, *a, **k):
        raise ParserTimeout("Document processing timed out after 30s")

    monkeypatch.setattr(ats, "run_cpu_task", boom)
    r = client.post(f"/api/v1/ats/jobs/{job['id']}/apply",
                    files=[("file", ("a.docx", _docx(), "application/octet-stream"))],
                    headers=_auth(cand["token"]))
    assert r.status_code == 504
