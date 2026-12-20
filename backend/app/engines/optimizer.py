"""Evidence Collection Optimizer: which unknown outcomes to collect next, under a budget.

Setting
-------
A finite population of N records. ``y`` positive outcomes are observed. In group g,
``m_g`` outcomes are unknown. Collecting one unknown outcome in group g costs ``c_g``
(an integer), at most ``cap_g`` can be collected, and at least ``min_g`` must be.
Optionally the user has confirmed that the positive *rate* among group g's unknown
outcomes lies in [lo_g, hi_g]; in counts, the group's unknown positives x_g lie in
[L_g, U_g] = [ceil(lo_g m_g), floor(hi_g m_g)]. Without an assumption L_g = 0, U_g = m_g.

Worst-case (guaranteed) model -- no assumption about the outcomes that will be found
------------------------------------------------------------------------------------
The identification interval for the population positive count has width
sum_g (U_g - L_g) records. After collecting n_g outcomes in group g, whatever they turn
out to be (any outcome consistent with the assumption), the group's remaining width is
at most

    W_g(n_g) = min(m_g - n_g, U_g - L_g)           (attained by some outcome)

so the *guaranteed* reduction is  r_g(n_g) = max(0, n_g - s_g),  s_g = m_g - (U_g - L_g).
Without assumptions s_g = 0 and every collected outcome removes exactly one record of
uncertainty. With an assumption, the first s_g collections in a group buy no guaranteed
reduction: greedy rules can then be far from optimal, so plans are found by exact
integer optimisation (Z3) and cross-checked by enumeration on small problems.

Decision analysis for a plan is also exact. After collection, the population positive
count lies in [y + sum_g max(z_g, L_g), y + sum_g min(z_g + m_g - n_g, U_g)] where z_g is
the number of positives found. A decision *can* become established only if some outcome
makes the whole interval satisfy (or fail) the threshold. Nothing here says it *will*.

An optional illustrative probability model (Beta-Binomial, unknowns resemble the group's
respondents) is offered separately and labelled as an assumption, never as a fact.
"""
from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Optional

import z3

from .core import satisfying_k_interval, to_fraction
from .solver import _z3_serialised

OBJECTIVES = ("max_width_reduction", "min_cost_target_width", "min_cost_decision_reachable")


class OptimizerError(ValueError):
    pass


@dataclass
class OptGroup:
    name: str
    m: int                      # unknown outcomes
    cost: int = 1               # cost per collected outcome (integer units)
    cap: Optional[int] = None   # maximum collectable (default m)
    minimum: int = 0            # required minimum (evidence priority)
    weight: int = 1             # priority weight in the width objective
    min_rate: Fraction = Fraction(0)
    max_rate: Fraction = Fraction(1)
    observed_n: int = 0         # observed outcomes in the group (illustrative model only)
    observed_y: int = 0

    @property
    def L(self) -> int:
        return math.ceil(self.min_rate * self.m)

    @property
    def U(self) -> int:
        return math.floor(self.max_rate * self.m)

    @property
    def capacity(self) -> int:
        return self.m if self.cap is None else min(self.cap, self.m)

    @property
    def width(self) -> int:
        return self.U - self.L

    @property
    def slack(self) -> int:
        return self.m - self.width


