"""Multi-Claim Reality Engine: shared-world consistency of several related claims.

A *reality* is an integer assignment of, for every declared population group g,
    n_g  = number of members, and
    p_g  = number of members with the positive outcome (0 <= p_g <= n_g).

Claims (sizes, counts, rates, rate comparisons) and explicitly declared group
relations (partitions, subsets, two-set unions with a modelled intersection)
become integer constraints. Nothing is assumed: groups are only mutually
exclusive or exhaustive when a relation says so, and a rounded percentage is an
interval under an explicit rounding model, never an exact equality.

Z3 (de Moura & Bjorner, 2008) decides feasibility over the integers. Every claim
is guarded by its own Boolean literal so that an unsatisfiable core names claims,
not solver internals. Cores are shrunk by deletion to an inclusion-minimal
conflicting set (a MUS), and a separate bounded search looks for a
minimum-cardinality conflicting set. Minimum corrections use Z3 Optimize over
per-claim slack variables measured in people/outcomes.

Every world the solver returns is re-checked by ``check_world``: plain Python
with exact ``Fraction`` arithmetic and no solver. A solver ``unknown`` or timeout
is reported as such and is never treated as a contradiction.

All linear claim types are decided exactly. Rate *comparisons* between two
groups whose sizes are not fixed are non-linear; Z3 may answer ``unknown`` for
them, which is reported honestly.
"""
from __future__ import annotations

import itertools
import math
import re
import time
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Literal, Optional

import z3
from pydantic import BaseModel, Field, field_validator, model_validator

from .solver import _Z3_LOCK

ENGINE = "multiclaim/1.0"
MAX_GROUPS = 40
MAX_CLAIMS = 80
MAX_DECISIONS = 10
MAX_ABS_VALUE = 10**9
DEFAULT_TIMEOUT_MS = 3000
MIN_CARD_BUDGET = 400          # subset checks allowed in the minimum-cardinality search
MAX_ALT_REPAIRS = 4

ID_RE = re.compile(r"^[A-Za-z0-9_\-]{1,40}$")
Op = Literal["=", "<=", ">=", "<", ">"]


class MultiClaimError(ValueError):
    """Invalid specification (reported to the user as invalid input)."""


# ---------------------------------------------------------------------------
# Typed specification (AI may propose one; it is data, never code)
# ---------------------------------------------------------------------------
class SourceRef(BaseModel):
    document_id: Optional[str] = Field(None, max_length=80)
    quote: Optional[str] = Field(None, max_length=600)
    location: Optional[str] = Field(None, max_length=120)


class MCGroup(BaseModel):
    id: str
    label: str = Field(..., max_length=120)

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not ID_RE.match(v):
            raise ValueError("Group ids use letters, digits, '-' or '_' (max 40).")
        return v


class MCRelation(BaseModel):
    """partition: parts lie inside whole; exclusive/exhaustive only when stated.
    subset: parts[0] lies inside whole.
    union: whole = parts[0] ∪ parts[1] with intersection group `intersection`."""
    kind: Literal["partition", "subset", "union"]
    whole: str
    parts: list[str] = Field(..., min_length=1, max_length=20)
    exclusive: bool = False
    exhaustive: bool = False
    intersection: Optional[str] = None
    source: Optional[SourceRef] = None

    @model_validator(mode="after")
    def _shape(self):
        if self.kind == "partition" and len(self.parts) < 2:
            raise ValueError("A partition needs at least two parts.")
        if self.kind == "subset" and len(self.parts) != 1:
            raise ValueError("A subset relation has exactly one part.")
        if self.kind == "union" and (len(self.parts) != 2 or not self.intersection):
            raise ValueError("A union relation needs two parts and an explicit intersection group.")
        if self.kind != "partition" and (self.exclusive or self.exhaustive):
            raise ValueError("exclusive/exhaustive apply to partitions only.")
        if self.whole in self.parts or len(set(self.parts)) != len(self.parts):
            raise ValueError("A relation's groups must be distinct.")
        return self


class MCClaim(BaseModel):
    id: str
    label: str = Field(..., max_length=200)
    kind: Literal["size", "count", "rate", "compare"]
    group: str
    other_group: Optional[str] = None          # compare only
    measure: Literal["positive", "negative"] = "positive"
    op: Op = "="
    value: str = Field("0", max_length=40)     # "600", "85%", "0.85", "17/20"; unused for compare
    rounding: Literal["exact", "nearest", "truncate"] = "exact"
    resolution: Optional[str] = Field(None, max_length=20)  # e.g. "1%"; default from the digits written
    hard: bool = False                         # immutable in repairs
    weight: str = Field("1", max_length=20)    # cost per person/outcome of adjustment
    removable: bool = False                    # may a repair drop this claim entirely?
    removal_cost: str = Field("1000000", max_length=20)
    source: Optional[SourceRef] = None

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not ID_RE.match(v):
            raise ValueError("Claim ids use letters, digits, '-' or '_' (max 40).")
        return v

    @model_validator(mode="after")
    def _shape(self):
        if self.kind == "compare":
            if not self.other_group or self.other_group == self.group:
                raise ValueError("A comparison needs a different other_group.")
            if self.op == "=":
                raise ValueError("Comparisons use <, <=, > or >=.")
        if self.kind in ("size", "count") and self.rounding != "exact":
            raise ValueError("Rounding models apply to rates only.")
        if self.rounding != "exact" and self.op != "=":
            raise ValueError("A rounding model applies to a reported value (op '=') only.")
        return self


class MCDecision(BaseModel):
    id: str
    label: str = Field(..., max_length=200)
    group: str
    measure: Literal["positive", "negative"] = "positive"
    op: Literal["<=", ">=", "<", ">"] = ">="
    threshold: str = Field(..., max_length=20)

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not ID_RE.match(v):
            raise ValueError("Decision ids use letters, digits, '-' or '_' (max 40).")
        return v


