"""Decision Strategy Optimizer: approve, reject, or collect evidence first.

Model (integers throughout; "loss units" are whatever the user's costs mean).
  * N people, y observed positives; subgroup g has m_g unknown outcomes with
    positives x_g in [L_g, U_g] (confirmed assumptions). True total T = y + sum x_g.
  * The decision condition "rate op t" is met iff T is on the right side of an
    integer boundary. dist(T) = how many outcomes T is from meeting it;
    excess(T) = how many outcomes T is past the boundary (>= 1 when met).
  * Approve when the condition is not met costs  F_A + a * dist(T).
    Reject when it is met costs                    F_R + b * excess(T).
    Correct actions cost 0.
  * A collection plan k (k_g <= capacity_g) costs sum c_g k_g plus a delay cost D.
    It reveals s_g positives among the k_g collected outcomes of group g, after
    which the decision maker picks approve/reject.

Robust (worst-case) evaluation of a plan: nature picks the observations s that
leave the decision maker worst off, knowing they will then choose the better
action against the remaining worst case:
    V(k) = max_s  min( approve_loss(Tmin(s)), reject_loss(Tmax(s)) )
with Tmin(s) = y + sum max(L_g, s_g) and Tmax(s) = y + sum min(U_g, s_g + m_g - k_g).
Total worst-case loss = cost(k) + D + V(k). V is computed exactly by dynamic
programming over groups (best Tmax for every reachable Tmin); `brute_value`
enumerates every observation vector for validation.

Minimax regret: in every world one of approve/reject has zero loss, so the
hindsight-optimal loss is 0 and regret equals loss. The engine reports both and
says so instead of presenting them as different analyses.

Expected loss is computed only under an explicit probability model supplied by
the user: every unknown outcome in group g is positive independently with
probability p_g. Under that model collected outcomes carry no information about
the uncollected ones, so collection only resolves the collected part. Expected
values use exact rational arithmetic for small problems and floating point
convolution otherwise (reported).

Plan search is exhaustive when the number of plans within budget is at most
PLAN_LIMIT; otherwise a documented candidate set is searched and the result is
labelled approximate.
"""
from __future__ import annotations

import itertools
import math
import time
from fractions import Fraction
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

ENGINE = "decision/1.0"
PLAN_LIMIT = 20_000
EXACT_EXPECTED_LIMIT = 60         # total unknowns up to which expected values use Fractions


class DecisionError(ValueError):
    pass


