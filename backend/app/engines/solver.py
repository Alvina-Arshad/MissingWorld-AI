"""Integer constraint solving for subgroup-restricted alternative worlds.

Each subgroup g has m_g unknown outcomes and an integer decision variable
x_g = number of those unknown outcomes that are positive in a hypothetical world.
Confirmed subgroup assumptions restrict x_g to [lo_g, hi_g]. A global decision
threshold adds one linear constraint on y + sum(x_g).

We use Z3's Optimize engine (de Moura & Bjorner, 2008) to find boundary worlds
and allocations, then *independently* re-verify every returned solution with
exact integer arithmetic. For this constraint family (independent boxes plus one
linear sum constraint) the closed form is also exact; tests compare both.
"""
from __future__ import annotations

import functools
import math
import os
import threading
import time
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Optional

import z3

from .core import to_fraction

# Z3's default context is not thread-safe, and FastAPI runs sync endpoints in a
# thread pool. Concurrent requests corrupted the shared context ("ASSERTION
# VIOLATION", "Value cannot be converted into a Z3 Boolean value"). Solves take
# well under a millisecond, so serialising them costs nothing.
#
# Serialising is not enough on its own: Python's garbage collector can release
# Z3 objects on any thread at any time, outside the lock, and reference counts
# on one shared context are not thread-safe. Under concurrent sessions this
# corrupted the default context (a crash, and a hang in its destructor at exit).
# So every outermost locked section also gets its own fresh Z3 context: z3py
# takes its default context from z3.z3.main_ctx(), which returns the section's
# context while one is active. Objects from different sections never share a
# context, and the process-wide default context is never touched.
import z3.z3 as _z3mod  # noqa: E402

_ORIG_MAIN_CTX = _z3mod.main_ctx
_TLS = threading.local()


def _section_ctx():
    c = getattr(_TLS, "ctx", None)
    if c is not None:
        return c
    if os.environ.get("MW_Z3_STRICT") == "1":   # tests: any Z3 use outside a locked section is a bug
        raise RuntimeError("Z3 used outside a _Z3_LOCK section")
    return _ORIG_MAIN_CTX()


_z3mod.main_ctx = _section_ctx
z3.main_ctx = _section_ctx


class _Z3Guard:
    """Re-entrant lock whose outermost acquisition installs a fresh Z3 context for this thread."""

    def __init__(self) -> None:
        self._lock = threading.RLock()

    def __enter__(self):
        self._lock.acquire()
        depth = getattr(_TLS, "depth", 0)
        if depth == 0:
            _TLS.ctx = z3.Context()
        _TLS.depth = depth + 1
        return self

    def __exit__(self, *exc):
        try:
            _TLS.depth -= 1
            if _TLS.depth == 0:
                _TLS.ctx = None
        finally:
            self._lock.release()
        return False

    def acquire(self, *a, **k):          # lock-compatible API for any caller that uses it directly
        return self.__enter__() is not None

    def release(self):
        self.__exit__(None, None, None)


_Z3_LOCK = _Z3Guard()


