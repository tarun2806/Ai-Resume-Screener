# AI ScreenX

**AI ScreenX** is an AI-powered resume analysis, job-description matching and
resume improvement platform. Upload your resume, compare it against a target
job description, understand your weaknesses, improve your content in a live
editor, preview the result and download a professionally formatted PDF.

> Match scores are **screening estimates to guide your own review** — not
> hiring decisions and not predictions of job performance.

---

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
  undo and restore-original.
- **PDF generation** — multiple professional templates, preview before
  download, ATS-friendly output with working hyperlinks.
- **Authenticated workspace** — JWT accounts (applicant role), private
  resume library, analysis history, generated document versions, career
  profile and full account deletion.

---

## Architecture

```
React 19 + TS + Vite + Tailwind ──► FastAPI ──► PostgreSQL (prod) / SQLite (dev)
        │                            │
        │                            ├─ S3-compatible object storage (private bucket)
        │                            └─ clamd INSTREAM malware scanning (optional/required)
        └─ Nginx (docker) / Vercel (static) — /api reverse proxy or absolute API URL
```

- **Backend**: `backend/` — FastAPI, SQLAlchemy 2, Alembic migrations,
  scikit-learn (TF-IDF), python-docx, PyMuPDF, slowapi rate limiting,
  boto3 (S3), stdlib-socket clamd client.
- **Frontend**: `frontend/` — React 19, TypeScript, Vite, Tailwind CSS,
  lucide icons, axios.
- **Deployment**: `render.yaml` (backend blueprint), `vercel.json` (frontend
  SPA + rewrites), `docker-compose.yml` (full local production-like stack:
  Postgres + s3mock + ClamAV + api + frontend), `Dockerfile`s.

---

## How matching works (verified, not assumed)

There are **no neural embeddings in the production path**. The pipeline is
deterministic:

1. **Parsing** (`app/services/resume_parser.py`): rule-based section
   splitting; contact extraction (incl. international phone formats);
   degree detection incl. abbreviations (B.S./M.S./B.A./M.A.); experience
   estimated by merging date-range intervals (abutting roles counted once,
   career gaps excluded).
2. **Skill vocabulary** (`app/ml/skill_vocabulary.py`): ~150 canonical skills
   with alias normalization; dedicated canonicals win over generic alias
   claims (fixed alias-shadowing defect).
3. **Ontology** (`app/ml/ontology.py`, `skill_taxonomy.py`): related-skill
   expansion with explicit vs inferred weights — partial credit for adjacent
   expertise.
4. **JD analysis** (`app/ml/nlp_processor.py`): required vs preferred skills,
   min-years regex, degree requirements.
5. **Scoring** (`app/services/semantic_matcher.py`): TF-IDF (1–2 gram,
   English stopwords) cosine via scikit-learn on full resume/JD text, plus
   canonical skill overlap, ontology-related partial credit, experience fit,
   education fit via a degree-level hierarchy (bachelor < master < phd;
   master's satisfies bachelor's, not vice versa).

**Versioned scoring** (`scoring-v2`, `app/config.py`):

| Component | Weight |
|---|---|
| Skill overlap | 0.45 |
| Semantic similarity (TF-IDF) | 0.15 |
| Experience fit | 0.20 |
| Education fit | 0.15 |
| Preferred skills | 0.05 |

`SCORING_WEIGHTS` env JSON can override weights; `SCORING_VERSION` is emitted
in every result for provenance. Rollback = revert the constants.

> Note: the legacy SBERT/faiss modules (`matching_engine.py`,
> `vector_store.py`) were removed — they were never imported and their
> dependencies (sentence-transformers, faiss) are not installed. The
> production path is the deterministic TF-IDF pipeline described above.
> `eval/run_evaluation.py` remains as an optional benchmark comparing
> semantic-similarity strategies (`--tfidf-only` runs without SBERT).

---

## Privacy & retention

- **Account data is private**: every resume, analysis and generated document
  is scoped to its owner; cross-user access returns 404.
- **Originals are immutable**: uploaded resume bytes are never modified;
  every edit/export creates a new `UserResumeDocument` row.
- **Account deletion** (`DELETE /api/v1/applicant/account`) removes the user
  and all associated rows and storage objects.
- **Orphaned-object GC**: storage objects with no DB reference (crash
  leftovers, failed deletes — including files orphaned by removed
  features) are swept opportunistically on resume uploads, interval-guarded
  by `GC_SWEEP_INTERVAL_SECONDS`; objects younger than 24h are never
  eligible.
