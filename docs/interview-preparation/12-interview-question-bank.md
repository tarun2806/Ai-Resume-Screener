# 12 — Interview Question Bank (80+)

Format: Q · beginner answer · technical answer · follow-up · wrong answer to avoid.
Condensed for space — each entry verified against the code paths cited.

## A. Project overview

1. **What does AI ScreenX do?**
   - Beginner: helps job seekers improve resumes against a target job ad.
   - Technical: FastAPI+React app; deterministic scoring-v2 pipeline;
     private storage; PDF export.
   - Follow-up: "walk me through one analysis request" → see W6 in 04.
   - Wrong: "it's an ATS" — it's applicant-facing, not recruiter-facing.

2. **Who is the user?** Job seekers, not recruiters. Every query is
   `user_id`-scoped; role forced `applicant`.

3. **What's the core differentiator?** Explainability — matched/missing
   skills with evidence snippets, categorized issues, scoring-version
   provenance. Most screeners output a bare score.

4. **Is it a job portal?** No — explicitly not. Job posting/application/
   recruiter features were removed; dormant tables dropped via migration.

5. **Monetization/business model?** Not implemented — open-source project;
   don't invent one.

## B. Product/feature decisions

6. **Why account-based instead of anonymous?**
   - Verified: current product requires JWT auth; earlier anonymous
     iteration was removed. Rationale inferred: resume libraries, version
     history, and profile import need persistence tied to identity.
   - Wrong: claiming anonymous sessions still exist — tables were dropped.

7. **Why does the improver never invent facts?**
   - `resume_improver.py` only transforms verified `ResumeDocument` fields
     or emits prompts asking the user for missing info. Prevents
     hallucinated credentials — critical for trust.

8. **Why 5 PDF templates?** User choice for different professions/seniority;
   all share `build_html`→`render_resume_pdf` so fixes apply everywhere.

9. **Why live preview instead of export-then-check?** `POST /resume/preview`
   renders the same HTML the PDF uses — WYSIWYG without storage writes.

10. **Why undo history in the builder?** `ResumeBuilder.tsx` keeps 50 doc
    snapshots; cheap (JSON in memory), prevents destructive edits.

## C. Frontend

11. **Why React+TS+Vite?** See 07 matrix — component UI, typed API client,
    fast builds; `VITE_API_BASE_URL` enforced at build time.
12. **How does auth state work?** JWT in `sessionStorage` via `tokenStore`
    (`lib/api.ts:12`); Axios interceptor attaches Bearer; 401 → auth page.
13. **How does live preview work?** Debounced `previewHtml()` →
    `POST /resume/preview` → HTML → sandboxed iframe `srcDoc`.
14. **What state does the builder hold?** `ResumeDocument` JSON + undo
    stack + template + suggestions — all client-side until export.
15. **Why a single `api.ts`?** One typed contract = compile-time drift
    detection; tsc build gate caught mismatches during the pivot.

## D. Backend

16. **Why FastAPI?** Async uploads, pydantic validation, DI auth, auto
    docs; lighter than Django for an API-only service.
17. **How are routes organized?** `api/auth.py`, `api/profile.py`,
    `api/applicant.py` — all under `/api/v1`; business logic in
    `services/` (no HTTP imports).
18. **How is CPU-bound work handled?** `asyncio.to_thread` +
    `parser_guard` — parsing/scoring never block the event loop.
19. **Why services separate from routers?** Testability + reuse (parser
    used by upload, profile-import, builder parse endpoints).
20. **Error handling?** Global handlers in `main.py:192-210` — structured
    HTTP errors; unexpected → 500 sans internals.

## E. API design

21. **REST shape?** Resource-oriented: `/resumes`, `/analyses`,
    `/documents` with POST/GET/PATCH/DELETE; actions as sub-resources
    (`/resume/parse`, `/resume/preview`).
