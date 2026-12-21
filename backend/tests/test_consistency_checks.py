"""Unit tests for the cross-engine checks, including the label mapping and no-missing cases found by the P3 benchmark."""
from types import SimpleNamespace

import pytest

from app.engines.compiler import PopulationModel
from app.engines.consistency import run_checks


def _ctx(tp_status, k, wc_verdict, y=90, N=100, n_obs=None, op=">=", thr="9/10"):
    pop = PopulationModel(status="determined", N=N, n_obs=n_obs if n_obs is not None else N, y=y, op=op, threshold=thr)
    results = {"calculate_tipping_point": {"status": tp_status, "required_unknown_positives": k, "unknown": N - pop.n_obs},
               "evaluate_sensitivity": {"models": [{"id": "worst_case", "verdict": wc_verdict}]}}
    return SimpleNamespace(results=results, mc_original={}, pop=pop, extraction=SimpleNamespace(costs=[]))


def _check(ctx, cid):
    return next(c for c in run_checks(ctx) if c["id"] == cid)


@pytest.mark.parametrize("tp,verdict,expected", [
    ("guaranteed", "met", "pass"), ("guaranteed", "established", "pass"), ("guaranteed", "not_established", "fail"),
    ("impossible", "not_met", "pass"), ("impossible", "refuted", "pass"), ("impossible", "met", "fail"),
    ("contingent", "not_established", "pass"), ("contingent", "met", "fail"), ("contingent", "refuted", "fail"),
])
def test_sensitivity_label_mapping(tp, verdict, expected):
    ctx = _ctx(tp, 0 if tp == "guaranteed" else (None if tp == "impossible" else 5), verdict, y=80, n_obs=90)
    assert _check(ctx, "sensitivity_vs_assumptions")["status"] == expected


@pytest.mark.parametrize("y,verdict,expected", [(95, "met", "pass"), (95, "established", "pass"), (95, "refuted", "fail"),
                                                (80, "not_met", "pass"), (80, "refuted", "pass"), (80, "met", "fail")])
def test_no_missing_outcomes_compare_against_the_observed_rate(y, verdict, expected):
    ctx = _ctx("no_missing", 0 if y >= 90 else None, verdict, y=y)
    assert _check(ctx, "sensitivity_vs_assumptions")["status"] == expected


def test_unknown_tipping_status_never_passes_silently():
    ctx = _ctx("something_new", None, "met")
    assert _check(ctx, "sensitivity_vs_assumptions")["status"] == "fail"


def test_missing_worst_case_model_fails():
    ctx = _ctx("guaranteed", 0, "met")
    ctx.results["evaluate_sensitivity"]["models"] = []
    assert _check(ctx, "sensitivity_vs_assumptions")["status"] == "fail"


def test_tipping_minimality_detected():
    # 90/100 needed, 80 known positives, 10 unknown: 10 are required; claiming 9 must fail
    ok = _ctx("contingent", 10, "not_established", y=80, n_obs=90)
    assert _check(ok, "tipping_vs_threshold")["status"] == "pass"
    bad = _ctx("contingent", 9, "not_established", y=80, n_obs=90)
    assert _check(bad, "tipping_vs_threshold")["status"] == "fail"


def test_checks_without_results_are_skipped_not_passed():
    ctx = SimpleNamespace(results={}, mc_original={}, pop=None, extraction=SimpleNamespace(costs=[]))
    assert {c["status"] for c in run_checks(ctx)} == {"skipped"}