class MCSpec(BaseModel):
    title: str = Field("Untitled reality", max_length=160)
    synthetic: bool = True
    groups: list[MCGroup] = Field(..., min_length=1, max_length=MAX_GROUPS)
    relations: list[MCRelation] = Field(default_factory=list, max_length=MAX_GROUPS)
    claims: list[MCClaim] = Field(default_factory=list, max_length=MAX_CLAIMS)
    decisions: list[MCDecision] = Field(default_factory=list, max_length=MAX_DECISIONS)
    timeout_ms: int = Field(DEFAULT_TIMEOUT_MS, ge=100, le=10000)
    # Optional declared ceiling on every group's size (e.g. a known population cap).
    max_group_size: Optional[int] = Field(None, ge=0, le=MAX_ABS_VALUE)

    @model_validator(mode="after")
    def _refs(self):
        gids = [g.id for g in self.groups]
        if len(set(gids)) != len(gids):
            raise ValueError("Group ids must be unique.")
        known = set(gids)
        for r in self.relations:
            for x in [r.whole, *r.parts, *([r.intersection] if r.intersection else [])]:
                if x not in known:
                    raise ValueError(f"Relation refers to unknown group '{x}'.")
        cids = [c.id for c in self.claims]
        if len(set(cids)) != len(cids):
            raise ValueError("Claim ids must be unique.")
        for c in self.claims:
            for x in [c.group, *([c.other_group] if c.other_group else [])]:
                if x not in known:
                    raise ValueError(f"Claim '{c.id}' refers to unknown group '{x}'.")
        dids = [d.id for d in self.decisions]
        if len(set(dids)) != len(dids):
            raise ValueError("Decision ids must be unique.")
        for d in self.decisions:
            if d.group not in known:
                raise ValueError(f"Decision '{d.id}' refers to unknown group '{d.group}'.")
        return self


# ---------------------------------------------------------------------------
# Exact numeric parsing
# ---------------------------------------------------------------------------
def parse_rational(s: str, *, allow_percent: bool = True) -> Fraction:
    t = str(s).strip().replace(",", "")
    pct = t.endswith("%")
    if pct:
        if not allow_percent:
            raise MultiClaimError(f"'{s}' must be a plain number.")
        t = t[:-1].strip()
    if not re.fullmatch(r"[+-]?(\d+(\.\d+)?|\.\d+|\d+/\d+)", t):
        raise MultiClaimError(f"'{s}' is not a number (use 85%, 0.85 or 17/20).")
    try:
        v = Fraction(t)
    except (ValueError, ZeroDivisionError):
        raise MultiClaimError(f"'{s}' is not a valid number.") from None
    if abs(v.numerator) > MAX_ABS_VALUE or v.denominator > 10**6:
        raise MultiClaimError(f"'{s}' is outside the supported range.")
    return v / 100 if pct else v


def default_resolution(s: str) -> Fraction:
    """Smallest unit of the value as written: '85%' -> 1%, '85.0%' -> 0.1%, '0.85' -> 0.01."""
    t = str(s).strip().replace(",", "")
    pct = t.endswith("%")
    t = t.rstrip("%").strip()
    if "/" in t:
        return Fraction(0)
    dec = len(t.split(".")[1]) if "." in t else 0
    unit = Fraction(1, 10**dec)
    return unit / 100 if pct else unit


def _int_value(c: MCClaim) -> int:
    v = parse_rational(c.value, allow_percent=False)
    if v.denominator != 1:
        raise MultiClaimError(f"Claim '{c.id}': sizes and counts are whole numbers.")
    if v < 0:
        raise MultiClaimError(f"Claim '{c.id}': sizes and counts cannot be negative.")
    return int(v)


def _nonneg_rational(s: str, what: str) -> Fraction:
    v = parse_rational(s, allow_percent=False)
    if v < 0:
        raise MultiClaimError(f"{what} cannot be negative.")
    return v


@dataclass(frozen=True)
class RateBand:
    """lo/hi bounds on q/n with per-end strictness; None = unbounded."""
    lo: Optional[Fraction]
    hi: Optional[Fraction]
    lo_strict: bool = False
    hi_strict: bool = False

    def describe(self) -> str:
        def pct(x: Fraction) -> str:
            return _pct(x)
        if self.lo is not None and self.hi is not None and self.lo == self.hi:
            return f"exactly {pct(self.lo)}"
        parts = []
        if self.lo is not None:
            parts.append(("> " if self.lo_strict else "≥ ") + pct(self.lo))
        if self.hi is not None:
            parts.append(("< " if self.hi_strict else "≤ ") + pct(self.hi))
        return " and ".join(parts) or "any rate"


def rate_band(c: MCClaim) -> RateBand:
    v = parse_rational(c.value)
    if v < 0 or v > 1:
        raise MultiClaimError(f"Claim '{c.id}': a rate must lie between 0% and 100%.")
    if c.op == "=":
        if c.rounding == "exact":
            return RateBand(v, v)
        h = parse_rational(c.resolution) if c.resolution else default_resolution(c.value)
        if h <= 0:
            raise MultiClaimError(f"Claim '{c.id}': a rounding model needs a positive resolution.")
        if c.rounding == "nearest":
            # Closed on both ends: covers round-half-up and round-half-even.
            return RateBand(max(Fraction(0), v - h / 2), min(Fraction(1), v + h / 2))
        return RateBand(v, min(Fraction(1), v + h), hi_strict=v + h <= 1)   # truncate: [v, v+h)
    return {">=": RateBand(v, None), ">": RateBand(v, None, lo_strict=True),
            "<=": RateBand(None, v), "<": RateBand(None, v, hi_strict=True)}[c.op]


def _pct(x: Fraction) -> str:
    v = x * 100
    if v.denominator == 1:
        return f"{v.numerator}%"
    f = float(v)
    s = f"{f:.2f}".rstrip("0").rstrip(".")
    return f"{s}%" if Fraction(s) == v else f"≈{s}%"


def _pp(x: Fraction) -> str:
    """A difference of two rates, in percentage points."""
    t = _pct(x).replace("%", "")
    return f"{t} percentage point{'' if t == '1' else 's'}"


def _cmp(a, op: str, b) -> bool:
    return {"=": a == b, "<=": a <= b, ">=": a >= b, "<": a < b, ">": a > b}[op]


# ---------------------------------------------------------------------------
# Independent checker: exact arithmetic, no solver
# ---------------------------------------------------------------------------
def _q(world: dict, g: str, measure: str) -> int:
    n, p = world[g]["n"], world[g]["p"]
    return p if measure == "positive" else n - p


