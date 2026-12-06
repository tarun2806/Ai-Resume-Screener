"""Deterministic resume improvement suggestions.

Truthfulness by construction: every suggestion is either
  - a *transformation* of verified extracted content (reordering,
    templated summary built only from detected fields), or
  - a *prompt* asking the applicant to supply missing information.

The engine has no generative model — it cannot invent employers, dates,
degrees, skills, projects, or metrics.
"""
import re
from typing import Any, Dict, List, Optional

from app.ml.skill_vocabulary import canonical_skill

_MAX_SKILL_PROMPTS = 3

# Issue taxonomy (spec §5): every suggestion is categorized so the UI can
# distinguish missing information, weak presentation, missing evidence and
# qualification gaps — and ranked by importance.
CATEGORIES = ("missing_information", "weak_presentation",
              "missing_evidence", "qualification_gap")
SEVERITIES = ("high", "medium", "low")


def _meta(category: str, severity: str) -> Dict[str, str]:
    return {"category": category, "severity": severity}


def _bullet_relevance(bullet: str, jd_terms: List[str]) -> int:
    low = bullet.lower()
    return sum(1 for t in jd_terms if t and t.lower() in low)


def _reorder_bullets(entry: Dict[str, Any], jd_terms: List[str]) -> Optional[Dict[str, Any]]:
    """Suggest ordering JD-relevant bullets first. Only fires when the
    current order is suboptimal — stable sort keeps ties in place."""
    bullets = entry.get("bullets") or []
    if len(bullets) < 2 or not jd_terms:
        return None
    scored = [(b, _bullet_relevance(b, jd_terms)) for b in bullets]
    if all(s == 0 for _, s in scored):
        return None
    reordered = [b for b, _ in sorted(scored, key=lambda x: -x[1])]
    if reordered == bullets:
        return None
    return {
        "kind": "reorder_bullets",
        **_meta("weak_presentation", "low"),
        "section": "experience",
        "field_path": f"experience[].bullets",
        "entry_title": entry.get("title") or "",
        "original": list(bullets),
        "proposed": reordered,
        "rationale": (
            "Bullets mentioning skills required by the job description "
            "were moved to the top of this entry so recruiters see "
            "relevant evidence first. No content was changed or added."
        ),
    }