22. **Why 404 not 403 for foreign resources?** Prevents ID enumeration.
23. **Versioning?** `/api/v1` prefix — allows future v2 alongside.
24. **Idempotency?** Uploads create new rows (content_hash recorded for
    dedup awareness); deletes are naturally idempotent-ish via 404.
25. **Rate limits?** slowapi per-route; stricter on auth/upload;
    Redis-backed optional.

## F. Database

26. **Why relational?** FK chains user→resume→analysis→document;
    transactional deletes; unique constraints. See 06.
27. **Why SQLite dev / Postgres prod?** Zero-config dev+tests; managed PG
    for concurrency/backups. Dialect-agnostic code (0/1 bools).
28. **How are migrations handled?** Alembic chain → head
    `d4e5f6a7b8c9`; `create_all` is dev-only convenience.
29. **How was the destructive drop done safely?** Verified on fresh DB and
    old-schema-with-data; audit rows preserved; README backup warning.
30. **JSON columns?** `parsed_document`, `match_result`, `document_json`,
    profile `data` — schemaless payloads that evolve with the parser;
    metadata stays relational.

## G. Resume parsing

31. **How is a PDF parsed?** `utils/parser.py:extract_text` → PyMuPDF
    `page.get_text()`; DOCX → python-docx paragraphs.
32. **How does text become a ResumeDocument?** `resume_document.py:
    build_document` — section splitting, header/contact line parsing,
    date-range entries, links, certifications, education.
33. **What if the PDF is scanned?** No text layer → low extraction;
    confidence/limitations surfaced, not hidden. OCR is future work.
34. **How is experience computed?** Date intervals merged — abutting roles
    once, gaps excluded (fixed double-counting bug).

## H. AI & matching

35. **Is there a trained model?** No — verified zero artifacts; deterministic
    scoring-v2. Don't claim otherwise.
36. **What are the 5 score components?** skill_overlap .45,
    experience_fit .20, education_fit .15, semantic_similarity .15,
    preferred_match .05 (`config.py:109-117`).
37. **How are skills matched?** Canonical vocabulary + alias
    normalization + ontology partial credit for related skills.
38. **How does the ontology help?** `expand_skills_semantically` gives
    graded credit — e.g., React partially covers frontend requirements.
39. **How is JD parsed?** `extract_min_years` (regex), `extract_
    preferred_skills`, `extract_required_degree` in `analysis.py`.
40. **What does the score mean?** Weighted composite 0-100 + verdict band;
    explicitly a screening estimate, not a hiring decision.

## I. TF-IDF & cosine

41. **What is TF-IDF?** Term frequency × inverse document frequency —
    weights rare discriminative terms higher.
42. **How is it used here?** `semantic_matcher.py:_text_cosine` —
    `TfidfVectorizer(ngram 1-2, stopwords, max_features=5000)`.
43. **When is the vectorizer fitted?** Per comparison, on exactly the two
    texts (resume, JD) — nothing persisted.
44. **Why fit per-comparison instead of a fixed vocabulary?** Stateless,
    no corpus drift, deterministic; cost is trivial at 2 docs.
45. **Cosine similarity?** dot(a,b)/(|a||b|) on sparse vectors — scale-
    invariant text similarity.
46. **Weakness?** Lexical only — synonyms/semantic equivalents missed;
    saturation on long texts. Mitigation path: dense embeddings.
47. **Fallback if sklearn missing?** Token-Jaccard — graceful degradation.

## J. Auth & security

48. **How are passwords stored?** PBKDF2 hash — never plaintext/ reversible.
49. **How do tokens work?** HS256 JWT, `sub`=user id, exp from
    `jwt_expire_minutes`; `get_current_user` on every route.
50. **How are uploads secured?** ext+size+magic-byte → **mandatory clamd
    scan (fail closed 503)** → opaque storage key → private bucket.
51. **Why fail closed on scanner-down?** `CLAMAV_REQUIRED=true` — better to
    reject uploads than parse unscanned files. Verified in
    `test_upload_security.py`.
52. **How is user data isolated?** `user_id` filter on every query;
    cross-user → 404.
