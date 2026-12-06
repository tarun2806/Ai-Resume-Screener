# 01 — Project Overview

## Simple explanation

AI ScreenX helps a job applicant improve their resume. You create an account,
upload your resume (PDF or DOCX), paste the job description you're targeting,
and the app produces an explainable compatibility score — matched skills,
missing requirements, experience and education fit — plus grounded suggestions
to improve the resume. You edit the result in a live builder and download a
professionally formatted PDF.

## Technical explanation

AI ScreenX is a full-stack web application: a React 19 + TypeScript SPA
(`frontend/`) backed by a FastAPI service (`backend/`) with SQLAlchemy 2 +
Alembic over PostgreSQL (prod) / SQLite (dev). Resume files and generated
PDFs live in private object storage (S3-compatible in prod, local filesystem
in dev) behind mandatory ClamAV malware scanning. Scoring is a deterministic
pipeline (`scoring-v2`): canonical skill matching with an ontology, TF-IDF
cosine similarity, experience and education fit, combined with fixed weights.
There is **no trained ML model** — verified: no `.pkl`/`.pt`/`.onnx`/model
artifacts exist anywhere in the repository, and the only ML dependency is
scikit-learn's `TfidfVectorizer`, fitted per comparison and discarded
(`backend/app/services/semantic_matcher.py:30-55`).

## Problem statement

Applicants get little feedback on why a resume does or doesn't match a target
job. Recruiter-side ATS tools exist, but they serve employers, not candidates.
AI ScreenX inverts this: the applicant is the customer.

## Target users / use cases

- Job seekers evaluating resume–JD fit before applying
- Applicants who received vague rejection feedback
- Users iterating on resume content with evidence-based suggestions

## Product scope and boundaries

**In scope:** resume upload/parse, JD matching, explainable scoring, issue
detection, grounded improvement suggestions, structured resume editing,
PDF generation (5 templates), analysis history, account management.

**Out of scope (removed):** job postings, applications, recruiter dashboards,
organizations, candidate shortlisting, anonymous public screening. These
existed in earlier iterations and were removed — HR tables were dropped by
migration `d4e5f6a7b8c9_drop_dormant_tables.py`.

## Authenticated-user features (verified against routes)

| Area | Endpoints (`backend/app/api/`) |
|---|---|
| Auth | `POST /api/v1/auth/register`, `/login`, `/forgot-password`, `/reset-password`, `/verify-email/send`, `/verify-email/confirm`, `GET /me` (`auth.py`) |
| Profile | `GET/PUT /api/v1/profile`, `POST /profile/import-resume` (`profile.py`) |
| Resumes | `POST/GET /applicant/resumes`, `GET/PATCH/DELETE /resumes/{id}`, `GET /resumes/{id}/download` (`applicant.py:186-360`) |
| Analyses | `POST/GET /applicant/analyses`, `GET/DELETE /analyses/{id}` (`applicant.py:360-530`) |
| Builder | `POST /resume/parse`, `/resume/suggestions`, `/resume/preview`, `POST/GET /documents`, `GET /documents/{id}[/download]`, `DELETE /documents/{id}` (`applicant.py:530-708`) |
| Account | `DELETE /api/v1/applicant/account` (`applicant.py:708`) |
| Public | `GET /health`, `GET /api/v1/config`, `GET /` (`main.py:213-238`) |

## Main user journey

Register (`AuthPage.tsx`) → workspace `Dashboard` → upload resume
(`Resumes.tsx`) → run analysis with JD (`Analysis.tsx` → `AnalysisResult.tsx`)
→ improve + edit (`Editor.tsx` / `ResumeBuilder.tsx`) → preview/download PDF
(`Documents.tsx`) → revisit history → delete account (`Settings.tsx`).

## What makes it useful

- **Explainability**: every score component is inspectable; evidence snippets
  show where a skill was found in the resume text (`analysis.py:_evidence_for_skill`).
- **Truthfulness constraint**: suggestions only transform verified resume
  content or prompt the user for missing info — the improver cannot invent
  employers, degrees, skills, or metrics (`resume_improver.py`).
- **Privacy**: per-user isolation (cross-user access → 404), private storage,
  account deletion cascades to storage objects.

## Limitations (verified)

- TF-IDF captures vocabulary overlap, not deep semantics (`README.md` "Current limitations").
- Scanned PDFs without a text layer degrade extraction; confidence score reflects this.
- Eval set is small/synthetic (`backend/eval/dataset.py`: 8 resumes × 4 JDs).
- In-memory rate limits unless `RATE_LIMIT_STORAGE_URI` (Redis) is set.
- Free-tier Render cold starts ~30–60s.
