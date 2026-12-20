"""Controlled masking benchmark on UCI Adult and UCI Bank Marketing.

The same evaluation as the UCI Student Performance masking suite in run_benchmarks.py (which stays
frozen in results/latest.json), applied to two larger public datasets whose outcomes are complete:
for each replication a fresh random mask hides outcomes, and the identification bounds, the naive
respondent-rate conclusion, a Wilson interval and MissingWorld's decision status are compared with
the hidden true population rate.

Mechanisms per dataset: two random (MCAR) masks and two outcome-dependent (MNAR) masks, one that
under-represents positive outcomes and one that over-represents them.

Run:  cd backend && .venv/bin/python ../benchmarks/run_masking_public.py [--reps 250]
Writes benchmarks/results/masking_public.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import platform
import random
import sys
import time
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.engines.core import binary_bounds, decide, wilson_interval  # noqa: E402
from app.models import ENGINE_VERSION  # noqa: E402

EVAL_SEED = 20261220  # evaluation-only seed, distinct from the masks shipped with the demos

DATASETS = {
    "adult": {"file": "adult_complete_outcomes.csv", "outcome": "over_50k",
              "label": "UCI Adult (48,842 records), CC BY 4.0, outcome: income over $50K",
              "claim": "at most 15% of all adults earn more than $50,000", "operator": "<=", "threshold": Fraction(15, 100),
              "mechanisms": {"MCAR p=0.30": (0.30, 0.30), "MCAR p=0.10": (0.10, 0.10),
                             "MNAR positive 0.15 / negative 0.35": (0.15, 0.35),
                             "MNAR positive 0.45 / negative 0.20": (0.45, 0.20)}},
    "bank": {"file": "bank_complete_outcomes.csv", "outcome": "subscribed",
             "label": "UCI Bank Marketing (45,211 contacts), CC BY 4.0, outcome: subscribed a term deposit",
             "claim": "at least 20% of all contacted clients subscribed", "operator": ">=", "threshold": Fraction(20, 100),
             "mechanisms": {"MCAR p=0.30": (0.30, 0.30), "MCAR p=0.10": (0.10, 0.10),
                            "MNAR positive 0.60 / negative 0.25": (0.60, 0.25),
                            "MNAR positive 0.15 / negative 0.35": (0.15, 0.35)}},
}


def satisfies(rate: Fraction, op: str, th: Fraction) -> bool:
    return {"<=": rate <= th, "<": rate < th, ">=": rate >= th, ">": rate > th}[op]


def run(name: str, spec: dict, reps: int, seed: int) -> dict:
    with open(ROOT / "benchmarks" / "ground_truth" / spec["file"], newline="") as f:
        truth = [r[spec["outcome"]] == "yes" for r in csv.DictReader(f)]
    N, pos = len(truth), sum(truth)
    true_rate = Fraction(pos, N)
    op, th = spec["operator"], spec["threshold"]
    true_decision = satisfies(true_rate, op, th)
    rng = random.Random(seed)
    out = {}
    for mech, (pp, pn) in spec["mechanisms"].items():
        cover = naive_wrong = wilson_cover = contingent = definitive_wrong = 0
        widths, abs_err, obs_rates, times = [], [], [], []
        for _ in range(reps):
            resp = [rng.random() < (pp if t else pn) for t in truth]
            n = sum(resp)
            y = sum(1 for t, r in zip(truth, resp) if r and t)
            if n == 0:
                continue
            t0 = time.perf_counter()
            b = binary_bounds(N, n, y)
            d = decide(N, y, N - n, op, th)
            times.append((time.perf_counter() - t0) * 1000)
            cover += b.lower <= true_rate <= b.upper
            widths.append(float(b.upper - b.lower))
            obs = Fraction(y, n)
            obs_rates.append(float(obs))
            abs_err.append(abs(float(obs - true_rate)))
            naive_wrong += satisfies(obs, op, th) != true_decision
            lo, hi = wilson_interval(y, n, N=N)
            wilson_cover += lo <= float(true_rate) <= hi
            contingent += d.status == "contingent"
            definitive_wrong += (d.status == "guaranteed" and not true_decision) or (d.status == "impossible" and true_decision)
        k = len(widths)
        out[mech] = {
            "replications": k,
            "identification_bound_coverage": round(cover / k, 4),
            "mean_bound_width": round(sum(widths) / k, 4),
            "mean_observed_rate": round(sum(obs_rates) / k, 4),
            "mean_abs_error_observed_vs_true_rate": round(sum(abs_err) / k, 4),
            "naive_generalisation_wrong_decision_rate": round(naive_wrong / k, 4),
            "wilson_ci_coverage_of_true_rate": round(wilson_cover / k, 4),
            "missingworld_decision_contingent_rate": round(contingent / k, 4),
            "missingworld_definitive_but_wrong": definitive_wrong,
            "median_engine_ms": round(sorted(times)[k // 2], 4),
        }
    return {"dataset": spec["label"], "N": N, "true_positive": pos, "true_rate": round(float(true_rate), 4),
            "decision": f"population rate {op} {float(th):.0%} ({spec['claim']})", "true_decision": true_decision,
            "mechanisms": out}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=250, help="replications per mechanism (4 mechanisms per dataset)")
    a = ap.parse_args()
    t0 = time.time()
    res = {name: run(name, spec, a.reps, EVAL_SEED + i) for i, (name, spec) in enumerate(DATASETS.items())}
    total = sum(m["replications"] for d in res.values() for m in d["mechanisms"].values())
    body = {"suite": "controlled masking on additional public datasets", "engine_version": ENGINE_VERSION,
            "eval_seed": EVAL_SEED, "replications_total": total, "python": platform.python_version(),
            "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "duration_s": round(time.time() - t0, 1),
            "note": "Masks are simulated non-response applied to complete public datasets (controlled experiments). "
                    "They are not evidence about how any real survey or report behaved.",
            "datasets": res}
    out = ROOT / "benchmarks" / "results" / "masking_public.json"
    out.write_text(json.dumps(body, indent=2) + "\n")
    for name, d in res.items():
        print(f"{name}: N={d['N']} true rate={d['true_rate']} true decision={d['true_decision']}")
        for mech, m in d["mechanisms"].items():
            print(f"  {mech:36s} reps={m['replications']} bound coverage={m['identification_bound_coverage']:.3f} "
                  f"width={m['mean_bound_width']:.3f} naive wrong={m['naive_generalisation_wrong_decision_rate']:.3f} "
                  f"wilson coverage={m['wilson_ci_coverage_of_true_rate']:.3f} contingent={m['missingworld_decision_contingent_rate']:.3f} "
                  f"definitive-but-wrong={m['missingworld_definitive_but_wrong']}")
    print(f"total replications {total} in {body['duration_s']} s -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
