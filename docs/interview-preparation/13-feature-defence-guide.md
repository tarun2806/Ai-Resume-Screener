# 13 — Feature Defence Guide

For each major feature: the 9-question sequence with verified answers.

## Auth (register/login/JWT)

1. **What**: email+password accounts issuing HS256 JWTs.
2. **Why**: resumes are sensitive; per-user isolation needs identity.
3. **Implementation**: PBKDF2 hash (`auth.py:23`), `create_token`/`get_current_user`.
4. **Why not sessions/cookies?** Stateless bearer fits SPA + separate
   frontend/backend deploys; no server-side session store to scale.
   (Inferred rationale.)
5. **Internally**: register → validate → hash → User row → sign JWT;
   login → verify → sign; every route → decode + load user.
6. **On failure**: bad creds → 401; expired/invalid token → 401; dup
   email → 409.
7. **Trade-offs**: no revocation/refresh — stolen token lives until expiry;
   sessionStorage JWT is XSS-exposed (React escaping mitigates).
8. **Tested**: `test_auth_tokens.py`, auth cases across suite.
9. **Improve**: refresh rotation or denylist; httpOnly cookie + CSRF.

## Resume upload pipeline

1. **What**: PDF/DOCX upload → validated, scanned, stored privately,
   parsed.
2. **Why**: the core input; security failures here are existential.
3. **Implementation**: `ensure_uploads_enabled` → `read_and_validate` →
   `scan_bytes` (clamd) → `generate_key` → `storage.save` → parse →
   `user_resumes` row → `maybe_sweep`.
4. **Why not trust client validation?** Client checks are bypassable —
   server re-validates ext, size, magic bytes, and scans content.
5. **Internally**: see W5 in file 04 — order matters (scan BEFORE parse).
6. **On failure**: scanner down + `CLAMAV_REQUIRED` → 503 (fail closed);
   malware → reject; oversize → 413; bad type → 422.
7. **Trade-offs**: clamd is a hard dependency in prod (availability vs
   security — chose security); synchronous scan adds latency (~ms-tens of ms).
8. **Tested**: 22 tests in `test_upload_security.py` incl. EICAR +
   scanner-down.
9. **Improve**: async scan queue for throughput; virus-total second-opinion.

## Scoring engine (scoring-v2)

1. **What**: weighted compatibility score + explainable breakdown.
2. **Why**: the product's core value; must be reproducible.
3. **Implementation**: `analysis.run_analysis` → `SemanticMatcher` →
   `get_scoring_weights` → snapshot row with `scoring_version`.
4. **Why deterministic not ML?** Auditability, reproducibility, zero model
   ops, explainable components. Trade-off: lexical ceiling.
5. **Internally**: JD feature extraction → skill canonicalization +
   ontology expansion → TF-IDF cosine → experience/education fit →
   weighted sum → verdict + evidence.
6. **On failure**: sklearn missing → Jaccard fallback; parse failure →
   confidence/limitations surfaced.
7. **Trade-offs**: misses semantic nuance; vocabulary-bound; saturation.
   Accepted for explainability.
8. **Tested**: `test_pipeline.py` (18), `test_evaluation.py` (16), eval
   harness P@K/R@K/NDCG + determinism + fairness.
9. **Improve**: dense-embedding signal alongside TF-IDF; bigger eval set.

## Improvement suggestions

1. **What**: categorized, severity-tagged, reviewable suggestions.
2. **Why**: turns analysis into action; must not fabricate credentials.
3. **Implementation**: `generate_suggestions` — transforms on verified
   `ResumeDocument` fields + prompts for missing info; `_meta` adds
   category/severity.
4. **Why not LLM-generate?** Hallucination risk on credentials; deterministic
   transforms are safe; prompts engage the user. (LLM assist could draft
   *within* verified facts later.)
5. **Internally**: analyze doc → detect gaps → emit suggestion objects →
   UI accept/dismiss/edit.
6. **On failure**: insufficient data → suggestion becomes a clarification
   prompt, not a guess.
7. **Trade-offs**: less fluent prose than LLM; by design.
8. **Tested**: `test_resume_improver.py` (8) incl. taxonomy fields.
9. **Improve**: optional LLM drafting constrained to verified fields.

## Resume builder + PDF

1. **What**: structured editor + live preview + 5-template PDF export.
2. **Why**: closes the loop — analysis → improvement → downloadable result.
3. **Implementation**: `ResumeDocument` JSON edited client-side; undo
   history (50); `POST /resume/preview` → `build_html`; `POST /documents`
   → `render_resume_pdf` → private storage → version row.
4. **Why not client-side PDF?** PyMuPDF Story gives reliable pagination,
   link annotations, ATS-safe text — consistent server-side.
5. **Internally**: doc state → HTML render → Story layout → bytes →
   storage + `user_resume_documents` row.
6. **On failure**: unknown template → falls back to `ats`; render errors →
   500 handler; storage failure → no orphan row (ordering).
7. **Trade-offs**: server round-trip per preview (debounced, 600/min
   limit); no WYSIWYG pixel-parity with PDF (HTML approximation).
8. **Tested**: `test_resume_pdf.py` (5), builder E2E spec.
9. **Improve**: client-side PDF (pdf-lib) for offline; template previews.

## Versioning & deletion

1. **What**: every export is an immutable version; deletes cascade to
   storage; account deletion wipes everything.
2. **Why**: audit trail + privacy (right-to-erasure).
3. **Implementation**: `user_resume_documents` rows per render; `kind`
   field; `delete_with_retry`; account endpoint iterates storage keys.
4. **Why not overwrite?** Originals must be preserved (spec + trust).
5. **Internally**: render → save object → insert row; delete → delete
   object → delete row (retry on storage failure).
6. **On failure**: storage delete retry ×3; orphan GC sweeps leftovers.
7. **Trade-offs**: storage growth over time — mitigated by GC + retention.
8. **Tested**: deletion + GC tests in `test_applicant.py`/
   `test_upload_security.py`.
9. **Improve**: lifecycle policies on bucket; scheduled GC worker at scale.
