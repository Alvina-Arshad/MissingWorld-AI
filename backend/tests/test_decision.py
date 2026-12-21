"""Decision Strategy Optimizer: hand-checked values, independent reference, honesty, API."""
import random
from fractions import Fraction

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.engines import decision as D
from app.engines.decision_reference import analyse
from app.main import app


def prob(**kw):
    base = dict(N=10, y=5, groups=[{"name": "a", "m": 4, "cost": 1}], op=">=", threshold="1/2",
                fixed_false_approve=100, fixed_false_reject=40, delay_cost=0, frontier_points=0)
    base.update(kw)
    return D.DProblem(**base)


def strat(r, sid):
    return next(s for s in r["strategies"] if s["id"] == sid)


def test_condition_already_established_needs_no_evidence():
    r = D.solve(prob())                       # 5/10 >= 1/2 holds even if every unknown is negative
    assert r["identification"]["met_in_all"]
    assert strat(r, "approve")["total"] == 0 and r["recommended"] == "approve"
    assert "approve weakly dominates" in r["dominance"]


def test_hand_checked_worst_case_two_stage():
    # y=3 of N=10, 4 unknowns, need T >= 5. Approve-now worst case 100, reject-now worst case 40.
    p = prob(y=3, groups=[{"name": "a", "m": 4, "cost": 3}])
    r = D.solve(p)
    assert strat(r, "approve")["total"] == 100 and strat(r, "reject")["total"] == 40
    # Collecting all 4 (cost 12) resolves everything: total 12, the optimum.
    assert r["recommended"] == "collect" and strat(r, "collect")["total"] == 12
    assert strat(r, "collect")["plan"] == {"a": 4}
    # Collecting 3 leaves one unknown: observing 1 positive leaves T in {4, 5} -> min(100, 40) = 40.
    L = D.Lossf(p)
    assert D.plan_value(p, L, (3,)) == 40 and D.brute_value(p, L, (3,)) == 40


def test_budget_constraint_respected_and_changes_recommendation():
    p = prob(y=3, groups=[{"name": "a", "m": 4, "cost": 3}], budget=9)
    r = D.solve(p)
    assert all(s.get("collection_cost", 0) <= 9 for s in r["strategies"])
    # Any partial plan leaves 40 at risk, so the cheapest partial plan (1 outcome, cost 3) is the best collect option.
    assert r["recommended"] == "reject" and strat(r, "collect")["total"] == 43


def test_infeasible_inputs_rejected():
    with pytest.raises(ValidationError):
        prob(y=8)                                      # 8 positives + 4 unknown > 10
    with pytest.raises(ValidationError):
        prob(groups=[{"name": "a", "m": 4, "lo": 3, "hi": 2}])
    with pytest.raises(ValidationError):
        prob(objective="expected")                     # no probabilities given
    with pytest.raises(D.DecisionError):
        D.solve(prob(threshold="150%"))


def test_delay_cost_is_charged_and_not_compared_alone():
    p = prob(y=3, groups=[{"name": "a", "m": 4, "cost": 3}], delay_cost=50)
    r = D.solve(p)
    c = strat(r, "collect")
    assert c["total"] == c["collection_cost"] + c["delay_cost"] + c["residual"]
    assert r["recommended"] == "reject"                # 12 + 50 = 62 > 40


def test_regret_note_and_expected_disclosure():
    r = D.solve(prob(y=3))
    assert "Minimax regret equals worst-case loss" in r["regret_note"]
    e = D.solve(prob(y=3, objective="expected", groups=[{"name": "a", "m": 4, "p": "1/2"}]))
    assert "assumption, not a finding" in e["model_note"]
    # P(at least 2 of 4 positive) = 11/16
    assert abs(e["probability_condition_met"] - 11 / 16) < 1e-12


