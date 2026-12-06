"""Synthetic demonstration dataset for the public read-only recruiter demo.

All names, emails, resumes and scores are fabricated for demonstration.
Candidate match results are computed live through the real analysis engine
(`run_analysis`) and cached in-process — no database rows, no real candidate
data, no recruiter tenancy involved. Every payload is marked synthetic.
"""
import threading
from typing import Any

from app.services.analysis import run_analysis

# ---------------------------------------------------------------- jobs ----

DEMO_JOBS: list[dict[str, Any]] = [
    {
        "slug": "senior-backend-engineer",
        "title": "Senior Backend Engineer",
        "location": "Remote (US)",
        "status": "open",
        "min_years": 5,
        "required_skills": ["Python", "FastAPI", "PostgreSQL", "Docker", "AWS", "REST API"],
        "description": """Senior Backend Engineer — Platform team.

We are looking for a Senior Backend Engineer with 5+ years of experience
building scalable web services.

Requirements: Python, FastAPI or Django, PostgreSQL, Docker, AWS, REST API
design, SQL. Experience with Kubernetes is a plus.

Responsibilities: design and operate backend services, improve reliability,
mentor junior engineers, and partner with product on technical design.

Nice to have: Kubernetes, React, CI/CD experience.""",
    },
    {
        "slug": "frontend-engineer",
        "title": "Frontend Engineer",
        "location": "San Francisco, CA",
        "status": "open",
        "min_years": 3,
        "required_skills": ["React", "TypeScript", "JavaScript", "CSS", "REST API", "Git"],
        "description": """Frontend Engineer — Product experience team.

We are looking for a Frontend Engineer with 3+ years of experience building
modern web applications.

Requirements: React, TypeScript, JavaScript, CSS/Tailwind, REST API
integration, Git. Experience with Vite and responsive design is important.

Responsibilities: build and ship UI features, own component quality,
collaborate with designers, and improve frontend performance.

Nice to have: Next.js, accessibility, design systems.""",
    },
    {
        "slug": "data-analyst",
        "title": "Data Analyst",
        "location": "New York, NY",
        "status": "open",
        "min_years": 2,
        "required_skills": ["SQL", "Python", "Excel", "Tableau", "Statistics", "Data Visualization"],
        "description": """Data Analyst — Insights team.

We are looking for a Data Analyst with 2+ years of experience turning data
into decisions.

Requirements: SQL, Python or R, Excel, Tableau or Looker, statistics,
data visualization, stakeholder communication.

Responsibilities: build dashboards, run analyses, communicate findings,
and maintain data pipelines with engineering.

Nice to have: dbt, machine learning basics, A/B testing.""",
    },
]

# ------------------------------------------------------------ candidates ---
# Synthetic personas screened against every demo job by the real engine.

RESUME_ALEX = """Alex Rivera
alex.rivera@example.com | Seattle, WA

EXPERIENCE
Senior Software Engineer, CloudNine Inc, 2019 - Present
- Designed REST APIs in Python/FastAPI serving 2M requests/day
- Led migration to PostgreSQL and Docker-based deployments on AWS
- Mentored 4 engineers; owned CI/CD pipelines

Software Engineer, DataWorks LLC, 2016 - 2019
- Built Django web applications with PostgreSQL

EDUCATION
B.S. Computer Science, University of Washington, 2016

SKILLS
Python, FastAPI, Django, PostgreSQL, Docker, AWS, SQL, REST APIs,
JavaScript, React, Git, Linux, Kubernetes

CERTIFICATIONS
AWS Certified Solutions Architect
"""

RESUME_BLAKE = """Blake Chen
blake.chen@example.com | Austin, TX

EXPERIENCE
Frontend Developer, PixelForge Studio, 2021 - Present
- Built React/TypeScript SPAs for e-commerce clients
- Implemented responsive designs with Tailwind CSS
- Integrated REST APIs and managed state with Redux

Junior Web Developer, BrightSites, 2019 - 2021
- Developed JavaScript and jQuery marketing sites

EDUCATION
B.S. Information Systems, UT Austin, 2019

SKILLS
React, TypeScript, JavaScript, CSS, Tailwind, HTML, Redux,
REST APIs, Git, Figma, Jest
"""

RESUME_CASEY = """Casey Okafor
casey.okafor@example.com | Chicago, IL

EXPERIENCE
Data Analyst, Metricly Corp, 2022 - Present
- Built Tableau dashboards used by 40+ stakeholders weekly
- Wrote SQL queries against PostgreSQL and Snowflake warehouses
- Ran A/B test analyses and presented findings to leadership

Business Analyst, RetailCo, 2020 - 2022
- Developed Excel reporting and Python automation scripts

EDUCATION
B.A. Economics, Northwestern University, 2020

SKILLS
SQL, Python, Excel, Tableau, Statistics, Data Visualization,
Power BI, dbt, A/B Testing, Looker
"""

