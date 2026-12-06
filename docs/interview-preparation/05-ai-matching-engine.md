# 05 — AI / Matching Engine Deep Dive

## Is there a trained model? — NO (verified)

Repo-wide search for `.pkl`, `.joblib`, `.pt`, `.onnx`, `.bin`, `.safetensors`,
`.h5`, model dirs, checkpoints: **zero model artifacts**. The only ML
dependency is `scikit-learn>=1.8.0` (`requirements.txt`), used solely for
`TfidfVectorizer`. `backend/app/ml/evaluator.py` contains ranking metrics
(P@K/R@K/NDCG@K) used only by `backend/eval/`. Legacy SBERT/faiss modules
were removed; `eval/run_evaluation.py` is an optional dev benchmark whose
deps (sentence-transformers) are not installed.

## Components

### Skill vocabulary — `app/ml/skill_vocabulary.py`

- ~150 canonical skills as Python dicts + alias map.
- `canonical_skill(name)` → canonical form or None; `find_skills_in_text(text)`
  → list of `{skill, ...}` matches with alias normalization.
- Fixes a real defect class: dedicated canonicals win over generic alias
  claims (alias-shadowing).

### Ontology / taxonomy — `app/ml/ontology.py`, `skill_taxonomy.py`,
`skill_ontology.json`

- `load_ontology()` loads the related-skill graph once.
- `expand_skills_semantically(skills)` → `{skill: weight}` including
  related skills at reduced weight (explicit vs inferred credit).
- `related_skills_for(skill)` / `get_skill_category(skill)` helpers.

### JD analysis — `app/services/analysis.py`

- `extract_min_years(jd)` — regex for "X+ years".
- `extract_preferred_skills(jd)` — nice-to-have section parsing.
- `extract_required_degree(jd)` — degree keywords.
- `match_verdict(score)` — score → label band.
- `_evidence_for_skill(skill, raw_text)` — returns the snippet where the
  skill appears (powers the "evidence" UI).

### Semantic matcher — `app/services/semantic_matcher.py`

- `_text_cosine(text1, text2)` (lines 30-55): `TfidfVectorizer`
  (ngram_range 1-2, English stopwords, `max_features=5000`) →
  `fit_transform([text1, text2])` → cosine similarity of the two vectors.
  **Fitted per comparison on the two texts only — nothing persisted.**
  Falls back to token-Jaccard if sklearn unavailable.
- `_degree_level(edu_text)` — bachelor=1 < master=2 < phd=3 hierarchy.
- `SemanticMatcher` — orchestrates: skill overlap (canonical + ontology
  partial credit), experience fit (parsed years vs JD min-years),
  education fit (degree level vs required), semantic similarity, preferred
  skills → weighted sum.

### Scoring — `app/config.py:107-134`

```python
SCORING_VERSION = "scoring-v2"
DEFAULT_SCORING_WEIGHTS = {
    "skill_overlap": 0.45,
    "experience_fit": 0.20,
    "education_fit": 0.15,
    "semantic_similarity": 0.15,
    "preferred_match": 0.05,
}
```

`get_scoring_weights()` merges `SCORING_WEIGHTS` env JSON over defaults.
Every `user_analyses` row stores `scoring_version` for provenance;
rollback = revert constants (documented in README).

### Orchestration — `analysis.py:run_analysis(resume_text, jd_text)`

Parses resume text → extracts features → calls matcher → assembles
`match_result` dict (score, verdict, matched/missing skills, evidence,
experience/education comparison, limitations, `scoring_version`).

## The 12 required answers

1. **Trained model?** No — deterministic code + per-request TF-IDF.
2. **Persisted artifacts?** None. Vectorizer is fitted and discarded per call.
3. **How TF-IDF works here**: resume text and JD text are vectorized
   together; term frequency × inverse document frequency over the 2-doc
   corpus; cosine = dot/(|a||b|).
4. **When fitted**: every `_text_cosine` call, on just those two strings.
5. **Cosine**: sklearn cosine on the sparse TF-IDF vectors.
6. **Skill normalization**: alias map → canonical skill; categories via
   taxonomy; ontology expands to related skills at partial weight.
7. **Related skills**: `expand_skills_semantically` gives fractional credit
   (e.g., "React" partially covers "frontend").
8. **Final score**: `Σ weight_i × component_i`, weights above, result 0-100
   scaled (verify band in `match_verdict`).
9. **Weights config**: `DEFAULT_SCORING_WEIGHTS` + `SCORING_WEIGHTS` env.
10. **Evaluation**: `backend/eval/run_eval.py` on synthetic ground truth —
    parser field accuracy, skill P/R/F1, matching P@K/R@K/NDCG@K, fairness
    probe (name/contact/demographic deltas), determinism check; reports in
    `eval/reports/*.json`.
11. **Weaknesses**: no semantic depth ("led team" ≠ "managed engineers"),
    vocabulary-bound skills, TF-IDF saturates, small synthetic eval set.
12. **Replacing with sentence-transformers**: add dep, load model once at
    startup (lazy), embed resume+JD once per analysis, cosine on dense
    vectors; keep deterministic components for explainability; bump
    `SCORING_VERSION`, add eval report, follow `docs/model-and-artifact-
    management.md` future convention (`backend/models/` + MANIFEST.json).

## Eval assets (committed, safe — synthetic data only)

`backend/eval/`: `dataset.py`/`dataset.json` (8 resumes × 4 JDs + labels),
`run_eval.py` (maintained runner), `run_evaluation.py` (optional SBERT
benchmark), `reports/` (baseline.json, improved-v2.json,
milestone-e-baseline.json), `results.json`.
