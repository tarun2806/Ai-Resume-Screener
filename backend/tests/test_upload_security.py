"""Upload & file-storage security tests.

Covers file validation (magic bytes, archives, size, empty), parser
isolation (timeout, malformed docs), malware-scan fail-closed behavior,
storage deletion retries, per-session caps, and orphan GC.
"""
import io
import os
import sys
import tempfile
import time
import zipfile

_tmpdb = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmpstore = tempfile.mkdtemp(prefix="uploadsec_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdb.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["STORAGE_DIR"] = _tmpstore
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from main import app
from app.config import settings
from app.db import SessionLocal
from app.services import storage as storage_mod
from app.services.scanner import MalwareDetected, ScannerUnavailable, scan_bytes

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
"""


def _docx(text: str = RESUME_TEXT) -> bytes:
    import docx
    d = docx.Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _pdf(text: str = RESUME_TEXT) -> bytes:
    import fitz
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(50, 50, 545, 800), text, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def _corrupt_docx() -> bytes:
    """Valid ZIP with a word/document.xml that is not real XML."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", b"<this is not valid docx xml")
        zf.writestr("[Content_Types].xml", b"<Types/>")
    return buf.getvalue()


_TOKEN = None


def _auth():
    global _TOKEN
    if _TOKEN is None:
        r = client.post("/api/v1/auth/register", json={
            "email": "upload-sec@t.com", "password": "password123",
            "name": "Upload Sec"})
        assert r.status_code == 200, r.text
        _TOKEN = r.json()["token"]
    return {"Authorization": f"Bearer {_TOKEN}"}


def _post(file_field, filename, content, token=None, jd=JD):
    return client.post(
        "/api/v1/applicant/resumes",
        files=[("file", (filename, content, "application/octet-stream"))],
        headers=_auth(),
    )


# ---------- valid formats ----------

def test_valid_docx_accepted():
    r = _post("file", "resume.docx", _docx())
    assert r.status_code == 201, r.text
    assert r.json()["document"]


def test_valid_pdf_accepted():
    r = _post("file", "resume.pdf", _pdf())
    assert r.status_code == 201, r.text
    assert r.json()["document"]


# ---------- file validation ----------

def test_invalid_pdf_rejected():
    r = _post("file", "fake.pdf", b"this is not a pdf at all")
    assert r.status_code == 400


def test_invalid_docx_rejected():
    # DOCX must be a ZIP containing word/document.xml
    r = _post("file", "fake.docx", b"PK\x03\x04" + b"\x00" * 100)
    assert r.status_code == 400


def test_non_document_zip_rejected():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.txt", b"hello")
    r = _post("file", "fake.docx", buf.getvalue())
    assert r.status_code == 400


def test_renamed_executable_rejected():
    r = _post("file", "resume.pdf", b"MZ\x90\x00" + b"\x00" * 200)
    assert r.status_code == 400


def test_oversized_file_rejected():
    big = b"%PDF-1.4\n" + b"0" * (settings.max_upload_mb * 1024 * 1024)
    r = _post("file", "huge.pdf", big)
    assert r.status_code == 400
    assert "size" in r.text.lower() or "mb" in r.text.lower()


def test_empty_file_rejected():
    r = _post("file", "empty.docx", b"")
    assert r.status_code == 400


def test_corrupt_document_rejected_not_500():
    r = _post("file", "corrupt.docx", _corrupt_docx())
    assert r.status_code in (400, 422)


# ---------- malware scanning ----------

def test_scanner_infected_rejected(monkeypatch):
    import app.api.applicant as appi
    monkeypatch.setattr(appi, "scan_bytes",
                        lambda b: (_ for _ in ()).throw(MalwareDetected("Eicar-Test")))
    r = _post("file", "evil.docx", _docx())
    assert r.status_code == 400


def test_scanner_clean_accepted(monkeypatch):
    import app.api.applicant as appi
    monkeypatch.setattr(appi, "scan_bytes", lambda b: "clean")
    r = _post("file", "clean.docx", _docx())
    assert r.status_code == 201


def test_scanner_unavailable_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, "clamav_required", True)
    try:
        with pytest.raises(ScannerUnavailable):
            scan_bytes(b"data")  # no CLAMAV_HOST configured in tests
    finally:
        monkeypatch.setattr(settings, "clamav_required", False)


def test_scanner_required_blocks_upload(monkeypatch):
    import app.api.applicant as appi
    monkeypatch.setattr(settings, "clamav_required", True)

    def _unavailable(b):
        raise ScannerUnavailable("down")
    monkeypatch.setattr(appi, "scan_bytes", _unavailable)
    r = _post("file", "x.docx", _docx())
    assert r.status_code == 503


def test_scanner_skipped_allowed_when_optional():
    # Default test env: no CLAMAV_HOST, CLAMAV_REQUIRED=false -> "skipped"
    assert scan_bytes(b"data") == "skipped"


# ---------- parser isolation ----------