@dataclass
class OptProblem:
    N: int
    y: int
    groups: list[OptGroup]
    budget: Optional[int] = None
    objective: str = "max_width_reduction"
    operator: Optional[str] = None
    threshold: Optional[Fraction] = None
    target_width: Optional[int] = None          # records, for min_cost_target_width
    decision_side: str = "met"                  # met | not_met, for min_cost_decision_reachable

    def validate(self) -> None:
        if self.N <= 0:
            raise OptimizerError("The reference population must be known and non-empty.")
        if not self.groups:
            raise OptimizerError("At least one group with unknown outcomes is required.")
        if self.objective not in OBJECTIVES:
            raise OptimizerError(f"Unknown objective '{self.objective}'.")
        names = set()
        for g in self.groups:
            if g.name in names:
                raise OptimizerError(f"Duplicate group '{g.name}'.")
            names.add(g.name)
            if g.m < 0 or g.cost <= 0 or g.weight < 0 or g.minimum < 0:
                raise OptimizerError(f"Group '{g.name}': unknown count must be >= 0, cost > 0, weight and minimum >= 0.")
            if g.cap is not None and g.cap < 0:
                raise OptimizerError(f"Group '{g.name}': capacity must be >= 0.")
            if not (0 <= g.min_rate <= g.max_rate <= 1):
                raise OptimizerError(f"Group '{g.name}': assumed rate range must satisfy 0 <= min <= max <= 1.")
            if g.L > g.U:
                raise OptimizerError(f"Group '{g.name}': the assumed rate range admits no integer count of its {g.m} unknown outcomes.")
        if self.budget is not None and self.budget < 0:
            raise OptimizerError("Budget must be >= 0.")
        if self.y < 0 or self.y + sum(g.m for g in self.groups) > self.N:
            raise OptimizerError("Observed positives plus unknown outcomes cannot exceed the population.")
        if self.objective != "max_width_reduction" or self.operator:
            pass
        if self.objective == "min_cost_target_width" and (self.target_width is None or self.target_width < 0):
            raise OptimizerError("A target width (in records, >= 0) is required for this objective.")
        if self.objective == "min_cost_decision_reachable":
            if self.operator is None or self.threshold is None:
                raise OptimizerError("A decision threshold is required for this objective.")
            if self.decision_side not in ("met", "not_met"):
                raise OptimizerError("decision_side must be 'met' or 'not_met'.")
        if self.operator is not None and self.operator not in (">=", ">", "<=", "<"):
            raise OptimizerError("Operator must be one of >=, >, <=, <.")


# ---- exact closed forms (pure integers) ------------------------------------------
def remaining_width(g: OptGroup, n: int) -> int:
    return min(g.m - n, g.width)


def reduction(g: OptGroup, n: int) -> int:
    return g.width - remaining_width(g, n)


def plan_cost(p: OptProblem, plan: dict[str, int]) -> int:
    return sum(g.cost * plan.get(g.name, 0) for g in p.groups)


def plan_value(p: OptProblem, plan: dict[str, int]) -> int:
    return sum(g.weight * reduction(g, plan.get(g.name, 0)) for g in p.groups)


def plan_feasible(p: OptProblem, plan: dict[str, int], enforce_budget: bool = True) -> bool:
    for g in p.groups:
        n = plan.get(g.name, 0)
        if not (g.minimum <= n <= g.capacity):
            return False
    return not (enforce_budget and p.budget is not None and plan_cost(p, plan) > p.budget)


def _k_rule(p: OptProblem):
    """(direction, bound): unknown positives x_total must satisfy x >= bound ('ge') or x <= bound ('le') for 'met'."""
    lo, hi = satisfying_k_interval(p.N, p.y, p.operator, p.threshold)
    return ("ge", lo) if lo is not None else ("le", hi)


def decision_after(p: OptProblem, plan: dict[str, int]) -> Optional[dict]:
    """Exact reachability of each decision outcome after collecting ``plan``.

    met_reachable     : some outcome of the collected observations establishes the threshold as met
    not_met_reachable : some outcome establishes it as not met
    Without assumptions the conditions depend only on the number of positives found, and the
    exact count rules are returned.
    """
    if p.operator is None or p.threshold is None:
        return None
    direction, bound = _k_rule(p)
    n = {g.name: plan.get(g.name, 0) for g in p.groups}
    lower_now, upper_now = sum(g.L for g in p.groups), sum(g.U for g in p.groups)
    lower_max = sum(max(min(n[g.name], g.U), g.L) for g in p.groups)           # all collected positive (as far as feasible)
    upper_min = sum(min(max(g.m - n[g.name], g.L), g.U) for g in p.groups)     # all collected negative (as far as feasible)
    if direction == "ge":
        met_now, not_met_now = lower_now >= bound, upper_now < bound
        met_reach, not_reach = lower_max >= bound, upper_min < bound
    else:
        met_now, not_met_now = upper_now <= bound, lower_now > bound
        met_reach, not_reach = upper_min <= bound, lower_max > bound
    out = {"already_established": "met" if met_now else ("not_met" if not_met_now else None),
           "met_reachable": met_reach, "not_met_reachable": not_reach,
           "rule": {"direction": direction, "unknown_positive_bound": bound}, "count_rules": None,
           "always_resolved": False}
    no_assumption = all(g.L == 0 and g.U == g.m for g in p.groups)
    if no_assumption:
        total_n = sum(n.values())
        m = sum(g.m for g in p.groups)
        rest = m - total_n
        # z = positives among the collected outcomes; remaining unknowns contribute [0, rest]
        if direction == "ge":
            met_if = bound            # z >= bound
            not_if = bound - rest - 1  # z <= bound - rest - 1
            out["count_rules"] = {"met_if_positives_at_least": met_if if met_if <= total_n else None,
                                  "not_met_if_positives_at_most": not_if if not_if >= 0 else None,
                                  "collected": total_n}
            out["always_resolved"] = (met_if <= 0) or (not_if >= total_n) or (met_if <= not_if + 1)
        else:
            met_if = bound - rest      # z <= bound - rest
            not_if = bound + 1         # z >= bound + 1
            out["count_rules"] = {"met_if_positives_at_most": met_if if met_if >= 0 else None,
                                  "not_met_if_positives_at_least": not_if if not_if <= total_n else None,
                                  "collected": total_n}
            out["always_resolved"] = (met_if >= total_n) or (not_if <= 0) or (met_if + 1 >= not_if)
    return out


