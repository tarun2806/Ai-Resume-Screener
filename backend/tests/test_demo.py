"""Public read-only recruiter demo tests.

Verifies: synthetic data only, ranked candidates, match detail, analytics,
404 handling, and — critically — that no write operation or private
recruiter surface is reachable through the demo.
"""
import os
import sys
import tempfile

_tmpdb = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmpstore = tempfile.mkdtemp(prefix="demo_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdb.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["STORAGE_DIR"] = _tmpstore
os.environ["WORKER_ENABLED"] = "false"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


# ---------- read access ----------

def test_demo_jobs_listed_and_marked_synthetic():
    r = client.get("/api/v1/public/demo/jobs")
    assert r.status_code == 200
    body = r.json()
    assert body["demo"] is True and body["synthetic"] is True
    assert len(body["jobs"]) >= 3
    for j in body["jobs"]:
        assert j["synthetic"] is True
        assert j["application_count"] > 0
        assert j["required_skills"]


def test_demo_candidates_ranked():
    r = client.get("/api/v1/public/demo/jobs/senior-backend-engineer/candidates")
    assert r.status_code == 200
    cands = r.json()["candidates"]
    assert len(cands) >= 5
    scores = [c["score"] for c in cands]
    assert scores == sorted(scores, reverse=True)
    assert all(0 <= s <= 100 for s in scores)
    # Top candidate should be a plausible backend profile
    assert cands[0]["matched_skills"]


def test_demo_candidate_detail_has_real_match_result():
    r = client.get(
        "/api/v1/public/demo/jobs/senior-backend-engineer/candidates/alex-rivera")
    assert r.status_code == 200
    d = r.json()
    assert d["synthetic"] is True and d["demo"] is True
    m = d["match_result"]
    for key in ("overall_score", "score_breakdown", "matched_skills",
                "missing_skills", "verdict", "suggestions", "candidate"):
        assert key in m, f"missing match_result key: {key}"
    weights = {b["key"]: b["weight"] for b in m["score_breakdown"]}
    assert abs(sum(weights.values()) - 1.0) < 0.01


def test_demo_top_candidate_skills_match_evidence():
    """Regression: the recruiter UI renders matched/missing chips from
    match_result — they must agree with the evidence snippets, never both
    render 'none detected' while evidence lists real skills."""
    r = client.get(
        "/api/v1/public/demo/jobs/senior-backend-engineer/candidates/alex-rivera")
    assert r.status_code == 200
    m = r.json()["match_result"]
    evidence_skills = {e["skill"] for e in m.get("evidence", []) if e.get("snippet")}
    matched, missing = set(m["matched_skills"]), set(m["missing_skills"])
    assert not (matched & missing)
    assert evidence_skills <= matched
    if evidence_skills:
        assert matched, "evidence lists skills but matched_skills is empty"
    # Verdict must be one of the display bands, never a subjective label.
    assert m["verdict"] in ("High Match", "Good Match", "Partial Match", "Low Match")


def test_demo_analytics_shape():
    r = client.get("/api/v1/public/demo/analytics")
    assert r.status_code == 200
    a = r.json()
    assert a["synthetic"] is True
    assert a["total_jobs"] >= 3
    assert a["total_applications"] == a["total_jobs"] * 8 or a["total_applications"] > 0
    assert len(a["per_job"]) == a["total_jobs"]
    assert a["avg_score"] > 0


def test_demo_unknown_slugs_404():
    assert client.get("/api/v1/public/demo/jobs/nope").status_code == 404
    assert client.get("/api/v1/public/demo/jobs/nope/candidates").status_code == 404
    assert client.get(
        "/api/v1/public/demo/jobs/senior-backend-engineer/candidates/nobody"
    ).status_code == 404


# ---------- write operations impossible ----------

def test_demo_rejects_all_write_methods():
    base = "/api/v1/public/demo/jobs/senior-backend-engineer"
    for method in ("post", "put", "patch"):
        r = getattr(client, method)(base, json={"title": "hacked"})
        assert r.status_code == 405, f"{method.upper()} {base} -> {r.status_code}"
    assert client.delete(base).status_code == 405


def test_demo_candidates_write_rejected():
    url = "/api/v1/public/demo/jobs/senior-backend-engineer/candidates/alex-rivera"
    assert client.post(url, json={}).status_code == 405
    assert client.patch(url, json={"score": 100}).status_code == 405
    assert client.delete(url).status_code == 405


def test_demo_does_not_require_or_create_sessions():
    # Demo endpoints must work with no session token and must not create one.
    r = client.get("/api/v1/public/demo/jobs")
    assert r.status_code == 200
    assert "token" not in r.text


# ---------- private surface stays private ----------

def test_private_recruiter_apis_still_require_auth():
    # No token at all -> 401 on every mutating/read recruiter endpoint.
    assert client.get("/api/v1/ats/jobs").status_code == 401
    assert client.post("/api/v1/ats/jobs", json={"title": "x", "description": "y" * 60}).status_code == 401
    assert client.get("/api/v1/ats/analytics").status_code == 401
    assert client.get("/api/v1/orgs").status_code == 401
    # Demo routes must not shadow or weaken these.
    assert client.post("/api/v1/public/demo/jobs",
                       json={"title": "x"}).status_code == 405
