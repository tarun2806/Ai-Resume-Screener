# 03 — System Architecture

## Verified architecture

```mermaid
flowchart LR
    subgraph Browser
        UI["React 19 SPA<br/>Vite + TS + Tailwind<br/>src/pages/*, src/components/*"]
    end
    subgraph Edge
        Vercel["Vercel<br/>vercel.json: build frontend/dist,<br/>SPA rewrites"]
        Nginx["nginx (docker)<br/>frontend/nginx.conf<br/>/api → api:8000"]
        Render["Render<br/>render.yaml: uvicorn main:app"]
    end
    subgraph API["FastAPI backend (backend/)"]
        MW["Middleware: request size,<br/>security headers, CORS,<br/>request_context, metrics"]
        RAuth["api/auth.py<br/>register·login·reset·verify"]
        RProf["api/profile.py"]
        RApp["api/applicant.py<br/>resumes·analyses·documents·account"]
        Svc["services/: parser, document,<br/>improver, pdf, matcher,<br/>storage, scanner, retention"]
        ML["ml/: skill_vocabulary,<br/>skill_taxonomy, ontology"]
    end
    subgraph Data
        DB[("PostgreSQL (prod)<br/>SQLite (dev/test)<br/>7 tables, Alembic")]
        Obj[("Private object storage<br/>S3 (prod) / backend/data/resumes (dev)")]
        AV["clamd INSTREAM<br/>scanner.py"]
    end
    UI -->|"JWT Bearer /api/v1/*"| Vercel
    UI -.->|"docker: nginx proxy"| Nginx
    Vercel & Nginx & Render --> MW
    MW --> RAuth & RProf & RApp
    RApp --> Svc --> ML
    RAuth & RProf & RApp --> DB
    Svc --> Obj
    Svc --> AV
    Svc -->|"PyMuPDF Story"| PDFQ["resume_pdf.py<br/>HTML → PDF bytes"]
    PDFQ --> Obj
```

## Layer-by-layer

### Frontend (`frontend/src/`)

- **What**: SPA — `App.tsx` routes landing → auth → workspace pages
  (`pages/`: Dashboard, Analysis, Resumes, Editor, Documents, Profile,
  Settings). `lib/api.ts` is the single typed Axios client + `tokenStore`
  (JWT in `sessionStorage`).
- **Why React+TS+Vite**: component model fits document-editor UI; Vite for
  fast dev/build; TS for API type safety shared with backend payload shapes.
- **Alternatives**: Next.js (SSR unnecessary for an authenticated app behind
  JWT), Vue/Svelte (valid, smaller ecosystem for this team's context).

### API layer (`backend/app/api/`)

- **What**: three routers — `auth.py` (9 endpoints), `profile.py` (3),
  `applicant.py` (18). All workspace routes depend on `get_current_user`.
- **Why FastAPI**: async support (upload parsing offloaded via
  `asyncio.to_thread`/`parser_guard`), automatic OpenAPI docs, pydantic
  validation, dependency injection for auth.
- **Alternatives**: Flask (sync-first, would need more ceremony for async
  file handling), Django (heavier, ORM-first; FastAPI+SQLAlchemy is leaner
  for an API-only service).

### Services (`backend/app/services/`)

Pure-ish business logic, no HTTP: `resume_parser` (text→structure),
`resume_document` (text→ResumeDocument JSON), `nlp_processor` (JD feature
extraction helpers), `analysis` (orchestrates scoring),
`semantic_matcher` (TF-IDF + weighted score), `resume_improver`
(suggestions), `resume_pdf` (HTML+PDF render), `storage`/`storage_gc`
(object I/O + orphan sweep), `scanner` (clamd), `retention` (GC interval),
`audit` (event log), `career_assistant` (summary drafting used by
`analysis.py:6-12`).

### ML/scoring (`backend/app/ml/` + `services/semantic_matcher.py`)

Deterministic: `skill_vocabulary.py` (~150 canonicals + aliases,
`canonical_skill()`/`find_skills_in_text()`), `skill_taxonomy.py` +
`ontology.py` + `skill_ontology.json` (related-skill graph,
`expand_skills_semantically()`), `semantic_matcher.py` (`_text_cosine`
TF-IDF, `_degree_level`, `SemanticMatcher`). `evaluator.py` is eval-only
metrics (P@K/R@K/NDCG@K).

### Data layer (`backend/app/db.py`)

SQLAlchemy 2 declarative models; `DATABASE_URL` env selects dialect —
SQLite for dev/tests (`ai_screenx.db`, in-memory for pytest via
`tests/conftest.py`), PostgreSQL+psycopg in prod. Alembic migrations in
`backend/alembic/versions/` are the schema source of truth (11 revisions,
head `d4e5f6a7b8c9`).

### Storage (`backend/app/services/storage.py`)

`StorageBackend` interface → `LocalStorage` (`STORAGE_DIR`, default
`backend/data/resumes`) or `S3Storage` (boto3, any S3-compatible endpoint).
`get_storage()` picks via `STORAGE_BACKEND`. Keys validated by
`validate_key()` (opaque `user/{id}/…`, `generate_key()`).
`delete_with_retry()` for resilient deletes.

### PDF (`backend/app/services/resume_pdf.py`)

`build_html(doc, template)` → semantic HTML string (also served by
`/resume/preview`); `render_resume_pdf()` → PyMuPDF Story layout → bytes;
`_add_link_annotations()` post-processes for clickable links.

## Deployment

- **Frontend**: `vercel.json` — `cd frontend && npm run build`, output
  `frontend/dist`, SPA rewrites to `index.html`. Requires
  `VITE_API_BASE_URL` at build time.
- **Backend**: `render.yaml` — Python service, `uvicorn main:app`,
  `RUN_MIGRATIONS_ON_START=true` (single instance runs `alembic upgrade
  head` at boot), health check `/health`.
- **Docker**: `docker-compose.yml` — Postgres 16 + s3mock + ClamAV +
  migrate + api + frontend(nginx proxying `/api` → `api:8000`).
- **CI**: `.github/workflows/ci.yml` — pytest+coverage, pip-audit on lock
  files, frontend lint/build, Playwright E2E on isolated ports (8001/5174).

## Why separate frontend/backend deploys

Likely rationale (inferred): independent scaling, different runtimes
(static SPA vs Python service), and the existing `vercel.json`/`render.yaml`
split. Trade-off: CORS + absolute API URL config (`VITE_API_BASE_URL`,
`ALLOWED_ORIGINS`) must be kept in sync — a real operational cost already
documented in `docs/deployment.md`.