def test_expected_prefix_sums_match_direct_sum():
    rng = random.Random(5)
    for _ in range(200):
        m = rng.randint(0, 6)
        p = prob(N=m + 6, y=rng.randint(0, 6), op=rng.choice([">=", ">", "<=", "<"]), threshold=rng.choice(["1/3", "1/2", "4/5"]),
                 per_outcome_false_approve=rng.randint(0, 5), per_outcome_false_reject=rng.randint(0, 5),
                 objective="expected", groups=[{"name": "a", "m": m, "p": rng.choice(["0", "1/3", "1/2", "1"])}])
        L = D.Lossf(p)
        S, R = D._dists(p, (rng.randint(0, m),), True)
        assert D.expected_from_dists(p, L, S, R) == D.expected_from_dists_slow(p, L, S, R)


def test_closed_form_matches_dp_envelope():
    rng = random.Random(9)
    for _ in range(500):
        gs = []
        for j in range(rng.randint(1, 3)):
            m = rng.randint(0, 7)
            a, b = sorted([rng.randint(0, m), rng.randint(0, m)])
            gs.append({"name": f"g{j}", "m": m, "lo": a, "hi": b})
        p = prob(N=sum(g["m"] for g in gs) + 2, y=1, groups=gs)
        k = tuple(rng.randint(0, g["m"]) for g in gs)
        env = {}
        for a, b in D.plan_states_dp(p, k):
            env[a] = max(env.get(a, -1), b)
        assert dict(D.plan_states(p, k)) == env


@pytest.mark.parametrize("seed", range(40))
def test_random_problems_match_reference(seed):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmarks"))
    from run_decision_benchmark import random_problem
    rng = random.Random(1000 + seed)
    p = random_problem(rng, "worst_case" if seed % 2 else "expected")
    r, ref = D.solve(p, include_frontier=False, include_sensitivity=False), analyse(p)
    assert r["recommended"] == ref["recommended"]
    L, ev = D.Lossf(p), D.Evaluator(p, True)
    for k, v in ref["values"].items():
        assert ev.residual(L, k) == v


def test_large_problem_flags_candidate_search():
    p = D.DProblem(N=1000, y=150, groups=[{"name": n, "m": 200} for n in "abcd"], threshold="60%",
                   fixed_false_approve=1000, fixed_false_reject=1000, frontier_points=4)
    r = D.solve(p)
    assert r["search"] == "candidates" and r["approximate"] and "may not be optimal" in r["plan_search_note"]


def test_sensitivity_grid_shape():
    r = D.solve(prob(y=3, groups=[{"name": "a", "m": 4, "cost": 3}]))
    s = r["sensitivity"]
    assert len(s["regions"]) == 5 and all(len(row) == 5 for row in s["regions"])
    assert s["regions"][2][2] == r["recommended"]


def test_api_plan_from_aldermoor_investigation():
    with TestClient(app) as c:
        h = {"X-MW-Session": "dec-api-test-1"}
        d = c.get("/api/demos/aldermoor").json()
        req = {"claim": {**d["claim"], "status": "confirmed"}, "mapping": d["mapping"], "assumptions": {}}
        r = c.post("/api/decision/plan", json={"analysis": req, "fixed_false_approve": 5000, "fixed_false_reject": 1000,
                                               "delay_cost": 100}, headers=h)
        assert r.status_code == 200
        j = r.json()
        assert j["identification"]["T_min"] < j["identification"]["boundary"] <= j["identification"]["T_max"]
        assert j["recommended"] in ("approve", "reject", "collect")
        bad = c.post("/api/decision/plan", json={"analysis": req, "objective": "expected"}, headers=h)
        assert bad.status_code == 422 and "explicit probability" in bad.json()["message"]
        kinds = [e["kind"] for e in c.get("/api/replay/timeline", headers=h).json()["events"]]
        assert "decision_run" in kinds


def test_api_raw_solve():
    with TestClient(app) as c:
        r = c.post("/api/decision/solve", json=prob(y=3).model_dump(mode="json"))
        assert r.status_code == 200 and r.json()["engine"] == D.ENGINE
