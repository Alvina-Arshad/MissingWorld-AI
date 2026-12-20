"""Evidence Collection Optimizer benchmark.

    backend/.venv/bin/python benchmarks/run_optimizer_benchmark.py

1. Exactness: the Z3 plan versus exhaustive enumeration of every integer plan, on random
   small problems, for all three objectives (value and cost must match exactly; every Z3
   plan is re-checked with plain integer arithmetic).
2. Strategy comparison on random medium problems in four regimes. Values are the
   guaranteed (worst-case) reduction of the identification interval, weighted by priority.
3. Case studies on the built-in investigations.

Evaluation seed differs from the unit-test seeds. Results: benchmarks/results/optimizer.json.
"""
from __future__ import annotations

import json
import random
import statistics
import sys
import time
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.engines.optimizer import (OptGroup, OptimizerError, OptProblem, decision_after, enumerate_best, plan_cost,  # noqa: E402
                                   plan_value, solve, strategy_cheapest_first, strategy_proportional, strategy_random)

SEED = 20261221


def small_problem(rng: random.Random, objective: str) -> OptProblem:
    groups = []
    for i in range(rng.randint(1, 3)):
        m = rng.randint(0, 8)
        lo, hi = F(0), F(1)
        if rng.random() < 0.5:
            lo = F(rng.randint(0, 4), 8)
            hi = max(lo, F(rng.randint(2, 8), 8))
        g = OptGroup(f"g{i}", m, cost=rng.randint(1, 6), cap=rng.choice([None, None, rng.randint(0, m)]),
                     minimum=rng.choice([0, 0, 0, 1, 2]), weight=rng.randint(0, 3), min_rate=lo, max_rate=hi)
        if g.L > g.U:
            g.min_rate, g.max_rate = F(0), F(1)
        groups.append(g)
    unknown = sum(g.m for g in groups)
    N = unknown + rng.randint(1, 12)
    p = OptProblem(N=N, y=rng.randint(0, N - unknown), groups=groups, budget=rng.randint(0, 40), objective=objective,
                   operator=rng.choice([">=", ">", "<=", "<"]), threshold=F(rng.randint(0, 40), 40))
    if objective == "min_cost_target_width":
        p.target_width = rng.randint(0, max(0, sum(g.width for g in groups)))
    if objective == "min_cost_decision_reachable":
        p.decision_side, p.budget = rng.choice(["met", "not_met"]), None
    return p


def suite_exactness(rng: random.Random, per_objective: int) -> dict:
    out = {}
    for objective in ("max_width_reduction", "min_cost_target_width", "min_cost_decision_reachable"):
        agree = cases = infeasible = verified = 0
        times = []
        failures = []
        while cases < per_objective:
            p = small_problem(rng, objective)
            try:
                p.validate()
            except OptimizerError:
                continue
            cases += 1
            ref = enumerate_best(p)
            got = solve(p)
            times.append(got["execution_ms"])
            if ref is None:
                ok = got["status"] == "infeasible"
                infeasible += ok
            else:
                ok = got["status"] == "optimal" and got["verified"] and got["cost"] == ref["cost"] and \
                    (objective != "max_width_reduction" or got["value"] == ref["value"])
                verified += bool(got.get("verified"))
            agree += ok
            if not ok and len(failures) < 5:
                failures.append({"problem": repr(p), "reference": ref, "solver": got})
        times.sort()
        out[objective] = {"cases": cases, "agree_with_enumeration": agree, "infeasible_correctly_reported": infeasible,
                          "solutions_verified": verified, "median_ms": round(statistics.median(times), 3),
                          "p95_ms": round(times[int(0.95 * (len(times) - 1))], 3), "failures": failures}
    return out


