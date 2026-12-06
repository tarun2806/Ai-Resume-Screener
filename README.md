# AI ScreenX

**AI Resume Analysis & Improvement Platform** — upload your resume, compare it
against a target job description, understand your weaknesses, improve your
content in a live editor, preview the result and download a professionally
formatted PDF.

> [!IMPORTANT]
> **[Open AI ScreenX — Live Application](https://ai-resume-screener-a8br.vercel.app/)**
>
> This link opens the deployed application (frontend on Vercel, backend API
> on Render). The deployed workflows are expected to mirror this repository
> but have not all been independently re-verified end-to-end.

Match scores are **screening estimates to guide your own review** — not hiring
decisions and not predictions of job performance.

## Screenshots

No verified screenshots are committed to this repository yet. Add real
captures of the dashboard, analysis result and resume builder here.

## Features

- **Resume analysis** — upload a PDF/DOCX resume (≤ 5 MB), paste a job
  description, get a weighted compatibility score with skill breakdown,
  matched/missing requirements, experience and education comparison,
  evidence snippets, extraction status and scoring limitations.
- **Issue detection** — weaknesses categorized by importance (missing
  information, weak presentation, missing evidence, qualification gaps),
  without claiming skills the resume doesn't support.
- **AI improvement suggestions** — reviewable, editable suggestions for the
  professional summary, skills, experience, projects, education and more.
  Nothing is invented: no degrees, employers, skills, projects or metrics
  that aren't supported by your resume.
- **Resume builder** — section editor (summary, skills, experience,
  projects, education, certifications) with live preview, reorder, templates,
  undo/redo and restore-original.
- **PDF generation** — five professional templates, preview before
  download, ATS-friendly output with working hyperlinks.
- **Authenticated workspace** — JWT accounts (applicant role), private
  resume library, analysis history, generated document versions, career
  profile and full account deletion.

## How AI ScreenX works

1. Register and log in.
2. Create and maintain a career profile (optionally import from a resume).
3. Upload and manage resumes in your private library.
4. Paste or provide a job description.
5. Analyze resume compatibility — review matched and missing skills,
   evidence snippets, experience/education comparison and limitations.
6. Review categorized weaknesses and grounded improvement suggestions.
7. Edit the structured resume in the builder with live preview, undo/redo
   and template choice.
8. Generate, preview and download the improved resume PDF.
9. Optionally analyze the updated resume again.

## Technology stack

- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2, Alembic, scikit-learn
  (TF-IDF), python-docx, PyMuPDF, slowapi, boto3 (S3), stdlib-socket clamd
  client.
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS, lucide icons,
  axios.
- **Data**: PostgreSQL in production (managed, e.g. Neon), SQLite for
  dev/test; private S3-compatible object storage for files.
- **Infra**: Vercel (frontend), Render (backend), Docker Compose for the
  full local stack.

## Architecture

```mermaid
flowchart LR
    UI["React SPA<br/>Vite + TS + Tailwind"] -->|"JWT /api/v1/*"| API["FastAPI"]
    API --> DB[("PostgreSQL / SQLite")]
    API --> OBJ["Private object storage<br/>S3 (prod) / local FS (dev)"]
    API --> AV["clamd malware scan"]
    API --> PDF["PyMuPDF PDF renderer"]
```

Full detail: [`docs/architecture.md`](docs/architecture.md).

## Repository structure

```
.
├── backend/    # FastAPI app, Alembic migrations, eval harness, tests
├── frontend/   # React SPA (src/pages, src/components, src/lib/api.ts)
├── docs/       # architecture, folder structure, models/artifacts, deployment
├── data/       # LOCAL ONLY — manual test uploads/JDs (gitignored)
├── backups/    # LOCAL ONLY — DB dumps (gitignored)
├── render.yaml # Render backend blueprint
├── vercel.json # Vercel frontend build + SPA rewrites
└── docker-compose.yml # full local stack (Postgres + s3mock + ClamAV + api + frontend)
```

Complete map: [`docs/folder-structure.md`](docs/folder-structure.md).

## ML & scoring architecture

There are **no trained neural models in production** — no `.pkl`,
`.joblib`, `.pt`, `.onnx`, SBERT or FAISS artifacts. The deterministic
`scoring-v2` pipeline (`backend/app/services/` + `backend/app/ml/`):

1. **Parsing** — rule-based section splitting; contact/degree/experience
   extraction with career-gap-aware date merging.
2. **Skill vocabulary** — ~150 canonical skills with alias normalization.
3. **Ontology** — related-skill expansion for explicit vs inferred credit.
4. **JD analysis** — required vs preferred skills, min-years, degree needs.
5. **Scoring** — TF-IDF cosine (vectorizer fitted per comparison) + skill
   overlap + ontology partial credit + experience fit + education fit.

| Component | Weight |
|---|---|
| Skill overlap | 0.45 |
| Experience fit | 0.20 |
| Education fit | 0.15 |
| Semantic similarity (TF-IDF) | 0.15 |
| Preferred skills | 0.05 |

`SCORING_VERSION` is emitted in every result; `SCORING_WEIGHTS` env JSON can
override weights. Details:
[`docs/model-and-artifact-management.md`](docs/model-and-artifact-management.md).

## Model & artifact storage

- Uploads and generated PDFs live in **private object storage** (local FS in
  dev, S3-compatible bucket in prod) under opaque server-generated keys —
  never committed, never publicly URL-accessible.
- Evaluation code, the synthetic dataset and benchmark reports live in
  `backend/eval/` and **are** committed (zero real personal data).
- Runtime artifacts (`backend/data/`, `data/`, `backups/`, `*.db`,
  `node_modules/`, `dist/`) are gitignored.

## Prerequisites

- Python 3.12 + `pip` (backend)
- Node.js 20+ + `npm` (frontend)
- Docker + Docker Compose (optional, full stack)
- `clamd` reachable for upload scanning in production-like setups
  (compose provides one)

## Local installation

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.lock   # runtime + test deps (pinned)
cp .env.example .env                   # fill in values
alembic upgrade head
uvicorn main:app --reload --port 8000
```

`requirements.txt`/`requirements-dev.txt` hold minimum-version floors; the
`*.lock` files are fully pinned (what CI and Docker install). Regenerate
with `uv pip compile` — see `backend/eval/README.md` siblings and the lock
header comments.

### Frontend

```bash
cd frontend
npm install
VITE_API_BASE_URL=http://localhost:8000/api/v1 npm run dev   # port 5173
```

### Docker (full stack)

```bash
cp backend/.env.example .env   # create a root .env for compose from the backend template
docker compose up -d --build
# frontend → http://localhost:8090 (nginx proxies /api → api:8000)
```

Includes Postgres 16, s3mock, ClamAV, migrations, API and frontend.
`CLAMAV_REQUIRED=true` — uploads fail closed if clamd is down.

## Environment configuration

All backend variables are documented in [`backend/.env.example`](backend/.env.example)
— never commit real `.env` files. Highlights:

- `DATABASE_URL`, `JWT_SECRET` (≥32 chars), `ALLOWED_ORIGINS` (exact origins)
- `STORAGE_BACKEND` (`local` dev / `s3` prod) + `S3_*`/`AWS_*` credentials
- `CLAMAV_HOST`/`CLAMAV_PORT`, `CLAMAV_REQUIRED=true` in production
- `UPLOADS_ENABLED`, `MAX_UPLOAD_MB`, `MAX_REQUEST_BYTES`, `MAX_JD_CHARS`
- `RATE_LIMIT_*`, `RATE_LIMIT_STORAGE_URI` (Redis for multi-instance)
- `SCORING_WEIGHTS` (optional JSON override)

Frontend: single build-time variable `VITE_API_BASE_URL` (mandatory for
production builds — `vite.config.ts` fails without it).

## Running the backend

```bash
cd backend && uvicorn main:app --reload --port 8000
# API → http://localhost:8000 · docs → /docs (disabled in production)
```

## Running the frontend

```bash
cd frontend && VITE_API_BASE_URL=http://localhost:8000/api/v1 npm run dev
# app → http://localhost:5173
```

## Docker setup

See "Docker (full stack)" above. `backend/Dockerfile` (Python 3.12-slim,
pinned lockfile) and `frontend/Dockerfile` (node build → nginx serve with
`/api` proxy) are production-ready; `docker compose config` validates the
stack.

## Testing & evaluation

```bash
cd backend && pytest tests -q                 # backend suite
cd backend && python -m eval.run_eval         # matching/parsing benchmark
cd frontend && npm run lint && npm run build  # lint + typecheck + bundle
cd frontend && npx playwright test            # e2e (spins isolated servers)
```

E2E specs in `frontend/e2e/` cover landing/auth UI, the full applicant
journey (register → upload → analyze → builder → PDF → delete) and auth
isolation. Evaluation details: `backend/eval/README.md` and
`docs/model-and-artifact-management.md`.

## Deployment

- **Backend → Render** (`render.yaml`): `uvicorn main:app`, `/health`
  check, `RUN_MIGRATIONS_ON_START=true` on a single instance.
- **Frontend → Vercel** (`vercel.json`): builds `frontend/dist`, SPA
  rewrites; set `VITE_API_BASE_URL` at build time.
- Full checklist, env table and smoke tests:
  [`docs/deployment.md`](docs/deployment.md).

## Security & privacy

- JWT auth on all workspace routes; per-user resource isolation (404 on
  cross-user access); PBKDF2 password hashing.
- Mandatory ClamAV INSTREAM scanning — uploads fail closed (503) when the
  scanner is unreachable in production.
- Upload validation: extension/MIME/magic bytes, size caps, request-size
  cap, JD length cap.
- Rate limiting (slowapi; Redis backend for multi-instance).
- Private object storage, opaque keys, authenticated downloads only — no
  public resume URLs.
- Original uploads immutable; generated documents are versioned rows.
- Account deletion removes all user rows and storage objects; orphaned
  storage objects are GC-swept (`GC_SWEEP_INTERVAL_SECONDS`).
- Sanitized `audit_events`; security headers; CORS explicit origins.

## Current limitations

- **No neural embeddings** — TF-IDF cosine captures vocabulary overlap,
  not deep semantics; scores saturate. Treat as a screening aid.
- **Eval set is small/synthetic** — proves regression-freedom, not
  production accuracy on diverse real resumes.
- **Text-layer PDFs/DOCX only** — scanned PDFs without a text layer and
  non-English resumes degrade extraction (confidence score reflects this).
- **Missing evidence ≠ missing skill** — analysis reports what the resume
  shows; it cannot prove an applicant lacks a requirement.
- **In-memory rate limits** — reset on restart, per-instance unless
  `RATE_LIMIT_STORAGE_URI` is set.
- **Free-tier Render sleeps** — cold starts ~30-60s.

## Contributing

1. Fork and branch (`git checkout -b feature/…`).
2. Keep changes scoped; run `pytest`, `npm run lint`, `npm run build`
   and `npx playwright test` before submitting.
3. Do not weaken security defaults (`CLAMAV_REQUIRED`, upload validation,
   CORS, JWT requirements) to make tests pass.
4. Do not commit secrets, user uploads, generated PDFs, local DBs or
   runtime artifacts — see `.gitignore`.
5. Database changes require an Alembic migration; do not rely on
   `create_all` for schema changes.
6. Open a PR describing the change, verification performed and any
   scoring/auth implications.

## License

MIT — see repository for details.
