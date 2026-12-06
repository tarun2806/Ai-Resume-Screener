# Repository structure

```
.
├── README.md                  # Project overview, setup, deployment summary
├── docker-compose.yml         # Local production-like stack (Postgres + s3mock + ClamAV + api + frontend)
├── render.yaml                # Render blueprint for the backend API
├── vercel.json                # Vercel build config for the frontend SPA
├── .gitignore / .dockerignore # Exclusions for secrets, runtime data, build output
├── docs/                      # Extended documentation (this directory)
│   ├── architecture.md
│   ├── folder-structure.md    # this file
│   ├── model-and-artifact-management.md
│   └── deployment.md
│
├── backend/                   # FastAPI application
│   ├── main.py                # App factory, middleware, /health + /api/v1/config
│   ├── Dockerfile             # API image (python:3.12-slim, pinned requirements.lock)
│   ├── requirements.txt       # Runtime dependency floors
│   ├── requirements-dev.txt   # requirements.txt + test tooling
│   ├── requirements*.lock     # Fully pinned lockfiles (CI + Docker install these)
│   ├── alembic.ini            # Alembic configuration
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/          # Migrations — source of truth for schema
│   ├── app/
│   │   ├── api/               # Routers: auth.py, profile.py, applicant.py
│   │   ├── ml/                # Scoring vocabulary/ontology + eval metrics helper
│   │   ├── services/          # Parsing, matching, suggestions, PDF, storage, security
│   │   ├── utils/             # Upload validation, text extraction
│   │   ├── auth.py            # JWT issue/verify, password hashing, get_current_user
│   │   ├── config.py          # Settings (env-driven) + scoring weights/version
│   │   ├── db.py              # SQLAlchemy models + engine/session
│   │   ├── ratelimit.py       # slowapi limiter (shared Redis backend optional)
│   │   ├── request_context.py # Per-request correlation/actor context vars
│   │   ├── logging_setup.py   # Structured JSON logging
│   │   └── metrics.py         # In-process counters/latency (not exposed)
│   ├── eval/                  # Evaluation harness + committed reports (see docs/model-and-artifact-management.md)
│   ├── tests/                 # pytest suite (backend/tests)
│   └── data/resumes/          # RUNTIME ONLY — local storage backend output (gitignored)
│
├── frontend/                  # React SPA
│   ├── Dockerfile             # Multi-stage: node build → nginx serve + /api proxy
│   ├── nginx.conf             # SPA fallback + /api reverse proxy to api:8000
│   ├── vite.config.ts         # Requires VITE_API_BASE_URL for production builds
│   ├── playwright.config.ts   # Spins isolated API (:8001) + web (:5174) for e2e
│   ├── package.json           # React 19, TS, Vite, Tailwind, axios, lucide, Playwright
│   ├── e2e/                   # Playwright specs + docx fixtures
│   ├── public/                # Static assets (app icon)
│   └── src/
│       ├── App.tsx            # Routing: landing → auth → workspace pages
│       ├── main.tsx / index.css / App.css
│       ├── lib/api.ts         # Typed Axios client + token store
│       ├── hooks/             # usePublicConfig (uploads/scanner status)
│       ├── components/        # LandingPage, AnalysisResult, ResumeBuilder, ScannerStatusNote
│       ├── pages/             # AuthPage, Dashboard, Analysis, Resumes, Editor,
│       │                      # Documents, Profile, Settings
│       └── index.css          # Tailwind entry stylesheet
│
├── data/                      # RUNTIME/LOCAL ONLY (gitignored)
│   ├── resumes/               # Local test uploads (test_candidate.pdf/.docx)
│   └── jds/                   # Local test job descriptions
├── backups/                   # RUNTIME/LOCAL ONLY (gitignored) DB dumps
└── .github/workflows/ci.yml   # pytest+coverage, pip-audit, frontend lint/build, playwright e2e
```

## What is source vs. artifact

| Kind | Location | Committed? |
|---|---|---|
| Application source | `backend/app/`, `frontend/src/` | yes |
| DB migrations | `backend/alembic/versions/` | yes |
| Tests | `backend/tests/`, `frontend/e2e/` | yes |
| Eval code + dataset + reports | `backend/eval/` | yes |
| Deploy config | `render.yaml`, `vercel.json`, `docker-compose.yml`, `Dockerfile`s, `nginx.conf` | yes |
| Env templates | `backend/.env.example`, `frontend/.env.example`* | yes |
| Local DB | `backend/ai_screenx.db*` | no (gitignored) |
| Runtime uploads/PDFs | `backend/data/resumes/` (dev), S3 bucket (prod) | no |
| Local test files | `data/`, `backups/` | no |
| Build output | `frontend/dist/` | no |

\* There is currently no `frontend/.env.example` — frontend config is a
single build-time variable, `VITE_API_BASE_URL` (see `docs/deployment.md`).

## Notes

- Unused Vite-template leftovers (`src/App.css`, `src/assets/react.svg`,
  `public/vite.svg`) and the empty `src/services/`/`src/types/` scaffold
  dirs were removed — all API access lives in `src/lib/api.ts`.
- `backend/app/ml/evaluator.py` contains ranking-metric helpers used only
  by `backend/eval/` — it is evaluation tooling, not a production model.
- `backend/eval/run_evaluation.py` is an optional SBERT benchmark script;
  the maintained eval entry point is `run_eval.py` (see
  `backend/eval/README.md`).
