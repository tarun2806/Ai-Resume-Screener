"""Resume PDF renderer — 5 professional, ATS-friendly templates.

Uses PyMuPDF's Story engine for automatic multi-page flow layout.
All content comes from an editable ResumeDocument dict; the renderer
never adds information that isn't in the document.
"""
import html
import os
import tempfile
from typing import Any, Dict, List, Optional

import fitz  # PyMuPDF

PAGE_W, PAGE_H = 612, 792  # US Letter, points
MARGIN = 54  # 0.75in

TEMPLATES: Dict[str, Dict[str, Any]] = {
    "ats": {
        "label": "ATS-Friendly Single Column",
        "font": "helv",
        "name_size": 20, "name_color": "#111111",
        "heading_color": "#111111", "accent": "#111111",
        "header_align": "left", "caps": False,
        "section_rule": True, "skills_inline": True,
    },
    "modern": {
        "label": "Modern Professional",
        "font": "helv",
        "name_size": 24, "name_color": "#0f172a",
        "heading_color": "#0e7490", "accent": "#0891b2",
        "header_align": "left", "caps": True,
        "section_rule": True, "skills_inline": True,
    },
    "developer": {
        "label": "Software Developer",
        "font": "cour",
        "name_size": 22, "name_color": "#1e293b",
        "heading_color": "#334155", "accent": "#0f766e",
        "header_align": "left", "caps": True,
        "section_rule": False, "skills_inline": True,
    },
    "minimal": {
        "label": "Minimal Professional",
        "font": "times",
        "name_size": 22, "name_color": "#222222",
        "heading_color": "#444444", "accent": "#666666",
        "header_align": "center", "caps": True,
        "section_rule": True, "skills_inline": True,
    },
    "executive": {
        "label": "Experienced Professional",
        "font": "times",
        "name_size": 24, "name_color": "#1a1a1a",
        "heading_color": "#8a6d3b", "accent": "#8a6d3b",
        "header_align": "left", "caps": True,
        "section_rule": True, "skills_inline": False,
    },
}

SECTION_TITLES = {
    "summary": "Professional Summary",
    "skills": "Skills",
    "experience": "Experience",
    "projects": "Projects",
    "education": "Education",
    "certifications": "Certifications",
}


def _esc(v: Any) -> str:
    return html.escape(str(v), quote=True) if v is not None else ""


def _nonempty(v: Any) -> bool:
    if v is None:
        return False
    if isinstance(v, str):
        return bool(v.strip())
    if isinstance(v, list):
        return any(_nonempty(x) for x in v)
    if isinstance(v, dict):
        return any(_nonempty(x) for x in v.values())
    return True


def _entry_has_content(e: Dict[str, Any]) -> bool:
    return any(_nonempty(e.get(k)) for k in ("title", "subtitle", "dates", "bullets", "description", "name"))


def _section_html(key: str, doc: Dict[str, Any], cfg: Dict[str, Any]) -> str:
    title = SECTION_TITLES[key]
    if cfg["caps"]:
        title = title.upper()
    head_color = cfg["heading_color"]
    rule = (f'<div style="border-bottom:1.5pt solid {head_color};margin:10pt 0 6pt 0;"></div>'
            if cfg["section_rule"] else
            f'<div style="margin:12pt 0 4pt 0;"></div>')
    head = (
        f'<p style="font-size:11pt;font-weight:bold;color:{head_color};'
        f'margin:0 0 2pt 0;">{_esc(title)}</p>{rule}'
    )

    if key == "summary":
        return head + f'<p style="font-size:10pt;line-height:1.45;margin:0 0 8pt 0;">{_esc(doc.get("summary"))}</p>'

    if key == "skills":
        skills = [s for s in (doc.get("skills") or []) if s]
        if not skills:
            return ""
        if cfg["skills_inline"]:
            body = '<p style="font-size:10pt;line-height:1.5;margin:0 0 8pt 0;">' + \
                   " &nbsp;•&nbsp; ".join(_esc(s) for s in skills) + "</p>"
        else:
            items = "".join(
                f'<p style="font-size:10pt;margin:0 0 1pt 12pt;">• {_esc(s)}</p>'
                for s in skills)
            body = items
        return head + body

    if key in ("experience", "projects"):
        entries = [e for e in (doc.get(key) or []) if _entry_has_content(e)]
        if not entries:
            return ""
        parts = [head]
        for e in entries:
            name = e.get("title") or e.get("name") or ""
            sub = e.get("subtitle") or e.get("description") or ""
            dates = e.get("dates") or ""
            title_line = f'<b>{_esc(name)}</b>'
            if sub:
                title_line += f' <i>{_esc(sub)}</i>'
            if dates:
                title_line += f' <span style="color:#555555;">{_esc(dates)}</span>'
            parts.append(f'<p style="font-size:10.5pt;margin:6pt 0 1pt 0;">{title_line}</p>')
            for b in (e.get("bullets") or []):
                if b:
                    parts.append(
                        f'<p style="font-size:10pt;margin:0 0 1pt 14pt;">'
                        f'• {_esc(b)}</p>')
        return "".join(parts)

    if key == "education":
        entries = [e for e in (doc.get("education") or []) if _entry_has_content(e)]
        if not entries:
            return ""
        parts = [head]
        for e in entries:
            bits = [e.get("degree"), e.get("institution"), e.get("year")]
            line = " — ".join(_esc(b) for b in bits if b) or _esc(e.get("raw"))
            parts.append(f'<p style="font-size:10pt;margin:0 0 2pt 0;">{line}</p>')
        return "".join(parts)

    if key == "certifications":
        certs = [c for c in (doc.get("certifications") or []) if c]
        if not certs:
            return ""
        items = "".join(
            f'<p style="font-size:10pt;margin:0 0 1pt 12pt;">• {_esc(c)}</p>'
            for c in certs)
        return head + items

    return ""


