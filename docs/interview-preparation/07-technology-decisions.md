# 07 — Technology Decision Matrix

Only technologies actually present in the repo (`requirements.txt`,
`package.json`, configs). "Why" = verified usage; rationale beyond that is
labeled inferred.

| Technology | Where used | Why selected | Alternative | Why not alternative | Trade-off |
|---|---|---|---|---|---|
| React 19 | `frontend/src/` | Component UI for editor/dashboard; huge ecosystem | Vue/Svelte | Smaller hiring/ecosystem pool; team familiarity inferred | Bundle size, re-render discipline needed |
| TypeScript | all `frontend/src` | Type-safe API contracts shared with backend payloads | Plain JS | Runtime errors in API shapes; no intellisense | Compile step, occasional type friction |
| Vite | `vite.config.ts` | Fast dev server + build; enforces `VITE_API_BASE_URL` | webpack/CRA | Slower, more config | Smaller plugin ecosystem than webpack |
| Tailwind CSS | `index.css`, components | Utility styling consistent with dark gradient identity | CSS modules/styled-components | Less consistent design velocity inferred | Utility-class verbosity in JSX |
| FastAPI | `backend/main.py` | Async file handling, auto OpenAPI, DI auth, pydantic | Flask, Django | Flask sync-first needs more async plumbing; Django heavier for API-only | Smaller middleware ecosystem than Django |
| Python 3.12 | backend, eval | NLP/ML ecosystem (sklearn, pymupdf, docx) | Java/Node | No equivalent parsing/ML libs; slower raw throughput | GIL — mitigated via `asyncio.to_thread` for CPU work |
| SQLAlchemy 2 | `app/db.py` | ORM + explicit migrations; dialect-agnostic SQLite/PG | Raw SQL, Tortoise | Raw SQL loses validation/migrations; Tortoise less mature | Verbosity vs raw SQL |
| Alembic | `backend/alembic/` | Versioned schema; destructive drops done explicitly | Manual SQL, create_all only | `create_all` can't alter/drop; no history | Migration discipline required |
| scikit-learn | `semantic_matcher.py` | TF-IDF vectorizer, battle-tested sparse cosine | Custom TF-IDF, gensim | Reinventing sparse linear algebra is error-prone | Dense-only mental model doesn't apply |
| PyMuPDF | `utils/parser.py`, `resume_pdf.py` | PDF text extraction + Story-layout PDF *generation* in one lib | pdfminer+reportlab, WeasyPrint | Two libs for extract+render; WeasyPrint heavier | Native dep (mupdf) — pinned `<2` for API stability (`requirements.txt` comment) |
| python-docx | `utils/parser.py` | DOCX text extraction | textract, antiword | python-docx is pure-Python, maintained | Limited formatting fidelity (text only — sufficient) |
| slowapi | `app/ratelimit.py` | Rate limits on auth/upload/analysis endpoints | Custom middleware | Reinventing sliding-window counters | In-memory default — Redis needed at scale |
| PyJWT | `app/auth.py` | HS256 stateless tokens | Session cookies, Authlib | Stateless fits SPA+multi-deploy; no server session store | Token revocation requires short expiry or denylist |
| psycopg3 | `DATABASE_URL` | PostgreSQL driver, v3 protocol | psycopg2, asyncpg | psycopg2 legacy; asyncpg needs async SQLAlchemy path | Sync driver — fine for current load |
| boto3 | `services/storage.py` | S3-compatible storage (AWS + MinIO/s3mock) | MinIO SDK, native FS only | boto3 is the standard; works with any S3 API | Heavy dep for simple puts/gets — accepted |
| pytest | `backend/tests/` | Standard, fixtures, parametrize | unittest | Less ergonomic | None significant |
| Playwright | `frontend/e2e/` | Real-browser E2E incl. file uploads | Cypress, Selenium | Cypress weaker file-upload/fixture story historically; Selenium slower | Browser download weight in CI |
| uvicorn | `main.py`/Dockerfile | ASGI server for FastAPI | gunicorn+uvicorn workers, hypercorn | gunicorn adds process mgmt not needed at current scale | Single-process — mitigated by `asyncio.to_thread` |
| nginx | `frontend/nginx.conf` | Serves SPA + proxies `/api` in docker | Caddy, traefik | nginx is ubiquitous, config is 30 lines | Manual proxy config vs managed ingress |

## "WHY I CHOSE THIS APPROACH INSTEAD OF ANOTHER" — master defences

**React over Angular/Vue** — SPA with complex local state (editor doc,
undo history, live preview). React's component model + ecosystem fit;
Angular's DI/forms overhead unjustified; Vue viable but smaller talent
pool. *Inferred rationale — not a documented original decision.*

**FastAPI over Flask/Django** — need async file uploads, pydantic request
validation, dependency-injected auth, auto docs. Flask would need
manual async + marshmallow; Django brings ORM/admin we don't need (we use
SQLAlchemy+Alembic deliberately). Trade-off: fewer batteries included.

**Python over Java/Node** — the domain is NLP-adjacent: sklearn TF-IDF,
PyMuPDF, python-docx, and the eval harness. No JVM/Node equivalent covers
this stack. Trade-off: GIL → CPU-bound parse/score runs in
`asyncio.to_thread` (`applicant.py`, `parser_guard.py`).

**PostgreSQL over MongoDB** — deeply relational data (user→resume→
analysis→document chains, FK integrity, unique constraints, transactional
deletes). Document DB would push referential integrity into app code.
SQLite for dev keeps tests hermetic.

**SQLAlchemy over raw SQL** — models double as schema documentation,
Alembic autogenerates diffs, dialect portability (SQLite dev → PG prod).
Trade-off: ORM overhead on hot paths — negligible here.

**TF-IDF over transformer embeddings** — verified: no model artifacts
exist; deterministic, reproducible, explainable, zero model ops. SBERT was
benchmarked in `eval/run_evaluation.py` as an option. Trade-off: misses
semantic nuance — documented limitation; dense embeddings are the
planned upgrade path (see 05, 11).

**Deterministic scoring over trained model** — auditability: every point
traces to a skill/date/text-similarity; `SCORING_VERSION` provenance on
every row; no training-data/privacy burden; no GPU/serving cost.
Trade-off: ceiling on semantic understanding — accepted for v1.

**Skill vocabulary + ontology over pure embeddings** — skills are a
closed-ish vocabulary; canonicalization + alias handling gives precise
matched/missing lists that embeddings can't reliably produce. Ontology
gives graded partial credit deterministically. Trade-off: vocabulary
maintenance burden (~150 skills hand-curated).

**Object storage over DB BLOBs** — resumes/PDFs are large binaries;
streaming through the API, CDN-friendly, and lifecycle (GC sweep, account
deletion) is cleaner. DB stores metadata + `storage_key` only. Trade-off:
consistency between DB row and object must be managed (hence
`delete_with_retry` + orphan GC).

**Separate frontend/backend deploys** — static SPA on Vercel, API on
Render: independent scaling, free-tier friendly, standard SPA pattern.
Trade-off: CORS/`VITE_API_BASE_URL` config coupling — mitigated by build-
time enforcement in `vite.config.ts`.

**Alembic over create_all/manual** — versioned, reviewable schema history;
required for the destructive dormant-table drop done safely. `create_all`
is dev convenience only.

**Automated tests (pytest + Playwright + eval)** — 157 backend tests,
11 E2E, eval harness with fairness/determinism probes. Justified by the
security surface (uploads, auth, deletion) where regressions are
high-cost.