53. **How are tokens for reset stored?** SHA-256 hash in `auth_tokens`,
    single-use (`used_at`), expiry — DB leak doesn't expose tokens.
54. **CORS/rate limits/headers?** Explicit origins, slowapi limits,
    nosniff/DENY-frame/no-store/HSTS middleware.
55. **What happens on account deletion?** All rows + storage objects
    removed; verified in `test_applicant.py`.

## K. Testing

56. **Test pyramid here?** 157 pytest unit/integration + 11 Playwright E2E
    + eval benchmark — heavy backend because security surface is large.
57. **How is the scanner tested without clamd?** Mocked/fake scanner
    responses; scanner-down path asserts 503.
58. **How is E2E isolated?** Playwright spawns dedicated API :8001 + web
    :5174 with throwaway DB/storage — no dev-data contamination.
59. **What does the eval measure?** Parser field accuracy, skill P/R/F1,
    matching P@K/R@K/NDCG@K, fairness deltas, determinism.
60. **Fairness probe?** Score deltas under name/contact/demographic-text
    swaps — checks the scorer isn't biased by identity markers.

## L. Deployment

61. **Where is it deployed?** Frontend Vercel (`vercel.json`), backend
    Render (`render.yaml`); Docker Compose mirrors prod locally.
62. **How do migrations run in prod?** `RUN_MIGRATIONS_ON_START=true` on a
    single instance → `alembic upgrade head` at boot.
63. **How does the frontend find the API?** `VITE_API_BASE_URL` build-time
    env; build fails without it (vite.config.ts).
64. **Health checks?** `/health` returns api+database status; Render
    health-checks it.

## M. Architecture & scale

65. **How does it scale?** Stateless API → horizontal replicas; shared
    Redis for rate limits; S3 storage already shared; DB is the bottleneck
    candidate → read replicas/PG pooler later.
66. **Why object storage not DB blobs?** Large binaries, streaming,
    lifecycle/GC, DB stays lean. Trade-off: dual-write consistency handled
    by retry+GC.
67. **What breaks first under load?** CPU-bound parse/score per request →
    add workers/replicas; in-memory rate limits → Redis.
68. **Why separate deploys?** Independent scaling, static SPA vs Python
    service, free-tier fit. Cost: CORS/env coupling.

## N. Limitations & future

69. **Biggest weakness?** Lexical matching — no semantic understanding.
    Honest answer + concrete upgrade path (embeddings) scores well.
70. **What would you build next?** Dense-embedding signal; real email
    delivery; larger eval set; OCR for scanned PDFs.
71. **Why not just use an LLM for everything?** Cost/latency/privacy per
    request; deterministic scoring is auditable and free; LLM fits
    suggestion-*drafting* assist, not scoring — and even suggestions are
    constrained to verified facts to avoid hallucination.
72. **How do you prevent hallucinated resumes?** `resume_improver.py`
    only transforms verified fields or prompts the user — cannot invent
    employers/degrees/metrics. This is a designed constraint, not a prompt
    hope.

## Scenario questions

73. **"A user's resume has 'React' but the JD wants 'frontend engineer'."**
    → Ontology related-skill credit + TF-IDF text similarity give partial
    score; matched-skills list shows the evidence snippet.
74. **"clamd goes down mid-upload."** → `ScannerUnavailable` → 503; no
    unscanned parse; `scan_counters` shows the failure mode.
75. **"Two users guess each other's resume IDs."** → every query has
    `user_id` filter → 404; verified in isolation tests.
76. **"You need to re-score all past analyses after a weight change."**
    → `scoring_version` stored per row; new analyses use new weights;
    historical rows keep their version — provenance preserved.
77. **"A DOCX is actually a renamed EXE."** → extension allowlist +
    magic-byte validation + clamd scan → rejected before parsing.
78. **"How do you know the scorer isn't biased by name/gender markers?"**
    → eval fairness probe measures score deltas under identity swaps.

(Plus feature-defence sequences in file 13 and spoken scripts in file 14.)
