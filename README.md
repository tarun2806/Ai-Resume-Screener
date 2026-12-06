# AI ScreenX

**AI ScreenX** is an open-source AI resume screening and job-description
matching platform with a public, no-signup screening tool, a read-only
recruiter screening preview using sample data, and an authenticated
multi-tenant workspace. Every match score is explainable:
scores decompose into inspectable weighted components backed by evidence
extracted from the actual documents.

> Matching scores are **screening estimates for human review** — not hiring
> decisions and not predictions of job performance.

---

## Features

### Public product surface (no account required)

- **Anonymous resume screening** — upload a PDF/DOCX resume (≤ 5 MB), paste a
  job description, get an instant weighted match score with skill breakdown,
  evidence snippets, experience/education comparison, and improvement tips.
- **Isolated anonymous sessions** — opaque bearer tokens (`X-Anon-Session`),
  SHA-256-hashed server-side, 30-day expiry, per-session data isolation,
  instant revocation and one-click deletion of all session data.
- **Optional consent-based learning** — visitors can separately consent to
  contribute *de-identified* match features (never resume text, names, emails,
  or filenames) for `resume_parsing` and `job_matching` purposes. Declining
  has zero effect on results; withdrawal removes contributions from future
  datasets.
- **Recruiter screening preview** — sample job descriptions and
  AI-screened candidates scored live by the real engine. GET-only by
  construction; no write routes.
- **Automatic retention** — a worker sweeps expired/revoked anonymous sessions
  (DB rows + stored files) on an interval; admins can trigger a manual purge.

### Authenticated workspace (recruiter / candidate / admin)

- JWT auth (PBKDF2 password hashing), role-based access, multi-tenant
  organizations with membership checks.
- Recruiter dashboard: job creation, resume upload (sync + async queue),
  ranked candidate lists, comparison view, score-breakdown drill-down,
  analytics, CSV export, audit events.
- Candidate portal: profile, job browsing, applications.
- Async processing queue with worker heartbeats, structured JSON logging,
  audit log, `/health` + `/metrics` endpoints.

---

## Architecture

```
React 19 + TS + Vite + Tailwind ──► FastAPI ──► PostgreSQL (prod) / SQLite (dev)
        │                            │
        │                            ├─ S3-compatible object storage (private bucket)
        │                            ├─ clamd INSTREAM malware scanning (optional/required)
        │                            └─ embedded or standalone processing worker
        └─ Nginx (docker) / Vercel (static) — /api reverse proxy or absolute API URL
```

- **Backend**: `backend/` — FastAPI, SQLAlchemy 2, Alembic migrations,
  scikit-learn (TF-IDF), python-docx, PyMuPDF, slowapi rate limiting,
  boto3 (S3), stdlib-socket clamd client.
- **Frontend**: `frontend/` — React 19, TypeScript, Vite, Tailwind CSS,
  lucide icons, axios, recharts, framer-motion.
- **Deployment**: `render.yaml` (backend blueprint), `vercel.json` (frontend
  SPA + rewrites), `docker-compose.yml` (full local production-like stack:
  Postgres + s3mock + ClamAV + api + worker + frontend), `Dockerfile`s.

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
in every result and learning-contribution record for provenance. Rollback =
revert the constants.

> Note: the legacy SBERT/faiss modules (`matching_engine.py`,
> `vector_store.py`) were removed — they were never imported and their
> dependencies (sentence-transformers, faiss) are not installed. The
> production path is the deterministic TF-IDF pipeline described above.
> `eval/run_evaluation.py` remains as an optional benchmark comparing
> semantic-similarity strategies (`--tfidf-only` runs without SBERT).

---

## Privacy, retention & consent

- Anonymous sessions: 30-day TTL, token hashed at rest, revocation deletes
  all session data (DB rows + storage objects).
- Retention sweeper runs inside the worker loop (interval
  `ANON_SWEEP_INTERVAL_SECONDS`, default 300s); admin endpoint
  `POST /api/v1/ats/admin/maintenance/purge-anonymous` for manual/cron use.
- Learning contributions store **only de-identified features** — detected
  skills, experience years, score components, booleans like `has_email`.
  No raw resume text, names, emails, or filenames. Latest consent per
  purpose wins; decline-after-grant revokes; withdrawal quarantines
  contributions (`status=withdrawn`) and excludes them from dataset export.
- Recruiter uploads can never become learning data — consent exists only on
  the anonymous-session API.
- Deleting a record removes it from future datasets; it cannot retroactively
  reverse influence on any model already trained on prior exports.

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

Includes Postgres 16, s3mock (S3 API), ClamAV, migrations, API, worker,
frontend. `CLAMAV_REQUIRED=true` in compose — uploads fail closed if clamd
is down.

---

## Deployment

- **Backend → Render**: see `render.yaml` blueprint (Python runtime,
  `uvicorn main:app`, health check `/health`, `RUN_MIGRATIONS_ON_START=true`
  for single instance). Required env: `DATABASE_URL` (Postgres/Neon),
  `JWT_SECRET` (≥32 chars), `ALLOWED_ORIGINS` (exact frontend origin),
  `STORAGE_BACKEND=s3` + bucket credentials, optionally `CLAMAV_HOST`.
