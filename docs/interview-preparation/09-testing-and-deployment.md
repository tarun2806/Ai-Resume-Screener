# 09 — Testing & Deployment

## Backend tests — `backend/tests/` (157 passed, 1 skipped — verified run)

| File | Tests | What it verifies |
|---|---|---|
| `test_upload_security.py` | 22 | EICAR malware reject, oversize, bad ext/MIME, scanner-down 503, GC sweep, storage key safety |
| `test_pipeline.py` | 18 | Parser → matcher → analysis end-to-end; skill/experience/education extraction; scoring-v2 consistency |
| `test_evaluation.py` | 16 | Eval-metric helpers, matcher ranking behavior |
| `test_hardening_b.py` | 15 | Rate limits, request-size cap, security headers, error paths |
| `test_phase9_security.py` | 13 | Auth required on all workspace routes, removed HR routes → 404, CORS, prod validation |
| `test_applicant.py` | 10 | Full applicant journey: register→upload→analyze→suggestions→preview→documents→delete; suggestion taxonomy fields |
| `test_profile.py` | 8 | Profile CRUD + import-from-resume |
| `test_resume_document.py` | 8 | Text→ResumeDocument parsing (entries, dates, links, certs) |
| `test_resume_improver.py` | 8 | Suggestion kinds, truthfulness (no invented facts), categories/severity |
| `test_auth_tokens.py` | 4 | Reset/verify token hash, expiry, single-use |
| `test_hardening_c.py` | 6 | Audit sanitization, logging, misc hardening |
| `test_storage.py` | 5 | LocalStorage/S3Storage key validation, save/get/delete, retry |
| `test_resume_pdf.py` | 5 | HTML render per template, PDF bytes, link annotations, multi-page |
| `test_scanner.py` | 4 | clamd protocol, MalwareDetected, ScannerUnavailable |

Fixtures: `conftest.py` — in-memory/file SQLite, dependency overrides,
`RATE_LIMIT_ENABLED=false`. `eval/` is a separate benchmark, not pytest.

## Frontend E2E — `frontend/e2e/` (11 passed — verified run)

`playwright.config.ts` spins **dedicated** servers: API on :8001
(`uvicorn`, throwaway `/tmp/aiscreenx-e2e.db` + storage) and vite on :5174
— isolated from dev. Specs:

- `landing.spec.ts` — landing/auth UI
- `auth.spec.ts` — register/login flows
- `applicant.spec.ts` — full journey: register → upload (docx fixtures in
  `e2e/fixtures/`) → analyze → builder → PDF → account delete; auth
  isolation; asserts removed `/public/*` routes 404
- `builder.spec.ts` — editor flow

## Evaluation harness — `backend/eval/`

`run_eval.py` (`cd backend && python -m eval.run_eval`): parser field
accuracy (skills P/R/F1, education marker recall, experience ±1yr),
matching P@K/R@K/NDCG@K, **fairness probe** (score deltas under
name/contact/protected-attribute-text swaps), **determinism check**.
Reports committed under `eval/reports/`. `run_evaluation.py` = optional
SBERT-vs-TF-IDF benchmark (deps not installed).

## CI — `.github/workflows/ci.yml`

Backend: pytest + coverage, `pip-audit` against `requirements*.lock`
(fails on any vuln). Frontend: `npm run lint`, `tsc -b && vite build`.
E2E: Playwright on isolated ports. `npm audit` verified 0 vulnerabilities
after dep bumps (recommend adding `npm audit --audit-level=high` to CI —
currently not present).

## Deployment

- **Render** (`render.yaml`): `uvicorn main:app`, `/health` check,
  `RUN_MIGRATIONS_ON_START=true` single instance; env secrets `sync:false`.
- **Vercel** (`vercel.json`): `cd frontend && npm install && npm run build`
  → `frontend/dist`, SPA rewrites; requires `VITE_API_BASE_URL`.
- **Docker Compose**: Postgres 16 + s3mock + ClamAV + migrate + api +
  frontend(nginx). `docker compose config` validated; all 3 images build.
- **Health**: `GET /health` → `{status, checks:{api,database}}`;
  `GET /api/v1/config` → `{uploads_enabled}` public.

## Verified results (this session)

- Backend pytest: **157 passed, 1 skipped**
- Playwright: **11/11 passed**
- Frontend lint: clean; production build: pass (~362 kB bundle)
- Alembic fresh-DB upgrade to head: clean; old-schema-with-data upgrade:
  dormant tables dropped, audit rows preserved
- `pip-audit`/CI: lockfiles pinned; `npm audit`: 0 vulnerabilities
