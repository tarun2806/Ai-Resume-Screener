# Deployment

Live app: **https://ai-resume-screener-a8br.vercel.app/** (frontend on
Vercel; backend API deployed separately — see `render.yaml`).

## Frontend — Vercel

`vercel.json` at the repo root builds `frontend/` (`npm install` →
`npm run build` → `frontend/dist`) and rewrites all routes to
`index.html` for SPA navigation.

**Required build env:**

| Variable | Value | Notes |
|---|---|---|
| `VITE_API_BASE_URL` | `https://<api-host>/api/v1` (or `/api/v1` behind a same-origin proxy) | **Mandatory** — `vite.config.ts` fails the build without it. Must not be `localhost`. |

The frontend has no other runtime configuration; the JWT lives in
`sessionStorage` and is sent as `Authorization: Bearer`.

## Backend — Render

`render.yaml` defines a single Python web service (`ai-screenx-api`):
`uvicorn main:app`, health check `/health`, `RUN_MIGRATIONS_ON_START=true`
(single instance only — it runs `alembic upgrade head` at boot).

**Environment variables** (all documented in `backend/.env.example`;
secrets are `sync:false` in the blueprint):

| Variable | Required | Purpose |
|---|---|---|
| `ENVIRONMENT` | yes (`production`) | Enables production validation (JWT/CORS/DB checks) |
| `DATABASE_URL` | yes | PostgreSQL DSN, e.g. `postgresql+psycopg://…` (Neon etc.) |
| `JWT_SECRET` | yes | Random ≥32 chars — `python3 -c "import secrets;print(secrets.token_hex(32))"` |
| `ALLOWED_ORIGINS` | yes | Exact frontend origin(s), comma-separated — **no wildcards** |
| `RUN_MIGRATIONS_ON_START` | single-instance only | Applies `alembic upgrade head` at boot |
| `STORAGE_BACKEND` | prod: `s3` | `local` is dev-only |
| `S3_BUCKET`, `S3_ENDPOINT_URL`, `AWS_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | with `s3` | Private bucket credentials |
| `CLAMAV_HOST`, `CLAMAV_PORT` | with uploads | Private clamd endpoint (Render has no managed ClamAV — run a private `clamav/clamav` service in the same region) |
| `CLAMAV_REQUIRED` | **must be `true` in prod** | Fail closed: uploads get 503 when the scanner is unreachable |
| `CLAMAV_TIMEOUT_SECONDS` | optional | Default 15 |
| `UPLOADS_ENABLED` | optional | `false` disables all upload endpoints |
| `RATE_LIMIT_STORAGE_URI` | multi-instance only | `redis://…` for shared rate-limit counters |
| `MAX_UPLOAD_MB`, `MAX_REQUEST_BYTES`, `MAX_JD_CHARS`, `PARSER_*`, `MAX_EXTRACTED_CHARS`, `MAX_ZIP_*` | optional | Guardrail tuning (defaults in `app/config.py`) |
| `GC_SWEEP_INTERVAL_SECONDS` | optional | Orphaned-object sweep interval (default 300) |
| `RATE_LIMIT_PUBLIC_READ/WRITE` | optional | slowapi limit strings |
| `RATE_LIMIT_ENABLED` | tests only | `false` in TestClient suites |

**Never commit real values** — `.env` is gitignored; keep
`backend/.env.example` updated instead.

## Database

Managed PostgreSQL (e.g. Neon). Apply schema with `alembic upgrade head`
(migrations live in `backend/alembic/versions/`). `init_db()` also runs
`create_all` at startup for dev convenience, but Alembic is the source of
truth — do not rely on `create_all` for production schema changes.

## Private storage

Production uses any S3-compatible bucket via `STORAGE_BACKEND=s3`.
Requirements: private bucket (no public ACL/policy), encryption at rest,
credentials scoped to the bucket. All resume originals and generated PDFs
live there under opaque `user/{id}/…` keys; downloads are authenticated
endpoints only.

## Malware scanning

Uploads are **never** parsed unscanned when `CLAMAV_REQUIRED=true` —
scanner unreachable ⇒ HTTP 503. Verify on the live deploy: an EICAR test
file must be rejected before enabling `UPLOADS_ENABLED=true` publicly.

## Health checks & smoke test

- `GET /health` → `{"status":"ok","checks":{"api":"ok","database":"ok"}}`
- `GET /api/v1/config` → `{uploads_enabled, demo_mode}` (public, no auth)
- Smoke flow: register → upload resume → create analysis → render
  document → download PDF → delete account.

## Local production-like stack

```bash
cp .env.example .env   # or use root env for compose
docker compose up -d --build
# frontend → http://localhost:8090 (nginx proxies /api → api:8000)
```

Includes Postgres 16, s3mock (S3 API), ClamAV, migrations, API, frontend.
`CLAMAV_REQUIRED=true` in compose — uploads fail closed if clamd is down.
