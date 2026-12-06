# Model & artifact management

## Are there trained models?

**No.** The production matching path contains no persisted, trained model
weights — no `.pkl`, `.joblib`, `.pt`, `.onnx`, SBERT or FAISS artifacts
exist or are required at runtime.

The "ML" in `backend/app/ml/` is deterministic code and data:

| File | Role |
|---|---|
| `skill_vocabulary.py` | ~150 canonical skills + alias normalization (pure Python dicts) |
| `skill_taxonomy.py` | Skill categories + RELATED graph (partial-credit weights) |
| `ontology.py` + `skill_ontology.json` | Loads the related-skill graph used for partial credit |
| `evaluator.py` | Ranking metrics (P@K, R@K, NDCG@K) — **eval tooling only** |

The actual similarity signal is **TF-IDF cosine** computed by
scikit-learn's `TfidfVectorizer` inside
`app/services/semantic_matcher.py::_text_cosine`. The vectorizer is
`fit_transform`ed on the two texts (resume + job description) **per
comparison** — there is no fitted vocabulary persisted between requests,
so results are fully deterministic and stateless.

Scoring is `scoring-v2` (`app/config.py`): weighted sum of skill overlap
(0.45), experience fit (0.20), education fit (0.15), semantic similarity
(0.15), preferred skills (0.05). Weights are code constants overridable
via the `SCORING_WEIGHTS` env JSON; `SCORING_VERSION` is stamped on every
result for provenance.

Legacy SBERT/faiss modules were removed; `backend/eval/run_evaluation.py`
can optionally benchmark an SBERT strategy, but it is a dev-time
comparison tool, not part of the product path, and its dependency
(sentence-transformers) is not installed.

## Where generated artifacts live

| Artifact | Location | Notes |
|---|---|---|
| Uploaded resume originals | Private object storage — `LocalStorage` → `backend/data/resumes/` (dev), `S3Storage` → configured bucket (prod) | Gitignored; never web-accessible; keys are opaque `user/{id}/…` |
| Generated/edited resume PDFs | Same private storage backend | One `user_resume_documents` row per version; originals immutable |
| Parsed resume text / match results | `user_analyses`, `user_resumes.parsed_document` columns | In the database, not files |
| Local SQLite dev DB | `backend/ai_screenx.db*` | Gitignored |
| Local manual test files | `data/resumes/`, `data/jds/` (repo root) | Gitignored — developer scratch files |
| DB dumps | `backups/` | Gitignored |

## Evaluation assets (committed intentionally)

`backend/eval/` is source + data + reports — all safe to commit because
the dataset is synthetic with zero real personal data:

- `dataset.py` / `dataset.json` — 8 authored resumes + 4 JDs with
  hand-labeled ground truth
- `run_eval.py` — maintained runner: parser field metrics, matching
  P@K/R@K/NDCG@K, fairness probe, determinism check
- `run_evaluation.py` — optional SBERT-vs-TF-IDF benchmark (needs an
  external venv with sentence-transformers)
- `reports/*.json`, `results.json` — committed benchmark outputs

Run: `cd backend && python3 -m eval.run_eval --out eval/reports/<name>.json`

## Commit vs. ignore rules

**Commit:** all of `backend/app/`, `backend/eval/` (code, dataset,
reports), `backend/alembic/versions/`, `backend/tests/`,
`frontend/src/`, `frontend/e2e/`, deploy configs, `.env.example` files.

**Never commit:** `.env`, `*.db`, `*.sqlite3`, `backend/data/`, `data/`,
`backups/`, `node_modules/`, `dist/`, `__pycache__/`, `*.log`,
`test-results/`, and any user-uploaded resume or generated PDF. These are
covered by the root `.gitignore`; `backend/data/` also holds a README-worthy
runtime dir note — files there are produced by `LocalStorage` at runtime.

## Future convention for real model artifacts

If a genuinely trained model is ever introduced (e.g. a fine-tuned
reranker), follow this convention:

1. Store weights outside the repo or in a dedicated, clearly named
   directory such as `backend/models/` — and add that path to
   `.gitignore` unless the artifact is small and intentionally versioned.
2. Record provenance in a `backend/models/MANIFEST.json` (or alongside
   the artifact): training date, dataset fingerprint (`eval` uses
   `dataset.fingerprint` SHA-256), base model, metrics, and the
   `SCORING_VERSION` it was evaluated against.
3. Load lazily at first use and fail gracefully — the current matcher
   already degrades to token-Jaccard if sklearn is missing; keep that
   property for any optional model.
4. Never let model files change scoring silently: bump
   `SCORING_VERSION` and add an eval report when weights change.