RESUME_DREW = """Drew Martinez
Drew.Martinez@example.com | Denver, CO

EXPERIENCE
Backend Engineer, StreamLine Systems, 2020 - Present
- Built Node.js microservices with Express and PostgreSQL
- Deployed containers on AWS ECS with Docker
- Maintained REST APIs consumed by mobile and web clients

Software Developer, CodeBase LLC, 2018 - 2020
- Developed internal tools in Python and JavaScript

EDUCATION
B.S. Computer Engineering, Colorado State University, 2018

SKILLS
JavaScript, Node.js, Express, PostgreSQL, Docker, AWS,
REST APIs, SQL, Git, Python
"""

RESUME_EMMA = """Emma Johansson
emma.johansson@example.com | Boston, MA

EXPERIENCE
Full-Stack Engineer, NovaTech, 2018 - Present
- Developed React frontends and Python/FastAPI backends
- Owned database schema design on PostgreSQL
- Contributed to open-source tooling and internal design systems

Software Intern, StartupXYZ, 2017
- Shipped features in JavaScript and Django

EDUCATION
M.S. Computer Science, MIT, 2018
B.S. Computer Science, KTH Royal Institute of Technology, 2016

SKILLS
Python, FastAPI, Django, React, TypeScript, PostgreSQL,
Docker, AWS, JavaScript, SQL, REST APIs, Kubernetes, Git
"""

RESUME_FRANK = """Frank Delgado
frank.delgado@example.com | Phoenix, AZ

EXPERIENCE
DevOps Engineer, InfraScale, 2019 - Present
- Managed Kubernetes clusters and Terraform infrastructure on AWS
- Built CI/CD pipelines with GitHub Actions and Docker
- Monitored production systems with Prometheus and Grafana

Systems Administrator, NetOps Inc, 2016 - 2019
- Administered Linux servers and PostgreSQL databases

EDUCATION
A.S. Network Administration, Maricopa Community College, 2016

SKILLS
Kubernetes, Docker, AWS, Terraform, Linux, GitHub Actions,
Prometheus, Grafana, PostgreSQL, Python, Bash, CI/CD
"""

RESUME_GRACE = """Grace Kim
grace.kim@example.com | San Jose, CA

EXPERIENCE
Data Scientist, Predicta AI, 2021 - Present
- Built ML models in Python for churn prediction (scikit-learn)
- Created Tableau dashboards for model performance monitoring
- Wrote SQL for feature engineering on large datasets

Data Analyst Intern, AnalyticsCo, 2020
- Developed Excel and Python reporting automation

EDUCATION
B.S. Statistics, UC Berkeley, 2021

SKILLS
Python, SQL, Tableau, Statistics, Machine Learning,
scikit-learn, Pandas, Data Visualization, Excel, R
"""

RESUME_HENRY = """Henry Osei
henry.osei@example.com | Atlanta, GA

EXPERIENCE
Junior Software Engineer, AppFoundry, 2023 - Present
- Contributing to React/Node.js codebase under senior mentorship
- Fixed bugs and implemented small features in JavaScript
- Learning TypeScript and PostgreSQL

Bootcamp Graduate, CodePath, 2023
- Completed full-stack web development intensive

EDUCATION
B.A. Business Administration, Georgia State University, 2022

SKILLS
JavaScript, React, Node.js, HTML, CSS, Git, REST APIs,
TypeScript (learning), SQL (learning)
"""

DEMO_CANDIDATES: list[dict[str, Any]] = [
    {"slug": "alex-rivera", "name": "Alex Rivera", "email": "alex.rivera@example.com",
     "location": "Seattle, WA", "resume_text": RESUME_ALEX,
     "bio": "Senior backend engineer; strong Python/FastAPI/PostgreSQL profile."},
    {"slug": "blake-chen", "name": "Blake Chen", "email": "blake.chen@example.com",
     "location": "Austin, TX", "resume_text": RESUME_BLAKE,
     "bio": "Frontend-focused engineer with React/TypeScript depth."},
    {"slug": "casey-okafor", "name": "Casey Okafor", "email": "casey.okafor@example.com",
     "location": "Chicago, IL", "resume_text": RESUME_CASEY,
     "bio": "Data analyst with SQL/Tableau/Python analytics background."},
    {"slug": "drew-martinez", "name": "Drew Martinez", "email": "drew.martinez@example.com",
     "location": "Denver, CO", "resume_text": RESUME_DREW,
     "bio": "Backend engineer on Node.js/PostgreSQL/AWS stack."},
    {"slug": "emma-johansson", "name": "Emma Johansson", "email": "emma.johansson@example.com",
     "location": "Boston, MA", "resume_text": RESUME_EMMA,
     "bio": "Full-stack engineer; MS CS; broad Python+React coverage."},
    {"slug": "frank-delgado", "name": "Frank Delgado", "email": "frank.delgado@example.com",
     "location": "Phoenix, AZ", "resume_text": RESUME_FRANK,
     "bio": "DevOps/infrastructure engineer; Kubernetes and AWS specialist."},
    {"slug": "grace-kim", "name": "Grace Kim", "email": "grace.kim@example.com",
     "location": "San Jose, CA", "resume_text": RESUME_GRACE,
     "bio": "Data scientist with statistics and ML tooling."},
    {"slug": "henry-osei", "name": "Henry Osei", "email": "henry.osei@example.com",
     "location": "Atlanta, GA", "resume_text": RESUME_HENRY,
     "bio": "Early-career engineer from a bootcamp program."},
]

