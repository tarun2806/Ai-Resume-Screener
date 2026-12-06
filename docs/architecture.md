# Architecture

AI ScreenX is an applicant-facing resume analysis and improvement platform.
Users register an account, upload resumes, compare them against a target job
description, review grounded improvement suggestions, edit the result in a
live builder, and download a professionally formatted PDF.

## System overview

```mermaid
flowchart LR
    subgraph Client["Browser"]
        UI["React 19 SPA<br/>(Vite + TypeScript + Tailwind)"]
    end

    subgraph Edge["Edge / Reverse proxy"]
        Nginx["nginx<br/>(Docker) / Vercel rewrites"]
    end

    subgraph API["FastAPI backend"]
        Auth["/api/v1/auth<br/>register · login ·<br/>password reset · email verify"]
        Profile["/api/v1/profile<br/>career profile"]
        App["/api/v1/applicant<br/>resumes · analyses ·<br/>documents · account"]
        Pipeline["Analysis pipeline<br/>parse → match → explain"]
        PDF["PDF renderer<br/>(PyMuPDF Story)"]
    end

    subgraph Data["Data & storage"]
        DB[("PostgreSQL (prod)<br/>SQLite (dev/test)")]
        Obj["Private object storage<br/>S3-compatible (prod)<br/>local FS (dev)"]
        AV["clamd<br/>malware scanning"]
    end

    UI -->|"/api/v1/* (JWT)"| Nginx --> API
    Auth & Profile & App --> DB
    App --> Pipeline
    Pipeline --> PDF
    App -->|"validated uploads"| AV
    AV --> Obj
    PDF --> Obj
    App -->|"authenticated downloads"| Obj
```

## Request flow

1. **Auth** — `POST /api/v1/auth/register|login` issues a JWT
   (`app/auth.py`, PBKDF2 password hashing). Every workspace route requires
   `get_current_user`; all resource lookups filter on `user_id`, so an ID
   alone grants nothing (cross-user access returns 404).
2. **Uploads** — resume files go through a fixed pipeline
   (`app/utils/uploads.py`, `app/api/applicant.py`):
   extension/MIME/magic-byte validation → size cap (`MAX_UPLOAD_MB`) →
   mandatory ClamAV INSTREAM scan (`CLAMAV_REQUIRED=true` fails closed
   with 503 when the scanner is unreachable) → opaque server-generated
   storage key → private storage backend. Original bytes are immutable.
3. **Analysis** — `POST /api/v1/applicant/analyses` parses the resume
   (`app/services/resume_parser.py` + `app/services/nlp_processor.py`),
   extracts JD requirements, scores with the deterministic
   `scoring-v2` engine (`app/services/analysis.py` →
   `app/services/semantic_matcher.py`), and returns an explainable
   breakdown. CPU-bound work runs via `asyncio.to_thread` /
   `parser_guard` so the event loop is never blocked.
4. **Improvement** — `POST /api/v1/applicant/resume/suggestions` returns
   deterministic, categorized suggestions (`app/services/resume_improver.py`).
   Suggestions are transformations of verified content or prompts asking
   the applicant to supply missing information — the engine cannot invent
   employers, dates, degrees, skills, projects or metrics.
5. **Editing & export** — the builder edits a structured `ResumeDocument`
   (`app/services/resume_document.py`). `POST /resume/preview` renders the
   same HTML the PDF uses for a live preview; `POST /documents` renders
   the PDF (PyMuPDF Story, multi-page safe, clickable links) into private
   storage and records a `user_resume_documents` version row. Every render
   creates a new version — originals are never overwritten.
6. **Deletion** — `DELETE /api/v1/applicant/resumes/{id}`,
   `/analyses/{id}`, `/documents/{id}` remove the row and the storage
   object; `DELETE /api/v1/applicant/account` removes everything the user
   owns.

## Authenticated applicant workflow

| Step | UI | API |
|---|---|---|
| Register / log in | `AuthPage` | `POST /api/v1/auth/register`, `/login` |
| Career profile | `Profile` | `GET/PUT /api/v1/profile`, `POST /profile/import-resume` |
| Resume library | `Resumes` | `GET/POST/PATCH/DELETE /api/v1/applicant/resumes` |
| Analyse vs JD | `Analysis` | `POST /api/v1/applicant/analyses` |
| Review result | `AnalysisResult` | `GET /api/v1/applicant/analyses/{id}` |
| Improve + edit | `Editor` / `ResumeBuilder` | `POST /resume/parse`, `/resume/suggestions`, `/resume/preview`, `POST/GET/DELETE /documents` |
| History | `Dashboard`, `Documents` | `GET /analyses`, `GET /documents` |
| Account | `Settings` | `DELETE /api/v1/applicant/account` |

Password reset and email verification use single-use, SHA-256-hashed
`auth_tokens` rows (1h / 24h expiry); links are delivered through the
application log in non-production (`dev_token` is returned only outside
production).

## Storage & retention

- **Database** — SQLAlchemy 2 + Alembic. Active tables: `users`,
  `user_profiles`, `user_resumes`, `user_analyses`,
  `user_resume_documents`, `auth_tokens`, `audit_events`.
- **Objects** — `app/services/storage.py`: `LocalStorage`
  (`STORAGE_DIR`, default `backend/data/resumes`) for dev,
  `S3Storage` (any S3-compatible bucket) for production. Keys are opaque
  server-generated paths (`user/{id}/…`); filenames are never used as
  keys and downloads are always authenticated — there are no public URLs.
- **Orphan GC** — `app/services/retention.py` sweeps storage objects with
  no DB reference (crash leftovers, failed deletes) at most once per
  `GC_SWEEP_INTERVAL_SECONDS`; objects younger than 24h are never
  eligible.
- **Audit** — `app/services/audit.py` appends sanitized `audit_events`
  rows (secrets/contents stripped, ~2KB metadata cap).

## Frontend

Single-page React 19 + TypeScript app (`frontend/`). `App.tsx` owns
routing between the landing page, auth card, and workspace pages
(`Dashboard`, `Analysis`, `Resumes`, `Editor`, `Documents`, `Profile`,
`Settings`). `src/lib/api.ts` is the typed Axios client; auth is a JWT in
`sessionStorage`. Production builds require `VITE_API_BASE_URL`
(enforced in `vite.config.ts`).

## Security posture (summary)

JWT auth on all workspace routes · per-user resource isolation ·
PBKDF2 password hashing · mandatory ClamAV scanning (fail closed) ·
upload type/size/magic-byte validation · request-size and rate limits ·
private object storage with opaque keys · sanitized audit metadata ·
CORS explicit origins · security headers · no raw SQL.
