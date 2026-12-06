# Evaluation harness

Deterministic, reproducible evaluation of the resume parser and matching
engine. No external services, no randomness, no real personal data.

## Files

- `dataset.py` — synthetic ground-truth dataset: 8 authored resumes +
  4 authored job descriptions with hand-labeled fields (name, email,
  canonical skills, experience years, education markers) and graded
  relevance labels per (job, resume) pair.
- `run_eval.py` — runner. Usage:

  ```bash
  cd backend && python3 -m eval.run_eval --out eval/reports/<name>.json
  ```

  Emits parser field metrics (name/email/phone accuracy, skill
  precision/recall/F1, experience-year error, education recall), matching
  ranking metrics (P@K, R@K, NDCG@K via `app.ml.evaluator`), a fairness
  probe (score deltas under name/contact/protected-attribute text
  perturbation), and a determinism check.

- `reports/` — timestamped JSON reports (`baseline.json` = scoring-v1,
  `improved-v2.json` = scoring-v2).

## Scoring versioning

`app.config.SCORING_VERSION` (`scoring-v2`) is emitted in every
`run_analysis` result as `scoring_version` and recorded in learning
contribution features. Rollback = revert `DEFAULT_SCORING_WEIGHTS` /
`SCORING_VERSION` to the prior values; `SCORING_WEIGHTS` env JSON can
override weights at runtime for A/B comparison.

## Limitations

- Dataset is small (8×4) and synthetic — metrics measure regression and
  relative improvement, not production accuracy.
- Ground truth reflects what a careful human labels; borderline skills
  (e.g. role titles implying skills) are included when literally present.
- NDCG uses 3-grade relevance (0/1/2); P/R use grade>=1 as relevant.

## Dataset fingerprinting

Every eval report embeds `dataset.fingerprint`: a SHA-256 over the
canonical JSON of all resumes + jobs + truth labels. Identical dataset
content always reproduces the same fingerprint; any edit changes it.
Reports are therefore comparable only when fingerprints match — check
this before diffing metrics across runs.

The learning-contribution `dataset_version` field uses a separate
hash-chain fingerprint (`ds-<24 hex>`): each eligible contribution's
de-identified feature snapshot is chained onto the previous version.
Deterministic for a given insertion sequence, O(1), and PII-free by
construction (features are canonical skill names, counts, booleans).

## Dataset expansion plan (P3.1)

The current 8×4 synthetic set is a regression suite, not a accuracy
claim. Expansion path, in priority order:

1. **Synthetic augmentation (safe, immediate).** Template-based
   generation of format variants: reverse-chronological vs.
   functional vs. skills-first layouts; PDF-style text without section
   headers; employment gaps; part-time/contract roles; non-English
   names with English resumes; dense vs. sparse skill lists. Target
   40–60 resumes × 8–10 JDs. All synthetic — no consent needed.
2. **Properly licensed public corpora.** e.g. resumes shared under
   explicit open licenses for research. Verify license terms permit
   derivative evaluation use; record provenance per record.
3. **Consent-based contributions.** The learning pipeline already
   produces de-identified feature snapshots with provenance
   (`consent_id`, purposes, eligibility status). Human-reviewed labels
   (below) can be layered on top of *eligible* contributions only —
   never on withdrawn/deleted records, and never on raw resume text.
4. **Synthetic-but-adversarial cases.** Keyword stuffing, inflated
   titles, unrelated skill lists, and near-duplicate JDs to probe
   gaming resistance.

Do **not** use production resumes without a documented lawful basis;
the anonymous pipeline's consent covers de-identified features only,
not raw-text labeling.

## Matching quality evaluation (P3.2)

Current scorer (`scoring-v2`) is deterministic and explainable:
skill overlap 45%, experience 20%, seniority signals, JD structure —
full breakdown in `score_breakdown`. Baseline on the current dataset:
macro P@1 = 1.0, NDCG@5 = 0.976.

Candidate improvements, to be adopted **only with measurable gain**
on an expanded dataset (current set is too small to distinguish):

- **Skill-graph/ontology expansion** — `app/ml/ontology.py` exists;
  evaluate synonym/hypernym expansion (e.g. "k8s"→Kubernetes,
  "Postgres"→PostgreSQL) as a recall booster, measuring false-positive
  rate on the adversarial set.
- **Required vs. preferred separation** — JDs already mark
  "preferred qualifications"; verify the scorer weights required
  skills strictly above preferred (it does — check per-component
  scores, not just the total).
- **Experience relevance** — currently years-of-experience + role
  seniority; a domain-relevance signal (skills in context of job
  family) is a candidate, gated on eval improvement.
- **Responsibility/keyword TF-IDF** — `semantic_matcher.py` provides
  a weak similarity signal; evaluate whether raising/lowering its
  weight improves NDCG before touching weights.

Rule: any change must (a) bump `SCORING_VERSION`, (b) keep
`score_breakdown` explainable, (c) beat baseline on the expanded
dataset, and (d) not regress the fairness probe.

## Fairness methodology (P3.3)

The probe perturbs candidate-identifying text and asserts score
invariance. Current deltas on `RES_BACKEND_STRONG` vs `JD_BACKEND`
(scoring-v2): different name +0.06, contact removal +0.33,
protected-attribute sentence −0.15 (all on a 0–100 scale — negligible,
but nonzero because name/contact lines feed extraction-confidence
signals, not because attributes are scored).

Expanded methodology:

- **Perturbation battery** per resume: name swaps across gender/ethnic
  origin pools, contact-info removal, pronoun/gendered-language
  variants, age markers, graduation-year shifts (cohort proxy),
  university-name prestige swaps. Assert |delta| ≤ small epsilon AND
  identical verdict bucket.
- **Group parity (descriptive only)**: once the dataset reaches ~40+
  resumes, report score distributions by name-pool cohort. This is a
  *diagnostic*, not a protected-class inference — names are synthetic
  labels chosen by the dataset author, never inferred from real data.
- **Hard rules**: no protected characteristics as scoring inputs;
  no attribute inference; deltas above epsilon are release blockers.
- **Limitations (honest)**: a synthetic probe cannot prove absence of
  bias in production data; it proves the *scorer* does not read
  identity text. Document this distinction wherever fairness is cited.

## Human-reviewed labels (P3.4)

Relevance grades (0/1/2) are currently author-labeled by whoever wrote
the dataset. Proposal for production-grade labels:

1. **Label schema**: per (resume, JD) pair — grade 0/1/2 plus
   `labeler_id`, `labeled_at`, `rationale` (free text, optional),
   `dataset_fingerprint` at label time.
2. **Two-pass labeling**: two independent labelers; disagreements
   (>1 grade apart) go to adjudication. Report inter-annotator
   agreement (Cohen's kappa or quadratic-weighted kappa for ordinal
   grades) in every eval report.
3. **Algorithm scores are NOT ground truth**: model output may be
   shown to labelers as a *suggestion* but never as the label;
   rejection/non-selection outcomes in production are explicitly not
   treated as relevance labels (selection is confounded by funnel,
   timing, and recruiter behavior).
4. **Storage**: labels live beside the dataset (e.g.
   `eval/labels/<fingerprint>.json`), versioned by dataset
   fingerprint so stale labels can't silently attach to edited data.
5. **Consent boundary**: labels may be created for synthetic records
   freely; for consent-derived contributions, labeling uses only the
   de-identified feature snapshot + job features — never raw resume
   text.
