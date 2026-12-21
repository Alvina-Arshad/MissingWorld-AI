"""Adversarial Evidence Engine: exactness, honesty about references, validation, API."""
import random
from fractions import Fraction

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.engines import adversarial as adv
from app.main import app


def prob(**kw):
    base = dict(N=12, y=4, groups=[{"name": "a", "m": 4, "observed_n": 3, "observed_y": 2},
                                   {"name": "b", "m": 3, "observed_n": 0, "observed_y": 0}],
                conditions=[{"label": "overall", "op": ">=", "threshold": "1/2"}], objective="max_deterioration")
    base.update(kw)
    return adv.AdvProblem(**base)


def test_extremes_match_hand_calculation():
    r = adv.solve(prob())
    # N = 12: group a (3 observed, 2 positive; 4 unknown), group b (3 unknown), 2 people outside both (positive).
    assert r["pass"]["world"] == {"a": 4, "b": 3}
    assert Fraction(r["pass"]["check"]["conditions"][0]["value"]) == Fraction(11, 12)
    assert r["fail"]["world"] == {"a": 0, "b": 0}
    assert Fraction(r["fail"]["check"]["conditions"][0]["value"]) == Fraction(4, 12)


def test_minimum_counterexample_against_reference():
    p = prob(objective="min_changes", reference={"a": 3, "b": 2})       # (4+5)/12 = 75% passes
    r = adv.solve(p)
    assert r["reference"]["passes"] is True
    cx = r["counterexample"]
    assert cx["to"] == "fail" and cx["label"] == "minimum counterexample"
    # failing needs 4 + x < 6, so x <= 1: four flips; the tie (1,0) vs (0,1) breaks towards fewer in a
    assert r["fail"]["world"] == {"a": 0, "b": 1} and r["fail"]["flips"] == 4
    assert r["fail"]["verified"] and r["fail"]["passes"] is False


def test_change_objectives_require_an_explicit_reference():
    with pytest.raises(ValidationError):
        prob(objective="min_changes")
    r = adv.solve(prob(objective="max_world_difference"))
    assert "No reference world was supplied" in r["note"]
    assert r["pair"]["distance"] == 7 and r["pair"]["pass_world"]["passes"] and not r["pair"]["fail_world"]["passes"]


def test_locked_groups_and_confirmed_ranges_are_respected():
    p = prob(objective="min_changes", reference={"a": 3, "b": 2},
             groups=[{"name": "a", "m": 4, "observed_n": 3, "observed_y": 2, "locked": True},
                     {"name": "b", "m": 3, "min_rate": "1/3", "max_rate": "1"}])
    r = adv.solve(p)
    # a is locked at 3, b >= 1  ->  4 + 3 + 1 = 8 >= 6: no failing world exists
    assert r["fail"]["status"] == "unsat" and r["verdict"] == "always_passes"
    assert r["counterexample"]["label"] == "no counterexample"


def test_weighted_and_groups_affected_objectives():
    p = prob(objective="min_weighted_change", reference={"a": 4, "b": 3},
             groups=[{"name": "a", "m": 4, "observed_n": 3, "observed_y": 2, "weight": 5},
                     {"name": "b", "m": 3, "weight": 1}],
             conditions=[{"label": "overall", "op": ">=", "threshold": "9/10"}])
    r = adv.solve(p)
    # reference 11/12 passes 90%; failing needs 4 + x < 10.8, so drop one positive, cheapest from b (weight 1)
    assert r["fail"]["world"] == {"a": 4, "b": 2} and r["fail"]["weighted_flips"] == 1
    p2 = p.model_copy(update={"objective": "min_groups_affected"})
    r2 = adv.solve(p2)
    assert len(r2["fail"]["groups_affected"]) == 1


def test_multiple_conditions_conjunction():
    p = prob(conditions=[{"label": "overall", "op": ">=", "threshold": "1/2"},
                         {"label": "group b", "groups": ["b"], "op": ">=", "threshold": "2/3"}],
             objective="min_threshold_violation")
    r = adv.solve(p)
    assert r["pass"]["passes"] and all(c["holds"] for c in r["pass"]["check"]["conditions"])
    assert r["fail"]["passes"] is False


def test_infeasible_reference_and_bad_ranges_are_rejected():
    with pytest.raises(adv.AdversarialError):
        adv.solve(prob(objective="min_changes", reference={"a": 9, "b": 0}))
    with pytest.raises(adv.AdversarialError):
        adv.solve(prob(groups=[{"name": "a", "m": 4, "min_rate": "0.9", "max_rate": "0.2"}]))
    with pytest.raises(adv.AdversarialError):
        adv.solve(prob(groups=[{"name": "a", "m": 3, "min_rate": "0.4", "max_rate": "0.6"}]))   # no integer fits
    with pytest.raises(ValidationError):
        prob(groups=[{"name": "a", "m": 4, "observed_n": 2, "observed_y": 3}])
    with pytest.raises(ValidationError):     # positives outside groups but nobody outside them
        prob(N=7)


def test_checker_detects_tampered_world():
    p = prob(objective="min_changes", reference={"a": 3, "b": 2})
    assert adv.check_world(p, {"a": 3, "b": 2})["feasible"]
    assert not adv.check_world(p, {"a": 5, "b": 2})["feasible"]


def test_unknown_solver_result_is_not_a_counterexample(monkeypatch):
    monkeypatch.setattr(adv, "_st", lambda r: "unknown")
    r = adv.solve(prob(objective="min_changes", reference={"a": 3, "b": 2}))
    assert r["verdict"] == "unknown"
    assert r["counterexample"]["label"] == "no counterexample"
    assert "no result is claimed" in r["fail"]["message"]


def test_random_problems_match_enumeration():
    import importlib.util
    import pathlib
    spec = importlib.util.spec_from_file_location("advb", pathlib.Path(__file__).resolve().parents[2] / "benchmarks" / "run_adversarial_benchmark.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rng = random.Random(77)
    n = 0
    for _ in range(25):
        for obj in list(adv.REFERENCE_OBJECTIVES) + ["max_deterioration", "min_threshold_violation"]:
            p = mod.random_problem(rng, obj)
            r = adv.solve(p)
            ref = adv.enumerate_problem(p)
            for side in ("pass", "fail"):
                assert (r[side]["status"] == "sat") == (ref[side] is not None)
                if ref[side] is not None:
                    assert r[side]["verified"] and mod.metric(p, r[side], obj) == ref[side][obj]
                    n += 1
    assert n > 100


def test_api_plan_from_aldermoor_investigation():
    with TestClient(app) as c:
        h = {"X-MW-Session": "adv-api-test-1"}
        d = c.get("/api/demos/aldermoor").json()
        req = {"claim": {**d["claim"], "status": "confirmed"}, "mapping": d["mapping"], "assumptions": {}}
        r = c.post("/api/adversarial/plan", json={"analysis": req, "objective": "min_changes", "reference": "observed_rate"}, headers=h).json()
        assert r["verdict"] == "contested"
        assert "modelling choice, not a finding" in r["reference"]["label"]
        assert r["counterexample"]["label"] == "minimum counterexample" and r["fail"]["verified"]
        bad = c.post("/api/adversarial/plan", json={"analysis": req, "objective": "min_changes", "reference": "none"}, headers=h)
        assert bad.status_code == 422 and "reference world" in bad.json()["message"]
        kinds = [e["kind"] for e in c.get("/api/replay/timeline", headers=h).json()["events"]]
        assert "adversarial_run" in kinds
