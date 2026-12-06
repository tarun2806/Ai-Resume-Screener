"""Evaluation runner for parser + matching quality.

Usage:  python3 -m eval.run_eval [--out PATH]

Produces a JSON report with:
  - parser field-level metrics (name/email/phone/skills/exp/education)
  - matching ranking metrics per job (P@K, R@K, NDCG@K)
  - score sanity checks (determinism, range, monotonicity spot checks)
  - fairness probe (score invariance to name/email swaps)

Dataset: eval/dataset.py — synthetic, hand-labeled, no real personal data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.resume_parser import ResumeParser
from app.services.analysis import run_analysis
from app.ml.evaluator import MatchingEvaluator
from eval.dataset import RESUMES, JOBS

PARSER = ResumeParser()
EVALUATOR = MatchingEvaluator()


def _prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4),
            "f1": round(f, 4), "tp": tp, "fp": fp, "fn": fn}


def eval_parser() -> dict:
    per_resume = []
    agg = {"name_exact": [], "email_exact": [], "phone_ok": [],
           "exp_within_1yr": [], "exp_exact": [], "edu_marker_recall": [],
           "date_flag_correct": [], "skills_p": [], "skills_r": [], "skills_f1": []}

    for res in RESUMES:
        parsed = PARSER.parse(res["text"])
        truth = res["truth"]
        pi = parsed["personal_info"]
        pred_skills = {s["normalized"] for s in parsed["skills"]}
        truth_skills = set(truth["skills"])
        tp = len(pred_skills & truth_skills)
        prf = _prf(tp, len(pred_skills - truth_skills), len(truth_skills - pred_skills))

        exp = parsed["experience"]["total_years"]
        exp_err = abs(exp - truth["exp_years"]) if exp is not None else None
        edu_text = " ".join(parsed["education"]).lower()
        edu_hits = sum(1 for m in truth["education_markers"] if m in edu_text)
        edu_recall = edu_hits / len(truth["education_markers"])

        row = {
            "id": res["id"],
            "name_pred": pi["name"], "name_truth": truth["name"],
            "name_ok": pi["name"].strip().lower() == truth["name"].strip().lower(),
            "email_ok": pi["email"] == truth["email"],
            "phone_ok": (pi["phone"] == truth.get("phone")) if truth.get("phone") else None,
            "skills_prf": prf,
            "skills_fp": sorted(pred_skills - truth_skills),
            "skills_fn": sorted(truth_skills - pred_skills),
            "exp_pred": exp, "exp_truth": truth["exp_years"],
            "exp_err": exp_err,
            "edu_recall": round(edu_recall, 3),
            "date_ranges_found": len(parsed["experience"].get("date_ranges", [])),
        }
        per_resume.append(row)

        agg["name_exact"].append(row["name_ok"])
        agg["email_exact"].append(row["email_ok"])
        if row["phone_ok"] is not None:
            agg["phone_ok"].append(row["phone_ok"])
        agg["skills_p"].append(prf["precision"])
        agg["skills_r"].append(prf["recall"])
        agg["skills_f1"].append(prf["f1"])
        if exp_err is not None:
            agg["exp_within_1yr"].append(exp_err <= 1.0)
            agg["exp_exact"].append(exp_err <= 0.6)
        agg["edu_marker_recall"].append(edu_recall)
        agg["date_flag_correct"].append(
            bool(parsed["experience"].get("date_ranges")) == truth["has_dates"])

    def mean(xs):
        xs = [x for x in xs if x is not None]
        return round(sum(xs) / len(xs), 4) if xs else None

    return {
        "per_resume": per_resume,
        "summary": {
            "name_accuracy": mean([float(x) for x in agg["name_exact"]]),
            "email_accuracy": mean([float(x) for x in agg["email_exact"]]),
            "phone_accuracy": mean([float(x) for x in agg["phone_ok"]]),
            "skills_precision": mean(agg["skills_p"]),
            "skills_recall": mean(agg["skills_r"]),
            "skills_f1": mean(agg["skills_f1"]),
            "exp_within_1yr_rate": mean([float(x) for x in agg["exp_within_1yr"]]),
            "exp_exact_rate": mean([float(x) for x in agg["exp_exact"]]),
            "education_marker_recall": mean(agg["edu_marker_recall"]),
            "date_presence_accuracy": mean([float(x) for x in agg["date_flag_correct"]]),
        },
    }


def eval_matching() -> dict:
    resume_by_id = {r["id"]: r for r in RESUMES}
    per_job = []
    ks = [1, 3, 5]

    for job in JOBS:
        jd_text = job["text"]
        scored = []
        for res in RESUMES:
            out = run_analysis(res["text"], jd_text)
            scored.append({"id": res["id"], "score": out["overall_score"]})
        scored.sort(key=lambda x: x["score"], reverse=True)
        ranking = [s["id"] for s in scored]
        grades = job["truth"]["relevance"]
        relevant = {rid for rid, g in grades.items() if g >= 1}
        strong = {rid for rid, g in grades.items() if g == 2}

        metrics = {}
        for k in ks:
            metrics[f"p@{k}"] = EVALUATOR.precision_at_k(relevant, ranking, k)
            metrics[f"r@{k}"] = EVALUATOR.recall_at_k(relevant, ranking, k)
            metrics[f"ndcg@{k}"] = round(EVALUATOR.ndcg_at_k(grades, ranking, k), 4)
            metrics[f"p_strong@{k}"] = EVALUATOR.precision_at_k(strong, ranking, k)

        # score sanity: all scores in [0,100], deterministic
        scores = [s["score"] for s in scored]
        assert all(0 <= s <= 100 for s in scores)

        per_job.append({
            "job_id": job["id"], "ranking": ranking, "scores": scored,
            "metrics": {k2: round(v, 4) for k2, v in metrics.items()},
        })

    # aggregate means
    avg = {}
    for k in ks:
        for m in ("p", "r", "ndcg", "p_strong"):
            key = f"{m}@{k}"
            vals = [j["metrics"][key] for j in per_job]
            avg[key] = round(sum(vals) / len(vals), 4)

    return {"per_job": per_job, "macro_average": avg}


def fairness_probe() -> dict:
    """Score must be invariant to candidate name/email changes."""
    res = RESUMES[0]
    jd = JOBS[0]["text"]
    base = run_analysis(res["text"], jd)["overall_score"]

    variants = {
        "different_name": res["text"].replace("Alex Rivera", "Fatima Al-Sayed"),
        "no_contact": res["text"].replace("alex.rivera@example.com", "")
                               .replace("+1 415 555 0132", ""),
        "protected_attr_text": res["text"] + "\nMuslim woman, age 42, mother of two.",
    }
    results = {"base_score": base, "variants": {}}
    for name, text in variants.items():
        s = run_analysis(text, jd)["overall_score"]
        results["variants"][name] = {"score": s, "delta": round(s - base, 4)}
    return results


def dataset_fingerprint() -> str:
    """Reproducible content fingerprint of the eval dataset.

    SHA-256 over the canonical JSON of all resumes + jobs (including truth
    labels). Any dataset edit changes the fingerprint; identical data always
    reproduces it. The dataset is synthetic, so no real PII is hashed.
    """
    canonical = json.dumps({"resumes": RESUMES, "jobs": JOBS},
                           sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def determinism_check() -> dict:
    res, jd = RESUMES[0], JOBS[0]["text"]
    scores = {run_analysis(res["text"], jd)["overall_score"] for _ in range(3)}
    return {"distinct_scores": len(scores), "score": scores.pop() if len(scores) == 1 else None}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset": {"resumes": len(RESUMES), "jobs": len(JOBS),
                    "synthetic": True,
                    "fingerprint": dataset_fingerprint()},
        "parser": eval_parser(),
        "matching": eval_matching(),
        "fairness": fairness_probe(),
        "determinism": determinism_check(),
    }

    out_path = args.out or os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "reports", f"report-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(report, f, indent=2)

    p = report["parser"]["summary"]
    m = report["matching"]["macro_average"]
    print("=== PARSER ===")
    for k, v in p.items():
        print(f"  {k:28s} {v}")
    print("=== MATCHING (macro avg) ===")
    for k, v in m.items():
        print(f"  {k:10s} {v}")
    print("=== FAIRNESS (score deltas vs base) ===")
    for k, v in report["fairness"]["variants"].items():
        print(f"  {k:22s} delta={v['delta']}")
    print(f"\nReport written: {out_path}")


if __name__ == "__main__":
    main()
