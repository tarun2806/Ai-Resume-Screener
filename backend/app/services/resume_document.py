"""ResumeDocument — structured, editable representation of a parsed resume.

Built on top of ResumeParser output. Every field traces to text actually
present in the uploaded document; missing information is flagged via
``incomplete_sections`` and left empty — never invented.
"""
import re
from typing import Any, Dict, List, Optional

from app.services.resume_parser import ResumeParser

_BULLET = re.compile(r"^\s*[\-•*·▪◦]\s+")
_URL = re.compile(r"https?://[^\s)\]>\"']+|(?:www\.)?[a-z0-9-]+\.(?:com|dev|io|org|net|ai|co)(?:/[^\s)\]>\"']*)?", re.I)
# Reuse the parser's date grammar so ranges are detected identically.
_DATE_RANGE = re.compile(
    rf"{ResumeParser._DATE}\s*(?:-|–|—|to)\s*(?:{ResumeParser._DATE}|present|current|now)",
    re.I,
)
_YEAR = re.compile(r"\b(19|20)\d{2}\b")
_CERT_HEADER = re.compile(
    r"^\s*(certifications?|licenses?|credentials?|awards?(?:\s*&\s*honors?)?)\s*[:\-–—]?\s*$", re.I)
_LOCATION = re.compile(
    r"\b([A-Z][a-zA-Z .'-]+,\s*[A-Z]{2})\b|\b(Remote|Hybrid|On-?site)\b")
_DEGREE_WORDS = re.compile(
    r"\b(bachelor(?:'s)?|master(?:'s)?|ph\.?d|mba|b\.?tech|m\.?tech|b\.?e\.?|m\.?e\.?|"
    r"b\.?sc|m\.?sc|b\.?s\.?c?|m\.?s\.?c?|b\.?a\.?|m\.?a\.?|b\.?com|m\.?com|bca|mca|"
    r"associate(?:'s)?|diploma|bootcamp)\b", re.I)

_LINK_LABELS = {
    "linkedin": "LinkedIn", "github": "GitHub", "gitlab": "GitLab",
    "portfolio": "Portfolio", "website": "Website", "blog": "Blog",
    "dribbble": "Dribbble", "behance": "Behance",
}


def _clean_line(line: str) -> str:
    return _BULLET.sub("", line).strip()


def _split_entries(block: str) -> List[Dict[str, Any]]:
    """Split a section body into entries.

    A new entry starts at a line carrying a date range or at a non-bullet
    line following blank-separated content; bullet lines attach to the
    current entry. Heuristic — imperfect on unusual layouts, which is why
    the editor exposes every field for manual correction.
    """
    lines = [l.rstrip() for l in block.split("\n")]
    entries: List[Dict[str, Any]] = []
    cur: Optional[Dict[str, Any]] = None

    def flush():
        nonlocal cur
        if cur and (cur.get("title") or cur.get("bullets")):
            entries.append(cur)
        cur = None

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        is_bullet = bool(_BULLET.match(line))
        has_dates = bool(_DATE_RANGE.search(line))
        # A short plain line right after bullets likely starts a new
        # undated entry (e.g. "Product Manager" with no date range).
        looks_like_header = (
            cur is not None and bool(cur.get("bullets"))
            and not is_bullet and not has_dates
            and len(line) <= 70 and len(line.split()) <= 9
            and not line.endswith((".", ",", ";", ":"))
        )

        if is_bullet:
            if cur is None:
                cur = {"title": "", "subtitle": "", "dates": "", "bullets": []}
            cur["bullets"].append(_clean_line(line))
        elif has_dates or looks_like_header:
            flush()
            cur = {"title": "", "subtitle": "", "dates": "", "bullets": []}
            _parse_header_line(line, cur)
        elif cur is None:
            cur = {"title": "", "subtitle": "", "dates": "", "bullets": []}
            _parse_header_line(line, cur)
        else:
            # Continuation of current entry: append to last bullet or subtitle.
            if cur["bullets"]:
                cur["bullets"][-1] += " " + _clean_line(line)
            elif cur["subtitle"]:
                cur["subtitle"] += " " + _clean_line(line)
            else:
                cur["subtitle"] = _clean_line(line)
    flush()
    return entries


def _parse_header_line(line: str, entry: Dict[str, Any]) -> None:
    """Best-effort split of 'Title at Company, City — Jan 2020 - Present'."""
    text = line.strip(" -–—|")
    # Extract trailing date range if present.
    m = _DATE_RANGE.search(text)
    if m and _YEAR.search(m.group(0)):
        entry["dates"] = re.sub(r"\s+", " ", m.group(0)).strip(" -–—|")
        text = (text[: m.start()] + text[m.end():]).strip(" -–—|, ")
    # 'Title at Company' / 'Title, Company' / 'Title | Company'
    for sep in (" at ", " @ ", " | ", " — ", " – ", " - ", ", "):
        if sep in text:
            left, right = text.split(sep, 1)
            entry["title"] = left.strip(" ,–—-")
            entry["subtitle"] = right.strip(" ,–—-")
            return
    entry["title"] = text