def bounds_after_extremes(p: OptProblem, plan: dict[str, int]) -> dict:
    """Population-rate interval now, the guaranteed width after the plan, and where the
    remaining interval lands in the two extreme outcomes (every collected outcome negative /
    positive, as far as the confirmed ranges allow). Every other outcome lands in between."""
    L, U = sum(g.L for g in p.groups), sum(g.U for g in p.groups)
    n = {g.name: plan.get(g.name, 0) for g in p.groups}
    w_after = sum(remaining_width(g, n[g.name]) for g in p.groups)
    lower_max = sum(max(min(n[g.name], g.U), g.L) for g in p.groups)
    upper_min = sum(min(max(g.m - n[g.name], g.L), g.U) for g in p.groups)
    return {"lower_now": (p.y + L) / p.N, "upper_now": (p.y + U) / p.N, "width_now_records": U - L,
            "width_after_records": w_after, "width_now": (U - L) / p.N, "width_after": w_after / p.N,
            "if_all_negative_records": [p.y + L, p.y + upper_min], "if_all_positive_records": [p.y + lower_max, p.y + U],
            "if_all_negative": [(p.y + L) / p.N, (p.y + upper_min) / p.N],
            "if_all_positive": [(p.y + lower_max) / p.N, (p.y + U) / p.N]}


