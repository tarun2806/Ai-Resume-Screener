# 11 — Limitations & Future Roadmap

## Current limitations (verified, documented in README)

| Limitation | Why it exists | Impact | Solution | Cost/complexity |
|---|---|---|---|---|
| No semantic depth — TF-IDF is lexical | Deterministic design choice; no embeddings | "Led a team" won't match "managed engineers"; scores saturate | Add sentence-transformers embeddings as an extra signal, keep deterministic backbone for explainability | Medium: new dep, model hosting (~100-500MB), latency +~100ms, eval re-run, `SCORING_VERSION` bump |
| Skill vocabulary is closed (~150) | Hand-curated canonicals | Novel/niche skills missed → false "missing" | Expand vocabulary; add LLM-assisted alias suggestion pipeline (human-reviewed) | Low-medium: curation effort, no runtime cost |
| Scanned PDFs / non-English resumes | Text-layer extraction only | Low/zero extraction → unusable analysis | OCR fallback (e.g., Tesseract/PyMuPDF OCR) gated by confidence | Medium-high: OCR deps, accuracy limits, latency |
| Eval set small & synthetic (8×4) | Hand-labeled ground truth is expensive | Metrics prove regression-freedom, not production accuracy | Grow dataset; add real anonymized resumes w/ consent; A/B score sampling | Medium: labeling effort, privacy review |
| In-memory rate limits | slowapi default backend | Limits reset on restart; per-instance only | Set `RATE_LIMIT_STORAGE_URI=redis://…` | Low (config only) — already supported |
| No refresh tokens / token revocation | JWT stateless design | Stolen token valid until expiry | Add refresh rotation or denylist table | Medium: auth rework |
| Email via logs outside prod | No SMTP integration | Password reset/verify unusable in prod | Integrate SMTP/SES; keep log fallback for dev | Low-medium |
| Render free tier sleeps | Cost choice | ~30-60s cold starts | Paid instance or keep-warm ping | Cost decision |
| sessionStorage JWT | Simplicity | Lost on tab close; XSS-exfiltratable | httpOnly cookie + CSRF, or accept trade-off | Medium: auth + CORS rework |
| Single uvicorn worker | Current scale | CPU-bound parse/score serializes under load | gunicorn workers / more replicas + Redis limits | Low-medium: deploy config |

## Most valuable next improvements (ranked)

1. **Dense embeddings signal** — biggest accuracy win; infrastructure for
   model artifacts already designed (`docs/model-and-artifact-management.md`
   future convention).
2. **Real email delivery** — unblocks production password-reset UX.
3. **Larger eval dataset** — needed to *prove* any scoring change helps.
4. **Redis rate limiting + multi-worker** — only when scaling demands it.

## Explicitly NOT planned / removed

Recruiter dashboards, job postings, applications, org management,
anonymous public screening, ML contribution/learning-consent pipeline —
all removed; schema dropped. Do not reintroduce without product sign-off.