def relation_violations(spec: MCSpec, world: dict) -> list[str]:
    out = []
    for g in spec.groups:
        w = world.get(g.id)
        if w is None or not isinstance(w.get("n"), int) or not isinstance(w.get("p"), int):
            out.append(f"group {g.id}: missing assignment")
            continue
        if w["n"] < 0 or w["p"] < 0 or w["p"] > w["n"]:
            out.append(f"group {g.id}: need 0 ≤ positives ≤ size")
        elif spec.max_group_size is not None and w["n"] > spec.max_group_size:
            out.append(f"group {g.id}: size above the declared maximum {spec.max_group_size}")
    if out:
        return out

    def sub(child: str, parent: str, tag: str):
        c, p = world[child], world[parent]
        if c["n"] > p["n"] or c["p"] > p["p"] or (c["n"] - c["p"]) > (p["n"] - p["p"]):
            out.append(f"{tag}: {child} must lie inside {parent}")

    for r in spec.relations:
        if r.kind == "subset":
            sub(r.parts[0], r.whole, "subset")
        elif r.kind == "partition":
            for x in r.parts:
                sub(x, r.whole, "partition")
            for key in ("n", "p", "neg"):
                tot = sum((world[x]["n"] - world[x]["p"]) if key == "neg" else world[x][key] for x in r.parts)
                whole = (world[r.whole]["n"] - world[r.whole]["p"]) if key == "neg" else world[r.whole][key]
                if r.exclusive and r.exhaustive and tot != whole:
                    out.append(f"partition of {r.whole}: parts must add up exactly ({key})")
                elif r.exclusive and not r.exhaustive and tot > whole:
                    out.append(f"partition of {r.whole}: exclusive parts cannot exceed the whole ({key})")
                elif r.exhaustive and not r.exclusive and tot < whole:
                    out.append(f"partition of {r.whole}: exhaustive parts must cover the whole ({key})")
        else:  # union
            a, b, i, u = r.parts[0], r.parts[1], r.intersection, r.whole
            sub(i, a, "union"); sub(i, b, "union"); sub(a, u, "union"); sub(b, u, "union")
            for key in ("n", "p"):
                if world[u][key] != world[a][key] + world[b][key] - world[i][key]:
                    out.append(f"union {u}: |A∪B| = |A|+|B|−|A∩B| ({key})")
    return out


def claim_holds(c: MCClaim, world: dict) -> bool:
    if c.kind == "size":
        return _cmp(world[c.group]["n"], c.op, _int_value(c))
    if c.kind == "count":
        return _cmp(_q(world, c.group, c.measure), c.op, _int_value(c))
    if c.kind == "rate":
        n = world[c.group]["n"]
        if n == 0:
            return False
        r = Fraction(_q(world, c.group, c.measure), n)
        b = rate_band(c)
        if b.lo is not None and not (r > b.lo if b.lo_strict else r >= b.lo):
            return False
        if b.hi is not None and not (r < b.hi if b.hi_strict else r <= b.hi):
            return False
        return True
    na, nb = world[c.group]["n"], world[c.other_group]["n"]
    if na == 0 or nb == 0:
        return False
    return _cmp(Fraction(_q(world, c.group, c.measure), na), c.op, Fraction(_q(world, c.other_group, c.measure), nb))


def required_slack(c: MCClaim, world: dict) -> Optional[int]:
    """Smallest integer adjustment (people/outcomes) that makes the claim hold in
    this world; None when no adjustment can (empty group for a rate, or a
    comparison, which can only be removed)."""
    if c.kind in ("size", "count"):
        x = world[c.group]["n"] if c.kind == "size" else _q(world, c.group, c.measure)
        v = _int_value(c)
        return {"=": abs(x - v), "<=": max(0, x - v), ">=": max(0, v - x),
                "<": max(0, x - v + 1), ">": max(0, v - x + 1)}[c.op]
    if c.kind == "rate":
        n = world[c.group]["n"]
        if n == 0:
            return None
        q = _q(world, c.group, c.measure)
        b = rate_band(c)
        s = 0
        if b.lo is not None:   # need q >= lo*n - s  (strict: q > lo*n - s)
            x = b.lo * n - q
            s = max(s, (math.floor(x) + 1 if x >= 0 else 0) if b.lo_strict else max(0, math.ceil(x)))
        if b.hi is not None:   # need q <= hi*n + s  (strict: q < hi*n + s)
            x = q - b.hi * n
            s = max(s, (math.floor(x) + 1 if x >= 0 else 0) if b.hi_strict else max(0, math.ceil(x)))
        return s
    return 0 if claim_holds(c, world) else None


def decision_holds(d: MCDecision, world: dict) -> Optional[bool]:
    n = world[d.group]["n"]
    if n == 0:
        return None
    return _cmp(Fraction(_q(world, d.group, d.measure), n), d.op, parse_rational(d.threshold))


def check_world(spec: MCSpec, world: dict, claim_ids: Optional[list[str]] = None) -> list[str]:
    """Violations of relations and of the given claims (default: all) in `world`."""
    out = relation_violations(spec, world)
    if out:
        return out
    ids = set(claim_ids) if claim_ids is not None else None
    for c in spec.claims:
        if (ids is None or c.id in ids) and not claim_holds(c, world):
            out.append(f"claim {c.id} does not hold")
    return out


# ---------------------------------------------------------------------------
# Z3 encoding
# ---------------------------------------------------------------------------
@dataclass
class _Enc:
    spec: MCSpec
    n: dict = field(default_factory=dict)
    p: dict = field(default_factory=dict)

    def q(self, g: str, measure: str):
        return self.p[g] if measure == "positive" else self.n[g] - self.p[g]


def _base(spec: MCSpec, real: bool = False) -> tuple[_Enc, list]:
    """Integer encoding; real=True gives the fractional-count relaxation used to
    tell substantive conflicts from ones caused only by whole-number counts."""
    e = _Enc(spec)
    cons = []
    V = z3.Real if real else z3.Int
    for g in spec.groups:
        e.n[g.id] = V(f"n__{g.id}")
        e.p[g.id] = V(f"p__{g.id}")
        cons += [e.n[g.id] >= 0, e.p[g.id] >= 0, e.p[g.id] <= e.n[g.id]]
        if spec.max_group_size is not None:
            cons.append(e.n[g.id] <= spec.max_group_size)

    def sub(c: str, par: str):
        return [e.n[c] <= e.n[par], e.p[c] <= e.p[par], e.n[c] - e.p[c] <= e.n[par] - e.p[par]]

    for r in spec.relations:
        if r.kind == "subset":
            cons += sub(r.parts[0], r.whole)
        elif r.kind == "partition":
            for x in r.parts:
                cons += sub(x, r.whole)
            for f in (lambda g: e.n[g], lambda g: e.p[g], lambda g: e.n[g] - e.p[g]):
                tot = z3.Sum([f(x) for x in r.parts])
                if r.exclusive and r.exhaustive:
                    cons.append(tot == f(r.whole))
                elif r.exclusive:
                    cons.append(tot <= f(r.whole))
                elif r.exhaustive:
                    cons.append(tot >= f(r.whole))
        else:
            a, b, i, u = r.parts[0], r.parts[1], r.intersection, r.whole
            cons += sub(i, a) + sub(i, b) + sub(a, u) + sub(b, u)
            cons += [e.n[u] == e.n[a] + e.n[b] - e.n[i], e.p[u] == e.p[a] + e.p[b] - e.p[i]]
    return e, cons