- Deleting a record removes it from storage and the database; provider-level
  backups are separate — see "Data retention vs. provider backups" below.

---

## Evaluation

`backend/eval/` contains a documented synthetic ground-truth dataset
(resumes + JDs + labels, zero real personal data) and `run_eval.py`, which
reports parser field accuracy, skill P/R/F1, matching P@K/R@K/NDCG@K,
fairness probes (name/contact/demographic-text deltas), and determinism —
output to `eval/reports/*.json`. See `backend/eval/README.md`.

---

## Local setup

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in values
alembic upgrade head
uvicorn main:app --reload --port 8000
```

For reproducible installs (what CI and Docker use), install the pinned
lockfiles instead — they resolve every transitive dependency for
Python 3.12:

```bash
pip install -r requirements-dev.lock   # runtime + test deps
# production-equivalent: pip install -r requirements.lock
```

`requirements.txt` / `requirements-dev.txt` hold minimum-version floors;
the `*.lock` files are generated from them. To update dependencies, edit
the floors, then regenerate:

```bash
uv pip compile requirements.txt      --python-version 3.12 -o requirements.lock
uv pip compile requirements-dev.txt  --python-version 3.12 -o requirements-dev.lock
```

CI runs `pip-audit` against both lockfiles on every push and fails on any
known vulnerability.

### Frontend

```bash
cd frontend
npm install
VITE_API_BASE_URL=http://localhost:8000/api/v1 npm run dev   # port 5173
```

### Full production-like stack (Docker)

```bash
cp .env.example .env   # root file for compose: POSTGRES_PASSWORD, JWT_SECRET, ...
docker compose up -d --build
# frontend → http://localhost:8090 (nginx proxies /api → api:8000)
```

Includes Postgres 16, s3mock (S3 API), ClamAV, migrations, API, frontend.
`CLAMAV_REQUIRED=true` in compose — uploads fail closed if clamd is down.

---

## Deployment

- **Backend → Render**: see `render.yaml` blueprint (Python runtime,
  `uvicorn main:app`, health check `/health`, `RUN_MIGRATIONS_ON_START=true`
  for single instance). Required env: `DATABASE_URL` (Postgres/Neon),
  `JWT_SECRET` (≥32 chars), `ALLOWED_ORIGINS` (exact frontend origin),
  `STORAGE_BACKEND=s3` + bucket credentials, `CLAMAV_HOST`/`CLAMAV_PORT`.
- **Frontend → Vercel**: `vercel.json` builds `frontend/` and rewrites all
  routes to `index.html` (SPA). Set `VITE_API_BASE_URL` to the absolute
  backend URL at build time. The built bundle must not contain `localhost`
  URLs — verified.
- **Uploads decision**: `UPLOADS_ENABLED=true` exposes resume uploads.
  Only enable with a reachable clamd (`CLAMAV_REQUIRED=true`) or accept
  unscanned uploads — see `render.yaml` notes.
- **Rate limiting at scale**: single-instance deployments can leave
  `RATE_LIMIT_STORAGE_URI` empty (per-process memory). For multiple API
  replicas, set `RATE_LIMIT_STORAGE_URI=redis://<host>:6379/0` — counters
  are then shared. If Redis is unreachable the limiter degrades to
  per-process limits (still enforced, logged) until it recovers.

### Production release checklist

Verify each item against the *deployed* environment before enabling
`UPLOADS_ENABLED=true`:

- [ ] `DATABASE_URL` → managed Postgres; `alembic upgrade head` applied;
      provider backups enabled (see retention note below).
- [ ] `JWT_SECRET` ≥32 chars, `ALLOWED_ORIGINS` = exact frontend origin.
- [ ] Object storage bucket is **private** (no public ACL/policy),
      encryption enabled, credentials scoped to the bucket.
- [ ] `CLAMAV_HOST`/`CLAMAV_PORT` reachable; `CLAMAV_REQUIRED=true`.
- [ ] `RATE_LIMIT_STORAGE_URI` set when running >1 API replica.
- [ ] `GET /health` → `{"status":"ok"}` with `database: ok`.
- [ ] Applicant E2E on the live URL: register → upload → analyze → edit →
      PDF → download → delete; cross-user isolation; account deletion.
- [ ] `pip-audit` CI green on the locked dependencies.

### Data retention vs. provider backups (honest note)

