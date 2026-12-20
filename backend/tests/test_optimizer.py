"""Evidence Collection Optimizer: exact closed forms and solver results against brute force."""
import itertools
import random
from fractions import Fraction as F

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.engines.core import satisfies
from app.engines.optimizer import (OptGroup, OptimizerError, OptProblem, analyse, decision_after, enumerate_best,
                                   illustrative_probabilities, plan_cost, remaining_width, solve, strategy_cheapest_first,
                                   strategy_proportional, strategy_random)


def _brute_remaining_width(m, L, U, n):
    """Max over every feasible outcome of the collected n of the remaining width of the group's positives."""
    best = -1
    for z in range(0, n + 1):            # positives among the collected
        lo_r, hi_r = max(0, L - z), min(m - n, U - z)
        if lo_r > hi_r:
            continue                      # outcome inconsistent with the assumption
        best = max(best, hi_r - lo_r)
    return best


@settings(max_examples=400, deadline=None)
@given(st.integers(0, 14), st.data())
def test_guaranteed_width_closed_form_matches_enumeration(m, data):
    L = data.draw(st.integers(0, m))
    U = data.draw(st.integers(L, m))
    n = data.draw(st.integers(0, m))
    g = OptGroup("g", m, min_rate=F(L, m) if m else F(0), max_rate=F(U, m) if m else F(1))
    assert (g.L, g.U) == (L, U)
    assert remaining_width(g, n) == _brute_remaining_width(m, L, U, n)


def _random_problem(rng, objective):
    groups = []
    for i in range(rng.randint(1, 3)):
        m = rng.randint(0, 7)
        lo = F(rng.randint(0, 3), 4) if rng.random() < 0.5 else F(0)
        hi = max(lo, F(rng.randint(1, 4), 4)) if rng.random() < 0.5 else F(1)
        g = OptGroup(f"g{i}", m, cost=rng.randint(1, 5), cap=rng.choice([None, rng.randint(0, m)]),
                     minimum=rng.choice([0, 0, 0, 1]), weight=rng.randint(0, 3), min_rate=lo, max_rate=hi)
        if g.L > g.U:
            g.min_rate, g.max_rate = F(0), F(1)
        groups.append(g)
    unknown = sum(g.m for g in groups)
    N = unknown + rng.randint(1, 10)
    y = rng.randint(0, N - unknown)
    p = OptProblem(N=N, y=y, groups=groups, budget=rng.randint(0, 30), objective=objective,
                   operator=rng.choice([">=", ">", "<=", "<"]), threshold=F(rng.randint(0, 20), 20))
    if objective == "min_cost_target_width":
        p.target_width = rng.randint(0, sum(g.width for g in groups))
    if objective == "min_cost_decision_reachable":
        p.decision_side = rng.choice(["met", "not_met"])
        p.budget = None
    return p


@pytest.mark.parametrize("objective", ["max_width_reduction", "min_cost_target_width", "min_cost_decision_reachable"])
def test_solver_matches_exhaustive_enumeration(objective):
    rng = random.Random(f"opt-{objective}")
    checked = 0
    for _ in range(300):
        p = _random_problem(rng, objective)
        try:
            p.validate()
        except OptimizerError:
            continue
        ref = enumerate_best(p)
        got = solve(p)
        if ref is None:
            assert got["status"] == "infeasible", (p, got)
            continue
        assert got["status"] == "optimal" and got["verified"], (p, got)
        if objective == "max_width_reduction":
            assert (got["value"], -got["cost"]) == (ref["value"], -ref["cost"])
            assert plan_cost(p, got["plan"]) <= p.budget
        else:
            assert got["cost"] == ref["cost"]
        checked += 1
    assert checked > 150


