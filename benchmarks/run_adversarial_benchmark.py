"""Adversarial Evidence Engine benchmark: Z3 Optimize versus exhaustive enumeration.

    backend/.venv/bin/python benchmarks/run_adversarial_benchmark.py [N]

For N random small problems (default 300; fixed seed), every objective is solved on
both sides of the decision (passing and failing worlds) and compared with the best
value found by enumerating every feasible assignment of the unknown outcomes
(app/engines/adversarial.enumerate_problem). Each comparison checks the side's
feasibility status and, when feasible, that the returned world is feasible under
the independent checker and attains the enumerated optimum exactly.
Results: benchmarks/results/adversarial.json.
"""
from __future__ import annotations

import json
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.engines.adversarial import (FREE_OBJECTIVES, REFERENCE_OBJECTIVES, AdvProblem, enumerate_problem,  # noqa: E402
                                     margin_of, solve)

SEED = 20261222
THRESHOLDS = ["1/4", "1/3", "2/5", "1/2", "3/5", "2/3", "3/4", "4/5"]


def random_problem(rng: random.Random, objective: str) -> AdvProblem:
    k = rng.randint(1, 3)
    groups, ref = [], {}
    for i in range(k):
        m = rng.randint(0, 6)
        on = rng.randint(0, 6)
        oy = rng.randint(0, on)
        lo, hi = "0", "1"
        if rng.random() < 0.4:
            a, b = sorted([rng.randint(0, 4), rng.randint(0, 4)])
            lo, hi = f"{a}/4", f"{b}/4"
        g = {"name": f"g{i}", "m": m, "observed_n": on, "observed_y": oy, "min_rate": lo, "max_rate": hi,
             "weight": rng.randint(1, 4)}
        groups.append(g)
    other_n = rng.randint(0, 3)
    N = sum(g["m"] + g["observed_n"] for g in groups) + other_n
    if N == 0:
        groups[0]["observed_n"] = groups[0]["observed_y"] = 1
        N = 1
    y = sum(g["observed_y"] for g in groups) + rng.randint(0, other_n)
    conds = [{"label": "overall", "groups": None, "op": rng.choice([">=", ">", "<=", "<"]), "threshold": rng.choice(THRESHOLDS)}]
    if rng.random() < 0.35:
        gi = [g["name"] for g in groups if g["m"] + g["observed_n"] > 0]
        if gi:
            conds.append({"label": "subgroup", "groups": [rng.choice(gi)], "op": rng.choice([">=", "<="]), "threshold": rng.choice(THRESHOLDS)})
    p = {"N": N, "y": y, "groups": groups, "conditions": conds, "objective": objective}
    if objective in REFERENCE_OBJECTIVES or rng.random() < 0.3:
        import math
        from fractions import Fraction as F
        for g in groups:
            lo = math.ceil(F(g["min_rate"]) * g["m"]); hi = math.floor(F(g["max_rate"]) * g["m"])
            if lo > hi:
                g["min_rate"], g["max_rate"], lo, hi = "0", "1", 0, g["m"]
            ref[g["name"]] = rng.randint(lo, hi)
        p["reference"] = ref
        if rng.random() < 0.2:
            groups[0]["locked"] = True
    else:
        import math
        from fractions import Fraction as F
        for g in groups:
            if math.ceil(F(g["min_rate"]) * g["m"]) > math.floor(F(g["max_rate"]) * g["m"]):
                g["min_rate"], g["max_rate"] = "0", "1"
    if rng.random() < 0.15:
        tot = sum(g["m"] for g in groups)
        a = rng.randint(0, tot); b = rng.randint(a, tot)
        if ref:   # the stated range must contain the reference world
            s_ref = sum(ref.values()); a, b = min(a, s_ref), max(b, s_ref)
        p["unknown_positive_range"] = (a, b)
    return AdvProblem(**p)


def metric(p: AdvProblem, side_res: dict, objective: str):
    w = side_res["world"]
    if objective == "min_changes":
        return side_res["flips"]
    if objective == "min_weighted_change":
        return side_res["weighted_flips"]
    if objective == "min_groups_affected":
        return len(side_res["groups_affected"])
    return margin_of(p, w)


def main(n: int = 300) -> dict:
    rng = random.Random(SEED)
    objectives = list(REFERENCE_OBJECTIVES) + list(FREE_OBJECTIVES)
    per: dict[str, list[bool]] = {o: [] for o in objectives}
    failures, times, unknown = [], [], 0
    for i in range(n):
        for obj in objectives:
            p = random_problem(rng, obj)
            t0 = time.perf_counter()
            r = solve(p)
            times.append((time.perf_counter() - t0) * 1000)
            ref = enumerate_problem(p)
            if obj == "max_world_difference":
                pair = r["pair"]
                if pair["status"] == "unknown":
                    unknown += 1
                    continue
                ok = (pair["status"] == "sat") == (ref["max_world_difference"] is not None)
                if ok and pair["status"] == "sat":
                    ok = pair["pass_world"]["verified"] and pair["fail_world"]["verified"] and pair["pass_world"]["passes"] and \
                        not pair["fail_world"]["passes"] and pair["distance"] == ref["max_world_difference"]
                per[obj].append(ok)
                if not ok:
                    failures.append({"case": i, "objective": obj, "problem": p.model_dump(mode="json")})
                continue
            for side in ("pass", "fail"):
                s = r[side]
                if s["status"] == "unknown":
                    unknown += 1
                    continue
                exp = ref[side]
                ok = (s["status"] == "sat") == (exp is not None)
                if ok and exp is not None:
                    ok = s["verified"] and s["passes"] == (side == "pass") and metric(p, s, obj) == exp[obj]
                per[obj].append(ok)
                if not ok:
                    failures.append({"case": i, "objective": obj, "side": side, "problem": p.model_dump(mode="json")})
    total = sum(len(v) for v in per.values())
    agree = sum(sum(v) for v in per.values())
    return {"benchmark": "adversarial_vs_enumeration", "seed": SEED, "problems_per_objective": n,
            "objectives": objectives, "comparisons": total, "agreements": agree, "disagreements": total - agree,
            "solver_unknown": unknown, "by_objective": {k: {"compared": len(v), "agree": sum(v)} for k, v in per.items()},
            "solve_ms": {"median": round(statistics.median(times), 2), "p95": round(sorted(times)[int(0.95 * len(times)) - 1], 2), "max": round(max(times), 2)},
            "failures": failures[:10]}


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    res = main(n)
    if n == 300:
        (ROOT / "benchmarks" / "results" / "adversarial.json").write_text(json.dumps(res, indent=2))
    print(json.dumps({k: v for k, v in res.items() if k != "failures"}, indent=2))
    if res["failures"]:
        print("FIRST FAILURE:", json.dumps(res["failures"][0])[:1500])