The application's retention deletes DB rows and storage objects on account
deletion and via the orphaned-object sweep. **Provider-level backups are
separate**: Postgres snapshots/WAL archives and S3 versioning may retain
deleted data for the provider's backup window (e.g. Render/Neon daily
backups, S3 versioned deletes). Configure backup retention to match your
privacy policy — the app-level deletion does not shorten provider backup
windows. For S3, enable a lifecycle rule expiring noncurrent versions and
delete markers so "deleted" resumes actually disappear.

---

## API overview

| Surface | Auth | Notes |
|---|---|---|
| `POST /api/v1/auth/register`, `POST /auth/login`, `GET /auth/me` | —/JWT | applicant accounts (role forced to `applicant`) |
| `GET/PUT /api/v1/profile` | JWT | career profile |
| `POST /api/v1/applicant/resumes`, `GET /resumes[/{id}]`, `PATCH/DELETE /resumes/{id}`, `GET /resumes/{id}/download` | JWT | private resume library |
| `POST /api/v1/applicant/analyses`, `GET /analyses[/{id}]`, `DELETE /analyses/{id}` | JWT | JD-vs-resume analyses (scoring-v2 snapshots) |
| `POST /api/v1/applicant/resume/parse`, `POST /resume/suggestions` | JWT | structured parse + improvement suggestions |
| `POST/GET /api/v1/applicant/documents`, `GET /documents/{id}[/download]`, `DELETE /documents/{id}` | JWT | generated/edited resume versions + PDFs |
| `DELETE /api/v1/applicant/account` | JWT | delete account and all data |
| `/health` | — | liveness + deep health (DB check) |

Interactive docs: `/docs` (disabled in production).

---

## Security posture

- Rate limits on upload/analysis endpoints (configurable:
  `RATE_LIMIT_PUBLIC_READ/WRITE`).
- Request size cap (`MAX_REQUEST_BYTES`, default 10 MB → 413), JD length cap
  (`MAX_JD_CHARS`, default 50k), upload type/size/magic-byte validation.
- Malware scanning via clamd INSTREAM; `CLAMAV_REQUIRED=true` fails closed.
  Uploads are never enabled without scanning in production.
- Security headers: nosniff, DENY frame, Referrer-Policy, `no-store` on
  `/api/`, HSTS in production.
- CORS: explicit origins only, no credentials, no wildcards in production
  (startup validation fails closed).
- JWT: ≥32-char secret required in production; password hashing PBKDF2;
  docs disabled in prod.
- No raw SQL — SQLAlchemy ORM throughout; storage keys are opaque
  server-generated; resume filenames sanitized for Content-Disposition.
- Dependency floors pinned for known-vulnerable packages; CI installs
  `requirements*.lock` (fully pinned, Python 3.12) and runs `pip-audit`
  on every push — see "Local setup" for regenerating locks.

---

## Database notes

The schema contains only the applicant product's tables: `users`,
`user_profiles`, `user_resumes`, `user_analyses`,
`user_resume_documents`, `auth_tokens`, `audit_events`. Tables from the
earlier recruitment/anonymous iterations were dropped by migration
`d4e5f6a7b8c9` — that migration is destructive and irreversible; deploy it
only after confirming no historical data must be retained (take a backup
first).

---

## Testing

```bash
cd backend && pytest tests -q          # backend suite
cd frontend && npm run lint && npm run build
cd frontend && npx playwright test     # e2e (needs backend :8000 + vite :5173)
cd backend && python -m eval.run_eval  # matching/parsing benchmark report
```

E2E specs live in `frontend/e2e/`; they cover the landing page, auth,
the full applicant journey (register → upload → analyze → builder → PDF →
delete) and auth isolation.

---

## Limitations (honest list)

- **No neural embeddings** — semantic matching is TF-IDF cosine; it captures
  vocabulary overlap, not deep semantics. Scores saturate; treat as a
  screening aid.
- **Eval set is small/synthetic** — metrics prove regression-freedom, not
  production accuracy on diverse real resumes.
- **Matching is deterministic text analysis** — unusual formatting, scanned
  PDFs without text layer, or non-English resumes degrade extraction
  (confidence score reflects this).
- **Missing evidence ≠ missing skill** — analysis reports what the resume
  shows; it cannot prove an applicant lacks a requirement.
- **In-memory rate-limit storage** — limits reset on restart and don't share
  across instances; use `RATE_LIMIT_STORAGE_URI` (Redis) when scaling.
- **Free-tier Render sleeps** — cold starts ~30-60s.

## License

MIT — see repository for details.
