"""ResumeDocument extraction tests.

Verifies the editable document model preserves verified content, flags
incomplete sections, and never fabricates fields.
"""
from app.services.resume_document import build_document

FULL_RESUME = """Jane Smith
San Francisco, CA
jane.smith@email.com | +1-415-555-0132
linkedin.com/in/janesmith | github.com/janesmith

Professional Summary
Senior backend engineer with 8 years building distributed systems.

Experience
Senior Software Engineer at Acme Corp, Jan 2020 - Present
- Built REST APIs with Python, FastAPI, and PostgreSQL serving 2M requests/day
- Led migration to Kubernetes, cutting deploy time by 40%
Software Engineer at Beta Inc, 2017-2019
- Developed React and JavaScript frontends

Skills
Python, FastAPI, PostgreSQL, Docker, AWS, React, Kubernetes, SQL

Projects
TaskQueue — distributed job queue
- Implemented priority queues in Go serving internal tooling

Education
Bachelor of Technology in Computer Science, State University, 2017

Certifications
AWS Certified Solutions Architect - Associate
Certified Kubernetes Application Developer
"""


def test_full_document_structure():
    doc = build_document(FULL_RESUME)
    assert doc["name"] == "Jane Smith"
    assert doc["email"] == "jane.smith@email.com"
    assert doc["phone"]
    assert doc["location"] == "San Francisco, CA"
    labels = {l["label"] for l in doc["links"]}
    assert {"LinkedIn", "GitHub"} <= labels
    assert "distributed systems" in doc["summary"]


def test_experience_entries_parsed():
    doc = build_document(FULL_RESUME)
    exp = doc["experience"]
    assert len(exp) == 2
    titles = {e["title"] for e in exp}
    assert "Senior Software Engineer" in titles
    assert "Software Engineer" in titles
    senior = next(e for e in exp if e["title"] == "Senior Software Engineer")
    assert "Acme Corp" in senior["subtitle"]
    assert "2020" in senior["dates"]
    assert any("PostgreSQL" in b for b in senior["bullets"])


def test_skills_projects_education_certifications():
    doc = build_document(FULL_RESUME)
    assert "Python" in doc["skills"] and "FastAPI" in doc["skills"]
    assert len(doc["projects"]) == 1
    assert doc["projects"][0]["name"] == "TaskQueue"
    assert any("distributed job queue" in p for p in [doc["projects"][0]["description"]])
    assert doc["education"][0]["year"] == "2017"
    assert any("Computer Science" in (e["institution"] or "") or "Computer Science" in (e["raw"] or "")
               for e in doc["education"])
    assert any("AWS Certified" in c for c in doc["certifications"])
    assert any("Kubernetes" in c for c in doc["certifications"])


def test_sparse_resume_flags_incomplete_and_fabricates_nothing():
    doc = build_document("Random notes about cooking and travel. No structure here.")
    assert doc["name"] is None
    assert doc["email"] is None
    assert doc["experience"] == []
    assert doc["skills"] == []
    # Prose with no structure still counts as summary content; the
    # structured sections must all be flagged incomplete.
    for section in ("skills", "experience", "education"):
        assert section in doc["incomplete_sections"]


def test_empty_document_flags_all_core_sections():
    doc = build_document("")
    for section in ("summary", "skills", "experience", "education"):
        assert section in doc["incomplete_sections"]


def test_every_bullet_traces_to_source_text():
    doc = build_document(FULL_RESUME)
    for entry in doc["experience"] + doc["projects"]:
        for b in entry.get("bullets", []):
            # Bullets may merge wrapped lines, but every bullet must be
            # composed solely of words present in the original resume.
            for word in b.split():
                assert word.strip(".,;:()") in FULL_RESUME or any(
                    w.strip(".,;:()") == word.strip(".,;:()")
                    for w in FULL_RESUME.split())


def test_undated_entries_split_into_separate_jobs():
    text = """Alex Doe
alex@x.com

Experience
Software Engineer
Acme Corp
- Built internal tools
Product Manager
Beta Inc
- Ran roadmap
"""
    doc = build_document(text)
    titles = [e["title"] for e in doc["experience"]]
    assert "Software Engineer" in titles
    assert "Product Manager" in titles


def test_section_order_and_extraction_metadata():
    doc = build_document(FULL_RESUME)
    assert "experience" in doc["section_order"]
    assert "certifications" in doc["section_order"]
    assert doc["extraction"]["experience_years"] is not None