def _band_cons(q, n, b: RateBand, slack=None) -> list:
    s = 0 if slack is None else slack
    out = [n >= 1]
    if b.lo is not None:   # q/n >= lo  <=>  den*q >= num*n   (n > 0); relaxed by s outcomes
        lhs, rhs = b.lo.denominator * (q + s), b.lo.numerator * n
        out.append(lhs > rhs if b.lo_strict else lhs >= rhs)
    if b.hi is not None:
        lhs, rhs = b.hi.denominator * (q - s), b.hi.numerator * n
        out.append(lhs < rhs if b.hi_strict else lhs <= rhs)
    return out


def _claim_cons(e: _Enc, c: MCClaim, slack=None) -> list:
    s = 0 if slack is None else slack
    if c.kind in ("size", "count"):
        x = e.n[c.group] if c.kind == "size" else e.q(c.group, c.measure)
        v = _int_value(c)
        return {"=": [x >= v - s, x <= v + s], "<=": [x <= v + s], ">=": [x >= v - s],
                "<": [x < v + s], ">": [x > v - s]}[c.op]
    if c.kind == "rate":
        return _band_cons(e.q(c.group, c.measure), e.n[c.group], rate_band(c), slack)
    na, nb = e.n[c.group], e.n[c.other_group]
    qa, qb = e.q(c.group, c.measure), e.q(c.other_group, c.measure)
    lhs, rhs = qa * nb, qb * na      # non-linear unless sizes are fixed
    return [na >= 1, nb >= 1, {"<=": lhs <= rhs, ">=": lhs >= rhs, "<": lhs < rhs, ">": lhs > rhs}[c.op]]


def _decision_cons(e: _Enc, d: MCDecision, holds: bool) -> list:
    t = parse_rational(d.threshold)
    if t < 0 or t > 1:
        raise MultiClaimError(f"Decision '{d.id}': the threshold must lie between 0% and 100%.")
    q, n = e.q(d.group, d.measure), e.n[d.group]
    lhs, rhs = t.denominator * q, t.numerator * n
    cond = {">=": lhs >= rhs, ">": lhs > rhs, "<=": lhs <= rhs, "<": lhs < rhs}[d.op]
    return [n >= 1, cond if holds else z3.Not(cond)]


def _status(r) -> str:
    return "sat" if r == z3.sat else "unsat" if r == z3.unsat else "unknown"


def _world(e: _Enc, m) -> dict:
    return {g: {"n": m.eval(e.n[g], model_completion=True).as_long(), "p": m.eval(e.p[g], model_completion=True).as_long()}
            for g in e.n}


def _is_nonlinear(spec: MCSpec, claims: list[MCClaim]) -> bool:
    return any(c.kind == "compare" for c in claims)


class _Ctx:
    """One validated encoding plus helpers; used under the global Z3 lock."""

    def __init__(self, spec: MCSpec):
        self.spec = spec
        # validate every number up front (raises MultiClaimError)
        for c in spec.claims:
            if c.kind in ("size", "count"):
                _int_value(c)
            elif c.kind == "rate":
                rate_band(c)
            _nonneg_rational(c.weight, f"Claim '{c.id}' weight")
            _nonneg_rational(c.removal_cost, f"Claim '{c.id}' removal cost")
        for d in spec.decisions:
            t = parse_rational(d.threshold)
            if t < 0 or t > 1:
                raise MultiClaimError(f"Decision '{d.id}': the threshold must lie between 0% and 100%.")
        self.e, self.base = _base(spec)
        self.re, self.rbase = _base(spec, real=True)
        self.by_id = {c.id: c for c in spec.claims}
        self.labels = {g.id: g.label for g in spec.groups}
        self.checks = 0

    def gl(self, gid: Optional[str]) -> str:
        return self.labels.get(gid or "", gid or "")

    def solver(self) -> z3.Solver:
        s = z3.Solver()
        s.set("timeout", self.spec.timeout_ms)
        s.add(*self.base)
        return s

    def check_real(self, ids: list[str]) -> str:
        s = z3.Solver()
        s.set("timeout", self.spec.timeout_ms)
        s.add(*self.rbase)
        for cid in ids:
            s.add(*_claim_cons(self.re, self.by_id[cid]))
        self.checks += 1
        return _status(s.check())

    def check_subset(self, ids: list[str], extra: Optional[list] = None):
        s = self.solver()
        for cid in ids:
            s.add(*_claim_cons(self.e, self.by_id[cid]))
        if extra:
            s.add(*extra)
        self.checks += 1
        r = s.check()
        return _status(r), (s.model() if r == z3.sat else None)


# ---------------------------------------------------------------------------
# Analyses
# ---------------------------------------------------------------------------
def _shrink_real(ctx: _Ctx, core: list[str]) -> list[str]:
    """Deletion shrinking under the fractional-count relaxation: the result is a
    set that conflicts even if counts could be fractional, and every proper
    subset obtained by deleting one claim is satisfiable with fractional counts."""
    cur = list(core)
    for cid in list(core):
        trial = [x for x in cur if x != cid]
        if ctx.check_real(trial) == "unsat":
            cur = trial
    return cur


def _shrink(ctx: _Ctx, core: list[str]) -> tuple[list[str], bool]:
    """Deletion-based shrinking to an inclusion-minimal unsatisfiable subset.
    Returns (subset, minimal_established). An 'unknown' answer keeps the claim
    (conservative), and minimality is then not established."""
    cur = list(core)
    certain = True
    for cid in list(core):
        trial = [x for x in cur if x != cid]
        st, _ = ctx.check_subset(trial)
        if st == "unsat":
            cur = trial
        elif st == "unknown":
            certain = False
    return cur, certain


def _min_cardinality(ctx: _Ctx, ids: list[str], upper: int) -> dict:
    """Smallest conflicting subset, by increasing size, within a check budget."""
    budget = MIN_CARD_BUDGET
    saw_unknown = False
    for k in range(1, upper):
        for combo in itertools.combinations(ids, k):
            if budget <= 0:
                return {"status": "budget_exhausted", "searched_up_to_size": k - 1, "claims": None}
            budget -= 1
            st, _ = ctx.check_subset(list(combo))
            if st == "unsat":
                return {"status": "unknown_smaller" if saw_unknown else "minimum", "size": k, "claims": list(combo)}
            if st == "unknown":
                saw_unknown = True
    return {"status": "not_established" if saw_unknown else "minimum", "size": upper, "claims": None}


