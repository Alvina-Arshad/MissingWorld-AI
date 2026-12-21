"""Adversarial Evidence Engine: feasible alternative worlds that challenge a decision.

Population model (the same one the rest of MissingWorld uses):
  * N people in the reference population; y observed positives in total.
  * Subgroup g has observed_n observed outcomes (observed_y positive) that are
    immutable, and m_g unknown outcomes. x_g = positives among the unknowns.
  * Confirmed assumptions restrict x_g to [ceil(min_rate*m_g), floor(max_rate*m_g)];
    a locked group keeps its reference value; an optional range limits the total
    number of unknown positives.
A world is an integer vector x. A decision is a conjunction of threshold
conditions on the whole population or on chosen subgroups (each group's rate is
over all its members: observed plus unknown).

Objectives
  needs a reference world r (supplied by the user, never invented):
    min_changes          minimise sum |x_g - r_g|  (flipped unknown outcomes)
    min_weighted_change  minimise sum w_g |x_g - r_g|
    min_groups_affected  minimise #{g : x_g != r_g}, then flips
  no reference needed (labelled as such, no "change" is claimed):
    max_deterioration        the feasible world least / most favourable to the primary condition
    min_threshold_violation  the failing world that misses the threshold by the least,
                             and the passing world that clears it by the least
    max_world_difference     a passing and a failing world as far apart as possible (L1)

Z3 Optimize solves each problem exactly (linear integer arithmetic); ties are
broken lexicographically so results are reproducible. Every returned world is
re-checked by plain integer/Fraction arithmetic, and `enumerate_problem` gives
an exhaustive reference for small problems (tests and benchmark).
"""
from __future__ import annotations

import itertools
import math
import time
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal, Optional

import z3
from pydantic import BaseModel, Field, model_validator

from .solver import _Z3_LOCK

ENGINE = "adversarial/1.0"
MAX_GROUPS = 40
MAX_CONDITIONS = 6
REFERENCE_OBJECTIVES = ("min_changes", "min_weighted_change", "min_groups_affected")
FREE_OBJECTIVES = ("max_deterioration", "min_threshold_violation", "max_world_difference")
Objective = Literal["min_changes", "min_weighted_change", "min_groups_affected",
                    "max_deterioration", "min_threshold_violation", "max_world_difference"]


class AdversarialError(ValueError):
    pass


