"""Deterministic resume-improvement suggestion tests.

Core guarantee under test: suggestions never fabricate information —
proposed content is either a reorder/template of verified fields or a
prompt for the applicant to supply missing information.
"""
from app.services.resume_document import build_document
from app.services.resume_improver import generate_suggestions
from app.services.analysis import run_analysis

RESUME = """Jane Smith
jane@email.com

Professional Summary
Backend engineer focused on API development.

Experience
Software Engineer at Acme Corp, 2019-2024
- Maintained the codebase
- Built payment APIs with Python and FastAPI reducing errors by 30%

Skills
Python, SQL
"""

JD = """We need a backend engineer. Requirements: Python, FastAPI, PostgreSQL,
Docker, AWS. 3+ years experience. Bachelor's degree preferred."""


def _doc_and_analysis():
    return build_document(RESUME), run_analysis(RESUME, JD)


def test_bullet_reorder_puts_jd_relevant_first():
    doc, analysis = _doc_and_analysis()
    sugs = generate_suggestions(doc, analysis)
    reorder = [s for s in sugs if s["kind"] == "reorder_bullets"]
    assert reorder, "expected a bullet-reorder suggestion"
    s = reorder[0]
    # The FastAPI bullet mentions JD skills; the generic one does not.
    assert "FastAPI" in s["proposed"][0]
    # Reorder is a permutation — no content added or removed.
    assert sorted(s["proposed"]) == sorted(s["original"])


def test_no_reorder_when_already_optimal():
    resume = RESUME.replace(
        "- Maintained the codebase\n- Built payment APIs with Python and FastAPI reducing errors by 30%",
        "- Built payment APIs with Python and FastAPI reducing errors by 30%\n- Maintained the codebase")
    doc = build_document(resume)
    analysis = run_analysis(resume, JD)
    sugs = generate_suggestions(doc, analysis)
    assert not [s for s in sugs if s["kind"] == "reorder_bullets"]


def test_missing_skill_prompts_are_conditional_not_instructions_to_fabricate():
    doc, analysis = _doc_and_analysis()
    sugs = generate_suggestions(doc, analysis)
    prompts = [s for s in sugs if s["kind"] == "add_content_prompt"]
    assert prompts
    for p in prompts:
        assert p["proposed"] == ""  # never inserts fabricated skill text
        assert "if you have" in p["rationale"].lower() or "only add what is true" in p["rationale"].lower()


def test_draft_summary_uses_only_verified_fields():
    resume_no_summary = """Jane Smith
jane@email.com

Experience
Engineer at Acme, 2019-2024
- Built things with Python

Skills
Python
"""
    doc = build_document(resume_no_summary)
    assert not doc["summary"]
    sugs = generate_suggestions(doc, run_analysis(resume_no_summary, JD))
    draft = next((s for s in sugs if s["kind"] == "draft_summary"), None)
    assert draft is not None
    # Draft must only contain words traceable to the source document.
    # Pure numbers (e.g. computed experience years) are allowed.
    for word in draft["proposed"].split():
        clean = word.strip(".,()—-")
        if clean.replace(".", "", 1).isdigit():
            continue
        assert clean.lower() in resume_no_summary.lower() or clean.lower() in {
            "with", "years", "of", "experience", "core", "skills", "include",
            "draft", "generated", "from", "your", "resumes", "detected",
            "details", "review", "and", "edit", "before", "use", "a",
            "resume's",
        }


def test_no_summary_draft_when_summary_exists():
    doc, analysis = _doc_and_analysis()
    sugs = generate_suggestions(doc, analysis)
    assert not [s for s in sugs if s["kind"] == "draft_summary"]


def test_sparse_document_gets_section_prompts_not_inventions():
    doc = build_document("random text with no structure")
    sugs = generate_suggestions(doc, None)
    kinds = {s["kind"] for s in sugs}
    assert "section_completion" in kinds
    # No proposed content anywhere except prompts/reorders of real text.
    for s in sugs:
        if s["kind"] in ("add_content_prompt", "section_completion", "quantify_prompt"):
            assert s["proposed"] == ""


def test_deterministic_output():
    doc, analysis = _doc_and_analysis()
    assert generate_suggestions(doc, analysis) == generate_suggestions(doc, analysis)


def test_suggestions_have_reviewable_fields():
    doc, analysis = _doc_and_analysis()
    for s in generate_suggestions(doc, analysis):
        for key in ("id", "kind", "section", "rationale"):
            assert key in s