# ---- exact optimisation -------------------------------------------------------------
@_z3_serialised
def solve(p: OptProblem) -> dict:
    p.validate()
    t0 = time.perf_counter()
    opt = z3.Optimize()
    xs = {g.name: z3.Int(f"n_{i}") for i, g in enumerate(p.groups)}
    for g in p.groups:
        opt.add(xs[g.name] >= g.minimum, xs[g.name] <= g.capacity)
    cost = z3.Sum([g.cost * xs[g.name] for g in p.groups])
    rem = {g.name: z3.If(g.m - xs[g.name] < g.width, g.m - xs[g.name], g.width) for g in p.groups}
    value = z3.Sum([g.weight * (g.width - rem[g.name]) for g in p.groups])
    if p.budget is not None and p.objective != "min_cost_decision_reachable":
        opt.add(cost <= p.budget)
    if p.objective == "max_width_reduction":
        h1 = opt.maximize(value)
        opt.minimize(cost)  # lexicographic tie-break: cheapest among optimal plans
    elif p.objective == "min_cost_target_width":
        opt.add(z3.Sum(list(rem.values())) <= p.target_width)
        opt.minimize(cost)
    else:
        direction, bound = _k_rule(p)
        if direction == "ge":
            if p.decision_side == "met":
                lower_max = z3.Sum([z3.If(z3.If(xs[g.name] < g.U, xs[g.name], g.U) > g.L, z3.If(xs[g.name] < g.U, xs[g.name], g.U), g.L) for g in p.groups])
                opt.add(lower_max >= bound)
            else:
                upper_min = z3.Sum([z3.If(z3.If(g.m - xs[g.name] > g.L, g.m - xs[g.name], g.L) < g.U, z3.If(g.m - xs[g.name] > g.L, g.m - xs[g.name], g.L), g.U) for g in p.groups])
                opt.add(upper_min < bound)
        else:
            if p.decision_side == "met":
                upper_min = z3.Sum([z3.If(z3.If(g.m - xs[g.name] > g.L, g.m - xs[g.name], g.L) < g.U, z3.If(g.m - xs[g.name] > g.L, g.m - xs[g.name], g.L), g.U) for g in p.groups])
                opt.add(upper_min <= bound)
            else:
                lower_max = z3.Sum([z3.If(z3.If(xs[g.name] < g.U, xs[g.name], g.U) > g.L, z3.If(xs[g.name] < g.U, xs[g.name], g.U), g.L) for g in p.groups])
                opt.add(lower_max > bound)
        opt.minimize(cost)
        opt.maximize(value)
    # Final tie-break among equally good plans: cover every group as evenly as possible
    # (maximise the minimum share of each group's unknowns collected, in 0.1% units; linear).
    z = z3.Int("min_coverage_permille")
    opt.add(z >= 0, z <= 1000)
    for g in p.groups:
        if g.capacity > 0:
            opt.add(1000 * xs[g.name] >= z * g.capacity)
    opt.maximize(z)
    # Last, a canonical choice so the same inputs always give the same plan (Investigation Replay
    # re-computes plans): among plans equal on every criterion above, collect as many as possible
    # in the first group of the table, then the second, and so on. This fixes every variable.
    for g in p.groups:
        opt.maximize(xs[g.name])
    res = opt.check()
    ms = round((time.perf_counter() - t0) * 1000, 3)
    if res != z3.sat:
        return {"status": "infeasible" if res == z3.unsat else "unknown", "execution_ms": ms, "plan": None,
                "reason": _infeasibility_reason(p)}
    mdl = opt.model()
    plan = {g.name: mdl.eval(xs[g.name], model_completion=True).as_long() for g in p.groups}
    # independent verification with plain integer arithmetic
    verified = plan_feasible(p, plan, enforce_budget=p.objective != "min_cost_decision_reachable")
    if p.objective == "min_cost_target_width":
        verified = verified and sum(remaining_width(g, plan[g.name]) for g in p.groups) <= p.target_width
    if p.objective == "min_cost_decision_reachable":
        d = decision_after(p, plan)
        verified = verified and bool(d and d["met_reachable" if p.decision_side == "met" else "not_met_reachable"])
    within_budget = p.budget is None or plan_cost(p, plan) <= p.budget
    return {"status": "optimal", "plan": plan, "cost": plan_cost(p, plan), "value": plan_value(p, plan),
            "verified": verified, "within_budget": within_budget, "execution_ms": ms, "solver": "z3 Optimize (exact integer)"}


def _infeasibility_reason(p: OptProblem) -> str:
    need = sum(g.cost * g.minimum for g in p.groups)
    if any(g.minimum > g.capacity for g in p.groups):
        bad = next(g for g in p.groups if g.minimum > g.capacity)
        return f"Group '{bad.name}' requires {bad.minimum} observations but only {bad.capacity} can be collected."
    if p.budget is not None and need > p.budget and p.objective != "min_cost_decision_reachable":
        return f"The required minimum observations cost {need}, more than the budget of {p.budget}."
    if p.objective == "min_cost_target_width":
        best = sum(remaining_width(g, g.capacity) for g in p.groups)
        return (f"Even collecting every collectable outcome leaves a worst-case width of {best} records, above the target of "
                f"{p.target_width}" + (" within the budget." if p.budget is not None else "."))
    if p.objective == "min_cost_decision_reachable":
        return (f"No collection plan within the capacities can make the threshold become established as "
                f"{'met' if p.decision_side == 'met' else 'not met'}, whatever the outcomes.")
    return "No plan satisfies the constraints."