class DGroup(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    m: int = Field(..., ge=0, le=10**7)
    lo: int = Field(0, ge=0)              # confirmed bounds on positives among unknowns
    hi: Optional[int] = None
    cost: int = Field(1, ge=0, le=10**9)  # loss units per collected outcome
    capacity: Optional[int] = Field(None, ge=0)
    p: Optional[str] = None               # explicit probability (expected mode only)

    @model_validator(mode="after")
    def _b(self):
        if self.hi is None:
            self.hi = self.m
        if not 0 <= self.lo <= self.hi <= self.m:
            raise ValueError(f"Group '{self.name}': need 0 <= lower <= upper <= unknown outcomes.")
        if self.capacity is None or self.capacity > self.m:
            self.capacity = self.m
        return self


class DProblem(BaseModel):
    N: int = Field(..., ge=1, le=10**9)
    y: int = Field(..., ge=0)
    groups: list[DGroup] = Field(..., min_length=1, max_length=8)
    op: Literal[">=", ">", "<=", "<"] = ">="
    threshold: str = Field(..., max_length=24)
    fixed_false_approve: int = Field(100, ge=0, le=10**12)
    per_outcome_false_approve: int = Field(0, ge=0, le=10**9)
    fixed_false_reject: int = Field(100, ge=0, le=10**12)
    per_outcome_false_reject: int = Field(0, ge=0, le=10**9)
    delay_cost: int = Field(0, ge=0, le=10**12)
    budget: Optional[int] = Field(None, ge=0, le=10**12)
    objective: Literal["worst_case", "regret", "expected"] = "worst_case"
    frontier_points: int = Field(12, ge=0, le=40)

    @model_validator(mode="after")
    def _c(self):
        if self.y + sum(g.m for g in self.groups) > self.N:
            raise ValueError("Observed positives plus unknown outcomes exceed the population.")
        names = [g.name for g in self.groups]
        if len(set(names)) != len(names):
            raise ValueError("Group names must be unique.")
        if self.objective == "expected" and any(g.p is None for g in self.groups):
            raise ValueError("Expected loss needs an explicit probability for every group's unknown outcomes.")
        return self


def _t(p: DProblem) -> Fraction:
    s = p.threshold.strip()
    try:
        v = Fraction(s.rstrip("%")) / (100 if s.endswith("%") else 1)
    except (ValueError, ZeroDivisionError):
        raise DecisionError(f"'{p.threshold}' is not a valid threshold.") from None
    if not 0 <= v <= 1:
        raise DecisionError("The threshold must lie between 0% and 100%.")
    return v


class Lossf:
    """Integer loss functions of the true total T."""

    def __init__(self, p: DProblem):
        t = _t(p)
        tn = t * p.N
        self.op = p.op
        if p.op == ">=":
            self.b = math.ceil(tn)           # met iff T >= b
        elif p.op == ">":
            self.b = math.floor(tn) + 1      # met iff T >= b
        elif p.op == "<=":
            self.b = math.floor(tn)          # met iff T <= b
        else:
            self.b = math.ceil(tn) - 1       # met iff T <= b
        self.up = p.op in (">=", ">")
        self.FA, self.a = p.fixed_false_approve, p.per_outcome_false_approve
        self.FR, self.r = p.fixed_false_reject, p.per_outcome_false_reject

    def met(self, T: int) -> bool:
        return T >= self.b if self.up else T <= self.b

    def approve(self, T: int) -> int:
        if self.met(T):
            return 0
        return self.FA + self.a * ((self.b - T) if self.up else (T - self.b))

    def reject(self, T: int) -> int:
        if not self.met(T):
            return 0
        return self.FR + self.r * ((T - self.b + 1) if self.up else (self.b - T + 1))

    def worst_approve(self, lo: int, hi: int) -> int:
        """max over T in [lo, hi] of approve loss (monotone in T)."""
        return self.approve(lo if self.up else hi)

    def worst_reject(self, lo: int, hi: int) -> int:
        return self.reject(hi if self.up else lo)


def _range(p: DProblem) -> tuple[int, int]:
    return p.y + sum(g.lo for g in p.groups), p.y + sum(g.hi for g in p.groups)


def _group_pairs(g: DGroup, k: int) -> list[tuple[int, int]]:
    """(lowest, highest) possible x_g after seeing s positives among k collected, for every consistent s."""
    out = []
    for s in range(0, k + 1):
        lo, hi = max(g.lo, s), min(g.hi, s + g.m - k)
        if lo <= hi:
            out.append((lo, hi))
    return out


def plan_states(p: DProblem, k: tuple[int, ...]) -> list[tuple[int, int]]:
    """Closed form of plan_states_dp. For one group, the largest possible x_g given the smallest is
    hi(lo) = min(U, lo + m - k) on lo in [L, max(L, min(k, U))]: concave with slopes 1 then 0. The
    max-plus combination of such functions takes the slope-1 steps first, so with j extra units of
    the summed lower bound the summed upper bound is H0 + min(j, C1)."""
    lo0 = hi0 = c1 = J = 0
    for g, kg in zip(p.groups, k):
        top = max(g.lo, min(kg, g.hi))
        start = min(g.hi, g.lo + g.m - kg)
        lo0 += g.lo
        hi0 += start
        J += top - g.lo
        c1 += max(0, min(g.hi - start, top - g.lo))
    return [(p.y + lo0 + j, p.y + hi0 + min(j, c1)) for j in range(J + 1)]


def plan_states_dp(p: DProblem, k: tuple[int, ...]) -> list[tuple[int, int]]:
    """Every reachable (T_min, T_max) after observing plan k, reduced to the pairs nature could
    prefer (for a given T_min only the largest T_max matters, and vice versa)."""
    best: dict[int, int] = {0: 0}   # sum of lows -> max sum of highs
    for g, kg in zip(p.groups, k):
        pairs = _group_pairs(g, kg)
        nxt: dict[int, int] = {}
        for slo, shi in best.items():
            for lo, hi in pairs:
                a, b = slo + lo, shi + hi
                if nxt.get(a, -1) < b:
                    nxt[a] = b
        best = nxt
    return [(p.y + a, p.y + b) for a, b in best.items()]


def value_from_states(L: "Lossf", states) -> int:
    return max((min(L.worst_approve(a, b), L.worst_reject(a, b)) for a, b in states), default=0)


def plan_value(p: DProblem, L: "Lossf", k: tuple[int, ...]) -> int:
    """Exact worst-case post-observation loss V(k) by dynamic programming over groups."""
    return value_from_states(L, plan_states(p, k))


def brute_value(p: DProblem, L: Lossf, k: tuple[int, ...]) -> int:
    """Same quantity by enumerating every observation vector (validation only)."""
    opts = [_group_pairs(g, kg) for g, kg in zip(p.groups, k)]
    v = 0
    for combo in itertools.product(*opts):
        tmin = p.y + sum(c[0] for c in combo)
        tmax = p.y + sum(c[1] for c in combo)
        v = max(v, min(L.worst_approve(tmin, tmax), L.worst_reject(tmin, tmax)))
    return v


def plan_cost(p: DProblem, k) -> int:
    return sum(g.cost * kg for g, kg in zip(p.groups, k))


def _plans(p: DProblem, budget: Optional[int]):
    caps = [g.capacity for g in p.groups]
    count = 1
    for c in caps:
        count *= c + 1
    if count <= PLAN_LIMIT:
        for k in itertools.product(*[range(c + 1) for c in caps]):
            if budget is None or plan_cost(p, k) <= budget:
                yield k
        return
    raise OverflowError


def _candidate_plans(p: DProblem, budget: Optional[int]) -> list[tuple[int, ...]]:
    """Documented candidate set for large problems: for budget fractions 0..100% in 5% steps,
    cheapest-first, proportional-to-unknowns and 'single group' allocations."""
    caps = [g.capacity for g in p.groups]
    full = plan_cost(p, caps)
    B = full if budget is None else min(budget, full)
    cands = {tuple(0 for _ in caps)}
    order = sorted(range(len(caps)), key=lambda i: (p.groups[i].cost, -p.groups[i].m))
    for step in range(1, 21):
        b = B * step // 20
        # cheapest first
        k, left = [0] * len(caps), b
        for i in order:
            c = p.groups[i].cost
            take = caps[i] if c == 0 else min(caps[i], left // c)
            k[i] = take
            left -= take * c
        cands.add(tuple(k))
        # proportional to unknowns
        tot = sum(caps) or 1
        k = [min(caps[i], int(b * caps[i] / tot / max(1, p.groups[i].cost))) for i in range(len(caps))]
        cands.add(tuple(k))
        for i in range(len(caps)):     # one group only
            k = [0] * len(caps)
            k[i] = caps[i] if p.groups[i].cost == 0 else min(caps[i], b // p.groups[i].cost)
            cands.add(tuple(k))
    return [k for k in cands if budget is None or plan_cost(p, k) <= budget]


# ---------------------------------------------------------------------------
# Expected loss under an explicit independent-Bernoulli model
# ---------------------------------------------------------------------------
def _p(g: DGroup) -> Fraction:
    s = str(g.p).strip()
    v = Fraction(s.rstrip("%")) / (100 if s.endswith("%") else 1)
    if not 0 <= v <= 1:
        raise DecisionError(f"Group '{g.name}': probability must lie between 0 and 1.")
    return v


def _binom(n: int, q, exact: bool):
    if exact:
        return [Fraction(math.comb(n, i)) * q**i * (1 - q)**(n - i) for i in range(n + 1)]
    qf = float(q)
    out, lg = [], math.lgamma
    for i in range(n + 1):
        if qf in (0.0, 1.0):
            out.append(1.0 if (qf == 0.0 and i == 0) or (qf == 1.0 and i == n) else 0.0)
        else:
            out.append(math.exp(lg(n + 1) - lg(i + 1) - lg(n - i + 1) + i * math.log(qf) + (n - i) * math.log(1 - qf)))
    return out


def _conv(a, b):
    out = [0 * a[0]] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if not x:
            continue
        for j, y in enumerate(b):
            out[i + j] += x * y
    return out


def expected_plan(p: DProblem, L: Lossf, k: tuple[int, ...], exact: bool):
    """E_S[ min(E[approve loss | S], E[reject loss | S]) ] under the independence model."""
    return expected_from_dists(p, L, *_dists(p, k, exact))


def expected_immediate(p: DProblem, L: Lossf, exact: bool):
    R = [Fraction(1)] if exact else [1.0]
    for g in p.groups:
        R = _conv(R, _binom(g.m, _p(g), exact))
    ea = sum(pr * L.approve(p.y + r) for r, pr in enumerate(R) if pr)
    er = sum(pr * L.reject(p.y + r) for r, pr in enumerate(R) if pr)
    pm = sum(pr for r, pr in enumerate(R) if pr and L.met(p.y + r))
    return ea, er, pm


def _dists(p: DProblem, k, exact: bool):
    S = [Fraction(1)] if exact else [1.0]
    R = [Fraction(1)] if exact else [1.0]
    for g, kg in zip(p.groups, k):
        q = _p(g)
        S = _conv(S, _binom(kg, q, exact))
        R = _conv(R, _binom(g.m - kg, q, exact))
    return S, R


def _prefix(R):
    P, M = [0 * R[0]], [0 * R[0]]
    for r, pr in enumerate(R):
        P.append(P[-1] + pr)
        M.append(M[-1] + r * pr)
    return P, M


def expected_from_dists(p: DProblem, L: "Lossf", S, R, pref=None):
    """Sum over observed s of P(s) * min(E[approve loss | s], E[reject loss | s]).
    Uses prefix sums of the remaining-outcome distribution, so each s costs O(1)."""
    P, M = pref or _prefix(R)
    n = len(R)
    Pt, Mt = P[n], M[n]
    total = 0 * S[0]
    for s, ps in enumerate(S):
        if not ps:
            continue
        base = p.y + s
        if L.up:          # met iff base + r >= b
            c = min(max(L.b - base, 0), n)
            ea = L.FA * P[c] + L.a * ((L.b - base) * P[c] - M[c])
            er = L.FR * (Pt - P[c]) + L.r * ((base - L.b + 1) * (Pt - P[c]) + (Mt - M[c]))
        else:             # met iff base + r <= b
            c = min(max(L.b - base + 1, 0), n)
            er = L.FR * P[c] + L.r * ((L.b - base + 1) * P[c] - M[c])
            ea = L.FA * (Pt - P[c]) + L.a * ((base - L.b) * (Pt - P[c]) + (Mt - M[c]))
        total += ps * min(ea, er)
    return total


def expected_from_dists_slow(p: DProblem, L: "Lossf", S, R):
    """Direct double sum; used only to validate the prefix-sum version."""
    total = 0 * S[0]
    for s, ps in enumerate(S):
        if not ps:
            continue
        ea = sum(pr * L.approve(p.y + s + r) for r, pr in enumerate(R) if pr)
        er = sum(pr * L.reject(p.y + s + r) for r, pr in enumerate(R) if pr)
        total += ps * min(ea, er)
    return total


class Evaluator:
    """Caches what does not depend on losses or costs (observation states / outcome distributions),
    so the same plans can be re-scored under different loss settings."""

    def __init__(self, p: DProblem, exact: bool):
        self.p, self.exact, self._c = p, exact, {}

    def residual(self, L: "Lossf", k):
        if k not in self._c:
            if self.p.objective == "expected":
                S, R = _dists(self.p, k, self.exact)
                self._c[k] = (S, R, _prefix(R))
            else:
                self._c[k] = plan_states(self.p, k)
        if self.p.objective == "expected":
            return expected_from_dists(self.p, L, *self._c[k])
        return value_from_states(L, self._c[k])


def _num(x) -> float:
    return float(x)


# ---------------------------------------------------------------------------
def _plan_list(p: DProblem) -> tuple[list[tuple[int, ...]], str]:
    try:
        plans = [k for k in _plans(p, p.budget) if any(k)]
        return plans, "exhaustive"
    except OverflowError:
        return [k for k in _candidate_plans(p, p.budget) if any(k)], "candidates"


def _immediate(p: DProblem, L: Lossf, exact: bool) -> dict:
    if p.objective == "expected":
        ea, er, _ = expected_immediate(p, L, exact)
        return {"approve": ea, "reject": er}
    lo, hi = _range(p)
    return {"approve": L.worst_approve(lo, hi), "reject": L.worst_reject(lo, hi)}


ORDER = {"approve": 0, "reject": 1, "collect": 2}


def _choose(p: DProblem, L: Lossf, ev: Evaluator, plans) -> tuple[dict, Optional[dict]]:
    """Best immediate values and the best collection plan (total = cost + delay + residual)."""
    imm = _immediate(p, L, ev.exact)
    best = None
    for k in plans:
        cost = plan_cost(p, k) + p.delay_cost
        if best is not None and cost >= best[0]:
            # residual >= 0, so a plan costing at least the current best total cannot win
            continue
        r = ev.residual(L, k)
        tot = cost + r
        if best is None or (tot, cost, k) < (best[0], best[1], best[3]):
            best = (tot, cost, r, k)
    return imm, best


def recommend(p: DProblem, ev: Optional[Evaluator] = None, plans=None) -> str:
    L = Lossf(p)
    ev = ev or Evaluator(p, sum(g.m for g in p.groups) <= EXACT_EXPECTED_LIMIT)
    plans = plans if plans is not None else _plan_list(p)[0]
    imm, best = _choose(p, L, ev, plans)
    opts = dict(imm)
    if best:
        opts["collect"] = best[0]
    return min(opts, key=lambda a: (opts[a], ORDER[a]))


def solve(p: DProblem, include_frontier: bool = True, include_sensitivity: bool = True) -> dict:
    t0 = time.perf_counter()
    L = Lossf(p)
    lo, hi = _range(p)
    mode = p.objective
    exact = sum(g.m for g in p.groups) <= EXACT_EXPECTED_LIMIT
    ev = Evaluator(p, exact)
    plans, search = _plan_list(p)
    names = [g.name for g in p.groups]
    imm = _immediate(p, L, exact)
    wc = {"approve": L.worst_approve(lo, hi), "reject": L.worst_reject(lo, hi)}
    scored = []
    for k in plans:
        cost = plan_cost(p, k) + p.delay_cost
        r = ev.residual(L, k)
        scored.append({"k": k, "plan": dict(zip(names, k)), "cost": cost, "residual": r, "total": cost + r})
    strategies = [
        {"id": "approve", "label": "Approve now", "cost": 0, "residual": imm["approve"], "total": imm["approve"], "worst_case": wc["approve"]},
        {"id": "reject", "label": "Reject now", "cost": 0, "residual": imm["reject"], "total": imm["reject"], "worst_case": wc["reject"]},
    ]
    best_collect = min(scored, key=lambda s: (s["total"], s["cost"], s["k"])) if scored else None
    if best_collect:
        strategies.append({"id": "collect", "label": "Collect evidence, then decide", "cost": best_collect["cost"],
                           "residual": best_collect["residual"], "total": best_collect["total"], "plan": best_collect["plan"],
                           "collection_cost": best_collect["cost"] - p.delay_cost, "delay_cost": p.delay_cost})
    best = min(strategies, key=lambda s: (s["total"], ORDER[s["id"]]))
    ties = [s["id"] for s in strategies if s["total"] == best["total"]]
    # Pareto frontier of (spend, remaining loss); "spend" includes the delay cost.
    pts = [(0, min(imm.values()), None)] + [(s["cost"], s["residual"], s["plan"]) for s in scored]
    pareto = []
    for c, r, plan in sorted(pts, key=lambda x: (x[0], x[1])):
        if not pareto or r < pareto[-1]["_r"]:
            pareto.append({"_r": r, "cost": _num(c), "residual": _num(r), "total": _num(c + r), "plan": plan})
    for x in pareto:
        x.pop("_r")
    pareto_full = len(pareto)
    if len(pareto) > 60:
        step = len(pareto) / 60
        pareto = [pareto[int(i * step)] for i in range(60)] + [pareto[-1]]
    # Weak dominance between the immediate actions over every feasible true total.
    Ts = range(lo, hi + 1) if hi - lo <= 200_000 else (lo, hi, min(max(L.b, lo), hi), min(max(L.b - 1, lo), hi))
    A = [L.approve(T) for T in Ts]
    R = [L.reject(T) for T in Ts]
    if A == R:
        dom = "approve and reject have identical losses in every feasible world"
    elif all(x <= y for x, y in zip(A, R)):
        dom = "approve weakly dominates reject: it is never worse in any feasible world"
    elif all(y <= x for x, y in zip(A, R)):
        dom = "reject weakly dominates approve: it is never worse in any feasible world"
    else:
        dom = "neither immediate action dominates: each is worse in some feasible world"
    out = {
        "engine": ENGINE, "objective": mode, "search": search, "approximate": search != "exhaustive",
        "plans_evaluated": len(scored),
        "identification": {"T_min": lo, "T_max": hi, "N": p.N, "boundary": L.b, "op": p.op,
                           "met_in_all": L.met(lo) and L.met(hi), "met_in_none": not L.met(lo) and not L.met(hi),
                           "rate_min": lo / p.N, "rate_max": hi / p.N},
        "strategies": [{k: (_num(v) if k in ("total", "residual", "cost", "worst_case") else v) for k, v in s.items()} for s in strategies],
        "recommended": best["id"], "ties": ties, "pareto": pareto, "pareto_points": pareto_full, "dominance": dom,
        "probability_condition_met": _num(expected_immediate(p, L, exact)[2]) if mode == "expected" else None,
        "regret_note": ("Minimax regret equals worst-case loss in this model: in every feasible world one immediate action "
                        "has zero loss, so the hindsight-optimal loss is 0."),
        "model_note": ("Expected losses assume every unknown outcome in a group is positive independently with the probability "
                       "you entered. That model ignores confirmed ranges and is an assumption, not a finding."
                       + ("" if exact else " Values are computed in floating point."))
        if mode == "expected" else
        ("Worst case over every world consistent with the evidence and confirmed ranges, including the worst observations "
         "the collected evidence could show. No probabilities are used."),
        "plan_search_note": None if search == "exhaustive" else
        (f"More than {PLAN_LIMIT:,} collection plans fit the constraints, so a documented candidate set was searched "
         "(cheapest-first, proportional and single-group allocations at 5% budget steps). The plan may not be optimal."),
    }
    if include_frontier and p.frontier_points and scored:
        full = plan_cost(p, [g.capacity for g in p.groups])
        top = full if p.budget is None else min(full, p.budget)
        frontier = []
        immv = min(imm.values())
        for i in range(p.frontier_points + 1):
            b = top * i // p.frontier_points
            c = [s for s in scored if s["cost"] - p.delay_cost <= b]
            frontier.append({"budget": b, "best_total": _num(min([immv] + [s["total"] for s in c])),
                             "best_residual": _num(min([immv] + [s["residual"] for s in c]))})
        out["frontier"] = frontier
    if include_sensitivity:
        out["sensitivity"] = _sensitivity(p, ev, plans)
    out["execution_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return out


def _scale(v: int, s: Fraction) -> int:
    return int(v * s)


def _sensitivity(p: DProblem, ev: Evaluator, plans) -> dict:
    """Recommendation over a grid of scaled false-approval / false-rejection losses (x1/4 .. x4)
    and the evidence-cost multiplier at which it first changes."""
    scales = [Fraction(1, 4), Fraction(1, 2), Fraction(1), Fraction(2), Fraction(4)]
    grid = []
    for sa in scales:
        row = []
        for sr in scales:
            q = p.model_copy(update={"fixed_false_approve": _scale(p.fixed_false_approve, sa),
                                     "per_outcome_false_approve": _scale(p.per_outcome_false_approve, sa),
                                     "fixed_false_reject": _scale(p.fixed_false_reject, sr),
                                     "per_outcome_false_reject": _scale(p.per_outcome_false_reject, sr)})
            ev.p = q
            row.append(recommend(q, ev, plans))
        grid.append(row)
    ev.p = p
    base = recommend(p, ev, plans)
    switch = None
    for mult in [Fraction(1, 8), Fraction(1, 4), Fraction(1, 2), Fraction(2), Fraction(4), Fraction(8)]:
        q = p.model_copy(update={"groups": [g.model_copy(update={"cost": _scale(g.cost, mult)}) for g in p.groups]})
        ev.p = q
        r = recommend(q, ev, plans)
        if r != base:
            switch = {"cost_multiplier": str(mult), "recommendation": r}
            break
    ev.p = p
    return {"loss_scales": [str(s) for s in scales], "regions": grid, "rows": "false-approval loss scale",
            "cols": "false-rejection loss scale", "cost_switch": switch,
            "note": "Recommendations recomputed for each setting with the same evidence; costs scaled, nothing else changed."}
