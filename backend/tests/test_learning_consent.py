"""Learning-consent lifecycle tests.

Covers: no-consent default, per-purpose grant/decline/withdraw, de-identified
contribution snapshots, eligibility, deletion, isolation, and admin export.
"""
import io
import os
import sys
import tempfile

_tmpdb = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmpstore = tempfile.mkdtemp(prefix="learning_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdb.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["STORAGE_DIR"] = _tmpstore
os.environ["WORKER_ENABLED"] = "false"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from main import app
from app.db import SessionLocal, User
from app.auth import hash_password
from app.services import learning

client = TestClient(app)

RESUME = """Jane Doe
jane.doe@example.com

Experience
Engineer at Corp, 2020 - Present
- Built Python services

Skills
Python, SQL, Docker
"""

JD = """Software Engineer role. Requirements: Python, SQL, Docker, 2+ years experience."""


def _docx(text: str = RESUME) -> bytes:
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


def _screen(token: str):
    r = client.post(
        "/api/v1/public/screenings",
        files=[("file", ("cv.docx", _docx(), "application/octet-stream"))],
        data={"job_description": JD},
        headers=_hdr(token))
    assert r.status_code == 201, r.text
    return r.json()


def _consent(token: str, purpose: str, action: str):
    return client.post("/api/v1/public/consents",
                       json={"purpose": purpose, "action": action},
                       headers=_hdr(token))


def _contributions(token: str):
    return client.get("/api/v1/public/contributions", headers=_hdr(token)).json()["contributions"]


# ---------- default: no consent, no contribution ----------

def test_screening_without_consent_creates_no_contribution():
    token = _new_session()
    _screen(token)
    assert _contributions(token) == []
    state = client.get("/api/v1/public/consents", headers=_hdr(token)).json()
    assert state["consents"] == {}
    assert "resume_parsing" in state["purposes"]
    assert "job_matching" in state["purposes"]


# ---------- grant ----------

def test_grant_creates_deidentified_contribution_for_existing_screening():
    token = _new_session()
    _screen(token)
    r = _consent(token, "job_matching", "grant")
    assert r.status_code == 200
    assert r.json()["consents"]["job_matching"]["status"] == "granted"

    contribs = _contributions(token)
    assert len(contribs) == 1
    assert contribs[0]["purposes"] == ["job_matching"]
    assert contribs[0]["status"] == "eligible"

    # Features are de-identified: derived signals only, no PII values.
    db = SessionLocal()
    try:
        from app.db import LearningContribution
        row = db.query(LearningContribution).first()
        import json
        feats = json.loads(row.features)
        for banned in ("name", "email", "resume_text", "filename",
                       "candidate_name", "candidate_email"):
            assert banned not in feats or feats[banned] in (None, ""), banned
        # Booleans may exist but never the underlying values.
        assert isinstance(feats.get("has_email"), bool)
        assert isinstance(feats.get("has_name"), bool)
        assert "Jane Doe" not in row.features
        assert "jane.doe@example.com" not in row.features
    finally:
        db.close()


def test_new_screening_auto_contributes_when_consent_active():
    token = _new_session()
    _consent(token, "resume_parsing", "grant")
    _consent(token, "job_matching", "grant")
    _screen(token)
    contribs = _contributions(token)
    assert len(contribs) == 1
    assert sorted(contribs[0]["purposes"]) == ["job_matching", "resume_parsing"]


def test_grant_is_per_purpose():
    token = _new_session()
    _screen(token)
    _consent(token, "resume_parsing", "grant")
    contribs = _contributions(token)
    assert contribs[0]["purposes"] == ["resume_parsing"]


# ---------- decline / invalid ----------

def test_decline_creates_no_contribution():
    token = _new_session()
    _screen(token)
    r = _consent(token, "job_matching", "decline")
    assert r.status_code == 200
    assert _contributions(token) == []


def test_invalid_purpose_and_action_rejected():
    token = _new_session()
    assert _consent(token, "everything", "grant").status_code == 422
    assert _consent(token, "job_matching", "maybe").status_code == 422


def test_consents_require_session():
    assert client.get("/api/v1/public/consents").status_code == 401
    assert client.post("/api/v1/public/consents",
                       json={"purpose": "job_matching", "action": "grant"}).status_code == 401


# ---------- withdrawal ----------

def test_withdrawal_quarantines_contributions():
    token = _new_session()
    _screen(token)
    _consent(token, "job_matching", "grant")
    assert len(_contributions(token)) == 1

    r = _consent(token, "job_matching", "withdraw")
    assert r.status_code == 200
    assert r.json()["consents"]["job_matching"]["status"] == "withdrawn"

    contribs = _contributions(token)
    assert contribs[0]["status"] == "withdrawn"
    # Excluded from the learning dataset export.
    db = SessionLocal()
    try:
        eligible_ids = {c["contribution_id"] for c in learning.eligible_contributions(db)}
        assert contribs[0]["id"] not in eligible_ids
    finally:
        db.close()


def test_decline_after_grant_revokes():
    token = _new_session()
    _screen(token)
    _consent(token, "job_matching", "grant")
    _consent(token, "job_matching", "decline")
    assert _contributions(token)[0]["status"] in ("withdrawn",)
    # Re-grant works afterwards: prior snapshot reactivates and the new
    # screening contributes too -> two eligible records.
    _consent(token, "job_matching", "grant")
    _screen(token)
    eligible = [c for c in _contributions(token) if c["status"] == "eligible"]
    assert len(eligible) == 2


# ---------- deletion & isolation ----------

def test_contribution_delete():
    token = _new_session()
    _screen(token)
    _consent(token, "job_matching", "grant")
    cid = _contributions(token)[0]["id"]
    r = client.delete(f"/api/v1/public/contributions/{cid}", headers=_hdr(token))
    assert r.status_code == 200
    assert _contributions(token) == []


def test_cross_session_contribution_isolation():
    tok_a, tok_b = _new_session(), _new_session()
    _screen(tok_a)
    _screen(tok_b)
    _consent(tok_a, "job_matching", "grant")
    _consent(tok_b, "resume_parsing", "grant")

    a_ids = {c["id"] for c in _contributions(tok_a)}
    b_ids = {c["id"] for c in _contributions(tok_b)}
    assert a_ids.isdisjoint(b_ids)

    # B cannot delete A's contribution.
    victim = next(iter(a_ids))
    r = client.delete(f"/api/v1/public/contributions/{victim}", headers=_hdr(tok_b))
    assert r.status_code == 404


def test_session_revoke_removes_learning_records():
    import hashlib as _hl
    token = _new_session()
    _screen(token)
    _consent(token, "job_matching", "grant")
    contrib = _contributions(token)[0]
    client.post("/api/v1/public/sessions/revoke", headers=_hdr(token))
    db = SessionLocal()
    try:
        from app.db import AnonymousSession, LearningConsent, LearningContribution
        sess = db.query(AnonymousSession).filter(
            AnonymousSession.token_hash == _hl.sha256(token.encode()).hexdigest()
        ).first()
        assert sess is not None
        assert db.query(LearningContribution).filter(
            LearningContribution.session_id == sess.id).count() == 0
        assert db.query(LearningConsent).filter(
            LearningConsent.session_id == sess.id).count() == 0
        assert db.query(LearningContribution).filter(
            LearningContribution.id == contrib["id"]).first() is None
    finally:
        db.close()


# ---------- admin dataset export ----------

def _make_admin_token() -> str:
    db = SessionLocal()
    try:
        u = db.query(User).filter(User.email == "admin-test@x.com").first()
        if not u:
            u = User(email="admin-test@x.com", name="Admin",
                     password_hash=hash_password("adminpass123"), role="admin")
            db.add(u)
            db.commit()
    finally:
        db.close()
    r = client.post("/api/v1/auth/login",
                    json={"email": "admin-test@x.com", "password": "adminpass123"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def test_admin_dataset_export_requires_admin():
    assert client.get("/api/v1/ats/admin/learning/dataset").status_code == 401
    tok = _make_admin_token()
    r = client.get("/api/v1/ats/admin/learning/dataset",
                   headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    body = r.json()
    assert "records" in body and "dataset_versions" in body
    # No raw PII keys anywhere in exported features.
    for rec in body["records"]:
        feats = rec["features"]
        assert "resume_text" not in feats
        assert "name" not in feats or isinstance(feats.get("name"), bool)


# ---------- dataset version fingerprint ----------

def test_dataset_version_is_reproducible_fingerprint():
    """dataset_version is a content hash chain, not date+count."""
    token = _new_session()
    _consent(token, "job_matching", "grant")
    _screen(token)
    v = _contributions(token)[0]["dataset_version"]
    assert v.startswith("ds-")
    assert len(v) == 27                      # "ds-" + 24 hex chars
    assert all(c in "0123456789abcdef" for c in v[3:])


def test_dataset_version_chains_and_is_deterministic():
    """Same inputs -> same fingerprint; different features -> different."""
    token = _new_session()
    _consent(token, "job_matching", "grant")
    _screen(token)
    db = SessionLocal()
    try:
        feats = {"skills": ["Python"], "score": 80.0}
        v1 = learning._dataset_version(db, feats)
        v2 = learning._dataset_version(db, feats)
        assert v1 == v2                       # deterministic
        v3 = learning._dataset_version(db, {"skills": ["Go"], "score": 80.0})
        assert v3 != v1                       # content-sensitive
        assert v1.startswith("ds-") and len(v1) == 27
    finally:
        db.close()


def test_dataset_versions_differ_across_contributions():
    t1, t2 = _new_session(), _new_session()
    for t in (t1, t2):
        _consent(t, "job_matching", "grant")
        _screen(t)
    v1 = _contributions(t1)[0]["dataset_version"]
    v2 = _contributions(t2)[0]["dataset_version"]
    assert v1 != v2  # hash chain commits to prior dataset state
