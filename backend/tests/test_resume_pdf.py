"""Resume PDF renderer tests — text extraction, pagination, links."""
import fitz

from app.services.resume_document import build_document
from app.services.resume_pdf import TEMPLATES, render_resume_pdf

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
"""


def _text(pdf_bytes: bytes) -> str:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    text = "".join(p.get_text() for p in doc)
    doc.close()
    return text


def test_all_templates_render_extractable_text():
    doc = build_document(FULL_RESUME)
    for name in TEMPLATES:
        pdf = render_resume_pdf(doc, name)
        assert pdf[:5] == b"%PDF-", f"{name} did not produce a PDF"
        text = _text(pdf)
        assert "Jane Smith" in text, f"{name}: name missing"
        assert "Python" in text, f"{name}: skills missing"
        assert "Acme Corp" in text, f"{name}: experience missing"


def test_links_are_clickable_annotations():
    doc = build_document(FULL_RESUME)
    pdf = fitz.open(stream=render_resume_pdf(doc, "modern"), filetype="pdf")
    uris = [l.get("uri") for page in pdf for l in page.get_links()]
    pdf.close()
    assert any("linkedin" in (u or "") for u in uris)


def test_long_resume_paginates():
    bullets = "\n".join(f"- Built feature number {i} improving system reliability"
                        for i in range(120))
    text = f"""Alex Doe
alex@x.com

Experience
Engineer at BigCorp, 2015-Present
{bullets}

Skills
Python
"""
    pdf = render_resume_pdf(build_document(text), "ats")
    doc = fitz.open(stream=pdf, filetype="pdf")
    assert doc.page_count >= 2, "expected multi-page output"
    doc.close()


def test_empty_document_still_renders():
    pdf = render_resume_pdf(build_document(""), "minimal")
    assert pdf[:5] == b"%PDF-"


def test_unknown_template_falls_back_to_ats():
    doc = build_document(FULL_RESUME)
    assert render_resume_pdf(doc, "nope")[:5] == b"%PDF-"
