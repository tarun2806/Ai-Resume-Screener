"""Authenticated applicant workflow tests: resume library, JD analyses,
resume documents/versions, and ownership isolation."""
import io
import os
import sys
import tempfile

_tmpdb = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmpstore = tempfile.mkdtemp(prefix="applicant_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdb.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["STORAGE_DIR"] = _tmpstore
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)

RESUME = """Alex Rivera
alex@example.com

EXPERIENCE
Engineer at Corp, 2020 - Present
- Built Python services

SKILLS
Python, SQL, Docker, AWS
"""
JD = "Software Engineer role. Requirements: Python, SQL, Docker, 2+ years experience building backend services."

DOCX_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "frontend", "e2e", "fixtures", "strong.docx")
DOCX = open(DOCX_PATH, "rb").read() if os.path.exists(DOCX_PATH) else None
MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _docx(text: str = RESUME) -> bytes:
    import docx
    d = docx.Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _register(email):
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": "password123", "name": email.split("@")[0]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _upload(auth, name="cv.docx", data=None):
    payload = data if data is not None else (_docx() if DOCX is None else DOCX)
    r = client.post("/api/v1/applicant/resumes",
                    files={"file": (name, payload, MIME)}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


# ---------- resume library ----------

def test_multiple_resumes_upload_and_list():
    auth = _register("lib@t.com")
    r1 = _upload(auth, "one.docx")
    r2 = _upload(auth, "two.docx")
    resumes = client.get("/api/v1/applicant/resumes", headers=auth).json()["resumes"]
    names = {r["filename"] for r in resumes}
    assert {"one.docx", "two.docx"} <= names
    # first upload is default
    defaults = [r for r in resumes if r["is_default"]]
    assert len(defaults) == 1


def test_rename_and_set_default():
    auth = _register("lib2@t.com")
    r1 = _upload(auth, "a.docx")
    r2 = _upload(auth, "b.docx")
    rr = client.patch(f"/api/v1/applicant/resumes/{r2['id']}",
                      json={"filename": "renamed.docx", "is_default": True},
                      headers=auth)
    assert rr.status_code == 200, rr.text
    assert rr.json()["filename"] == "renamed.docx"
    assert rr.json()["is_default"] is True
    # previous default cleared
    r1b = client.get(f"/api/v1/applicant/resumes/{r1['id']}", headers=auth).json()
    assert r1b["is_default"] is False


def test_delete_resume_detaches_analyses():
    auth = _register("lib3@t.com")
    r = _upload(auth)
    a = client.post("/api/v1/applicant/analyses",
                    data={"resume_id": str(r["id"]), "job_description": JD},
                    headers=auth)
    assert a.status_code == 201, a.text
    aid = a.json()["id"]
    assert client.delete(f"/api/v1/applicant/resumes/{r['id']}",
                         headers=auth).status_code == 200
    # analysis survives with its snapshot; resume link detached
    got = client.get(f"/api/v1/applicant/analyses/{aid}", headers=auth).json()
    assert got["resume_id"] is None
    assert got["analysis"]["overall_score"] > 0


# ---------- analyses ----------

def test_analysis_lifecycle():
    auth = _register("ana@t.com")
    r = _upload(auth)
    a = client.post("/api/v1/applicant/analyses",
                    data={"resume_id": str(r["id"]), "job_description": JD},
                    headers=auth)
    assert a.status_code == 201, a.text
    body = a.json()
    assert body["score"] >= 0
    assert body["scoring_version"]
    assert body["analysis"]["overall_score"] == body["score"]

    listing = client.get("/api/v1/applicant/analyses", headers=auth).json()["analyses"]
    assert any(x["id"] == body["id"] for x in listing)

    assert client.delete(f"/api/v1/applicant/analyses/{body['id']}",
                         headers=auth).status_code == 200
    assert client.get(f"/api/v1/applicant/analyses/{body['id']}",
                      headers=auth).status_code == 404


def test_analysis_requires_exactly_one_source():
    auth = _register("ana2@t.com")
    r = _upload(auth)
    # neither source
    bad = client.post("/api/v1/applicant/analyses",
                      data={"job_description": JD}, headers=auth)
    assert bad.status_code == 422
    # short JD
    bad = client.post("/api/v1/applicant/analyses",
                      data={"resume_id": str(r["id"]), "job_description": "short"},
                      headers=auth)
    assert bad.status_code == 422


# ---------- documents / versions ----------

def _document():
    return {
        "name": "Alex Rivera",
        "email": "alex@example.com",
        "summary": "Backend engineer with 5 years of experience building "
                   "scalable Python services and REST APIs.",
        "skills": ["Python", "FastAPI", "PostgreSQL", "Docker", "AWS", "SQL"],
        "experience": [
            {"title": "Senior Engineer", "company": "Corp",
             "dates": "2020 - Present",
             "bullets": ["Built Python services", "Led PostgreSQL migration"]},
        ],
        "education": [{"degree": "B.S. Computer Science", "school": "UW", "year": "2016"}],
    }


def test_document_render_download_delete():
    auth = _register("doc@t.com")
    r = _upload(auth)
    d = client.post("/api/v1/applicant/documents",
                    json={"document": _document(), "template": "modern",
                          "resume_id": r["id"], "kind": "ai_improved"},
                    headers=auth)
    assert d.status_code == 201, d.text
    body = d.json()
    assert body["kind"] == "ai_improved"
    assert body["has_pdf"] is True

    dl = client.get(f"/api/v1/applicant/documents/{body['id']}/download",
                    headers=auth)
    assert dl.status_code == 200
    assert dl.content[:5] == b"%PDF-"

    docs = client.get("/api/v1/applicant/documents", headers=auth).json()["documents"]
    assert any(x["id"] == body["id"] for x in docs)

    assert client.delete(f"/api/v1/applicant/documents/{body['id']}",
                         headers=auth).status_code == 200
    assert client.get(f"/api/v1/applicant/documents/{body['id']}",
                      headers=auth).status_code == 404


def test_original_resume_immutable_across_versions():
    """Generating documents must not alter the stored original."""
    auth = _register("ver@t.com")
    r = _upload(auth, "orig.docx")
    before = client.get(f"/api/v1/applicant/resumes/{r['id']}/download",
                        headers=auth).content
    client.post("/api/v1/applicant/documents",
                json={"document": _document(), "resume_id": r["id"]},
                headers=auth)
    client.post("/api/v1/applicant/documents",
                json={"document": {**_document(), "name": "V2"},
                      "resume_id": r["id"], "kind": "export"},
                headers=auth)
    after = client.get(f"/api/v1/applicant/resumes/{r['id']}/download",
                       headers=auth).content
    assert before == after


def test_analyze_generated_document_version():
    """document_id source analyses the rendered version, not the original."""
    auth = _register("verana@t.com")
    r = _upload(auth)
    d = client.post("/api/v1/applicant/documents",
                    json={"document": _document(), "resume_id": r["id"]},
                    headers=auth).json()
    a = client.post("/api/v1/applicant/analyses",
                    data={"document_id": str(d["id"]),
                          "job_description": JD},
                    headers=auth)
    assert a.status_code == 201, a.text
    assert a.json()["document_id"] == d["id"]
    assert a.json()["resume_id"] == r["id"]


def test_suggestions_endpoint():
    auth = _register("sugg@t.com")
    r = client.post("/api/v1/applicant/resume/suggestions",
                    json={"document": _document(),
                          "analysis": {"matched_skills": ["Python"],
                                       "missing_skills": ["Kubernetes"]}},
                    headers=auth)
    assert r.status_code == 200, r.text
    sugs = r.json()["suggestions"]
    assert isinstance(sugs, list)
    # Every suggestion is categorized + ranked (spec issue taxonomy).
    for s in sugs:
        assert s["category"] in ("missing_information", "weak_presentation",
                                 "missing_evidence", "qualification_gap")
        assert s["severity"] in ("high", "medium", "low")


def test_resume_preview_returns_template_html():
    auth = _register("prev@t.com")
    r = client.post("/api/v1/applicant/resume/preview",
                    json={"document": _document(), "template": "modern"},
                    headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["template"] == "modern"
    assert "Alex Rivera" in body["html"]
    # Unknown templates fall back to ats.
    r2 = client.post("/api/v1/applicant/resume/preview",
                     json={"document": _document(), "template": "nope"},
                     headers=auth)
    assert r2.json()["template"] == "ats"
    # No auth → 401/403.
    assert client.post("/api/v1/applicant/resume/preview",
                       json={"document": _document()}).status_code in (401, 403)