def _range(ctx: _Ctx, expr, ids: list[str]) -> dict:
    """Exact min and max of an integer expression over worlds satisfying `ids`."""
    out = {}
    if any(ctx.by_id[cid].kind == "compare" for cid in ids):
        return {"min": None, "max": None, "status": "not_computed",
                "note": "Ranges are not optimised when a non-linear rate comparison is involved."}
    for sense in ("min", "max"):
        o = z3.Optimize()
        o.set("timeout", ctx.spec.timeout_ms)
        o.add(*ctx.base)
        for cid in ids:
            o.add(*_claim_cons(ctx.e, ctx.by_id[cid]))
        h = o.minimize(expr) if sense == "min" else o.maximize(expr)
        ctx.checks += 1
        r = o.check()
        if r != z3.sat:
            out[sense] = None
            out["status"] = _status(r)
            continue
        val = (o.lower(h) if sense == "min" else o.upper(h))
        txt = str(val)
        if "oo" in txt or "epsilon" in txt:
            out[sense] = None
            out[f"{sense}_unbounded"] = True
        else:
            out[sense] = int(txt)
    out.setdefault("status", "sat")
    return out


def _implied(ctx: _Ctx, c: MCClaim, others: list[str]) -> dict:
    """What the other claims force for this claim's quantity."""
    e = ctx.e
    if c.kind in ("size", "count"):
        G = ctx.gl(c.group)
        what = f"the size of {G}" if c.kind == "size" else f"the number of {c.measure} outcomes in {G}"
        r = _range(ctx, e.n[c.group] if c.kind == "size" else e.q(c.group, c.measure), others)
        lo, hi = r.get("min"), r.get("max")
        rng = ("any value" if lo is None and hi is None else f"at least {lo:,}" if hi is None
               else f"at most {hi:,}" if lo is None else f"exactly {lo:,}" if lo == hi else f"{lo:,}–{hi:,}")
        return {"quantity": what, "unit": "people" if c.kind == "size" else "outcomes", **r, "stated": c.op + " " + c.value,
                "explanation": f"The other claims require {what} to be {rng}; this claim states {c.op} {_int_value(c):,}."}
    if c.kind == "rate":
        nr = _range(ctx, e.n[c.group], others)
        qr = _range(ctx, e.q(c.group, c.measure), others)
        out = {"quantity": f"{c.measure} rate in {ctx.gl(c.group)}", "unit": "rate", "stated": rate_band(c).describe(),
               "stated_value": str(parse_rational(c.value)), "n": nr, "q": qr}
        if nr.get("min") is not None and nr.get("min") == nr.get("max") and nr["min"] > 0 and qr.get("min") is not None and qr.get("max") is not None:
            n = nr["min"]
            lo, hi = Fraction(qr["min"], n), Fraction(qr["max"], n)
            v = parse_rational(c.value)
            b = rate_band(c)
            out.update({"rate_min": str(lo), "rate_max": str(hi), "rate_text": _pct(lo) if lo == hi else f"{_pct(lo)}–{_pct(hi)}"})
            # discrepancy between the stated value and the nearest implied rate
            if v < lo:
                gap_point, nearest = lo - v, lo
            elif v > hi:
                gap_point, nearest = v - hi, hi
            else:
                gap_point, nearest = Fraction(0), v
            out["gap_pp_from_stated_value"] = str(gap_point * 100)
            gap_band = Fraction(0)
            if b.hi is not None and lo > b.hi:
                gap_band = lo - b.hi
            if b.lo is not None and hi < b.lo:
                gap_band = b.lo - hi
            out["gap_pp_from_permitted_band"] = str(gap_band * 100)
            out["explanation"] = (f"The other claims force {ctx.gl(c.group)} to have exactly {n:,} members and "
                                  f"{qr['min']:,}{'' if qr['min'] == qr['max'] else '–' + format(qr['max'], ',')} {c.measure} outcomes, "
                                  f"a rate of {out['rate_text']}. This claim states {b.describe()}"
                                  f"{' (rounding model)' if c.rounding != 'exact' else ''}: "
                                  f"{_pp(gap_point)} from the stated value.")
        else:
            out["explanation"] = "The other claims do not fix this group's size, so the implied rate is reported as count ranges."
        return out
    return {"quantity": f"rate comparison {ctx.gl(c.group)} vs {ctx.gl(c.other_group)}", "unit": "comparison",
            "explanation": "Comparisons are reported as part of the conflict; their implied range is not computed."}


def _quantities_text(c: MCClaim) -> str:
    if c.kind == "size":
        return f"size of {c.group} {c.op} {c.value}"
    if c.kind == "count":
        return f"{c.measure} outcomes in {c.group} {c.op} {c.value}"
    if c.kind == "rate":
        return f"{c.measure} rate in {c.group}: {rate_band(c).describe()}"
    return f"{c.measure} rate in {c.group} {c.op} rate in {c.other_group}"


def _scale(weights: list[Fraction]) -> int:
    m = 1
    for w in weights:
        m = m * w.denominator // math.gcd(m, w.denominator)
    return m


def repair(ctx: _Ctx) -> dict:
    """Minimum weighted correction restoring consistency.

    Each adjustable claim c gets integer slack s_c >= 0 (people/outcomes) and,
    if removable, a Boolean r_c that drops it at removal_cost. Hard claims stay
    exact. Objective: sum(weight_c * s_c) + sum(removal_cost_c * r_c)."""
    spec, e = ctx.spec, ctx.e
    soft = [c for c in spec.claims if not c.hard]
    ws = [parse_rational(c.weight, allow_percent=False) for c in soft]
    rs = [parse_rational(c.removal_cost, allow_percent=False) for c in soft]
    k = _scale(ws + rs)
    o = z3.Optimize()
    o.set("timeout", spec.timeout_ms)
    o.add(*ctx.base)
    for c in spec.claims:
        if c.hard:
            o.add(*_claim_cons(e, c))
    S, R, terms = {}, {}, []
    for c, w, rc in zip(soft, ws, rs):
        if c.kind == "compare":
            s = None
        else:
            s = z3.Int(f"s__{c.id}")
            o.add(s >= 0)
            S[c.id] = s
            terms.append(int(w * k) * s)
        cons = z3.And(*_claim_cons(e, c, s))
        if c.removable:
            r = z3.Bool(f"r__{c.id}")
            R[c.id] = r
            o.add(z3.Or(cons, r))
            terms.append(z3.If(r, int(rc * k), 0))
        else:
            o.add(cons)
    obj = z3.Sum(terms) if terms else z3.IntVal(0)
    h = o.minimize(obj)
    ctx.checks += 1
    r = o.check()
    if r != z3.sat:
        st = _status(r)
        return {"status": "infeasible" if st == "unsat" else st,
                "message": ("Even with every adjustable claim relaxed, the immutable (hard) claims and group relations conflict."
                            if st == "unsat" else "The solver could not finish the repair search within the time limit.")}
    nonlinear = _is_nonlinear(spec, spec.claims)
    best = o.model()
    best_val = best.eval(obj, model_completion=True).as_long()
    sols = [_describe_repair(ctx, best, S, R, k)]
    # alternative optimal repairs: same cost, different set of changed claims
    for _ in range(MAX_ALT_REPAIRS):
        changed = sols[-1]["changed_ids"]
        block = []
        for c in soft:
            flag = z3.Or(*( ([S[c.id] > 0] if c.id in S else []) + ([R[c.id]] if c.id in R else []) )) if (c.id in S or c.id in R) else z3.BoolVal(False)
            block.append(flag if c.id not in changed else z3.Not(flag))
        o.push()
        o.add(obj == best_val)
        for prev in sols:
            pb = []
            for c in soft:
                if c.id not in S and c.id not in R:
                    continue
                flag = z3.Or(*(([S[c.id] > 0] if c.id in S else []) + ([R[c.id]] if c.id in R else [])))
                pb.append(z3.Not(flag) if c.id in prev["changed_ids"] else flag)
            o.add(z3.Or(*pb) if pb else z3.BoolVal(False))
        ctx.checks += 1
        r2 = o.check()
        if r2 == z3.sat:
            sols.append(_describe_repair(ctx, o.model(), S, R, k))
        o.pop()
        if r2 != z3.sat:
            break
    return {"status": "optimal" if not nonlinear else "feasible", "optimal": not nonlinear,
            "objective": str(Fraction(best_val, k)), "objective_unit": "weighted people/outcomes adjusted",
            "repairs": sols, "alternatives_capped": len(sols) > MAX_ALT_REPAIRS,
            "note": ("Hypothetical repairs: the smallest changes to reported values that would make all claims consistent. "
                     "They are not verified replacements, and the original evidence is unchanged.")}