def test_parser_timeout_returns_504(monkeypatch):
    import app.api.applicant as appi
    monkeypatch.setattr(settings, "parser_timeout_seconds", 0.2)

    def _slow(*a, **k):
        time.sleep(5)
        return {}
    monkeypatch.setattr(appi, "run_cpu_task", lambda fn: (_ for _ in ()).throw(
        __import__("app.services.parser_guard", fromlist=["ParserTimeout"]).ParserTimeout("timeout")))
    monkeypatch.setattr(appi, "extract_text", lambda d, f: "x" * 100)
    r = _post("file", "slow.docx", _docx())
    assert r.status_code == 504


def test_resume_library_cap(monkeypatch):
    import app.api.applicant as appi
    monkeypatch.setattr(appi, "MAX_RESUMES_PER_USER", 1)
    # count may already be >0 from earlier tests in this module; use a
    # fresh user so the cap of 1 applies cleanly.
    r = client.post("/api/v1/auth/register", json={
        "email": "cap@t.com", "password": "password123", "name": "Cap"})
    tok = r.json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    r1 = client.post("/api/v1/applicant/resumes",
                     files=[("file", ("a.docx", _docx(), "application/octet-stream"))],
                     headers=h)
    assert r1.status_code == 201, r1.text
    r2 = client.post("/api/v1/applicant/resumes",
                     files=[("file", ("b.docx", _docx(), "application/octet-stream"))],
                     headers=h)
    assert r2.status_code == 429


# ---------- storage deletion ----------

def test_delete_with_retry_succeeds_after_failures(monkeypatch):
    calls = {"n": 0}

    class Flaky:
        def delete(self, key):
            calls["n"] += 1
            if calls["n"] < 3:
                raise OSError("transient")

    monkeypatch.setattr(storage_mod, "get_storage", lambda: Flaky())
    assert storage_mod.delete_with_retry("0/x.pdf", attempts=3, base_delay=0) is True
    assert calls["n"] == 3


def test_delete_with_retry_gives_up(monkeypatch):
    class Dead:
        def delete(self, key):
            raise OSError("permanent")

    monkeypatch.setattr(storage_mod, "get_storage", lambda: Dead())
    assert storage_mod.delete_with_retry("0/x.pdf", attempts=2, base_delay=0) is False


def test_resume_delete_survives_storage_failure(monkeypatch):
    import app.api.applicant as appi
    r = _post("file", "gone.docx", _docx())
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    monkeypatch.setattr(appi, "delete_with_retry", lambda k: False)
    r = client.delete(f"/api/v1/applicant/resumes/{rid}", headers=_auth())
    assert r.status_code == 200
    assert client.get(f"/api/v1/applicant/resumes/{rid}",
                      headers=_auth()).status_code == 404


# ---------- orphan GC ----------

def test_orphan_gc_dry_run_and_delete(tmp_path):
    from app.services import storage_gc
    backend = storage_mod.LocalStorage(str(tmp_path))
    backend.put("0/orphan.pdf", b"%PDF-1.4 orphan")
    backend.put("applicant/9/referenced.pdf", b"%PDF-1.4 referenced")

    db = SessionLocal()
    try:
        from app.db import User, UserResume
        user = User(email="gc@t.com", password_hash="x", name="GC")
        db.add(user)
        db.flush()
        db.add(UserResume(user_id=user.id, filename="r.pdf",
                          storage_key="applicant/9/referenced.pdf"))
        db.commit()

        # Backdate objects so they pass the age gate.
        old = time.time() - 90000
        for root, _d, files in os.walk(tmp_path):
            for f in files:
                os.utime(os.path.join(root, f), (old, old))

        # Point GC at the tmp backend for both listing and deletion.
        import app.services.storage_gc as gc_mod
        orig = gc_mod.get_storage
        gc_mod.get_storage = lambda: backend

        def _del(key):
            backend.delete(key)
            return True
        try:
            dry = storage_gc.gc_orphans(db, min_age_seconds=3600, dry_run=True)
            assert dry["orphan_count"] == 1
            assert dry["deleted_count"] == 0
            assert backend.exists("0/orphan.pdf")

            real = storage_gc.gc_orphans(db, min_age_seconds=3600,
                                         dry_run=False, delete_fn=_del)
            assert real["deleted_count"] == 1
            assert not backend.exists("0/orphan.pdf")
            assert backend.exists("applicant/9/referenced.pdf")
        finally:
            gc_mod.get_storage = orig
    finally:
        db.close()


# ---------- runtime config exposure ----------

def test_public_config_reports_scan_state():
    r = client.get("/api/v1/config")
    assert r.status_code == 200
    assert r.json()["malware_scanning"] in (
        "disabled", "optional", "required", "unavailable_required")


@pytest.mark.parametrize("host,required,expected", [
    ("", False, "disabled"),
    ("", True, "unavailable_required"),
    ("clamav", False, "optional"),
    ("clamav", True, "required"),
])
def test_public_config_scan_state_matrix(monkeypatch, host, required, expected):
    """Every scanner configuration must surface an accurate status."""
    monkeypatch.setattr(settings, "clamav_host", host)
    monkeypatch.setattr(settings, "clamav_required", required)
    r = client.get("/api/v1/config")
    assert r.status_code == 200
    assert r.json()["malware_scanning"] == expected
