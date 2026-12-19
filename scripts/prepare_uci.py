"""Controlled missing-data experiment on the UCI Student Performance dataset.

Source: Cortez, P. (2008). Student Performance [Dataset]. UCI Machine Learning Repository.
https://doi.org/10.24432/C5TG7T  — licensed CC BY 4.0. Downloaded 2026-12-19 from
https://archive.ics.uci.edu/static/public/320/student+performance.zip

We use student-por.csv (Portuguese course, 649 students, no missing values).

Transformation:
  * student_id "POR-0001".. is assigned by row order (the original has no identifier).
  * Binary outcome pass = (G3 >= 10), the conventional pass mark on the 0–20 Portuguese scale.
  * The complete outcome is HIDDEN ground truth (benchmarks/ground_truth/), never given to the analysis.
  * Two reproducible masks simulate non-response:
      random  (MCAR): each student responds with probability 0.40
      outcome-dependent (MNAR): passing students respond with prob 0.45, failing with prob 0.15
This is a controlled experiment: the original dataset contains no missing outcomes and the
schools never published the claims used here.
"""
from __future__ import annotations

import csv
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "datasets" / "public" / "uci_student_performance" / "raw" / "student-por.csv"
OUT = ROOT / "datasets" / "public" / "uci_student_performance" / "derived"
GT = ROOT / "benchmarks" / "ground_truth"
SEED_RANDOM = 320
SEED_MNAR = 649
REF_COLS = ["school", "sex", "age", "address", "studytime", "failures", "absences"]


def load():
    with open(RAW, newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    for i, r in enumerate(rows):
        r["student_id"] = f"POR-{i + 1:04d}"
        r["passed"] = "pass" if int(r["G3"]) >= 10 else "fail"
    return rows


def mask(rows, seed, p_pass, p_fail):
    rng = random.Random(seed)
    return [r for r in rows if rng.random() < (p_pass if r["passed"] == "pass" else p_fail)]


def write(path, rows, cols):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    rows = load()
    OUT.mkdir(parents=True, exist_ok=True)
    GT.mkdir(parents=True, exist_ok=True)
    write(OUT / "uci_por_reference.csv", rows, ["student_id"] + REF_COLS)
    obs_r = mask(rows, SEED_RANDOM, 0.40, 0.40)
    obs_m = mask(rows, SEED_MNAR, 0.45, 0.15)
    write(OUT / "uci_por_observed_random.csv", obs_r, ["student_id", "school", "passed"])
    write(OUT / "uci_por_observed_mnar.csv", obs_m, ["student_id", "school", "passed"])
    write(GT / "uci_por_complete_outcomes.csv", rows, ["student_id", "school", "passed", "G3"])
    true_pass = sum(r["passed"] == "pass" for r in rows)
    meta = {}
    for name, obs in (("random", obs_r), ("mnar", obs_m)):
        y = sum(r["passed"] == "pass" for r in obs)
        meta[name] = {"observed_n": len(obs), "observed_pass": y, "observed_rate": y / len(obs)}
    truth = {"N": len(rows), "true_pass": true_pass, "true_rate": true_pass / len(rows),
             "masks": meta, "seeds": {"random": SEED_RANDOM, "mnar": SEED_MNAR},
             "outcome_definition": "pass = G3 >= 10"}
    (GT / "uci_por_truth.json").write_text(json.dumps(truth, indent=2))
    rr, rm = meta["random"], meta["mnar"]
    doc = f"""CONTROLLED EXPERIMENT BRIEF — UCI Student Performance (Portuguese course)
[Developer-authored claim for a controlled missing-data experiment. The schools in the UCI dataset did not publish this claim.]

A follow-up survey reached {rm['observed_n']} of the 649 students enrolled in the Portuguese course across both schools.
Of those who responded, {rm['observed_rate'] * 100:.1f}% passed the final assessment (final grade of 10 or more).

The course coordinators conclude that at least 85% of all enrolled students passed the course this year.
"""
    (OUT / "uci_por_experiment_brief.txt").write_text(doc)
    print(json.dumps(truth, indent=2))


if __name__ == "__main__":
    main()