def _describe_repair(ctx: _Ctx, m, S: dict, R: dict, k: int) -> dict:
    spec = ctx.spec
    world = _world(ctx.e, m)
    changes = []
    for c in spec.claims:
        if c.hard:
            continue
        removed = c.id in R and z3.is_true(m.eval(R[c.id], model_completion=True))
        s = m.eval(S[c.id], model_completion=True).as_long() if c.id in S else 0
        if not removed and s == 0:
            continue
        ch = {"claim_id": c.id, "label": c.label, "removed": removed, "adjustment": 0 if removed else s,
              "unit": "people" if c.kind == "size" else "outcomes", "original": _quantities_text(c)}
        if not removed:
            if c.kind == "size":
                ch["repaired_value"] = str(world[c.group]["n"])
            elif c.kind == "count":
                ch["repaired_value"] = str(_q(world, c.group, c.measure))
            elif c.kind == "rate" and world[c.group]["n"] > 0:
                r = Fraction(_q(world, c.group, c.measure), world[c.group]["n"])
                ch["repaired_value"] = _pct(r)
                ch["repaired_exact"] = f"{_q(world, c.group, c.measure)}/{world[c.group]['n']}"
                ch["change_pp"] = str((r - parse_rational(c.value)) * 100) if c.op == "=" else None
        changes.append(ch)
    kept = [c.id for c in spec.claims if c.id not in {x["claim_id"] for x in changes}]
    viol = check_world(spec, world, kept)
    # independent recheck of each adjusted claim's slack
    slack_ok = all(
        (x["removed"]) or (required_slack(ctx.by_id[x["claim_id"]], world) is not None and required_slack(ctx.by_id[x["claim_id"]], world) <= x["adjustment"])
        for x in changes)
    return {"changes": changes, "changed_ids": [x["claim_id"] for x in changes], "world": world,
            "verified": not viol and slack_ok, "violations": viol}