def enumerate_best(p: OptProblem) -> Optional[dict]:
    """Brute force over every integer plan (small problems only) -- the independent reference."""
    p.validate()
    ranges = [range(g.minimum, g.capacity + 1) for g in p.groups]
    best = None
    import itertools
    for combo in itertools.product(*ranges):
        plan = {g.name: n for g, n in zip(p.groups, combo)}
        c = plan_cost(p, plan)
        if p.objective == "max_width_reduction":
            if p.budget is not None and c > p.budget:
                continue
            key = (plan_value(p, plan), -c)
        elif p.objective == "min_cost_target_width":
            if p.budget is not None and c > p.budget:
                continue
            if sum(remaining_width(g, plan[g.name]) for g in p.groups) > p.target_width:
                continue
            key = (-c, plan_value(p, plan))
        else:
            d = decision_after(p, plan)
            if not d[("met_reachable" if p.decision_side == "met" else "not_met_reachable")]:
                continue
            key = (-c, plan_value(p, plan))
        if best is None or key > best[0]:
            best = (key, plan)
    if best is None:
        return None
    plan = best[1]
    return {"plan": plan, "cost": plan_cost(p, plan), "value": plan_value(p, plan)}


# ---- comparison strategies ------------------------------------------------------------
def strategy_cheapest_first(p: OptProblem) -> dict[str, int]:
    plan = {g.name: g.minimum for g in p.groups}
    left = (p.budget if p.budget is not None else 10 ** 12) - plan_cost(p, plan)
    for g in sorted(p.groups, key=lambda g: (g.cost, g.name)):
        extra = min(g.capacity - plan[g.name], max(0, left) // g.cost)
        plan[g.name] += extra
        left -= extra * g.cost
    return plan


def _proportional(groups: list[OptGroup], k: int) -> dict[str, int]:
    """floor(k * cap_g / total cap): monotone in k, so cost is monotone and binary search is valid
    (largest-remainder rounding is not monotone -- the Alabama paradox)."""
    total = sum(g.capacity for g in groups)
    if total == 0:
        return {g.name: 0 for g in groups}
    k = min(k, total)
    return {g.name: (k * g.capacity) // total for g in groups}


def strategy_proportional(p: OptProblem) -> dict[str, int]:
    """Largest k whose allocation proportional to each group's collectable unknowns fits the budget
    (rounded down per group), with the required minimums added first."""
    base = {g.name: g.minimum for g in p.groups}
    budget = None if p.budget is None else p.budget - plan_cost(p, base)
    free = [OptGroup(g.name, g.m, g.cost, g.capacity - g.minimum) for g in p.groups]
    best = {g.name: 0 for g in p.groups}
    lo_k, hi_k = 0, sum(g.capacity for g in free)
    while lo_k <= hi_k:
        mid = (lo_k + hi_k) // 2
        plan = _proportional(free, mid)
        cost = sum(g.cost * plan[g.name] for g in free)
        if budget is None or cost <= budget:
            best, lo_k = plan, mid + 1
        else:
            hi_k = mid - 1
    return {g.name: base[g.name] + best[g.name] for g in p.groups}


def strategy_random(p: OptProblem, seed: int, reps: int = 200) -> dict:
    """Collect unknown records drawn uniformly at random (without replacement), skipping any
    the remaining budget cannot pay for. Returns summary statistics over ``reps`` runs."""
    import numpy as np
    rng = np.random.default_rng(seed)
    caps = np.array([g.capacity for g in p.groups], dtype=np.int64)
    cost_of = np.array([g.cost for g in p.groups], dtype=np.int64)
    pool = np.repeat(np.arange(len(p.groups)), caps)
    if pool.size > 50_000:
        reps = min(reps, 40)
    budget = p.budget if p.budget is not None else int(cost_of[pool].sum()) if pool.size else 0
    values, costs, plans = [], [], []
    for _ in range(reps):
        perm = rng.permutation(pool) if pool.size else pool
        c = cost_of[perm]
        csum = np.cumsum(c)
        k0 = int(np.searchsorted(csum, budget, side="right"))
        counts = np.bincount(perm[:k0], minlength=len(p.groups)).astype(np.int64)
        left = budget - (int(csum[k0 - 1]) if k0 else 0)
        idx = k0
        while idx < perm.size and left >= int(cost_of.min()):
            nxt = np.nonzero(c[idx:] <= left)[0]
            if nxt.size == 0:
                break
            j = idx + int(nxt[0])
            counts[perm[j]] += 1
            left -= int(c[j])
            idx = j + 1
        plan = {g.name: int(counts[i]) for i, g in enumerate(p.groups)}
        values.append(plan_value(p, plan))
        costs.append(plan_cost(p, plan))
        plans.append(plan)
    values_sorted = sorted(values)
    mean_plan = {g.name: round(sum(pl[g.name] for pl in plans) / reps, 2) for g in p.groups}
    meets_min = sum(all(pl[g.name] >= g.minimum for g in p.groups) for pl in plans) / reps
    return {"mean_value": round(sum(values) / reps, 3), "min_value": values_sorted[0], "max_value": values_sorted[-1],
            "median_value": values_sorted[reps // 2], "mean_cost": round(sum(costs) / reps, 2), "mean_plan": mean_plan,
            "share_meeting_minimums": round(meets_min, 3), "replications": reps, "seed": seed}


# ---- marginal values and budget curve ----------------------------------------------------
def marginal_values(p: OptProblem, plan: dict[str, int]) -> list[dict]:
    out = []
    for g in p.groups:
        n = plan.get(g.name, 0)
        gain = g.weight * (reduction(g, n + 1) - reduction(g, n)) if n < g.capacity else 0
        out.append({"group": g.name, "collected": n, "capacity": g.capacity,
                    "next_observation_value": gain, "next_observation_cost": g.cost if n < g.capacity else None,
                    "value_per_cost": round(gain / g.cost, 4) if n < g.capacity else None,
                    "observations_before_any_guaranteed_gain": max(0, g.slack - n)})
    return out


def budget_curve(p: OptProblem, points: int = 17) -> list[dict]:
    if p.objective != "max_width_reduction":
        return []
    full_cost = sum(g.cost * g.capacity for g in p.groups)
    top = max(full_cost, p.budget or 0, 1)
    budgets = sorted({round(top * i / (points - 1)) for i in range(points)} | ({p.budget} if p.budget is not None else set()))
    out = []
    for b in budgets:
        q = OptProblem(**{**p.__dict__, "budget": b})
        r = solve(q)
        if r["status"] != "optimal":
            out.append({"budget": b, "feasible": False})
            continue
        width = sum(remaining_width(g, r["plan"][g.name]) for g in p.groups)
        out.append({"budget": b, "feasible": True, "value": r["value"], "cost": r["cost"],
                    "width_after_records": width, "width_after": width / p.N,
                    "cheapest_first_width": sum(remaining_width(g, strategy_cheapest_first(q)[g.name]) for g in p.groups) / p.N,
                    "proportional_width": sum(remaining_width(g, strategy_proportional(q)[g.name]) for g in p.groups) / p.N})
    return out


# ---- illustrative probability model (opt-in, labelled) -------------------------------------
def _beta_binomial_pmf(n: int, a: float, b: float) -> list[float]:
    lbeta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    out = []
    for k in range(n + 1):
        lc = math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
        lb = math.lgamma(k + a) + math.lgamma(n - k + b) - math.lgamma(n + a + b)
        out.append(math.exp(lc + lb - lbeta))
    s = sum(out)
    return [v / s for v in out]


def illustrative_probabilities(p: OptProblem, plan: dict[str, int]) -> Optional[dict]:
    """P(decision becomes established) if each group's unknown outcomes behaved like its respondents.

    Assumption (not supported by the evidence): within each group, unknown outcomes are exchangeable
    with observed ones (missing at random within group); uniform Beta(1, 1) prior updated by the
    group's observed outcomes; collected outcomes are a random draw from the group's unknowns.
    Only offered when no rate assumptions are set (the count rules then depend on the total only).
    """
    d = decision_after(p, plan)
    if d is None or d["count_rules"] is None:
        return None
    dist = [1.0]
    for g in p.groups:
        n = plan.get(g.name, 0)
        if n == 0:
            continue
        pmf = _beta_binomial_pmf(n, 1 + g.observed_y, 1 + g.observed_n - g.observed_y)
        new = [0.0] * (len(dist) + n)
        for i, a in enumerate(dist):
            if a == 0:
                continue
            for j, b in enumerate(pmf):
                new[i + j] += a * b
        dist = new
    cr = d["count_rules"]
    total = len(dist) - 1
    if d["rule"]["direction"] == "ge":
        met = sum(dist[k] for k in range(total + 1) if cr["met_if_positives_at_least"] is not None and k >= cr["met_if_positives_at_least"])
        notm = sum(dist[k] for k in range(total + 1) if cr["not_met_if_positives_at_most"] is not None and k <= cr["not_met_if_positives_at_most"])
    else:
        met = sum(dist[k] for k in range(total + 1) if cr["met_if_positives_at_most"] is not None and k <= cr["met_if_positives_at_most"])
        notm = sum(dist[k] for k in range(total + 1) if cr["not_met_if_positives_at_least"] is not None and k >= cr["not_met_if_positives_at_least"])
    return {"p_established_met": round(met, 4), "p_established_not_met": round(notm, 4),
            "p_still_undetermined": round(max(0.0, 1 - met - notm), 4),
            "model": "Illustrative Beta-Binomial: unknown outcomes in each group resemble that group's respondents (MAR within group), uniform prior.",
            "warning": "This is an assumption, not evidence. If non-respondents differ from respondents, these probabilities are wrong."}


# ---- full analysis -------------------------------------------------------------------------
def analyse(p: OptProblem, seed: int = 20261220, curve: bool = True, illustrative: bool = False) -> dict:
    p.validate()
    sol = solve(p)
    plans = {"cheapest_first": strategy_cheapest_first(p), "proportional": strategy_proportional(p)}
    strategies = []
    for name, pl in plans.items():
        strategies.append({"strategy": name, "plan": pl, "cost": plan_cost(p, pl), "value": plan_value(p, pl),
                           "width_after_records": sum(remaining_width(g, pl[g.name]) for g in p.groups),
                           "meets_minimums": all(pl[g.name] >= g.minimum for g in p.groups),
                           "decision": decision_after(p, pl)})
    rnd = strategy_random(p, seed)
    strategies.append({"strategy": "random", "plan": rnd["mean_plan"], "cost": rnd["mean_cost"], "value": rnd["mean_value"],
                       "value_range": [rnd["min_value"], rnd["max_value"]], "replications": rnd["replications"], "seed": seed,
                       "share_meeting_minimums": rnd["share_meeting_minimums"]})
    optimal = None
    if sol["status"] == "optimal":
        pl = sol["plan"]
        optimal = {"strategy": "optimized", "plan": pl, "cost": sol["cost"], "value": sol["value"],
                   "width_after_records": sum(remaining_width(g, pl[g.name]) for g in p.groups), "meets_minimums": True,
                   "decision": decision_after(p, pl), "verified": sol["verified"], "within_budget": sol["within_budget"],
                   "execution_ms": sol["execution_ms"]}
        strategies.append(optimal)
    plan_for_detail = sol["plan"] if sol["status"] == "optimal" else {g.name: 0 for g in p.groups}
    return {
        "objective": p.objective, "status": sol["status"], "reason": sol.get("reason"),
        "groups": [{"name": g.name, "unknown": g.m, "cost": g.cost, "capacity": g.capacity, "minimum": g.minimum, "weight": g.weight,
                    "assumed_min_rate": float(g.min_rate), "assumed_max_rate": float(g.max_rate), "L": g.L, "U": g.U,
                    "width_records": g.width, "slack": g.slack,
                    "recommended": plan_for_detail[g.name], "remaining_width_records": remaining_width(g, plan_for_detail[g.name])}
                   for g in p.groups],
        "optimal": optimal, "strategies": strategies,
        "bounds": bounds_after_extremes(p, plan_for_detail),
        "decision": decision_after(p, plan_for_detail),
        "marginal": marginal_values(p, plan_for_detail),
        "budget_curve": budget_curve(p) if curve else [],
        "illustrative": illustrative_probabilities(p, plan_for_detail) if illustrative else None,
        "model": "Worst-case guaranteed reduction: no assumption about the outcomes that will be collected.",
        "notes": ["Collecting these observations does not guarantee any particular outcome; it guarantees only the stated "
                  "maximum remaining width of the identification interval.",
                  "Group rate ranges are used only if you confirmed them; the global assumption range is not used here."],
    }