def test_decision_reachability_matches_outcome_enumeration():
    rng = random.Random(7)
    for _ in range(300):
        p = _random_problem(rng, "max_width_reduction")
        try:
            p.validate()
        except OptimizerError:
            continue
        plan = {g.name: rng.randint(0, g.capacity) for g in p.groups}
        d = decision_after(p, plan)
        met_seen = not_seen = False
        # every outcome of the collected observations consistent with the assumptions
        per_group = []
        for g in p.groups:
            n = plan[g.name]
            per_group.append([z for z in range(n + 1) if max(0, g.L - z) <= min(g.m - n, g.U - z)])
        for zs in itertools.product(*per_group):
            lo = p.y + sum(max(z, g.L) for z, g in zip(zs, p.groups))
            hi = p.y + sum(min(z + g.m - plan[g.name], g.U) for z, g in zip(zs, p.groups))
            ok = [satisfies(k, p.N, p.operator, p.threshold) for k in range(lo, hi + 1)]
            met_seen |= all(ok)
            not_seen |= not any(ok)
        assert d["met_reachable"] == met_seen, (p, plan, d)
        assert d["not_met_reachable"] == not_seen, (p, plan, d)


def test_extreme_outcome_windows_match_enumeration():
    """The two extreme landing positions of the remaining interval are exactly the lowest and the
    highest interval over every possible outcome, and none is wider than the guaranteed width."""
    from app.engines.optimizer import bounds_after_extremes
    rng = random.Random(11)
    checked = 0
    for _ in range(300):
        p = _random_problem(rng, "max_width_reduction")
        try:
            p.validate()
        except OptimizerError:
            continue
        plan = {g.name: rng.randint(0, g.capacity) for g in p.groups}
        b = bounds_after_extremes(p, plan)
        per_group = [[z for z in range(plan[g.name] + 1) if max(0, g.L - z) <= min(g.m - plan[g.name], g.U - z)] for g in p.groups]
        intervals = []
        for zs in itertools.product(*per_group):
            lo = p.y + sum(max(z, g.L) for z, g in zip(zs, p.groups))
            hi = p.y + sum(min(z + g.m - plan[g.name], g.U) for z, g in zip(zs, p.groups))
            intervals.append((lo, hi))
            assert hi - lo <= b["width_after_records"]
        assert min(intervals) == tuple(b["if_all_negative_records"]), (p, plan)
        assert max(intervals) == tuple(b["if_all_positive_records"]), (p, plan)
        assert max(hi - lo for lo, hi in intervals) == b["width_after_records"]  # the guarantee is tight
        checked += 1
    assert checked > 100


def test_aldermoor_decision_needs_604_favourable_follow_ups():
    p = OptProblem(N=1000, y=196, groups=[OptGroup("All", 800)], budget=603, operator=">=", threshold=F(4, 5))
    d = decision_after(p, {"All": 603})
    assert d["met_reachable"] is False and d["not_met_reachable"] is True
    assert d["count_rules"]["not_met_if_positives_at_most"] == 406  # 196 + z + 197 < 800
    d2 = decision_after(p, {"All": 604})
    assert d2["met_reachable"] is True and d2["count_rules"]["met_if_positives_at_least"] == 604
    assert d2["always_resolved"] is False
    assert decision_after(p, {"All": 800})["always_resolved"] is True
    r = solve(OptProblem(N=1000, y=196, groups=[OptGroup("All", 800)], objective="min_cost_decision_reachable",
                         operator=">=", threshold=F(4, 5), decision_side="met"))
    assert r["plan"] == {"All": 604}
    r = solve(OptProblem(N=1000, y=196, groups=[OptGroup("All", 800)], objective="min_cost_decision_reachable",
                         operator=">=", threshold=F(4, 5), decision_side="not_met"))
    assert r["plan"] == {"All": 197}


