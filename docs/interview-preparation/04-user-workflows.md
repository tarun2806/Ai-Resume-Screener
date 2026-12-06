# 04 — User Workflows (traced in code)

## W1 — Registration

1. User submits email/password/name on `AuthPage.tsx`.
2. `authApi.register` → `POST /api/v1/auth/register` (`api/auth.py:102`).
3. Backend: validate → `hash_password` (PBKDF2) → `User(role="applicant")`
   row → `create_token` JWT → `AuthResponse{token,user}`.
4. Frontend stores JWT via `tokenStore` (`lib/api.ts:12`), routes to
   `Dashboard`.
- **Edge cases**: duplicate email → 409; weak password → 422 (pydantic).

## W2 — Login / session

`POST /auth/login` (`api/auth.py:125`) → `verify_password` → JWT. Every
subsequent request sends `Authorization: Bearer`; `get_current_user`
decodes, loads `User`, 401 on invalid/expired. Token lives in
`sessionStorage` — cleared on tab close (documented trade-off).

## W3 — Password reset / email verify

`POST /auth/forgot-password` → creates `auth_tokens` row
(`purpose=password_reset`, SHA-256 hash, 1h expiry) → link delivered via
log in non-prod (`dev_token` in response outside production).
`POST /auth/reset-password` validates hash + expiry + `used_at IS NULL`,
updates `password_hash`, marks token used. Verify-email mirrors this with
24h expiry and sets `users.email_verified=1`.

## W4 — Career profile

`GET/PUT /api/v1/profile` (`api/profile.py:68-150`) reads/writes the JSON
`data` column of `user_profiles` (one row per user, `unique=True` FK).
`POST /profile/import-resume` accepts an uploaded resume, parses it via the
same parser pipeline, and merges extracted fields into profile sections.

## W5 — Resume upload

1. `Resumes.tsx` file input → `libraryApi.upload` → `POST
   /applicant/resumes` (`applicant.py:186`).
2. Backend chain (verified order): `ensure_uploads_enabled` →
   `read_and_validate` (ext `.pdf`/`.docx`, ≤ `MAX_UPLOAD_MB`, magic bytes)
   → `scan_bytes` (clamd INSTREAM; `CLAMAV_REQUIRED` → 503 if down) →
   `generate_key` → `storage.save` → `ResumeParser` text extraction →
   `build_document` → `user_resumes` row (`storage_key`, `content_hash`,
   `parsed_document`) → `maybe_sweep()` GC.
3. Response: resume metadata; UI refreshes library.
- **Failures**: infected file → 422/scan rejection; scanner down → 503;
  oversize → 413/422; bad type → 422. Originals immutable — re-upload
  creates a new row.

## W6 — Job description analysis

1. `Analysis.tsx`: user picks a library resume + pastes JD text.
2. `POST /applicant/analyses` (`applicant.py:360`) → loads `UserResume`,
   gets `parsed_document`/text → `analysis.run_analysis(resume_text,
   jd_text)`.
3. `run_analysis` (`services/analysis.py:100`): extracts JD min-years,
   preferred skills, required degree → `SemanticMatcher` computes
   components → weighted score (`get_scoring_weights`) → verdict →
   evidence snippets via `_evidence_for_skill`.
4. `user_analyses` row persists full snapshot (`match_result` JSON,
   `scoring_version`). Response returns score + breakdown.
5. `AnalysisResult.tsx` renders score ring, matched/missing skills,
   experience/education comparison, limitations.

## W7 — Improvement suggestions

`POST /applicant/resume/suggestions` (`applicant.py:559`) →
`generate_suggestions(document, analysis, profile)` (`resume_improver.py:223`)
→ returns list of `{kind, category, severity, section, payload}` —
transforms (reorder bullets, draft summary from verified fields) or prompts
(quantify achievements, complete sections, add missing-evidence skills).
UI: accept → applies edit to doc state; dismiss → hides.

## W8 — Edit + preview + export

1. `Editor.tsx` loads `ResumeDocument` (from `/resume/parse` or analysis).
2. Every edit → `commit()` pushes snapshot to undo history (50 deep) in
   `ResumeBuilder.tsx`.
3. Live preview: debounced `POST /resume/preview` → `build_html(doc,
   template)` → HTML string → sandboxed iframe `srcDoc`.
4. Export: `POST /documents` (`applicant.py:592`) →
   `render_resume_pdf` → PDF bytes → `storage.save` under
   `user/{id}/documents/…` → `user_resume_documents` row (`kind`,
   `template`, `document_json`).
5. `GET /documents/{id}/download` streams PDF with sanitized filename.
- **Immutability**: each export = new version row; `source_analysis_id`
  links back to the analysis that seeded it.

## W9 — History & deletion

`GET /analyses` / `GET /documents` return the user's rows only
(`user_id` filter everywhere — cross-user ID → 404). `DELETE` endpoints
remove row then `storage.delete` (+`delete_with_retry`). `DELETE
/account` iterates all owned storage keys then deletes the `User` row
(cascade via app logic, `applicant.py:708`).

## W10 — Orphan GC (background hygiene)

`maybe_sweep()` (`retention.py:36`) called on each upload; if
`GC_SWEEP_INTERVAL_SECONDS` elapsed, `storage_gc` lists storage objects,
subtracts keys referenced by `user_resumes`/`user_resume_documents`,
deletes orphans older than 24h. Returns stats; failures logged not fatal.