def _header_html(doc: Dict[str, Any], cfg: Dict[str, Any]) -> str:
    align = "center" if cfg["header_align"] == "center" else "left"
    contact = [p for p in (doc.get("name"), doc.get("location"),
                           doc.get("email"), doc.get("phone")) if p]
    link_bits = [f'{_esc(l["label"])}: {_esc(l["url"])}' for l in (doc.get("links") or [])]
    parts = [
        f'<p style="font-size:{cfg["name_size"]}pt;font-weight:bold;'
        f'color:{cfg["name_color"]};text-align:{align};margin:0 0 2pt 0;">'
        f'{_esc(doc.get("name") or "Resume")}</p>',
    ]
    if contact[1:]:
        parts.append(
            f'<p style="font-size:9.5pt;color:#444444;text-align:{align};'
            f'margin:0 0 1pt 0;">{" &nbsp;|&nbsp; ".join(_esc(c) for c in contact[1:])}</p>')
    if link_bits:
        parts.append(
            f'<p style="font-size:9pt;color:{cfg["accent"]};text-align:{align};'
            f'margin:0 0 6pt 0;">{" &nbsp;|&nbsp; ".join(link_bits)}</p>')
    parts.append(
        f'<div style="border-bottom:1pt solid {cfg["accent"]};'
        f'margin:2pt 0 8pt 0;"></div>')
    return "".join(parts)


def build_html(doc: Dict[str, Any], template: str = "ats") -> str:
    cfg = TEMPLATES.get(template) or TEMPLATES["ats"]
    order = doc.get("section_order") or list(SECTION_TITLES)
    body = [_header_html(doc, cfg)]
    for key in order:
        if key == "summary" and not _nonempty(doc.get("summary")):
            continue
        body.append(_section_html(key, doc, cfg))
    return (
        f'<div style="font-family:{cfg["font"]},helvetica;'
        f'font-size:10pt;color:#1a1a1a;">{"".join(body)}</div>'
    )


def _add_link_annotations(pdf_path: str, doc_dict: Dict[str, Any]) -> bytes:
    """Make URLs in the rendered text clickable where findable."""
    pdf = fitz.open(pdf_path)
    urls = [l["url"] for l in (doc_dict.get("links") or []) if l.get("url")]
    for page in pdf:
        for url in urls:
            for rect in page.search_for(url):
                page.insert_link({"kind": fitz.LINK_URI, "from": rect, "uri": url})
    data = pdf.tobytes()
    pdf.close()
    return data


def render_resume_pdf(document: Dict[str, Any], template: str = "ats") -> bytes:
    """Render a ResumeDocument to PDF bytes. Multi-page safe."""
    if template not in TEMPLATES:
        template = "ats"
    html_text = build_html(document, template)

    fd, tmp = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)
    try:
        writer = fitz.DocumentWriter(tmp)
        story = fitz.Story(html=html_text)
        mediabox = fitz.Rect(0, 0, PAGE_W, PAGE_H)
        more = 1
        while more:
            dev = writer.begin_page(mediabox)
            more, _ = story.place(fitz.Rect(MARGIN, MARGIN,
                                            PAGE_W - MARGIN, PAGE_H - MARGIN))
            story.draw(dev)
            writer.end_page()
        writer.close()
        return _add_link_annotations(tmp, document)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