def _draft_summary(document: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """When no summary exists, draft one strictly from verified fields:
    detected title, experience years, and top skills. Clearly a draft."""
    if (document.get("summary") or "").strip():
        return None
    exp = document.get("experience") or []
    if not exp:
        return None
    title = (exp[0].get("title") or "").strip()
    if not title:
        return None
    years = (document.get("extraction") or {}).get("experience_years")
    skills = [s for s in (document.get("skills") or []) if s][:6]
    parts = [f"{title}"]
    if years:
        parts.append(f"with {years} years of experience")
    else:
        parts.append("")
    sentence = " ".join(p for p in parts if p).rstrip(" ,") + "."
    if skills:
        sentence += f" Core skills include {', '.join(skills)}."
    sentence += " (Draft generated from your resume's detected details — review and edit before use.)"
    return {
        "kind": "draft_summary",
        **_meta("weak_presentation", "medium"),
        "section": "summary",
        "field_path": "summary",
        "original": "",
        "proposed": sentence,
        "rationale": (
            "No professional summary was detected. This draft uses only "
            "information already present in your resume (title, experience "
            "length, detected skills). Review carefully before keeping it."
        ),
    }


def _skill_prompts(analysis: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Missing required skills become *prompts*, never inserted text."""
    if not analysis:
        return []
    missing = analysis.get("missing_skills") or []
    out = []
    for skill in missing[:_MAX_SKILL_PROMPTS]:
        canon = canonical_skill(skill) or skill
        out.append({
            "kind": "add_content_prompt",
            **_meta("missing_evidence", "high"),
            "section": "experience",
            "field_path": "",
            "skill": canon,
            "original": "",
            "proposed": "",
            "rationale": (
                f"'{canon}' was not identified in your resume text. If you "
                f"have real experience with it, consider adding a project, "
                f"responsibility, or certification that demonstrates it. "
                f"Only add what is true — missing evidence does not mean "
                f"you lack the skill."
            ),
        })
    return out


def _quantify_prompts(document: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Bullets with no measurable outcome get a review prompt — the engine
    never invents numbers."""
    out = []
    for i, entry in enumerate(document.get("experience") or []):
        for j, b in enumerate(entry.get("bullets") or []):
            if re.search(r"\d", b):
                continue
            out.append({
                "kind": "quantify_prompt",
                **_meta("missing_evidence", "medium"),
                "section": "experience",
                "field_path": f"experience[{i}].bullets[{j}]",
                "original": b,
                "proposed": "",
                "rationale": (
                    "This bullet has no measurable outcome. If the work "
                    "produced a number (%, users, revenue, time saved), "
                    "consider adding it — only real figures you can verify."
                ),
            })
        if len(out) >= 4:
            break
    return out[:4]


def _section_prompts(document: Dict[str, Any]) -> List[Dict[str, Any]]:
    labels = {
        "summary": "a short professional summary",
        "skills": "a dedicated skills section",
        "experience": "detailed work experience with dates",
        "education": "education details (degree, institution, year)",
    }
    out = []
    for sec in document.get("incomplete_sections") or []:
        if sec not in labels:
            continue
        severity = "high" if sec in ("experience", "education") else "medium"
        out.append({
            "kind": "section_completion",
            **_meta("missing_information", severity),
            "section": sec,
            "field_path": sec,
            "original": "",
            "proposed": "",
            "rationale": (
                f"No {labels[sec]} could be detected in your resume. "
                f"Adding accurate information here improves how the "
                f"document parses — only include what is true."
            ),
        })
    return out


def _profile_skill_terms(profile: Optional[Dict[str, Any]]) -> List[str]:
    """Extract skill strings from a career-profile sections dict.

    Tolerant of the shapes the profile editor produces
    ({"skills": {"items": [...]}} or a bare list)."""
    if not isinstance(profile, dict):
        return []
    skills = profile.get("skills")
    if isinstance(skills, dict):
        skills = skills.get("items") or skills.get("skills") or []
    if not isinstance(skills, list):
        return []
    return [str(s).strip() for s in skills
            if isinstance(s, str) and s.strip()][:50]


def _profile_prompts(document: Dict[str, Any],
                     profile: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Surface skills present in the career profile but absent from the
    resume as *prompts* — the applicant verifies before adding; nothing
    is inserted automatically."""
    doc_skills = {str(s).lower() for s in (document.get("skills") or [])}
    out: List[Dict[str, Any]] = []
    for skill in _profile_skill_terms(profile):
        if len(out) >= 3:
            break
        if skill.lower() in doc_skills:
            continue
        out.append({
            "kind": "add_content_prompt",
            **_meta("missing_evidence", "low"),
            "section": "skills",
            "skill": skill,
            "rationale": (
                f"Your career profile lists '{skill}' but it doesn't "
                "appear on this resume — add it only if it's accurate "
                "and relevant to the target role."
            ),
        })
    return out


def generate_suggestions(document: Dict[str, Any],
                         analysis: Optional[Dict[str, Any]] = None,
                         profile: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Produce reviewable suggestions for a ResumeDocument.

    ``analysis`` is the run_analysis() output for the same resume+JD when
    available — it supplies the JD skill terms used for bullet ordering
    and the missing-skills prompts. ``profile`` is the applicant's career
    profile sections, used only to prompt about verified profile facts.
    All output is deterministic.
    """
    suggestions: List[Dict[str, Any]] = []

    jd_terms: List[str] = []
    if analysis:
        jd_terms = list(analysis.get("matched_skills") or [])
        jd_terms += [s for s in (analysis.get("preferred_skills") or [])
                     if s not in jd_terms]

    # 1. Bullet reordering per experience entry.
    for i, entry in enumerate(document.get("experience") or []):
        sug = _reorder_bullets(entry, jd_terms)
        if sug:
            sug["id"] = f"reorder-exp-{i}"
            sug["field_path"] = f"experience[{i}].bullets"
            suggestions.append(sug)

    # 2. Draft summary only when missing (verified fields only).
    summary_sug = _draft_summary(document)
    if summary_sug:
        summary_sug["id"] = "draft-summary"
        suggestions.insert(0, summary_sug)

    # 3. Missing-skill prompts (top 3) — phrased conditionally.
    suggestions.extend(_skill_prompts(analysis))

    # 4. Quantify prompts for outcome-free bullets.
    suggestions.extend(_quantify_prompts(document))

    # 5. Incomplete-section prompts.
    suggestions.extend(_section_prompts(document))

    # 6. Career-profile evidence prompts (verified profile facts only).
    suggestions.extend(_profile_prompts(document, profile))

    for n, s in enumerate(suggestions):
        s.setdefault("id", f"sug-{n}")
    return suggestions
