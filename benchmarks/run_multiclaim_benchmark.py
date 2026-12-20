"""Multi-Claim Reality Engine benchmark: Z3 engine versus brute-force enumeration.

    backend/.venv/bin/python benchmarks/run_multiclaim_benchmark.py [N]

For N random small specifications (default 600; seed fixed below) the engine's
answers are compared with exhaustive enumeration of every integer world
(app/engines/mc_reference.py, which uses no solver):

- consistency status (sat/unsat),
- every returned witness world re-checked with exact arithmetic,
- exact min/max size and positive count of every group (consistent cases),
- every decision verdict (established / refuted / not established),
- the reported conflict is unsatisfiable and inclusion-minimal,
- the minimum-cardinality conflict size,
- the minimum weighted repair cost, and every alternative repair's cost.

A solver 'unknown' (possible only for non-linear rate comparisons) is counted
separately, never as agreement. Results: benchmarks/results/multiclaim.json.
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
from app.engines import mc_reference as ref  # noqa: E402
from app.engines.multiclaim import parse_rational, required_slack, solve  # noqa: E402

SEED = 20261220


def compare(spec, nmax) -> tuple[list[tuple[str, bool]], dict]:
    t0 = time.perf_counter()
    r = solve(spec)
    eng_ms = (time.perf_counter() - t0) * 1000
    R = ref.analyse(spec, nmax)
    checks: list[tuple[str, bool]] = []
    info = {"status": r["status"], "ref_consistent": R["consistent"], "engine_ms": eng_ms, "worlds": R["worlds"]}
    if r["status"] not in ("sat", "unsat"):
        return [], {**info, "unknown": True}
    checks.append(("status", (r["status"] == "sat") == R["consistent"]))
    if r["status"] == "sat" and R["consistent"]:
        checks.append(("witness_verified", bool(r["witness"]["verified"])))
        for g, rg in r["groups"].items():
            for k in ("n", "p"):
                if rg[k].get("status") == "not_computed":   # non-linear comparison: engine says so explicitly
                    info["ranges_not_computed"] = info.get("ranges_not_computed", 0) + 1
                    continue
                checks.append((f"range_{k}", [rg[k].get("min"), rg[k].get("max")] == R["ranges"][g][k]))
        for d in r["decisions"]:
            checks.append(("decision", d["verdict"] == R["decisions"][d["id"]]))
            for key in ("pass_world", "fail_world"):
                if d[key]["world"] is not None:
                    checks.append(("decision_world_verified", bool(d[key].get("verified"))))
    elif r["status"] == "unsat" and not R["consistent"]:
        conflict = r["conflict"]["claims"]
        if r["conflict"]["inclusion_minimal"]:
            checks.append(("mus_unsat_and_minimal", ref.is_mus(R, conflict)))
        else:
            checks.append(("conflict_unsat", not R["sat"](conflict)))
        if r.get("substantive_conflict"):
            checks.append(("substantive_conflict_unsat", not R["sat"](r["substantive_conflict"]["claims"])))
        mc = r["minimum_conflict"]
        if mc["status"] == "minimum":
            checks.append(("min_cardinality", mc["size"] == R["min_conflict_size"]))
        rp = r["repair"]
        if rp["status"] in ("optimal", "feasible"):
            if rp["status"] == "optimal":
                checks.append(("repair_optimum", R["best_repair"] is not None and Fraction(rp["objective"]) == R["best_repair"]))
            for alt in rp["repairs"]:
                cost = Fraction(0)
                for ch in alt["changes"]:
                    c = R["by_id"][ch["claim_id"]]
                    cost += parse_rational(c.removal_cost, allow_percent=False) if ch["removed"] else parse_rational(c.weight, allow_percent=False) * ch["adjustment"]
                checks.append(("repair_alternative", alt["verified"] and cost == Fraction(rp["objective"])))
        elif rp["status"] == "infeasible":
            checks.append(("repair_infeasible", R["best_repair"] is None))
    return checks, info


def main(n: int = 600) -> dict:
    rng = random.Random(SEED)
    per_check: dict[str, list[bool]] = {}
    failures, unknown, times, sat_n, unsat_n, worlds, skipped_ranges = [], 0, [], 0, 0, 0, 0
    for i in range(n):
        spec, nmax = ref.random_spec(rng, i)
        checks, info = compare(spec, nmax)
        times.append(info["engine_ms"])
        worlds += info["worlds"]
        skipped_ranges += info.get("ranges_not_computed", 0)
        if info.get("unknown"):
            unknown += 1
            continue
        sat_n += info["status"] == "sat"
        unsat_n += info["status"] == "unsat"
        for name, ok in checks:
            per_check.setdefault(name, []).append(ok)
            if not ok:
                failures.append({"case": i, "check": name, "spec": spec.model_dump(mode="json")})
    total = sum(len(v) for v in per_check.values())
    agree = sum(sum(v) for v in per_check.values())
    out = {
        "benchmark": "multiclaim_vs_enumeration", "seed": SEED, "specs_attempted": n, "specs_compared": n - unknown,
        "solver_unknown": unknown, "consistent_specs": sat_n, "inconsistent_specs": unsat_n,
        "comparisons": total, "agreements": agree, "disagreements": total - agree,
        "by_check": {k: {"compared": len(v), "agree": sum(v)} for k, v in sorted(per_check.items())},
        "worlds_enumerated": worlds, "ranges_not_computed_nonlinear": skipped_ranges,
        "engine_ms": {"median": round(statistics.median(times), 2), "p95": round(sorted(times)[int(0.95 * len(times)) - 1], 2), "max": round(max(times), 2)},
        "failures": failures[:20],
    }
    return out


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 600
    res = main(n)
    dest = ROOT / "benchmarks" / "results" / "multiclaim.json"
    if n == 600:
        dest.write_text(json.dumps(res, indent=2))
    print(json.dumps({k: v for k, v in res.items() if k != "failures"}, indent=2))
    if res["failures"]:
        print("FIRST FAILURE:", json.dumps(res["failures"][0])[:1500])
