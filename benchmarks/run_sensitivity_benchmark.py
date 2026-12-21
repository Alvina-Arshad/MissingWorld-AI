"""Sensitivity Laboratory benchmark: engine versus independent enumeration and exact checks.

    backend/.venv/bin/python benchmarks/run_sensitivity_benchmark.py [N]

For N random small problems (default 300; fixed seed) the engine's results are compared with
quantities computed here without the engine's formulas:
  * worst-case, confirmed-range and user-range identification intervals and verdicts, by
    enumerating every whole-number assignment of the unknown outcomes;
  * an empty user range (no whole-number world fits) must be reported as infeasible, not clamped;
  * MCAR, MAR and odds-ratio MNAR expected rates, by summing per-person probabilities with an
    algebraically different odds formula, p' = 1 / (1 + (1 - r) / (gamma r));
  * the difference-model tipping shift: the rate at delta* equals the threshold exactly;
  * the odds-ratio tipping bracket: the verdict differs on the two sides of the bracket and the
    bracket is narrow;
  * every assumption-versus-threshold matrix cell, and sampled heatmap cells.
Results: benchmarks/results/sensitivity.json.
"""
from __future__ import annotations

import itertools
import json
import random
import statistics
import sys
import time
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.engines import sensitivity as S  # noqa: E402

SEED = 20261225
OPS = {">=": lambda a, b: a >= b, ">": lambda a, b: a > b, "<=": lambda a, b: a <= b, "<": lambda a, b: a < b}


def random_problem(rng: random.Random) -> S.SProblem:
    groups, tot_m, tot_y = [], 0, 0
    for i in range(rng.randint(1, 3)):
        m, n = rng.randint(0, 6), rng.randint(0, 6)
        yv = rng.randint(0, n)
        lo, hi = 0, m
        if rng.random() < 0.4:
            lo, hi = sorted([rng.randint(0, m), rng.randint(0, m)])
        rr = None
        if rng.random() < 0.5:
            a, b = sorted([Fraction(rng.randint(0, 10), 10), Fraction(rng.randint(0, 10), 10)])
            rr = (str(a), str(b))
        groups.append(S.SGroup(name=f"G{i + 1}", m=m, observed_n=n, observed_y=yv, lo=lo, hi=hi, rate_range=rr))
        tot_m += m + n
        tot_y += yv
    extra = rng.randint(0, 6)
    extra_y = rng.randint(0, extra)
    N = tot_m + extra
    return S.SProblem(N=N, y=tot_y + extra_y, groups=groups, op=rng.choice(list(OPS)),
                      threshold=rng.choice(["1/4", "1/3", "1/2", "3/5", "2/3", "3/4", "4/5", "55%"]), resolution=9)


def enum_interval(p: S.SProblem, ranges) -> tuple | None:
    if any(r is None for r in ranges):
        return None
    vals = [p.y + sum(x) for x in itertools.product(*[range(a, b + 1) for a, b in ranges])]
    return Fraction(min(vals), p.N), Fraction(max(vals), p.N), vals


def verdict(p, t, vals):
    hs = [OPS[p.op](Fraction(v, p.N), t) for v in vals]
    return "established" if all(hs) else "refuted" if not any(hs) else "not_established"


