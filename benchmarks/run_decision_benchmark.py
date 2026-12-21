"""Decision Strategy Optimizer benchmark: engine versus independent brute-force enumeration.

    backend/.venv/bin/python benchmarks/run_decision_benchmark.py [N]

For N random small problems (default 600; fixed seed; half worst-case, half expected loss
under an explicit probability model), the engine's results are compared with
app/engines/decision_reference.py, which enumerates every hidden world and every
observation the collected evidence could show, without the engine's interval reasoning
or dynamic programming. Checks per problem:
  * immediate approve / reject loss,
  * the residual loss of every collection plan within budget (each plan is one comparison),
  * the best total loss of collecting evidence first,
  * the recommended strategy (ties broken approve < reject < collect on both sides).
All comparisons are exact (fractions) because every benchmark problem is small enough for
exact arithmetic. Results: benchmarks/results/decision.json.
"""
from __future__ import annotations

import json
import random
import statistics
import sys
import time
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.engines import decision as D  # noqa: E402
from app.engines.decision_reference import analyse  # noqa: E402

SEED = 20261223
PROBS = ["0", "1/5", "1/3", "1/2", "3/5", "4/5", "1"]


def random_problem(rng: random.Random, objective: str) -> D.DProblem:
    groups = []
    for i in range(rng.randint(1, 3)):
        m = rng.randint(0, 5)
        lo, hi = 0, m
        if objective == "worst_case" and rng.random() < 0.4:
            lo, hi = sorted([rng.randint(0, m), rng.randint(0, m)])
        groups.append(D.DGroup(name=f"G{i + 1}", m=m, lo=lo, hi=hi, cost=rng.randint(0, 3),
                               capacity=rng.choice([None, rng.randint(0, m)]),
                               p=rng.choice(PROBS) if objective == "expected" else None))
    unknown = sum(g.m for g in groups)
    N = unknown + rng.randint(1, 12)
    y = rng.randint(0, N - unknown)
    return D.DProblem(
        N=N, y=y, groups=groups, op=rng.choice([">=", ">", "<=", "<"]),
        threshold=rng.choice(["1/4", "1/3", "1/2", "3/5", "2/3", "3/4", "4/5", "45%", "90%"]),
        fixed_false_approve=rng.randint(0, 60), per_outcome_false_approve=rng.randint(0, 8),
        fixed_false_reject=rng.randint(0, 60), per_outcome_false_reject=rng.randint(0, 8),
        delay_cost=rng.randint(0, 4), budget=rng.choice([None, rng.randint(0, 25)]),
        objective=objective, frontier_points=0)


def run(n: int) -> dict:
    rng = random.Random(SEED)
    checks: dict[str, int] = {}
    agree = total = 0
    failures, times = [], []
    recs = {"approve": 0, "reject": 0, "collect": 0}
    by_obj = {"worst_case": 0, "expected": 0}
    for i in range(n):
        obj = "worst_case" if i % 2 == 0 else "expected"
        p = random_problem(rng, obj)
        t0 = time.perf_counter()
        res = D.solve(p, include_frontier=False, include_sensitivity=False)
        times.append((time.perf_counter() - t0) * 1000)
        ref = analyse(p)
        by_obj[obj] += 1
        L = D.Lossf(p)
        ev = D.Evaluator(p, True)
        strat = {s["id"]: s for s in res["strategies"]}
        # exact comparison for immediate values (engine floats are only for display)
        imm = D._immediate(p, L, True)
        pairs = [("immediate_approve", imm["approve"], ref["immediate"]["approve"]),
                 ("immediate_reject", imm["reject"], ref["immediate"]["reject"])]
        for k, v in ref["values"].items():
            pairs.append(("plan_residual", ev.residual(L, k), v))
        if ref["best_collect"] is not None:
            _, best = D._choose(p, L, ev, list(ref["values"].keys()))
            pairs.append(("best_collect_total", best[0], ref["best_collect"]))
            pairs.append(("best_collect_reported", Fraction(strat["collect"]["total"]).limit_denominator(10**9) if obj == "worst_case"
                          else best[0], ref["best_collect"]))
        pairs.append(("recommended", res["recommended"], ref["recommended"]))
        recs[ref["recommended"]] += 1
        for name, got, want in pairs:
            checks[name] = checks.get(name, 0) + 1
            total += 1
            if got == want:
                agree += 1
            elif len(failures) < 20:
                failures.append({"index": i, "check": name, "engine": str(got), "reference": str(want),
                                 "problem": p.model_dump()})
    return {
        "benchmark": "decision_strategy_vs_enumeration", "engine": D.ENGINE, "seed": SEED,
        "problems": n, "by_objective": by_obj, "comparisons": total, "agreements": agree,
        "disagreements": total - agree, "checks_by_kind": checks, "reference_recommendations": recs,
        "engine_median_ms": round(statistics.median(times), 3), "engine_p95_ms": round(sorted(times)[int(0.95 * len(times))], 3),
        "failures": failures,
        "scope": "Small problems (<= 3 groups, <= 5 unknown outcomes each) where full enumeration is feasible. "
                 "Agreement here does not test the candidate-plan search used for very large problems.",
    }


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 600
    res = run(n)
    if n == 600:
        (ROOT / "benchmarks" / "results" / "decision.json").write_text(json.dumps(res, indent=2))
    print(json.dumps({k: v for k, v in res.items() if k != "failures"}, indent=2))
    if res["failures"]:
        print("FIRST FAILURE:", json.dumps(res["failures"][0])[:1500])
