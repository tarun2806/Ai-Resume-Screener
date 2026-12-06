# 02 — Feature Inventory

Every feature below was verified against source. "Likely rationale" labels
mark inferred (not documented) decision reasons.

## F1 — Authentication (register / login / JWT)

- **What**: email+password accounts; JWT (HS256, `app/auth.py:15`) issued on
  login; `get_current_user` dependency (`app/auth.py:58`) guards all
  workspace routes.
- **Why it exists**: resumes are sensitive PII; per-user isolation requires
  knowing who is asking.
- **Implementation**: PBKDF2 password hashing (`auth.py:23-41`), JWT with
  `sub`=user id and expiry (`jwt_expire_minutes`), role forced to
  `applicant` on register.
- **Alternatives**: session cookies (rejected — likely rationale: SPA +
  separate deploys favor stateless bearer tokens); OAuth-only (rejected —
  email/password needed for password-reset flow).
- **Tests**: `tests/test_auth_tokens.py`, auth cases in `test_applicant.py`.

## F2 — Password reset & email verification

- **What**: `POST /auth/forgot-password`, `/reset-password`,
  `/verify-email/send`, `/verify-email/confirm` (`api/auth.py:161-230`).
- **Implementation**: single-use tokens stored as SHA-256 hashes in
  `auth_tokens` (1h reset / 24h verify expiry, `db.py:170-184`); in
  non-production the token is returned as `dev_token` and delivery is via
  application log (no SMTP dependency).
- **Trade-off**: log-based delivery is dev-only; production needs a real
  mailer (not implemented — flagged as gap).

## F3 — Career profile

- **What**: `GET/PUT /api/v1/profile` stores a JSON `data` blob per user
  (`user_profiles` table, `db.py:73-88`); `POST /profile/import-resume`
  pre-fills it from a parsed resume.
- **Why**: gives the improver context (skills, experience) beyond one
  document.

## F4 — Resume upload & library

- **What**: `POST /applicant/resumes` validates → scans → stores → parses;
  library CRUD + authenticated download (`applicant.py:186-360`).
- **Pipeline** (`applicant.py` + `utils/uploads.py` + `services/scanner.py`
  + `services/storage.py`):
  1. `ensure_uploads_enabled()` — `UPLOADS_ENABLED` kill switch
  2. `read_and_validate()` — extension allowlist `.pdf`/`.docx`, size cap
     `MAX_UPLOAD_MB` (default 5MB), magic-byte check
  3. `scanner.scan_bytes()` — clamd INSTREAM; `CLAMAV_REQUIRED=true` fails
     closed with 503 (`scanner.py:36-82`)
  4. `storage.generate_key()` — opaque server key `user/{id}/…`; filename
     never used as key (`storage.py:34`)
  5. `ResumeParser` (`services/resume_parser.py`) extracts text via
     `utils/parser.py` (`pymupdf`, `python-docx`) under `parser_guard`
- **DB**: `user_resumes` row stores `storage_key`, `content_hash`
  (SHA-256 dedup check), `parsed_document` JSON, `is_default` flag.
- **Tests**: `test_upload_security.py` (22 tests — EICAR, oversize, bad
  ext, scanner-down), `test_storage.py`, `test_scanner.py`.

## F5 — Resume parsing → structured document

- **What**: `services/resume_document.py:build_document()` converts raw
  resume text into a `ResumeDocument` JSON (name, contact, summary, skills,
  experience entries with date parsing, projects, education, certifications,
  links).
- **Used by**: `/resume/parse` endpoint, profile import, builder prefill.
- **Tests**: `test_resume_document.py` (8), parser cases in `test_pipeline.py`.

## F6 — Job-description analysis

- **What**: `POST /applicant/analyses` takes `resume_id` + `job_description`
  text → `services/analysis.py:run_analysis()`.
- **JD extraction** (`analysis.py`): `extract_min_years` (regex),
  `extract_preferred_skills`, `extract_required_degree`.
- **Output**: `user_analyses` row stores `job_description`, `resume_text`,
  `parsed_profile`, `match_result` JSON, `score`, `verdict`,
  `scoring_version` — a full snapshot for reproducibility.

## F7 — Compatibility scoring (scoring-v2)

- **What**: weighted sum — see `05-ai-matching-engine.md` for full detail.
- **Config**: `SCORING_VERSION="scoring-v2"`, `DEFAULT_SCORING_WEIGHTS` in
  `app/config.py:107-117`; `SCORING_WEIGHTS` env JSON override;
  `get_scoring_weights()` merges overrides.
- **Verdict bands**: `match_verdict(score)` (`analysis.py:73`).
- **Tests**: `test_pipeline.py` (18), `test_evaluation.py` (16).

## F8 — Issue detection & improvement suggestions

- **What**: `POST /applicant/resume/suggestions` →
  `resume_improver.py:generate_suggestions()` returns categorized,
  severity-tagged suggestions.
- **Kinds** (verified): `section_completion`, `add_content_prompt`,
  `quantify_prompt`, `draft_summary`, `reorder_bullets` — each with
  `category` ∈ {missing_information, weak_presentation, missing_evidence}
  and `severity` via `_meta()` (`resume_improver.py:26`).
- **Truthfulness**: `_draft_summary` builds only from verified document
  fields; prompts ask the user for missing info rather than inventing it.
- **Tests**: `test_resume_improver.py` (8) + suggestion-taxonomy test in
  `test_applicant.py`.

## F9 — Resume builder (editor + versioning)

- **What**: `Editor.tsx` edits a `ResumeDocument` JSON (the same structure
  the PDF renderer consumes); `ResumeBuilder.tsx` adds undo/redo history
  (50 snapshots), live preview via `POST /resume/preview`, template picker.
- **Versioning**: every `POST /documents` render creates a new
  `user_resume_documents` row (`kind`: manual | ai_improved | export) —
  originals immutable (`db.py:142-163`).
- **Frontend state**: doc edits go through a `commit`/history model in
  `ResumeBuilder.tsx`; suggestions accept/dismiss flow through
  `applicantResumeApi` (`src/lib/api.ts:211`).

## F10 — PDF generation & preview

- **What**: `services/resume_pdf.py` — `build_html()` renders semantic HTML
  per template; `render_resume_pdf()` uses PyMuPDF Story API for paginated,
  multi-page-safe PDF; `_add_link_annotations()` makes hyperlinks clickable
  and extractable.
- **Templates** (5, verified in `resume_pdf.py` config): `ats`,
  `modern`, `developer`, `minimal`, `experienced`.
- **Preview**: `POST /resume/preview` returns HTML (no PDF, no storage) for
  the live iframe preview — 600/min rate limit for debounced typing.
- **Download**: `GET /documents/{id}/download` — authenticated, sanitized
  `Content-Disposition` filename.
- **Tests**: `test_resume_pdf.py` (5), preview test in `test_applicant.py`.

## F11 — History & account deletion

- **What**: `GET /analyses`, `GET /documents` list history; `DELETE` on each
  removes row + storage object (`delete_with_retry`, `storage.py:192`);
  `DELETE /account` removes user + all owned rows + storage objects.
- **Retention**: `services/retention.py:maybe_sweep()` — orphaned-object GC
  called on upload, interval `GC_SWEEP_INTERVAL_SECONDS` (default 300s),
  objects <24h never eligible.

## F12 — Audit logging

- **What**: `services/audit.py` appends sanitized `audit_events` rows
  (actor, action, resource, outcome, request_id, ≤2KB metadata JSON).
- **Why**: security forensics without storing resume content.