def test_infeasible_problems_are_reported_with_reasons():
    g = [OptGroup("A", 10, cost=5, minimum=4)]
    r = solve(OptProblem(N=20, y=0, groups=g, budget=10))
    assert r["status"] == "infeasible" and "cost 20" in r["reason"]
    r = solve(OptProblem(N=20, y=0, groups=[OptGroup("A", 10, cap=3, minimum=5)], budget=100))
    assert r["status"] == "infeasible" and "requires 5" in r["reason"]
    r = solve(OptProblem(N=20, y=0, groups=[OptGroup("A", 10, cap=4)], objective="min_cost_target_width", target_width=2))
    assert r["status"] == "infeasible" and "worst-case width of 6" in r["reason"]
    r = solve(OptProblem(N=100, y=10, groups=[OptGroup("A", 50)], objective="min_cost_decision_reachable",
                         operator=">=", threshold=F(9, 10)))
    assert r["status"] == "infeasible"
    with pytest.raises(OptimizerError):
        OptProblem(N=10, y=5, groups=[OptGroup("A", 8)]).validate()  # 5 + 8 > 10
    with pytest.raises(OptimizerError):
        OptProblem(N=10, y=0, groups=[OptGroup("A", 3, min_rate=F(1, 2), max_rate=F(1, 2))]).validate()  # no integer in [1.5]


def test_strategies_respect_budget_and_optimized_is_never_worse():
    rng = random.Random(11)
    for _ in range(80):
        p = _random_problem(rng, "max_width_reduction")
        try:
            p.validate()
        except OptimizerError:
            continue
        opt = solve(p)
        if opt["status"] != "optimal":
            continue
        for plan in (strategy_cheapest_first(p), strategy_proportional(p)):
            if all(plan[g.name] >= g.minimum for g in p.groups) and plan_cost(p, plan) <= p.budget:
                assert sum(g.weight * (g.width - remaining_width(g, plan[g.name])) for g in p.groups) <= opt["value"]
        rnd = strategy_random(p, 3, reps=20)
        assert rnd["mean_cost"] <= p.budget and rnd["max_value"] <= opt["value"] + max(0, 0) or rnd["share_meeting_minimums"] < 1


def test_greedy_is_suboptimal_when_assumptions_create_slack():
    # A: confirmed >= 50% positive among its 100 unknowns: the first 50 follow-ups buy no guaranteed reduction.
    p = OptProblem(N=400, y=50, budget=60, groups=[OptGroup("A", 100, cost=1, min_rate=F(1, 2)), OptGroup("B", 100, cost=2)])
    cheap = strategy_cheapest_first(p)
    assert cheap == {"A": 60, "B": 0}
    r = analyse(p, curve=False)
    opt = r["optimal"]
    assert opt["plan"] == {"A": 0, "B": 30} and opt["value"] == 30
    assert next(s for s in r["strategies"] if s["strategy"] == "cheapest_first")["value"] == 10


def test_illustrative_probabilities_are_labelled_and_coherent():
    p = OptProblem(N=1000, y=196, groups=[OptGroup("All", 800, observed_n=200, observed_y=196)], operator=">=", threshold=F(4, 5))
    out = illustrative_probabilities(p, {"All": 700})
    assert out and "assumption" in out["warning"]
    assert abs(out["p_established_met"] + out["p_established_not_met"] + out["p_still_undetermined"] - 1) < 1e-6
    assert illustrative_probabilities(p, {"All": 603})["p_established_met"] == 0  # 604 positives needed
    boxed = OptProblem(N=1000, y=196, groups=[OptGroup("All", 800, min_rate=F(1, 10))], operator=">=", threshold=F(4, 5))
    assert illustrative_probabilities(boxed, {"All": 700}) is None  # only offered without rate assumptions


def test_plan_is_canonical_whatever_the_solver_did_before():
    # Investigation Replay re-computes plans, so equal inputs must give the identical plan even
    # when many plans tie on every objective (here: equal costs, widths and weights).
    p = OptProblem(N=1000, y=100, budget=90, groups=[OptGroup(name=f"G{i}", m=150) for i in range(5)])
    first = solve(p)["plan"]
    for other in (OptProblem(N=500, y=10, budget=77, groups=[OptGroup(name="X", m=300, cost=3), OptGroup(name="Y", m=90)]),
                  OptProblem(N=1000, y=100, budget=91, groups=[OptGroup(name=f"G{i}", m=150) for i in range(5)])):
        solve(other)
        assert solve(p)["plan"] == first
    assert sum(first.values()) == 90 and max(first.values()) - min(first.values()) <= 1   # still spread evenly