def run(n: int) -> dict:
    rng = random.Random(SEED)
    checks: dict[str, int] = {}
    agree = total = 0
    failures, times = [], []

    def cmp(name, got, want, i, p):
        nonlocal agree, total
        checks[name] = checks.get(name, 0) + 1
        total += 1
        if got == want:
            agree += 1
        elif len(failures) < 20:
            failures.append({"index": i, "check": name, "engine": str(got), "reference": str(want), "problem": p.model_dump()})

    for i in range(n):
        p = random_problem(rng)
        S._solve_cached.cache_clear()
        t0 = time.perf_counter()
        r = S.solve(p)
        times.append((time.perf_counter() - t0) * 1000)
        t = S.Q(p.threshold)
        by = {m["id"]: m for m in r["models"]}
        known = p.N - sum(g.m for g in p.groups)
        r_all = Fraction(p.y, known) if known else None
        # intervals
        refs = {"worst_case": [(0, g.m) for g in p.groups], "confirmed": [(g.lo, g.hi) for g in p.groups]}
        if any(g.rate_range for g in p.groups):
            rr = []
            for g in p.groups:
                if g.rate_range:
                    a, b = Fraction(g.rate_range[0]), Fraction(g.rate_range[1])
                    # whole numbers x in the confirmed range whose rate x/m lies in [a, b]; no unknowns -> only x = 0
                    xs = [x for x in range(g.lo, g.hi + 1) if g.m == 0 or a <= Fraction(x, g.m) <= b]
                    rr.append((min(xs), max(xs)) if xs else None)
                else:
                    rr.append((g.lo, g.hi))
            refs["user"] = rr
        for mid, ranges in refs.items():
            e = enum_interval(p, ranges)
            if e is None:
                cmp(f"{mid}_infeasible", by[mid]["verdict"], "infeasible", i, p)
                continue
            lo, hi, vals = e
            cmp(f"{mid}_lo", Fraction(by[mid]["lo"]), lo, i, p)
            cmp(f"{mid}_hi", Fraction(by[mid]["hi"]), hi, i, p)
            cmp(f"{mid}_verdict", by[mid]["verdict"], verdict(p, t, vals), i, p)
            # matrix cells for interval rows
            row = next(x for x in r["matrix"]["rows"] if x["id"] == mid)
            ths = sorted({min(Fraction(1), max(Fraction(0), t + Fraction(k, 100))) for k in range(-15, 16, 5)})
            for th, cell in zip(ths, row["cells"]):
                cmp("matrix_interval_cell", cell, verdict(p, th, vals), i, p)

        # point models with an independent odds formula
        def mar_r(g):
            return Fraction(g.observed_y, g.observed_n) if g.observed_n else r_all

        def odds2(rv, gm):
            if rv in (0, 1):
                return rv
            return 1 / (1 + (1 - rv) / (gm * rv))
        if r_all is not None and "mcar" in by:
            cmp("mcar_rate", Fraction(by["mcar"]["lo"]), (p.y + sum(r_all * g.m for g in p.groups)) / p.N, i, p)
        if all(mar_r(g) is not None for g in p.groups):
            for mid, gm in (("mar", Fraction(1)), ("mnar_or_1/2", Fraction(1, 2)), ("mnar_or_2", Fraction(2))):
                want = (p.y + sum(odds2(mar_r(g), gm) * g.m for g in p.groups)) / p.N
                cmp(f"{mid}_rate", Fraction(by[mid]["lo"]), want, i, p)
                cmp(f"{mid}_verdict", by[mid]["verdict"], "met" if OPS[p.op](want, t) else "not_met", i, p)
            # tipping, difference model
            td = r["tipping"]["difference"]
            if td and td.get("exists"):
                d = Fraction(td["delta"])
                rate = (p.y + sum((mar_r(g) + d) * g.m for g in p.groups)) / p.N
                cmp("tipping_delta_exact", rate, t, i, p)
            # tipping, odds model: verdict flips across the bracket
            tg = r["tipping"]["odds_ratio"]
            if tg and tg.get("exists"):
                a, b = Fraction(tg["gamma_inner"]), Fraction(tg["gamma_outer"])
                va = OPS[p.op]((p.y + sum(odds2(mar_r(g), a) * g.m for g in p.groups)) / p.N, t)
                vb = OPS[p.op]((p.y + sum(odds2(mar_r(g), b) * g.m for g in p.groups)) / p.N, t)
                v1 = OPS[p.op]((p.y + sum(mar_r(g) * g.m for g in p.groups)) / p.N, t)
                cmp("tipping_gamma_bracket", (va == v1, vb != v1), (True, True), i, p)
                cmp("tipping_gamma_narrow", abs(b - a) <= Fraction(1, 10**5) * max(a, b), True, i, p)
            # heatmap rows: rate at each gamma
            for gm_f, rate_f in list(zip(r["heatmap"]["gammas"], r["heatmap"]["rate"]))[::3]:
                gm = Fraction(gm_f).limit_denominator(10**6)
                want = (p.y + sum(odds2(mar_r(g), gm) * g.m for g in p.groups)) / p.N
                cmp("heatmap_rate", abs(rate_f - float(want)) < 1e-9, True, i, p)
    return {
        "benchmark": "sensitivity_vs_enumeration", "engine": S.ENGINE, "seed": SEED, "problems": n,
        "comparisons": total, "agreements": agree, "disagreements": total - agree, "checks_by_kind": checks,
        "engine_median_ms": round(statistics.median(times), 3), "engine_p95_ms": round(sorted(times)[int(0.95 * len(times))], 3),
        "failures": failures,
        "scope": "Small problems (<= 3 groups, <= 6 unknown outcomes each). Heatmap rates are compared in floating point (1e-9); everything else exactly.",
    }


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    res = run(n)
    if n == 300:
        (ROOT / "benchmarks" / "results" / "sensitivity.json").write_text(json.dumps(res, indent=2))
    print(json.dumps({k: v for k, v in res.items() if k != "failures"}, indent=2))
    if res["failures"]:
        print("FIRST FAILURE:", json.dumps(res["failures"][0])[:1500])