def _links_from_text(text: str) -> List[Dict[str, str]]:
    links = []
    seen = set()
    for m in _URL.finditer(text):
        url = m.group(0).rstrip(".,;")
        low = url.lower()
        label = next((v for k, v in _LINK_LABELS.items() if k in low), "Link")
        if url not in seen:
            seen.add(url)
            links.append({"label": label, "url": url if url.startswith("http") else f"https://{url}"})
    return links[:6]


def _extract_certifications(text: str) -> List[str]:
    lines = text.split("\n")
    out: List[str] = []
    in_cert = False
    for line in lines:
        s = line.strip()
        if _CERT_HEADER.match(s):
            in_cert = True
            continue
        if in_cert:
            if not s:
                continue
            # Stop at another known section header or a date-bearing job header.
            if ResumeParser.SECTION_HEADERS and any(
                re.match(rf"^\s*({'|'.join(re.escape(a) for a in aliases)})\s*[:\-–—]?\s*$", s, re.I)
                for aliases in ResumeParser.SECTION_HEADERS.values()
            ):
                break
            if _BULLET.match(s) or not _DATE_RANGE.search(s):
                out.append(_clean_line(s))
            if len(out) >= 8:
                break
    # de-dupe preserving order
    seen, dedup = set(), []
    for c in out:
        if c.lower() not in seen:
            seen.add(c.lower())
            dedup.append(c)
    return dedup[:8]


def _summary_from_preamble(preamble: str, name: Optional[str], contact_lines: set) -> str:
    kept = []
    for line in preamble.split("\n"):
        s = line.strip()
        if not s or s in contact_lines:
            continue
        if "@" in s or _URL.search(s) or re.search(r"\+?\d[\d\s().\-]{6,}\d", s):
            continue
        if name and s.lower() == name.lower():
            continue
        kept.append(s)
    return "\n".join(kept).strip()


def _education_entries(raw_lines: List[str]) -> List[Dict[str, Optional[str]]]:
    out = []
    for line in raw_lines:
        text = line.strip(" -–—•*")
        if not text:
            continue
        year_m = _YEAR.search(text)
        deg_m = _DEGREE_WORDS.search(text)
        year = year_m.group(0) if year_m else None
        degree = None
        rest = text
        if deg_m:
            degree = deg_m.group(0)
            rest = (text[: deg_m.start()] + " " + text[deg_m.end():]).strip(" ,–—-")
        institution = rest.strip(" ,–—-") or None
        out.append({"degree": degree, "institution": institution,
                    "year": year, "raw": text})
    return out[:8]


def build_document(resume_text: str) -> Dict[str, Any]:
    """Parse resume text into an editable ResumeDocument dict.

    Returns a JSON-serializable document. ``incomplete_sections`` lists
    core sections with no detected content so the UI can prompt the user
    to supply them rather than the engine inventing them.
    """
    parser = ResumeParser()
    parsed = parser.parse(resume_text)
    sections = parser._extract_sections(resume_text)  # noqa: SLF001 - same package

    personal = parsed.get("personal_info") or {}
    name = personal.get("name")
    if name == "Candidate":
        name = None
    email = personal.get("email")
    phone = personal.get("phone")

    contact_lines = {l.strip() for l in resume_text.split("\n")
                     if "@" in l or _URL.search(l) or (phone and phone in l)}
    summary = _summary_from_preamble(sections.get("summary", ""), name, contact_lines)

    experience_entries = _split_entries(sections.get("experience", ""))
    project_entries = _split_entries(sections.get("projects", ""))
    # Normalize project shape: name/description/bullets.
    projects = []
    for p in project_entries:
        projects.append({
            "name": p.get("title") or "",
            "description": p.get("subtitle") or "",
            "dates": p.get("dates") or "",
            "bullets": p.get("bullets") or [],
            "link": "",
        })

    skills = [s["normalized"] for s in parsed.get("skills", [])]
    education = _education_entries(parsed.get("education") or [])
    certifications = _extract_certifications(resume_text)
    links = _links_from_text(resume_text.split("\n\n", 1)[0] + "\n" + resume_text[:800])

    loc_m = _LOCATION.search(resume_text[:1200])
    location = loc_m.group(0).strip() if loc_m else None

    found = set(parsed.get("sections_found") or [])
    incomplete = []
    if not summary:
        incomplete.append("summary")
    if not skills:
        incomplete.append("skills")
    if not experience_entries:
        incomplete.append("experience")
    if not education:
        incomplete.append("education")

    return {
        "name": name,
        "email": email,
        "phone": phone,
        "location": location,
        "links": links,
        "summary": summary,
        "skills": skills,
        "experience": experience_entries,
        "projects": projects,
        "education": education,
        "certifications": certifications,
        "section_order": [s for s in ("summary", "skills", "experience",
                                      "projects", "education", "certifications")
                          if s != "summary" or summary],
        "incomplete_sections": incomplete,
        "extraction": {
            "experience_years": (parsed.get("experience") or {}).get("total_years"),
            "sections_found": sorted(found),
        },
    }