class AdvGroup(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    m: int = Field(..., ge=0, le=10**9)                 # unknown outcomes
    observed_n: int = Field(0, ge=0, le=10**9)
    observed_y: int = Field(0, ge=0, le=10**9)
    min_rate: str = "0"                                 # confirmed range for the unknowns (exact rationals)
    max_rate: str = "1"
    weight: int = Field(1, ge=0, le=10**6)              # cost per flipped outcome (min_weighted_change)
    locked: bool = False                                # unknowns fixed to the reference value

    @model_validator(mode="after")
    def _obs(self):
        if self.observed_y > self.observed_n:
            raise ValueError(f"Group '{self.name}': observed positives exceed observed outcomes.")
        return self


class AdvCondition(BaseModel):
    label: str = Field("Decision condition", max_length=160)
    groups: Optional[list[str]] = None                  # None = whole population
    op: Literal[">=", ">", "<=", "<"] = ">="
    threshold: str = Field(..., max_length=24)


class AdvProblem(BaseModel):
    N: int = Field(..., ge=1, le=10**9)
    y: int = Field(..., ge=0, le=10**9)                 # observed positives in the whole population
    groups: list[AdvGroup] = Field(..., min_length=1, max_length=MAX_GROUPS)
    conditions: list[AdvCondition] = Field(..., min_length=1, max_length=MAX_CONDITIONS)
    reference: Optional[dict[str, int]] = None
    reference_label: Optional[str] = Field(None, max_length=400)
    unknown_positive_range: Optional[tuple[int, int]] = None
    objective: Objective = "min_changes"
    timeout_ms: int = Field(5000, ge=100, le=20000)

    @model_validator(mode="after")
    def _check(self):
        names = [g.name for g in self.groups]
        if len(set(names)) != len(names):
            raise ValueError("Group names must be unique.")
        if self.y > self.N:
            raise ValueError("Observed positives exceed the population.")
        if sum(g.m + g.observed_n for g in self.groups) > self.N:
            raise ValueError("Observed plus unknown outcomes across groups exceed the population.")
        if sum(g.observed_y for g in self.groups) > self.y:
            raise ValueError("Group observed positives exceed the population's observed positives.")
        outside = self.N - sum(g.m + g.observed_n for g in self.groups)
        if self.y - sum(g.observed_y for g in self.groups) > outside:
            raise ValueError("Observed positives outside the listed groups exceed the people outside them.")
        for c in self.conditions:
            for g in c.groups or []:
                if g not in names:
                    raise ValueError(f"Condition '{c.label}' refers to unknown group '{g}'.")
        if self.objective in REFERENCE_OBJECTIVES and self.reference is None:
            raise ValueError("This objective measures changes, so it needs an explicit reference world.")
        if self.reference is not None:
            for k in self.reference:
                if k not in names:
                    raise ValueError(f"Reference world names unknown group '{k}'.")
            for g in self.groups:
                if g.name not in self.reference:
                    raise ValueError(f"Reference world gives no value for group '{g.name}'.")
        if any(g.locked for g in self.groups) and self.reference is None:
            raise ValueError("Locked groups keep their reference value, so a reference world is required.")
        return self


def _rat(s: str, what: str) -> Fraction:
    try:
        v = Fraction(str(s).strip().rstrip("%")) / (100 if str(s).strip().endswith("%") else 1)
    except (ValueError, ZeroDivisionError):
        raise AdversarialError(f"{what}: '{s}' is not a number.") from None
    if v < 0 or v > 1:
        raise AdversarialError(f"{what} must lie between 0% and 100%.")
    return v


@dataclass
class _G:
    name: str
    m: int
    on: int
    oy: int
    lo: int
    hi: int
    w: int
    locked: bool


def _groups(p: AdvProblem) -> list[_G]:
    out = []
    for g in p.groups:
        lo_r, hi_r = _rat(g.min_rate, f"Group '{g.name}' minimum rate"), _rat(g.max_rate, f"Group '{g.name}' maximum rate")
        if lo_r > hi_r:
            raise AdversarialError(f"Group '{g.name}': minimum rate above maximum rate.")
        lo, hi = math.ceil(lo_r * g.m), math.floor(hi_r * g.m)
        if lo > hi:
            raise AdversarialError(f"Group '{g.name}': no whole number of positives fits the confirmed range.")
        out.append(_G(g.name, g.m, g.observed_n, g.observed_y, lo, hi, g.weight, g.locked))
    return out


def _conds(p: AdvProblem):
    return [(c, _rat(c.threshold, f"Condition '{c.label}' threshold")) for c in p.conditions]


# ---------------------------------------------------------------------------
# Independent checker (no solver)
# ---------------------------------------------------------------------------
def condition_value(p: AdvProblem, gs: list[_G], c: AdvCondition, x: dict[str, int]) -> Fraction:
    if c.groups is None:
        return Fraction(p.y + sum(x.values()), p.N)
    sel = [g for g in gs if g.name in c.groups]
    den = sum(g.on + g.m for g in sel)
    if den == 0:
        raise AdversarialError(f"Condition '{c.label}' covers an empty population.")
    return Fraction(sum(g.oy + x[g.name] for g in sel), den)


def holds(v: Fraction, op: str, t: Fraction) -> bool:
    return {">=": v >= t, ">": v > t, "<=": v <= t, "<": v < t}[op]


def check_world(p: AdvProblem, x: dict[str, int]) -> dict:
    gs = _groups(p)
    problems = []
    for g in gs:
        v = x.get(g.name)
        if not isinstance(v, int) or v < 0 or v > g.m:
            problems.append(f"{g.name}: positives among unknowns must be 0..{g.m}")
            continue
        if not g.lo <= v <= g.hi:
            problems.append(f"{g.name}: {v} outside the confirmed range {g.lo}..{g.hi}")
        if g.locked and p.reference is not None and v != p.reference[g.name]:
            problems.append(f"{g.name}: locked group changed")
    if problems:
        return {"feasible": False, "problems": problems}
    tot = sum(x.values())
    if p.unknown_positive_range and not p.unknown_positive_range[0] <= tot <= p.unknown_positive_range[1]:
        problems.append("total unknown positives outside the stated range")
    conds = []
    for c, t in _conds(p):
        v = condition_value(p, gs, c, x)
        conds.append({"label": c.label, "value": str(v), "value_pct": float(v) * 100, "op": c.op, "threshold": str(t), "holds": holds(v, c.op, t)})
    return {"feasible": not problems, "problems": problems, "conditions": conds, "passes": all(c["holds"] for c in conds)}


# ---------------------------------------------------------------------------
# Z3 model
# ---------------------------------------------------------------------------
def _cond_expr(p: AdvProblem, gs: list[_G], X: dict, c: AdvCondition, t: Fraction):
    if c.groups is None:
        num, den = p.y + z3.Sum([X[g.name] for g in gs]), p.N
    else:
        sel = [g for g in gs if g.name in c.groups]
        num, den = sum(g.oy for g in sel) + z3.Sum([X[g.name] for g in sel]), sum(g.on + g.m for g in sel)
        if den == 0:
            raise AdversarialError(f"Condition '{c.label}' covers an empty population.")
    lhs, rhs = t.denominator * num, t.numerator * den
    return {">=": lhs >= rhs, ">": lhs > rhs, "<=": lhs <= rhs, "<": lhs < rhs}[c.op], lhs - rhs


def _model(p: AdvProblem, gs: list[_G]):
    X = {g.name: z3.Int(f"x__{i}") for i, g in enumerate(gs)}
    cons = []
    for g in gs:
        cons += [X[g.name] >= g.lo, X[g.name] <= g.hi]
        if g.locked:
            cons.append(X[g.name] == p.reference[g.name])
    if p.unknown_positive_range:
        lo, hi = p.unknown_positive_range
        cons += [z3.Sum(list(X.values())) >= lo, z3.Sum(list(X.values())) <= hi]
    return X, cons


def _opt(p: AdvProblem) -> z3.Optimize:
    o = z3.Optimize()
    o.set("timeout", p.timeout_ms)
    return o


def _world(m, X: dict) -> dict[str, int]:
    return {k: m.eval(v, model_completion=True).as_long() for k, v in X.items()}


def _st(r) -> str:
    return "sat" if r == z3.sat else "unsat" if r == z3.unsat else "unknown"


def _solve_side(p: AdvProblem, gs, side: str, objective: str) -> dict:
    """Optimal world on one side of the decision (side = 'pass' | 'fail')."""
    X, base = _model(p, gs)
    conds = [_cond_expr(p, gs, X, c, t) for c, t in _conds(p)]
    decision = z3.And(*[e for e, _ in conds])
    o = _opt(p)
    o.add(*base)
    o.add(decision if side == "pass" else z3.Not(decision))
    ref = p.reference
    D = {}
    if ref is not None:
        for g in gs:
            d = z3.Int(f"d__{g.name}")
            o.add(d >= X[g.name] - ref[g.name], d >= ref[g.name] - X[g.name])
            D[g.name] = d
    obj_desc = ""
    if objective == "min_changes":
        o.minimize(z3.Sum(list(D.values())))
        obj_desc = "unknown outcomes flipped relative to the reference world"
    elif objective == "min_weighted_change":
        o.minimize(z3.Sum([g.w * D[g.name] for g in gs]))
        o.minimize(z3.Sum(list(D.values())))
        obj_desc = "weighted flipped outcomes relative to the reference world"
    elif objective == "min_groups_affected":
        A = {g.name: z3.Bool(f"a__{g.name}") for g in gs}
        for g in gs:
            o.add(z3.Implies(z3.Not(A[g.name]), X[g.name] == ref[g.name]))
        o.minimize(z3.Sum([z3.If(A[g.name], 1, 0) for g in gs]))
        o.minimize(z3.Sum(list(D.values())))
        obj_desc = "subgroups changed relative to the reference world (then flipped outcomes)"
    elif objective == "max_deterioration":
        c0, t0 = _conds(p)[0]
        _, margin = conds[0]
        # "pass" side = most favourable world; "fail" side = least favourable world (for >=/>: low values).
        better_high = c0.op in (">=", ">")
        if (side == "pass") == better_high:
            o.maximize(margin)
        else:
            o.minimize(margin)
        obj_desc = "most extreme value of the primary condition on this side"
    elif objective == "min_threshold_violation":
        c0, t0 = _conds(p)[0]
        _, margin = conds[0]
        # pass side: smallest margin above the line; fail side: smallest shortfall.
        better_high = c0.op in (">=", ">")
        if (side == "pass") == better_high:
            o.minimize(margin)
        else:
            o.maximize(margin)
        obj_desc = "closest world to the primary threshold on this side"
    if ref is not None and objective not in REFERENCE_OBJECTIVES:
        o.minimize(z3.Sum(list(D.values())))
    for g in gs:   # deterministic tie-break
        o.minimize(X[g.name])
    r = o.check()
    st = _st(r)
    out = {"side": side, "status": st, "objective_description": obj_desc}
    if st != "sat":
        out["message"] = (f"No feasible world {'passes' if side == 'pass' else 'fails'} the decision."
                          if st == "unsat" else "The solver could not finish within the time limit; no result is claimed.")
        return out
    x = _world(o.model(), X)
    out.update(_describe(p, gs, x))
    out["optimal"] = True
    return out


def _describe(p: AdvProblem, gs: list[_G], x: dict[str, int]) -> dict:
    chk = check_world(p, x)
    ref = p.reference
    groups = []
    for g in gs:
        row = {"name": g.name, "unknown": g.m, "observed_n": g.on, "observed_y": g.oy, "x": x[g.name],
               "range": [g.lo, g.hi], "at_lower": x[g.name] == g.lo, "at_upper": x[g.name] == g.hi}
        if ref is not None:
            row["reference_x"] = ref[g.name]
            row["change"] = x[g.name] - ref[g.name]
        groups.append(row)
    flips = sum(abs(r["change"]) for r in groups) if ref is not None else None
    binding = [f"{r['name']}: unknown positives at {'lower' if r['at_lower'] else 'upper'} limit of the confirmed range"
               for r in groups if r["unknown"] > 0 and (r["at_lower"] or r["at_upper"]) and r["range"] != [0, r["unknown"]]]
    binding += [f"{r['name']}: {'all' if r['x'] == r['unknown'] else 'none'} of the unknown outcomes positive"
                for r in groups if r["unknown"] > 0 and r["range"] == [0, r["unknown"]] and (r["at_lower"] or r["at_upper"])]
    for c in chk.get("conditions", []):
        v, t = Fraction(c["value"]), Fraction(c["threshold"])
        if abs(v - t) * p.N <= 1:
            binding.append(f"{c['label']}: within one outcome of the threshold")
    return {"world": x, "groups": groups, "check": chk, "verified": chk["feasible"], "passes": chk.get("passes"),
            "flips": flips, "weighted_flips": (sum(abs(r["change"]) * g.w for r, g in zip(groups, gs)) if ref is not None else None),
            "groups_affected": ([r["name"] for r in groups if r["change"] != 0] if ref is not None else None),
            "binding": binding}


def _max_difference(p: AdvProblem, gs) -> dict:
    Xp, bp = _model(p, gs)
    Xf = {g.name: z3.Int(f"y__{i}") for i, g in enumerate(gs)}
    bf = []
    for g in gs:
        bf += [Xf[g.name] >= g.lo, Xf[g.name] <= g.hi]
        if g.locked:
            bf.append(Xf[g.name] == p.reference[g.name])
    if p.unknown_positive_range:
        lo, hi = p.unknown_positive_range
        bf += [z3.Sum(list(Xf.values())) >= lo, z3.Sum(list(Xf.values())) <= hi]
    cp = z3.And(*[_cond_expr(p, gs, Xp, c, t)[0] for c, t in _conds(p)])
    cf = z3.And(*[_cond_expr(p, gs, Xf, c, t)[0] for c, t in _conds(p)])
    o = _opt(p)
    o.add(*bp, *bf, cp, z3.Not(cf))
    D = []
    for g in gs:
        d = z3.Int(f"dd__{g.name}")
        o.add(z3.Or(d == Xp[g.name] - Xf[g.name], d == Xf[g.name] - Xp[g.name]), d >= 0)
        D.append(d)
    o.maximize(z3.Sum(D))
    for g in gs:
        o.minimize(Xp[g.name])
        o.minimize(Xf[g.name])
    r = o.check()
    st = _st(r)
    if st != "sat":
        return {"status": st, "message": "There is no pair of worlds that disagree on the decision." if st == "unsat" else "Solver time limit reached."}
    m = o.model()
    a, b = _world(m, Xp), _world(m, Xf)
    return {"status": "sat", "optimal": True, "pass_world": _describe(p, gs, a), "fail_world": _describe(p, gs, b),
            "distance": sum(abs(a[k] - b[k]) for k in a)}


def solve(p: AdvProblem) -> dict:
    t0 = time.perf_counter()
    gs = _groups(p)
    _conds(p)
    for c in p.conditions:           # validate denominators early
        if c.groups is not None and sum(g.on + g.m for g in gs if g.name in c.groups) == 0:
            raise AdversarialError(f"Condition '{c.label}' covers an empty population.")
    out: dict = {"engine": ENGINE, "objective": p.objective, "needs_reference": p.objective in REFERENCE_OBJECTIVES}
    with _Z3_LOCK:
        if p.reference is not None:
            ref = dict(p.reference)
            chk = check_world(p, ref)
            out["reference"] = {"label": p.reference_label or "User-supplied reference world", **_describe(p, gs, ref)}
            if not chk["feasible"]:
                raise AdversarialError("The reference world is not feasible: " + "; ".join(chk["problems"]))
        if p.objective == "max_world_difference":
            out["pair"] = _max_difference(p, gs)
        else:
            out["pass"] = _solve_side(p, gs, "pass", p.objective)
            out["fail"] = _solve_side(p, gs, "fail", p.objective)
    sides = [out.get("pass", {}).get("status"), out.get("fail", {}).get("status")] if "pair" not in out else [out["pair"]["status"]]
    if "unknown" in sides:
        out["verdict"] = "unknown"
    elif "pair" in out:
        out["verdict"] = "contested" if out["pair"]["status"] == "sat" else "settled"
    else:
        ps, fs = out["pass"]["status"], out["fail"]["status"]
        out["verdict"] = "contested" if ps == fs == "sat" else "always_passes" if ps == "sat" else "always_fails" if fs == "sat" else "infeasible"
    if p.reference is not None and p.objective in REFERENCE_OBJECTIVES:
        rp = out["reference"]["passes"]
        flip = out["fail"] if rp else out["pass"]
        out["counterexample"] = {"from": "pass" if rp else "fail", "to": "fail" if rp else "pass",
                                 "status": flip["status"], "flips": flip.get("flips"), "groups_affected": flip.get("groups_affected"),
                                 "label": "minimum counterexample" if flip.get("optimal") else "no counterexample"}
    out["execution_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    out["note"] = ("Alternative worlds are hypothetical assignments of the unknown outcomes. Observed outcomes are never changed."
                   + ("" if p.reference is not None else " No reference world was supplied, so no result is described as a change."))
    return out


# ---------------------------------------------------------------------------
# Exhaustive reference (small problems only)
# ---------------------------------------------------------------------------
def enumerate_problem(p: AdvProblem, limit: int = 200_000) -> dict:
    gs = _groups(p)
    ranges = []
    for g in gs:
        if g.locked:
            ranges.append([p.reference[g.name]] if g.lo <= p.reference[g.name] <= g.hi else [])
        else:
            ranges.append(range(g.lo, g.hi + 1))
    total = 1
    for r in ranges:
        total *= max(1, len(r))
    if total > limit:
        raise ValueError("problem too large to enumerate")
    conds = _conds(p)
    ref = p.reference
    best: dict = {}
    worlds = {"pass": [], "fail": []}
    for combo in itertools.product(*ranges):
        x = {g.name: v for g, v in zip(gs, combo)}
        if p.unknown_positive_range and not p.unknown_positive_range[0] <= sum(combo) <= p.unknown_positive_range[1]:
            continue
        vals = [condition_value(p, gs, c, x) for c, _ in conds]
        ok = all(holds(v, c.op, t) for v, (c, t) in zip(vals, conds))
        side = "pass" if ok else "fail"
        c0, t0 = conds[0]
        margin = vals[0] - t0
        rec = {"x": x, "margin": margin}
        if ref is not None:
            rec["flips"] = sum(abs(x[k] - ref[k]) for k in x)
            rec["weighted"] = sum(abs(x[g.name] - ref[g.name]) * g.w for g in gs)
            rec["affected"] = sum(1 for k in x if x[k] != ref[k])
        worlds[side].append(rec)
    better_high = conds[0][0].op in (">=", ">")
    for side in ("pass", "fail"):
        W = worlds[side]
        if not W:
            best[side] = None
            continue
        b = {}
        if ref is not None:
            b["min_changes"] = min(w["flips"] for w in W)
            b["min_weighted_change"] = min(w["weighted"] for w in W)
            b["min_groups_affected"] = min(w["affected"] for w in W)
        ms = [w["margin"] for w in W]
        extreme_high = (side == "pass") == better_high
        b["max_deterioration"] = max(ms) if extreme_high else min(ms)
        b["min_threshold_violation"] = min(ms) if extreme_high else max(ms)
        best[side] = b
    if worlds["pass"] and worlds["fail"]:
        best["max_world_difference"] = max(sum(abs(a["x"][k] - b["x"][k]) for k in a["x"]) for a in worlds["pass"] for b in worlds["fail"])
    else:
        best["max_world_difference"] = None
    best["counts"] = {k: len(v) for k, v in worlds.items()}
    return best


def margin_of(p: AdvProblem, world: dict[str, int]) -> Fraction:
    gs = _groups(p)
    c, t = _conds(p)[0]
    return condition_value(p, gs, c, world) - t
