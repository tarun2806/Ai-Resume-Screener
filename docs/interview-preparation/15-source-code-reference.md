# 15 — Source Code Reference (verified paths & symbols)

Cite these in interviews. Line numbers verified this session; re-check if
code drifts.

## Backend entry & config

| What | Where |
|---|---|
| App factory, middleware, `/health`, `/api/v1/config` | `backend/main.py:135-238` |
| Settings (env-driven) + `SCORING_VERSION`/`DEFAULT_SCORING_WEIGHTS` | `backend/app/config.py:27-134` |
| DB engine/session, all models | `backend/app/db.py:44-184` |
| JWT: `ALGORITHM`, `hash_password`, `verify_password`, `create_token`, `get_current_user`, `require_roles` | `backend/app/auth.py:15-80` |
| Rate limiter | `backend/app/ratelimit.py` |
| Request context (correlation IDs) | `backend/app/request_context.py` |
| Metrics counters | `backend/app/metrics.py` |
| Structured logging | `backend/app/logging_setup.py` |

## API routers (`backend/app/api/`)

| Router | Endpoints (verified) |
|---|---|
| `auth.py` | `POST /register:102`, `/login:125`, `GET /me:143`, `/forgot-password:161`, `/reset-password:184`, `/verify-email/send:199`, `/verify-email/confirm:214` |
| `profile.py` | `GET "":68`, `PUT "":75`, `POST /import-resume:150` |
| `applicant.py` | resumes `:186-360`; analyses `:360-530`; `/resume/parse:530`, `/resume/suggestions:559`, `/resume/preview:578`, documents `:592-708`; `DELETE /account:708` |

## Services (`backend/app/services/`)

| Module | Key symbols |
|---|---|
| `resume_parser.py` | `ResumeParser` class |
| `resume_document.py` | `build_document():192`, `_split_entries:40`, `_parse_header_line:96`, `_links_from_text:114`, `_extract_certifications:127`, `_education_entries:172` |
| `nlp_processor.py` | JD feature helpers (used by `analysis.py`, `eval/run_evaluation.py`) |
| `analysis.py` | `run_analysis():100`, `extract_min_years:26`, `extract_preferred_skills:40`, `extract_required_degree:57`, `match_verdict:73`, `_evidence_for_skill:85` |
| `semantic_matcher.py` | `_text_cosine:30` (TF-IDF `fit_transform` at :45), `_degree_level:18`, `SemanticMatcher:56` |
| `resume_improver.py` | `generate_suggestions:223`, `_meta:26`, `_reorder_bullets:35`, `_draft_summary:63`, `_skill_prompts:100`, `_quantify_prompts:127`, `_section_prompts:153`, `_profile_prompts:197` |
| `resume_pdf.py` | `build_html:189`, `render_resume_pdf:216`, `_add_link_annotations:203`, `_section_html:90`, `_header_html:165` |
| `storage.py` | `StorageBackend:40`, `LocalStorage:63`, `S3Storage:115`, `get_storage:186`, `generate_key:34`, `validate_key:27`, `delete_with_retry:192` |
| `storage_gc.py` | orphan sweep (uses `UserResume.storage_key`, `UserResumeDocument.storage_key`) |
| `scanner.py` | `scan_bytes:36`, `MalwareDetected:26`, `ScannerUnavailable:32`, `scan_counters:82` |
| `retention.py` | `maybe_sweep:36`, `_interval:27` |
| `audit.py` | sanitized audit event writer |
| `career_assistant.py` | `CareerAssistant` — instantiated in `analysis.py:6-12` |
| `parser_guard.py` | CPU-bound timeout guard |

## ML (`backend/app/ml/`)

| Module | Key symbols |
|---|---|
| `skill_vocabulary.py` | `canonical_skill:179`, `find_skills_in_text:184`, ~150 canonicals + aliases |
| `ontology.py` | `load_ontology:11`, `expand_skills_semantically:33`, `related_skills_for:61`, `get_skill_category:89` |
| `skill_taxonomy.py` | categories + RELATED graph weights |
| `skill_ontology.json` | related-skill graph data |
| `evaluator.py` | P@K/R@K/NDCG@K — eval-only |

## Utils

`backend/app/utils/uploads.py`: `validate_upload:15`, `read_and_validate:75`,
`ensure_uploads_enabled:82`, `MAX_UPLOAD_BYTES:7`, `ALLOWED_EXTENSIONS:8`.
`backend/app/utils/parser.py`: `extract_text` (PyMuPDF + python-docx).

## Frontend (`frontend/src/`)

| What | Where |
|---|---|
| Routing | `App.tsx` |
| Typed API client + JWT store | `lib/api.ts` (`api:5`, `tokenStore:12`, `authApi:55`, `profileApi:88`, `libraryApi:111`, `analysesApi:146`, `applicantResumeApi:211`, `accountApi:252`) |
| Analysis view helpers | `lib/analysisView.ts` |
| Public config hook | `hooks/usePublicConfig.ts` |
| Pages | `pages/`: `AuthPage`, `Dashboard`, `Analysis`, `Resumes`, `Editor`, `Documents`, `Profile`, `Settings` |
| Components | `components/`: `LandingPage`, `AnalysisResult`, `ResumeBuilder` (undo history, live preview), `ScannerStatusNote` |
| Entry/styles | `main.tsx` (imports `index.css`) |

## Eval (`backend/eval/`)

`dataset.py`/`dataset.json` (8 resumes × 4 JDs + labels), `run_eval.py`
(parser metrics `_prf:34`, `eval_parser:42`, matching P@K/R@K/NDCG, fairness
probe, determinism), `run_evaluation.py` (optional SBERT benchmark),
`reports/` (baseline.json, improved-v2.json, milestone-e-baseline.json),
`results.json`.

## Deploy/config

`render.yaml` (API blueprint), `vercel.json` (SPA build+rewrites),
`docker-compose.yml` (PG+s3mock+clamd+migrate+api+frontend),
`backend/Dockerfile`, `frontend/Dockerfile`+`nginx.conf`,
`.github/workflows/ci.yml`, `backend/.env.example`,
`frontend/playwright.config.ts` (E2E :8001/:5174).

## Migrations

`backend/alembic/versions/` — 11 revisions; head `d4e5f6a7b8c9`
(drop dormant tables). Active schema = 7 tables (see file 06).

## Tests

`backend/tests/` — 14 files, 157 tests (inventory in file 09).
`frontend/e2e/` — `landing`, `auth`, `applicant`, `builder` specs +
`helpers.ts` + `fixtures/*.docx`.
