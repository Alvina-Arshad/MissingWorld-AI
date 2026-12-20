"""Controlled masking experiments on UCI Adult and UCI Bank Marketing (scripts/prepare_public_experiments.py)."""
import csv
import hashlib
import json
from fractions import Fraction
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.demos import load_builtins
from app.engines.core import binary_bounds, decide
from app.main import app

ROOT = Path(__file__).resolve().parents[2]
GT = ROOT / "benchmarks" / "ground_truth"
H = {"X-MW-Session": "public-exp-0001"}


@pytest.fixture(scope="module")
def c():
    load_builtins()
    with TestClient(app) as client:
        yield client


def _outcomes(name):
    col = {"adult": "over_50k", "bank": "subscribed"}[name]
    with open(GT / f"{name}_complete_outcomes.csv", newline="") as f:
        return {r["record_id"]: r[col] == "yes" for r in csv.DictReader(f)}


@pytest.mark.parametrize("name,N,positives", [("adult", 48842, 11687), ("bank", 45211, 5289)])
def test_ground_truth_matches_the_official_dataset_sizes(name, N, positives):
    # UCI lists 48,842 Adult instances and 45,211 Bank Marketing instances.
    t = json.loads((GT / f"{name}_truth.json").read_text())
    out = _outcomes(name)
    assert t["N"] == len(out) == N
    assert t["true_positive"] == sum(out.values()) == positives
    assert t["true_decision"] is False        # both developer-authored claims are false on the complete data


@pytest.mark.parametrize("name,mask", [("adult", "mnar"), ("adult", "random"), ("bank", "mnar"), ("bank", "random")])
def test_masked_files_are_exact_subsets_with_the_true_outcomes(name, mask):
    folder = {"adult": "uci_adult", "bank": "uci_bank_marketing"}[name]
    col = {"adult": "over_50k", "bank": "subscribed"}[name]
    truth = _outcomes(name)
    with open(ROOT / "datasets" / "public" / folder / "derived" / f"{name}_observed_{mask}.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len({r["record_id"] for r in rows}) == len(rows)
    assert all(truth[r["record_id"]] == (r[col] == "yes") for r in rows)   # masking hides outcomes, never changes them
    m = json.loads((GT / f"{name}_truth.json").read_text())["masks"][mask]
    assert (len(rows), sum(r[col] == "yes" for r in rows)) == (m["observed_n"], m["observed_positive"])


def test_pinned_archives_are_the_official_downloads():
    import importlib.util
    spec = importlib.util.spec_from_file_location("prep", ROOT / "scripts" / "prepare_public_experiments.py")
    prep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prep)
    for path, sha in ((prep.ADULT_ZIP, prep.ADULT_SHA), (prep.BANK_ZIP, prep.BANK_SHA)):
        assert hashlib.sha256(path.read_bytes()).hexdigest() == sha


@pytest.mark.parametrize("demo,name,mask", [("adult-mnar", "adult", "mnar"), ("adult-random", "adult", "random"),
                                            ("bank-mnar", "bank", "mnar"), ("bank-random", "bank", "random")])
def test_demo_end_to_end_against_hidden_ground_truth(c, demo, name, mask):
    t = json.loads((GT / f"{name}_truth.json").read_text())
    m = t["masks"][mask]
    d = c.get(f"/api/demos/{demo}").json()
    assert d["has_ground_truth"] and d["synthetic"] is False
    req = {"claim": {**d["claim"], "status": "confirmed"}, "mapping": d["mapping"]}
    r = c.post("/api/analysis", json=req, headers=H)
    assert r.status_code == 200, r.text
    j = r.json()
    b = j["bounds"]
    assert (b["n"], b["y"], b["N"]) == (m["observed_n"], m["observed_positive"], t["N"])
    assert j["verification"]["engines_agree"] is True
    assert j["verification"]["status"] == "observed_statistic_verified"      # the brief's rounded figure is reproduced
    assert b["lower"] <= t["true_rate"] <= b["upper"]                          # identification bounds contain the truth
    ref = binary_bounds(t["N"], m["observed_n"], m["observed_positive"])
    assert (Fraction(b["lower_fraction"]), Fraction(b["upper_fraction"])) == (ref.lower, ref.upper)
    th = t["threshold"]
    status = decide(t["N"], m["observed_positive"], t["N"] - m["observed_n"], th["operator"], Fraction(str(th["value"]))).status
    assert status == "contingent" and j["verdict"] == "Not established by supplied evidence"
    gt = c.get(f"/api/demos/{demo}/ground-truth").json()
    assert gt["true_rate"] == t["true_rate"] and gt["mask"] == mask and gt["mask_details"]["observed_n"] == m["observed_n"]
    rep = c.post("/api/report", json={"analysis": req, "demo_id": demo}, headers=H).json()
    assert rep["sections"]["controlled_experiment"]["within_bounds"] is True
    assert rep["sections"]["controlled_experiment"]["N"] == t["N"]


def test_naive_generalisation_is_wrong_on_the_outcome_dependent_masks():
    for name in ("adult", "bank"):
        t = json.loads((GT / f"{name}_truth.json").read_text())
        rate, th = t["masks"]["mnar"]["observed_rate"], t["threshold"]
        naive = rate <= th["value"] if th["operator"] == "<=" else rate >= th["value"]
        assert naive is True and t["true_decision"] is False


def test_at_most_claims_are_worded_as_upper_limits(c):
    d = c.get("/api/demos/adult-mnar").json()
    j = c.post("/api/analysis", json={"claim": {**d["claim"], "status": "confirmed"}, "mapping": d["mapping"]}, headers=H).json()
    assert "at most 5,608 of the 34,181 unknown outcomes" in j["qualified_conclusion"]
    assert "requires at least" not in j["qualified_conclusion"]
    node = next(n for n in j["graph"]["nodes"] if n["id"] == "counterexample")
    assert node["detail"].startswith("at most 5,608 of 34,181")


def test_report_ground_truth_only_for_the_demo_data(c):
    d = c.get("/api/demos/uci-mnar").json()
    req = {"claim": {**d["claim"], "status": "confirmed"}, "mapping": d["mapping"]}
    rep = c.post("/api/report", json={"analysis": req, "demo_id": "adult-mnar"}, headers=H).json()
    assert "controlled_experiment" not in rep["sections"]
