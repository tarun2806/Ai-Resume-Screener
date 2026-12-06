"""Phase 8 regression tests: parser/matcher quality guards.

Locks in the eval-validated fixes so valid cases cannot silently degrade:
alias canonical routing, international phone, degree abbreviations,
degree-level hierarchy, experience interval-union, education-text plumbing,
scoring version, and fairness invariance.
"""
import os
import sys
import tempfile

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["WORKER_ENABLED"] = "false"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from app.ml.skill_vocabulary import canonical_skill, find_skills_in_text
from app.services.resume_parser import ResumeParser
from app.services.semantic_matcher import SemanticMatcher, _degree_level
from app.services.analysis import run_analysis

PARSER = ResumeParser()
MATCHER = SemanticMatcher()


# ---------- alias canonical routing (shadowing fixes) ----------

@pytest.mark.parametrize("text,expected", [
    ("Built dashboards in Tableau", "Tableau"),
    ("Experience with power bi reports", "Power BI"),
    ("Led a scrum team", "Scrum"),
    ("Deployed spring boot services", "Spring Boot"),
    ("Designed microservices architecture", "Microservices"),
])
def test_dedicated_canonical_wins(text, expected):
    found = {h["name"] for h in find_skills_in_text(text)}
    assert expected in found
    # and the shadowed generic canonical must NOT claim the alias
    assert canonical_skill(expected.lower()) == expected


def test_tableau_not_swallowed_by_business_intelligence():
    found = {h["name"] for h in find_skills_in_text("Skills: Tableau, SQL")}
    assert "Tableau" in found
    assert "Business Intelligence" not in found


# ---------- contact / education extraction ----------

def test_international_phone_extracted():
    parsed = PARSER.parse("Jane Doe\njane@x.com\n+44 20 7946 0958\n\nExperience\nDev 2019-Present")
    assert parsed["personal_info"]["phone"] is not None
    assert "20" in parsed["personal_info"]["phone"]


def test_us_phone_still_extracted():
    parsed = PARSER.parse("Jane Doe\njane@x.com\n(415) 555-0132\n\nExperience\nDev 2019-Present")
    assert parsed["personal_info"]["phone"] is not None


@pytest.mark.parametrize("line", [
    "B.S. Computer Science, State University, 2018",
    "M.S. Statistics, City College, 2019",
    "B.A. Business Administration, Business School, 2012",
    "B.Tech Information Technology, Tech Inst, 2017",
])
def test_degree_abbreviations_in_education(line):
    parsed = PARSER.parse(f"Name\nn@x.com\n\nEducation\n{line}")
    assert any(line.split(",")[0].strip().lower()[:4] in e.lower()
               for e in parsed["education"]), parsed["education"]


# ---------- degree-level hierarchy ----------

@pytest.mark.parametrize("text,level", [
    ("Ph.D. Computer Science", 3),
    ("M.S. Statistics", 2),
    ("MBA Finance", 2),
    ("B.S. Computer Science", 1),
    ("B.Tech IT", 1),
    ("High school diploma", 0),
    ("", 0),
])
def test_degree_level(text, level):
    assert _degree_level(text.lower()) == level


def _match(edu_text, required_degree):
    return MATCHER.score_candidate(
        {"skills": [], "raw_text": "", "experience_years": None,
         "education_text": edu_text},
        {"required_skills": [], "raw_text": "", "preferred_skills": [],
         "min_years_experience": 0, "required_degree": required_degree},
    )["breakdown"]["education_fit"]


def test_master_satisfies_bachelor_requirement():
    assert _match("m.s. computer science", "bachelor") == 100.0


def test_bachelor_does_not_satisfy_master_requirement():
    assert _match("b.s. computer science", "master") == 50.0


def test_phd_satisfies_all():
    assert _match("ph.d. physics", "phd") == 100.0
    assert _match("ph.d. physics", "master") == 100.0


def test_no_degree_requirement_is_neutral():
    assert _match("", None) == 100.0
    assert _match("b.s. x", None) == 100.0


# ---------- experience interval union ----------

def test_abutting_ranges_not_double_counted():
    """2017-2019 + 2019-Present is a 9-year span (2026), not 11."""
    parsed = PARSER.parse(
        "Name\nn@x.com\n\nExperience\n"
        "Engineer, A (2017 - 2019)\n- work\n"
        "Engineer, B (2019 - Present)\n- work\n")
    assert parsed["experience"]["total_years"] == pytest.approx(9.0, abs=0.2)


def test_career_gap_not_counted():
    """Two disjoint stints sum their spans but exclude the gap."""
    parsed = PARSER.parse(
        "Name\nn@x.com\n\nExperience\n"
        "Engineer, A (2010 - 2012)\n- work\n"
        "Engineer, B (2018 - 2020)\n- work\n")
    # union = 2 + 2 = 4 (gap 2012-2018 excluded)
    assert parsed["experience"]["total_years"] == pytest.approx(4.0, abs=0.2)


# ---------- analysis plumbing ----------

def test_education_fit_uses_real_education_text():
    """Regression: education was char-joined, making fit always ~0/0.7."""
    resume = ("Jane Doe\njane@x.com\n\nExperience\nDev, X (2019 - Present)\n"
              "\nEducation\nB.S. Computer Science, State U, 2018\n")
    jd = "Engineer role. 3+ years experience. Bachelor's degree required."
    out = run_analysis(resume, jd)
    edu = next(c for c in out["score_breakdown"] if c["key"] == "education_fit")
    assert edu["score"] == 100.0


def test_scoring_version_emitted():
    out = run_analysis("Name\nn@x.com\nSkills: Python", "Python role. Requirements: Python")
    assert out["scoring_version"] == "scoring-v2"
    assert abs(sum(c["weight"] for c in out["score_breakdown"]) - 1.0) < 0.01


# ---------- fairness ----------

def test_score_invariant_to_candidate_name():
    resume = ("Alex Rivera\nalex@x.com\n\nExperience\n"
              "Engineer, X (2019 - Present)\n- Python, FastAPI, PostgreSQL, AWS\n"
              "\nEducation\nB.S. CS, U, 2018\n")
    jd = ("Backend Engineer. 3+ years experience.\nRequirements: Python, "
          "PostgreSQL, AWS. Bachelor's degree required.")
    base = run_analysis(resume, jd)["overall_score"]
    renamed = resume.replace("Alex Rivera", "Mohammed Al-Rashid")
    renamed = renamed.replace("alex@x.com", "mohammed@example.com")
    delta = abs(run_analysis(renamed, jd)["overall_score"] - base)
    assert delta < 1.0  # residual TF-IDF noise only; no name-based scoring


# ---------- eval harness regression ----------

def test_eval_metrics_do_not_degrade():
    """Guard: parser F1 and top-1 ranking must stay at eval-validated levels."""
    from eval.run_eval import eval_parser, eval_matching
    parser = eval_parser()["summary"]
    assert parser["skills_f1"] >= 0.95
    assert parser["name_accuracy"] == 1.0
    assert parser["email_accuracy"] == 1.0
    matching = eval_matching()["macro_average"]
    assert matching["p@1"] == 1.0
    assert matching["ndcg@1"] == 1.0