- **Frontend → Vercel**: `vercel.json` builds `frontend/` and rewrites all
  routes to `index.html` (SPA). Set `VITE_API_BASE_URL` to the absolute
  backend URL at build time. The built bundle must not contain `localhost`
  URLs — verified.
- **Uploads decision**: `UPLOADS_ENABLED=true` exposes the public screening
  feature. Only enable with a reachable clamd (`CLAMAV_REQUIRED=true`) or
  accept unscanned uploads — see `render.yaml` notes.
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
- [ ] `WORKER_ENABLED=true` on exactly one service (or a dedicated
      `python -m app.worker` process); retention sweeps also run
      opportunistically on session creation when no worker is active.
- [ ] `GET /health` → `{"status":"ok"}` with `database: ok`.
- [ ] Anonymous screening E2E on the live URL: upload → score → delete →
      404; cross-session isolation; preview read-only; consent decline/grant/
      withdraw.
- [ ] `pip-audit` CI green on the locked dependencies.

### Data retention vs. provider backups (honest note)

The application's 30-day anonymous retention deletes DB rows and storage
objects on schedule. **Provider-level backups are separate**: Postgres
snapshots/WAL archives and S3 versioning may retain deleted data for the
provider's backup window (e.g. Render/Neon daily backups, S3 versioned
deletes). Configure backup retention to match your privacy policy —
the app-level 30-day guarantee does not shorten provider backup windows.
For S3, enable a lifecycle rule expiring noncurrent versions and delete
markers so "deleted" resumes actually disappear.

---

## API overview

| Surface | Auth | Notes |
|---|---|---|
| `POST /api/v1/public/sessions` | — | create anonymous session (rate-limited) |
| `POST /api/v1/public/screenings` | anon token | multipart resume + JD → score |
| `GET/DELETE /api/v1/public/screenings[/{id}]` | anon token | own session only (404 cross-session) |
| `POST /api/v1/public/sessions/revoke` | anon token | delete all session data |
| `GET/POST /api/v1/public/consents`, `GET/DELETE /api/v1/public/contributions` | anon token | learning consent lifecycle |
| `GET /api/v1/public/demo/*` | — | read-only sample screening data (GET only) |
| `POST /api/v1/auth/register|login`, `GET /auth/me` | —/JWT | accounts |
| `/api/v1/ats/*` | JWT + roles | jobs, candidates, uploads, analytics, export |
| `/api/v1/ats/admin/*` | admin JWT | users, orgs, learning dataset, maintenance |
| `/api/v1/orgs/*` | JWT + membership | multi-tenant org management |
| `/health` | — | liveness + deep health (DB check) |
| `/api/v1/ats/admin/metrics` | admin JWT | operational metrics (pool, queue, storage) |

Interactive docs: `/docs` (disabled in production).

---

## Security posture

- Rate limits on all public endpoints (configurable:
  `RATE_LIMIT_PUBLIC_READ/WRITE`, `RATE_LIMIT_DEMO`); per-session caps.
- Request size cap (`MAX_REQUEST_BYTES`, default 10 MB → 413), JD length cap
  (`MAX_JD_CHARS`, default 50k), upload type/size/magic-byte validation.
- Malware scanning via clamd INSTREAM; `CLAMAV_REQUIRED=true` fails closed.
- Security headers: nosniff, DENY frame, Referrer-Policy, `no-store` on
  `/api/`, HSTS in production.
- CORS: explicit origins only, no credentials, no wildcards in production
  (startup validation fails closed).
- JWT: ≥32-char secret required in production; docs disabled in prod.
- No raw SQL — SQLAlchemy ORM throughout; storage keys are opaque
  server-generated; resume filenames sanitized for Content-Disposition.
- Dependency floors pinned for known-vulnerable packages; CI installs
  `requirements*.lock` (fully pinned, Python 3.12) and runs `pip-audit`
  on every push — see "Local setup" for regenerating locks.

---

## Testing

```bash
cd backend && pytest tests -q          # 219 tests
cd frontend && npm run lint && npm run build
cd frontend && npx playwright test     # 17 e2e (needs backend :8000 + vite :5173)
cd backend && python -m eval.run_eval  # matching/parsing benchmark report
```

E2E specs live in `frontend/e2e/`; they cover the public landing, visitor
journey scenarios (isolation, deletion, preview restrictions, consent), and
authenticated recruiter/org workflows. Authenticated e2e injects JWTs via
`localStorage` because the public UI intentionally exposes no login.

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
- **No automatic hiring decisions** — verdicts are labels for human review.
- **In-memory rate-limit storage** — limits reset on restart and don't share
  across instances; use `RATE_LIMIT_STORAGE_URI` (Redis) when scaling.
- **Consent dataset is export-only** — no model is trained on contributions
  yet; withdrawal can't reverse influence on already-trained models.
- **Free-tier Render sleeps** — cold starts ~30-60s; retention sweep only
  runs while awake (use the admin purge endpoint via cron for guarantees).
- **Auth UI not publicly exposed** — accounts are created via API; a sign-in
  surface can be re-added deliberately if self-service recruiter signup is
  wanted.

## License

MIT — see repository for details.