def medium_problem(rng: random.Random, regime: str) -> OptProblem:
    groups = []
    for i in range(rng.randint(2, 6)):
        m = rng.randint(50, 2000)
        g = OptGroup(f"g{i}", m, cost=rng.randint(1, 20), observed_n=0, observed_y=0)
        if regime in ("priorities", "everything"):
            g.weight = rng.randint(1, 3)
        if regime in ("ranges", "everything") and rng.random() < 0.6:
            lo = F(rng.randint(0, 6), 10)
            g.min_rate, g.max_rate = lo, max(lo, F(rng.randint(5, 10), 10))
        if regime == "everything" and rng.random() < 0.3:
            g.minimum = rng.randint(0, m // 10)
        groups.append(g)
    unknown = sum(g.m for g in groups)
    N = unknown + rng.randint(100, 5000)
    full = sum(g.cost * g.m for g in groups)
    budget = int(full * rng.uniform(0.1, 0.6))
    return OptProblem(N=N, y=rng.randint(0, N - unknown), groups=groups, budget=budget)


def suite_strategies(rng: random.Random, per_regime: int) -> dict:
    out = {}
    for regime in ("no_assumptions_equal_priority", "priorities", "ranges", "everything"):
        stats = {k: {"ratios": [], "optimal": 0, "violates_minimums": 0} for k in ("cheapest_first", "proportional", "random_mean")}
        done = 0
        while done < per_regime:
            p = medium_problem(rng, regime)
            try:
                p.validate()
            except OptimizerError:
                continue
            opt = solve(p)
            if opt["status"] != "optimal" or opt["value"] == 0:
                continue
            done += 1
            plans = {"cheapest_first": strategy_cheapest_first(p), "proportional": strategy_proportional(p)}
            for k, pl in plans.items():
                v = plan_value(p, pl)
                stats[k]["ratios"].append(v / opt["value"])
                stats[k]["optimal"] += v == opt["value"]
                stats[k]["violates_minimums"] += any(pl[g.name] < g.minimum for g in p.groups)
                assert plan_cost(p, pl) <= p.budget
            rnd = strategy_random(p, rng.randint(0, 10 ** 9), reps=30)
            stats["random_mean"]["ratios"].append(rnd["mean_value"] / opt["value"])
            stats["random_mean"]["optimal"] += rnd["mean_value"] == opt["value"]
            stats["random_mean"]["violates_minimums"] += rnd["share_meeting_minimums"] < 1
        out[regime] = {"problems": done, **{k: {"mean_share_of_optimal_reduction": round(statistics.mean(v["ratios"]), 4),
                                                "worst_share_of_optimal_reduction": round(min(v["ratios"]), 4),
                                                "problems_where_optimal": v["optimal"],
                                                "problems_violating_required_minimums": v["violates_minimums"]}
                                            for k, v in stats.items()}}
    return out


def case_studies() -> dict:
    from fastapi.testclient import TestClient
    from app.main import app

    out = {}
    with TestClient(app) as c:
        h = {"X-MW-Session": "benchmark-optimizer-01"}
        for demo in ("aldermoor", "uci-mnar"):
            d = c.get(f"/api/demos/{demo}").json()
            req = {"claim": {**d["claim"], "status": "confirmed"}, "mapping": d["mapping"]}
            row = {}
            for side in ("met", "not_met"):
                r = c.post("/api/optimizer/plan", json={"analysis": req, "objective": "min_cost_decision_reachable",
                                                        "decision_side": side, "budget_curve": False}, headers=h).json()
                row[f"min_follow_ups_for_{side}_to_become_possible"] = None if r["optimal"] is None else r["optimal"]["cost"]
            r = c.post("/api/optimizer/plan", json={"analysis": req, "budget": 100, "budget_curve": False}, headers=h).json()
            row["population"] = r["population"]
            row["width_now"] = r["bounds"]["width_now"]
            row["guaranteed_width_after_100_follow_ups"] = r["bounds"]["width_after"]
            out[demo] = row
    return out


def main() -> None:
    rng = random.Random(SEED)
    t0 = time.time()
    res = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seed": SEED,
           "exactness": suite_exactness(rng, 300), "strategies": suite_strategies(rng, 150), "case_studies": case_studies()}
    res["total_seconds"] = round(time.time() - t0, 1)
    (ROOT / "benchmarks" / "results" / "optimizer.json").write_text(json.dumps(res, indent=2))
    for k, v in res["exactness"].items():
        print(f"exactness {k:30s} {v['agree_with_enumeration']}/{v['cases']} agree  infeasible={v['infeasible_correctly_reported']} "
              f"verified={v['solutions_verified']} median={v['median_ms']}ms p95={v['p95_ms']}ms")
    for k, v in res["strategies"].items():
        print(f"strategies {k:30s} n={v['problems']} " + "  ".join(
            f"{s}: mean {v[s]['mean_share_of_optimal_reduction']:.3f} worst {v[s]['worst_share_of_optimal_reduction']:.3f} opt {v[s]['problems_where_optimal']}"
            for s in ("cheapest_first", "proportional", "random_mean")))
    print("case studies", json.dumps(res["case_studies"]))
    print(f"total {res['total_seconds']} s")
    bad = sum(v["cases"] - v["agree_with_enumeration"] for v in res["exactness"].values())
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