def _z3_serialised(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with _Z3_LOCK:
            return fn(*args, **kwargs)
    return wrapper


@dataclass
class GroupSpec:
    name: str
    m: int                # unknown outcomes in this group
    min_rate: Fraction = Fraction(0)
    max_rate: Fraction = Fraction(1)

    @property
    def lo(self) -> int:
        return math.ceil(self.min_rate * self.m)

    @property
    def hi(self) -> int:
        return math.floor(self.max_rate * self.m)


@dataclass
class SolveResult:
    status: str            # sat | unsat | unknown
    optimal: bool
    allocation: dict[str, int] = field(default_factory=dict)
    total: Optional[int] = None
    objective: str = ""
    constraints: list[str] = field(default_factory=list)
    execution_ms: float = 0.0
    verified: bool = False
    infeasibility_reason: Optional[str] = None


def _threshold_constraint(total, N: int, y: int, op: str, t: Fraction):
    # (y + total) / N  op  num/den   <=>  den*(y+total)  op  num*N   (N > 0, den > 0)
    lhs = t.denominator * (y + total)
    rhs = t.numerator * N
    return {">=": lhs >= rhs, ">": lhs > rhs, "<=": lhs <= rhs, "<": lhs < rhs}[op]


def _check_threshold(total: int, N: int, y: int, op: str, t: Fraction) -> bool:
    lhs, rhs = Fraction(y + total, N), t
    return {">=": lhs >= rhs, ">": lhs > rhs, "<=": lhs <= rhs, "<": lhs < rhs}[op]


def describe_constraints(groups: list[GroupSpec], N: int, y: int, op: Optional[str], t: Optional[Fraction]) -> list[str]:
    out = []
    for g in groups:
        out.append(f"{g.lo} <= x[{g.name}] <= {g.hi}   (unknown outcomes in group: {g.m})")
    if op is not None and t is not None:
        out.append(f"({y} + sum x) / {N} {op} {t.numerator}/{t.denominator}")
    return out


def box_infeasibility(groups: list[GroupSpec]) -> Optional[str]:
    for g in groups:
        if g.lo > g.hi:
            return (f"Group '{g.name}': assumed positive rate [{float(g.min_rate):.4g}, {float(g.max_rate):.4g}] "
                    f"admits no integer count of its {g.m} unknown outcomes (needs {g.lo} <= x <= {g.hi}).")
    return None


@_z3_serialised
def solve_boundary(groups: list[GroupSpec], N: int, y: int, op: str, t: Fraction, want: str) -> SolveResult:
    """Find the satisfying world closest to the decision boundary (want='satisfy')
    or the failing world closest to it (want='fail').

    For '>=' / '>' the closest satisfying world minimises sum x, the closest failing
    world maximises sum x. For '<=' / '<' the directions flip.
    """
    t = to_fraction(t)
    start = time.perf_counter()
    constraints = describe_constraints(groups, N, y, op, t)
    reason = box_infeasibility(groups)
    if reason:
        return SolveResult("unsat", False, constraints=constraints, infeasibility_reason=reason,
                           execution_ms=(time.perf_counter() - start) * 1000)
    opt = z3.Optimize()
    xs = {g.name: z3.Int(f"x_{i}") for i, g in enumerate(groups)}
    for g in groups:
        opt.add(xs[g.name] >= g.lo, xs[g.name] <= g.hi)
    total = z3.Sum(list(xs.values())) if xs else z3.IntVal(0)
    sat_c = _threshold_constraint(total, N, y, op, t)
    upward = op in (">=", ">")
    if want == "satisfy":
        opt.add(sat_c)
        minimize = upward
    else:
        opt.add(z3.Not(sat_c))
        minimize = not upward
    h = opt.minimize(total) if minimize else opt.maximize(total)
    objective = f"{'minimise' if minimize else 'maximise'} sum x  subject to threshold {'satisfied' if want == 'satisfy' else 'violated'}"
    res = opt.check()
    elapsed = (time.perf_counter() - start) * 1000
    if res != z3.sat:
        return SolveResult("unsat" if res == z3.unsat else "unknown", False, objective=objective,
                           constraints=constraints, execution_ms=elapsed,
                           infeasibility_reason=None if res == z3.unknown else
                           f"No feasible world {'satisfies' if want == 'satisfy' else 'violates'} the threshold under the stated constraints.")
    model = opt.model()
    alloc = {g.name: model.eval(xs[g.name], model_completion=True).as_long() for g in groups}
    tot = sum(alloc.values())
    # Optimize returns an optimum for linear integer objectives when sat; confirm the bound is attained.
    bound = h.value()
    optimal = bound is not None and z3.is_int_value(bound) and bound.as_long() == tot
    verified = verify_allocation(groups, alloc) and (_check_threshold(tot, N, y, op, t) == (want == "satisfy"))
    return SolveResult("sat", bool(optimal), alloc, tot, objective, constraints, elapsed, verified)


@_z3_serialised
def allocate_total(groups: list[GroupSpec], k: int) -> SolveResult:
    """Allocate exactly k hypothetical positives across groups within their boxes,
    as close as possible (L1) to a proportional split of k by unknown counts."""
    start = time.perf_counter()
    constraints = [f"{g.lo} <= x[{g.name}] <= {g.hi}" for g in groups] + [f"sum x = {k}"]
    reason = box_infeasibility(groups)
    if reason:
        return SolveResult("unsat", False, constraints=constraints, infeasibility_reason=reason)
    if not groups:
        return SolveResult("sat" if k == 0 else "unsat", True, {}, 0, "", constraints, 0.0, k == 0)
    m_total = sum(g.m for g in groups)
    targets = _largest_remainder(k, [g.m for g in groups]) if m_total > 0 else [0] * len(groups)
    opt = z3.Optimize()
    xs = [z3.Int(f"x_{i}") for i in range(len(groups))]
    ds = [z3.Int(f"d_{i}") for i in range(len(groups))]
    for g, x, d, tg in zip(groups, xs, ds, targets):
        opt.add(x >= g.lo, x <= g.hi, d >= x - tg, d >= tg - x)
    opt.add(z3.Sum(xs) == k)
    opt.minimize(z3.Sum(ds))
    res = opt.check()
    elapsed = (time.perf_counter() - start) * 1000
    if res != z3.sat:
        return SolveResult("unsat", False, constraints=constraints, execution_ms=elapsed,
                           objective="minimise L1 distance to proportional allocation",
                           infeasibility_reason=f"No allocation of {k} positives satisfies the subgroup constraints.")
    model = opt.model()
    alloc = {g.name: model.eval(x, model_completion=True).as_long() for g, x in zip(groups, xs)}
    ok = verify_allocation(groups, alloc) and sum(alloc.values()) == k
    return SolveResult("sat", True, alloc, k, "minimise L1 distance to proportional allocation", constraints, elapsed, ok)


def verify_allocation(groups: list[GroupSpec], alloc: dict[str, int]) -> bool:
    """Independent check (no solver): every x_g is an integer inside its box and within [0, m_g]."""
    for g in groups:
        x = alloc.get(g.name)
        if not isinstance(x, int) or x < max(0, g.lo) or x > min(g.m, g.hi):
            return False
    return set(alloc) == {g.name for g in groups}


def _largest_remainder(k: int, weights: list[int]) -> list[int]:
    total = sum(weights)
    if total == 0:
        return [0] * len(weights)
    raw = [Fraction(k * w, total) for w in weights]
    base = [math.floor(r) for r in raw]
    rem = k - sum(base)
    order = sorted(range(len(weights)), key=lambda i: (raw[i] - base[i], -i), reverse=True)
    for i in order[:rem]:
        base[i] += 1
    return base


def proportional_allocation(k: int, groups: list[GroupSpec]) -> dict[str, int]:
    """Deterministic largest-remainder split of k across groups by unknown count (no constraints)."""
    return {g.name: v for g, v in zip(groups, _largest_remainder(k, [g.m for g in groups]))}
