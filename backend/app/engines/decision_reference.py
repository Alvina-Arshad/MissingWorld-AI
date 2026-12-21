"""Independent brute-force reference for the Decision Strategy Optimizer (validation only).

It does not reuse the engine's interval reasoning or dynamic programming. Worst case: it enumerates
every hidden world x (positives per group within confirmed bounds) and every observation s the
collected outcomes could show in that world, groups worlds by what was observed, and takes
  max over observations of  min over actions of  max over worlds consistent with the observation.
Expected: it enumerates x ~ Binomial(m, p) per group and s | x ~ Hypergeometric (collected outcomes
are a uniformly random subset of the unknown ones), with exact fractions.
"""
from __future__ import annotations

import itertools
import math
from collections import defaultdict
from fractions import Fraction

from .decision import DProblem, _p, plan_cost


class RefLoss:
    """Loss defined directly from the rate condition, by searching every possible total.
    approve(T) = 0 if the condition holds, else F_A + a * (fewest outcome changes that would make it hold);
    reject(T)  = 0 if it fails,          else F_R + r * (fewest outcome changes that would make it fail)."""

    def __init__(self, p: DProblem):
        s = p.threshold.strip()
        t = Fraction(s.rstrip("%")) / (100 if s.endswith("%") else 1)
        ops = {">=": lambda a, b: a >= b, ">": lambda a, b: a > b, "<=": lambda a, b: a <= b, "<": lambda a, b: a < b}
        self.ok = [ops[p.op](Fraction(T, p.N), t) for T in range(p.N + 1)]
        self.p = p

    def _dist(self, T: int, want: bool) -> int:
        d = [abs(T - u) for u in range(len(self.ok)) if self.ok[u] == want]
        return min(d) if d else 0

    def approve(self, T: int) -> int:
        return 0 if self.ok[T] else self.p.fixed_false_approve + self.p.per_outcome_false_approve * self._dist(T, True)

    def reject(self, T: int) -> int:
        return 0 if not self.ok[T] else self.p.fixed_false_reject + self.p.per_outcome_false_reject * self._dist(T, False)


def _obs_range(m: int, k: int, x: int):
    return range(max(0, k - (m - x)), min(k, x) + 1)


def worst_value(p: DProblem, L: RefLoss, k) -> int:
    seen: dict[tuple, list[int]] = defaultdict(list)
    for x in itertools.product(*[range(g.lo, g.hi + 1) for g in p.groups]):
        T = p.y + sum(x)
        for s in itertools.product(*[_obs_range(g.m, kg, xg) for g, kg, xg in zip(p.groups, k, x)]):
            seen[s].append(T)
    return max(min(max(L.approve(T) for T in Ts), max(L.reject(T) for T in Ts)) for Ts in seen.values())


def expected_value(p: DProblem, L: RefLoss, k) -> Fraction:
    acc: dict[tuple, list[Fraction]] = defaultdict(lambda: [Fraction(0), Fraction(0)])
    for x in itertools.product(*[range(g.m + 1) for g in p.groups]):
        px = Fraction(1)
        for g, xg in zip(p.groups, x):
            q = _p(g)
            px *= math.comb(g.m, xg) * q**xg * (1 - q)**(g.m - xg)
        if not px:
            continue
        T = p.y + sum(x)
        for s in itertools.product(*[_obs_range(g.m, kg, xg) for g, kg, xg in zip(p.groups, k, x)]):
            ps = px
            for g, kg, xg, sg in zip(p.groups, k, x, s):
                ps *= Fraction(math.comb(xg, sg) * math.comb(g.m - xg, kg - sg), math.comb(g.m, kg))
            a = acc[s]
            a[0] += ps * L.approve(T)
            a[1] += ps * L.reject(T)
    return sum((min(a, r) for a, r in acc.values()), Fraction(0))


def analyse(p: DProblem) -> dict:
    """Best total for each strategy family and the overall optimum, by full enumeration of plans."""
    L = RefLoss(p)
    zero = tuple(0 for _ in p.groups)
    val = expected_value if p.objective == "expected" else worst_value
    imm_v = val(p, L, zero)   # with nothing collected: min over actions of the loss
    # immediate actions evaluated separately
    if p.objective == "expected":
        accA = accR = Fraction(0)
        for x in itertools.product(*[range(g.m + 1) for g in p.groups]):
            px = Fraction(1)
            for g, xg in zip(p.groups, x):
                q = _p(g)
                px *= math.comb(g.m, xg) * q**xg * (1 - q)**(g.m - xg)
            T = p.y + sum(x)
            accA += px * L.approve(T)
            accR += px * L.reject(T)
        imm = {"approve": accA, "reject": accR}
    else:
        Ts = [p.y + sum(x) for x in itertools.product(*[range(g.lo, g.hi + 1) for g in p.groups])]
        imm = {"approve": max(L.approve(T) for T in Ts), "reject": max(L.reject(T) for T in Ts)}
    assert imm_v == min(imm.values())
    best = None
    values = {}
    for k in itertools.product(*[range(g.capacity + 1) for g in p.groups]):
        if not any(k):
            continue
        c = plan_cost(p, k)
        if p.budget is not None and c > p.budget:
            continue
        v = val(p, L, k)
        values[k] = v
        tot = c + p.delay_cost + v
        if best is None or tot < best:
            best = tot
    opts = dict(imm)
    if best is not None:
        opts["collect"] = best
    order = {"approve": 0, "reject": 1, "collect": 2}
    rec = min(opts, key=lambda a: (opts[a], order[a]))
    return {"immediate": imm, "best_collect": best, "recommended": rec, "values": values}