# ------------------------------------------------------------- scoring -----

_lock = threading.Lock()
_score_cache: dict[tuple[str, str], dict] = {}


def _score(job: dict, candidate: dict) -> dict:
    """Run the real analysis engine once per (job, candidate) pair."""
    key = (job["slug"], candidate["slug"])
    with _lock:
        if key not in _score_cache:
            result = run_analysis(candidate["resume_text"], job["description"])
            result.pop("_resume_text", None)
            _score_cache[key] = result
        return _score_cache[key]


def _job_public(job: dict) -> dict:
    return {
        "id": job["slug"],
        "title": job["title"],
        "location": job["location"],
        "status": job["status"],
        "description": job["description"],
        "required_skills": job["required_skills"],
        "min_years": job["min_years"],
        "application_count": len(DEMO_CANDIDATES),
        "demo": True,
        "synthetic": True,
    }


def _candidate_summary(job: dict, candidate: dict) -> dict:
    m = _score(job, candidate)
    cand = m.get("candidate") or {}
    return {
        "id": candidate["slug"],
        "candidate_name": candidate["name"],
        "candidate_email": candidate["email"],
        "location": candidate["location"],
        "resume_filename": f"{candidate['slug']}.pdf",
        "score": round(float(m.get("overall_score") or 0.0), 1),
        "verdict": m.get("verdict"),
        "confidence": m.get("confidence"),
        "status": "screened",
        "experience_years": cand.get("experience_years"),
        "matched_skills": m.get("matched_skills", []),
        "missing_skills": m.get("missing_skills", []),
        "preferred_skills_matched": m.get("preferred_skills_matched", []),
        "created_at": None,
    }


def list_jobs() -> list[dict]:
    return [_job_public(j) for j in DEMO_JOBS]


def get_job(slug: str) -> dict | None:
    job = next((j for j in DEMO_JOBS if j["slug"] == slug), None)
    return _job_public(job) if job else None


def list_candidates(slug: str) -> list[dict] | None:
    job = next((j for j in DEMO_JOBS if j["slug"] == slug), None)
    if job is None:
        return None
    ranked = sorted(
        (_candidate_summary(job, c) for c in DEMO_CANDIDATES),
        key=lambda x: x["score"], reverse=True)
    return ranked


def get_candidate(slug: str, job_slug: str) -> dict | None:
    job = next((j for j in DEMO_JOBS if j["slug"] == job_slug), None)
    candidate = next((c for c in DEMO_CANDIDATES if c["slug"] == slug), None)
    if job is None or candidate is None:
        return None
    m = _score(job, candidate)
    m.pop("_resume_text", None)
    return {
        "id": candidate["slug"],
        "job_id": job["slug"],
        "candidate_name": candidate["name"],
        "candidate_email": candidate["email"],
        "location": candidate["location"],
        "bio": candidate["bio"],
        "resume_filename": f"{candidate['slug']}.pdf",
        "status": "screened",
        "demo": True,
        "synthetic": True,
        "match_result": m,
        "score": round(float(m.get("overall_score") or 0.0), 1),
    }


def analytics() -> dict:
    """Org-level synthetic analytics computed from live demo scores."""
    per_job = []
    all_scores = []
    status_counts = {"screened": 0}
    top_missing: dict[str, int] = {}
    top_matched: dict[str, int] = {}
    for job in DEMO_JOBS:
        summaries = list_candidates(job["slug"]) or []
        scores = [s["score"] for s in summaries]
        all_scores.extend(scores)
        for s in summaries:
            for sk in s["missing_skills"]:
                top_missing[sk] = top_missing.get(sk, 0) + 1
            for sk in s["matched_skills"]:
                top_matched[sk] = top_matched.get(sk, 0) + 1
        per_job.append({
            "job_id": job["slug"],
            "title": job["title"],
            "status": job["status"],
            "applications": len(summaries),
            "avg_score": round(sum(scores) / len(scores), 1) if scores else 0,
            "shortlisted": sum(1 for s in scores if s >= 70),
        })
        status_counts["screened"] += len(summaries)
    return {
        "demo": True,
        "synthetic": True,
        "total_jobs": len(DEMO_JOBS),
        "total_applications": len(all_scores),
        "avg_score": round(sum(all_scores) / len(all_scores), 1) if all_scores else 0,
        "by_status": status_counts,
        "per_job": per_job,
        "top_missing_skills": sorted(top_missing.items(), key=lambda x: -x[1])[:8],
        "top_matched_skills": sorted(top_matched.items(), key=lambda x: -x[1])[:8],
    }