def solve(spec: MCSpec) -> dict:
    t0 = time.perf_counter()
    with _Z3_LOCK:
        ctx = _Ctx(spec)
        out = _solve(ctx)
    out["engine"] = ENGINE
    out["solver_checks"] = ctx.checks
    out["execution_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return out


def _solve(ctx: _Ctx) -> dict:
    spec = ctx.spec
    ids = [c.id for c in spec.claims]
    nonlinear = _is_nonlinear(spec, spec.claims)
    # individual feasibility (each claim alone with the relations)
    individual = {}
    for cid in ids:
        st, _ = ctx.check_subset([cid])
        individual[cid] = st
    s = ctx.solver()
    lits = {}
    for c in spec.claims:
        b = z3.Bool(f"use__{c.id}")
        lits[b.get_id()] = c.id
        s.add(z3.Implies(b, z3.And(*_claim_cons(ctx.e, c))))
    assumptions = [z3.Bool(f"use__{cid}") for cid in ids]
    ctx.checks += 1
    r = s.check(*assumptions)
    st = _status(r)
    res: dict = {"status": st, "individually_feasible": individual, "nonlinear": nonlinear,
                 "assumptions_note": "Only the relations and claims listed are used. Groups are exclusive or exhaustive only where a partition says so."}
    if st == "unknown":
        res["status"] = "timeout" if "timeout" in (s.reason_unknown() or "").lower() or "canceled" in (s.reason_unknown() or "").lower() else "unknown"
        res["message"] = ("The solver could not decide consistency within the time limit. This is not evidence of a contradiction."
                          + (" Rate comparisons between groups of unfixed size are non-linear." if nonlinear else ""))
        return res
    if st == "sat":
        world = _world(ctx.e, s.model())
        viol = check_world(spec, world)
        res["witness"] = {"world": world, "verified": not viol, "violations": viol}
        res["message"] = "All claims can hold together in at least one integer world."
        res["groups"] = _group_ranges(ctx, ids)
        res["decisions"] = [_decide(ctx, d, ids) for d in spec.decisions]
        under = [g for g, r in res["groups"].items() if r["n"].get("max_unbounded")]
        if under:
            res["insufficiently_specified"] = under
        return res
    # unsat: name the conflicting claims
    core = [lits[x.get_id()] if x.get_id() in lits else str(x) for x in s.unsat_core()]
    core = [c for c in ids if c in set(core)]
    if not core:   # relations alone (cannot happen: all-zero world satisfies them) — defensive
        res["message"] = "The declared group relations are inconsistent on their own."
        return res
    mus, certain = _shrink(ctx, core)
    res["unsat_core"] = core
    real_core = ctx.check_real(core)
    substantive = None
    if real_core == "unsat":
        rs = _shrink_real(ctx, core)
        # Is the substantive set also inclusion-minimal over whole numbers?
        int_minimal = all(ctx.check_subset([x for x in rs if x != cid])[0] == "sat" for cid in rs)
        substantive = {"claims": rs, "minimal_with_fractional_counts": True, "inclusion_minimal_over_integers": int_minimal,
                       "note": "These claims conflict even if counts could be fractional: the conflict does not depend on rounding people to whole numbers."}
    res["substantive_conflict"] = substantive
    shown = substantive["claims"] if substantive else mus
    # Leave-one-out: what every other claim forces for this one (when the others are consistent).
    explanations = {}
    for cid in shown:
        others = [x for x in ids if x != cid]
        basis = others if ctx.check_subset(others)[0] == "sat" else [x for x in shown if x != cid]
        ex = _implied(ctx, ctx.by_id[cid], basis)
        ex["basis"] = "all other claims" if basis is others else "the other claims in this conflict"
        explanations[cid] = ex
    res["conflict"] = {"claims": mus, "inclusion_minimal": certain,
                       "integrality_only": real_core == "sat",
                       "explanations": explanations,
                       "sources": {cid: (ctx.by_id[cid].source.model_dump() if ctx.by_id[cid].source else None) for cid in set(mus) | set(shown)}}
    res["minimum_conflict"] = _min_cardinality(ctx, ids, len(mus))
    if res["minimum_conflict"]["status"] == "minimum" and res["minimum_conflict"].get("claims") is None:
        res["minimum_conflict"].update({"size": len(mus), "claims": mus})
    res["repair"] = repair(ctx)
    res["message"] = (f"The claims cannot all be true together. {len(shown)} claims conflict"
                      f"{'' if certain else ' (minimality not established: solver unknown on a sub-check)'}.")
    return res


def _group_ranges(ctx: _Ctx, ids: list[str]) -> dict:
    out = {}
    for g in ctx.spec.groups:
        out[g.id] = {"n": _range(ctx, ctx.e.n[g.id], ids), "p": _range(ctx, ctx.e.p[g.id], ids)}
    return out


def _decide(ctx: _Ctx, d: MCDecision, ids: list[str]) -> dict:
    op = {">=": "≥", ">": ">", "<=": "≤", "<": "<"}[d.op]
    res = {"id": d.id, "label": d.label, "group": d.group, "condition": f"{d.measure.capitalize()} rate in {ctx.gl(d.group)} {op} {_pct(parse_rational(d.threshold))}"}
    worlds = {}
    for holds in (True, False):
        st, m = ctx.check_subset(ids, _decision_cons(ctx.e, d, holds))
        worlds["pass" if holds else "fail"] = {"status": st, "world": _world(ctx.e, m) if m is not None else None}
    for key, w in worlds.items():
        if w["world"] is not None:
            viol = check_world(ctx.spec, w["world"])
            dh = decision_holds(d, w["world"])
            w["verified"] = not viol and dh is (key == "pass")
    sp, sf = worlds["pass"]["status"], worlds["fail"]["status"]
    st, m = ctx.check_subset(ids, [ctx.e.n[d.group] == 0])
    res["group_may_be_empty"] = st == "sat"
    if "unknown" in (sp, sf):
        verdict = "unknown"
    elif sp == "sat" and sf == "sat":
        verdict = "not_established"
    elif sp == "sat":
        verdict = "established"
    elif sf == "sat":
        verdict = "refuted"
    else:
        verdict = "undefined"   # every consistent world has an empty group
    res.update({"verdict": verdict, "pass_world": worlds["pass"], "fail_world": worlds["fail"]})
    return res


# ---------------------------------------------------------------------------
# Presets (all synthetic)
# ---------------------------------------------------------------------------
def _src(q: str) -> dict:
    return {"document_id": "synthetic", "quote": q}


PRESETS: dict[str, dict] = {
    "employee-contradiction": {
        "title": "Employee satisfaction report (signature example)", "synthetic": True,
        "summary": "Exact subgroup rates over an exhaustive, non-overlapping split imply 74% overall, not the reported 85%.",
        "groups": [{"id": "all", "label": "All employees"}, {"id": "eng", "label": "Engineering"}, {"id": "ops", "label": "Operations"}],
        "relations": [{"kind": "partition", "whole": "all", "parts": ["eng", "ops"], "exclusive": True, "exhaustive": True,
                       "source": _src("Every employee belongs to exactly one of Engineering or Operations.")}],
        "claims": [
            {"id": "total", "label": "1,000 employees", "kind": "size", "group": "all", "op": "=", "value": "1000", "hard": True, "source": _src("We surveyed all 1,000 employees.")},
            {"id": "eng_n", "label": "600 in Engineering", "kind": "size", "group": "eng", "op": "=", "value": "600", "hard": True, "source": _src("Engineering (600 people)")},
            {"id": "ops_n", "label": "400 in Operations", "kind": "size", "group": "ops", "op": "=", "value": "400", "hard": True, "source": _src("Operations (400 people)")},
            {"id": "eng_rate", "label": "Engineering 90% satisfied", "kind": "rate", "group": "eng", "op": "=", "value": "90%", "source": _src("90% of Engineering are satisfied")},
            {"id": "ops_rate", "label": "Operations 50% satisfied", "kind": "rate", "group": "ops", "op": "=", "value": "50%", "source": _src("50% of Operations are satisfied")},
            {"id": "overall", "label": "85% satisfied overall", "kind": "rate", "group": "all", "op": "=", "value": "85%", "source": _src("Overall, 85% of employees are satisfied.")},
        ],
        "decisions": [{"id": "target", "label": "Overall satisfaction target of 80%", "group": "all", "op": ">=", "threshold": "80%"}],
    },
    "rounded-feasible": {
        "title": "Rounded percentages that look inconsistent but are feasible", "synthetic": True,
        "summary": "Read as exact, 33% of 3 people is 0.99 people. Under a nearest-percent rounding model, 1/3, 2/3 and 4/9 fit every figure.",
        "groups": [{"id": "all", "label": "All respondents"}, {"id": "a", "label": "Team A"}, {"id": "b", "label": "Team B"}, {"id": "c", "label": "Team C"}],
        "relations": [{"kind": "partition", "whole": "all", "parts": ["a", "b", "c"], "exclusive": True, "exhaustive": True}],
        "claims": [
            {"id": "n", "label": "3 in Team A", "kind": "size", "group": "a", "op": "=", "value": "3", "hard": True},
            {"id": "nb", "label": "3 in Team B", "kind": "size", "group": "b", "op": "=", "value": "3", "hard": True},
            {"id": "nc", "label": "3 in Team C", "kind": "size", "group": "c", "op": "=", "value": "3", "hard": True},
            {"id": "ra", "label": "Team A: 33% (rounded)", "kind": "rate", "group": "a", "value": "33%", "rounding": "nearest"},
            {"id": "rb", "label": "Team B: 67% (rounded)", "kind": "rate", "group": "b", "value": "67%", "rounding": "nearest"},
            {"id": "rall", "label": "Overall: 44% (rounded)", "kind": "rate", "group": "all", "value": "44%", "rounding": "nearest"},
        ],
        "decisions": [{"id": "half", "label": "At least half satisfied overall", "group": "all", "op": ">=", "threshold": "50%"}],
    },
    "jointly-inconsistent": {
        "title": "Individually feasible, jointly inconsistent", "synthetic": True,
        "summary": "Each statement is possible on its own; together the counts cannot add up.",
        "groups": [{"id": "all", "label": "Customers surveyed"}, {"id": "new", "label": "New customers"}, {"id": "ret", "label": "Returning customers"}],
        "relations": [{"kind": "partition", "whole": "all", "parts": ["new", "ret"], "exclusive": True, "exhaustive": True}],
        "claims": [
            {"id": "n_all", "label": "500 customers", "kind": "size", "group": "all", "value": "500", "hard": True},
            {"id": "pos_all", "label": "At most 300 satisfied in total", "kind": "count", "group": "all", "op": "<=", "value": "300"},
            {"id": "new_n", "label": "200 new customers", "kind": "size", "group": "new", "value": "200"},
            {"id": "new_rate", "label": "At least 70% of new customers satisfied", "kind": "rate", "group": "new", "op": ">=", "value": "70%"},
            {"id": "ret_rate", "label": "At least 60% of returning customers satisfied", "kind": "rate", "group": "ret", "op": ">=", "value": "60%"},
        ],
        "decisions": [],
    },
    "overlap": {
        "title": "Overlapping populations with a modelled intersection", "synthetic": True,
        "summary": "Students can be in both the evening and the online programme; the overlap is explicit.",
        "groups": [{"id": "all", "label": "Evening or online students"}, {"id": "eve", "label": "Evening programme"}, {"id": "onl", "label": "Online programme"}, {"id": "both", "label": "Both programmes"}],
        "relations": [{"kind": "union", "whole": "all", "parts": ["eve", "onl"], "intersection": "both"}],
        "claims": [
            {"id": "eve_n", "label": "300 evening students", "kind": "size", "group": "eve", "value": "300", "hard": True},
            {"id": "onl_n", "label": "250 online students", "kind": "size", "group": "onl", "value": "250", "hard": True},
            {"id": "all_n", "label": "450 students in total", "kind": "size", "group": "all", "value": "450", "hard": True},
            {"id": "eve_r", "label": "80% of evening students completed", "kind": "rate", "group": "eve", "value": "80%"},
            {"id": "onl_r", "label": "60% of online students completed", "kind": "rate", "group": "onl", "value": "60%"},
        ],
        "decisions": [{"id": "goal", "label": "At least 75% completion across both programmes", "group": "all", "op": ">=", "threshold": "75%"}],
    },
    "subgroup-totals": {
        "title": "Conflicting subgroup totals", "synthetic": True,
        "summary": "Department headcounts add up to more than the stated workforce.",
        "groups": [{"id": "all", "label": "Workforce"}, {"id": "sales", "label": "Sales"}, {"id": "support", "label": "Support"}, {"id": "it", "label": "IT"}],
        "relations": [{"kind": "partition", "whole": "all", "parts": ["sales", "support", "it"], "exclusive": True, "exhaustive": False}],
        "claims": [
            {"id": "all_n", "label": "Workforce of 240", "kind": "size", "group": "all", "value": "240"},
            {"id": "sales_n", "label": "120 in Sales", "kind": "size", "group": "sales", "value": "120"},
            {"id": "support_n", "label": "90 in Support", "kind": "size", "group": "support", "value": "90"},
            {"id": "it_n", "label": "45 in IT", "kind": "size", "group": "it", "value": "45"},
        ],
        "decisions": [],
    },
    "thresholds": {
        "title": "Incompatible decision thresholds", "synthetic": True,
        "summary": "Two published targets for the same group cannot both be met in any world consistent with the data.",
        "groups": [{"id": "all", "label": "Participants"}],
        "relations": [],
        "claims": [
            {"id": "n", "label": "400 participants", "kind": "size", "group": "all", "value": "400", "hard": True},
            {"id": "obs", "label": "At least 150 dropped out", "kind": "count", "group": "all", "measure": "negative", "op": ">=", "value": "150", "hard": True},
        ],
        "decisions": [{"id": "keep70", "label": "Retention of at least 70%", "group": "all", "op": ">=", "threshold": "70%"},
                      {"id": "keep60", "label": "Retention of at least 60%", "group": "all", "op": ">=", "threshold": "60%"}],
    },
    "consistent": {
        "title": "A fully consistent report", "synthetic": True,
        "summary": "Every figure is exact and adds up; the decision is established.",
        "groups": [{"id": "all", "label": "All staff"}, {"id": "a", "label": "Site A"}, {"id": "b", "label": "Site B"}],
        "relations": [{"kind": "partition", "whole": "all", "parts": ["a", "b"], "exclusive": True, "exhaustive": True}],
        "claims": [
            {"id": "a_n", "label": "200 at Site A", "kind": "size", "group": "a", "value": "200", "hard": True},
            {"id": "b_n", "label": "300 at Site B", "kind": "size", "group": "b", "value": "300", "hard": True},
            {"id": "a_r", "label": "85% satisfied at Site A", "kind": "rate", "group": "a", "value": "85%"},
            {"id": "b_r", "label": "80% satisfied at Site B", "kind": "rate", "group": "b", "value": "80%"},
            {"id": "all_r", "label": "82% satisfied overall", "kind": "rate", "group": "all", "value": "82%"},
        ],
        "decisions": [{"id": "goal", "label": "At least 80% satisfied overall", "group": "all", "op": ">=", "threshold": "80%"}],
    },
    "underspecified": {
        "title": "An insufficiently specified report", "synthetic": True,
        "summary": "Rates are given without group sizes, so the overall rate is not determined.",
        "groups": [{"id": "all", "label": "All users"}, {"id": "free", "label": "Free plan"}, {"id": "paid", "label": "Paid plan"}],
        "relations": [{"kind": "partition", "whole": "all", "parts": ["free", "paid"], "exclusive": True, "exhaustive": True}],
        "claims": [
            {"id": "free_r", "label": "40% of free users satisfied", "kind": "rate", "group": "free", "value": "40%"},
            {"id": "paid_r", "label": "90% of paid users satisfied", "kind": "rate", "group": "paid", "value": "90%"},
        ],
        "decisions": [{"id": "goal", "label": "At least 75% satisfied overall", "group": "all", "op": ">=", "threshold": "75%"}],
    },
}


def preset(pid: str) -> Optional[MCSpec]:
    d = PRESETS.get(pid)
    if d is None:
        return None
    return MCSpec(**{k: v for k, v in d.items() if k != "summary"})
