"""Pure, exact mathematics for finite-population binary outcomes.

Notation (see docs/MATHEMATICAL_METHODOLOGY.md):
    N  total known reference population
    n  unique individuals with a valid observed binary outcome
    y  observed positive outcomes
    m  N - n  individuals whose outcome is unknown (missing record or missing value)
    k  number of unknown outcomes that are (hypothetically) positive, 0 <= k <= m

Every population world consistent with the evidence has population positive count
y + k for some integer k. All decisions are therefore made over integers with
``fractions.Fraction`` arithmetic, never floating point.

These are the worst-case identification bounds of Manski (1989, 2003) specialised
to a finite population; nothing here is novel statistics.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Optional


class CountError(ValueError):
    """Raised when supplied counts are mutually inconsistent."""


def to_fraction(x: float | int | str | Fraction) -> Fraction:
    """Convert a user threshold to an exact rational using its decimal representation.

    ``0.8`` becomes ``4/5`` (not the binary float 0.8000000000000000444...).
    """
    if isinstance(x, Fraction):
        return x
    if isinstance(x, bool):
        raise TypeError("boolean is not a valid threshold")
    if isinstance(x, int):
        return Fraction(x)
    if isinstance(x, float):
        if not math.isfinite(x):
            raise ValueError("threshold must be finite")
        return Fraction(repr(x))
    return Fraction(str(x))


def validate_counts(N: Optional[int], n: int, y: int) -> None:
    for name, v in (("n", n), ("y", y)):
        if not isinstance(v, int) or isinstance(v, bool):
            raise CountError(f"{name} must be an integer")
        if v < 0:
            raise CountError(f"{name} must be non-negative")
    if y > n:
        raise CountError(f"observed positives y={y} exceed observed outcomes n={n}")
    if N is not None:
        if not isinstance(N, int) or isinstance(N, bool):
            raise CountError("N must be an integer")
        if N < 0:
            raise CountError("N must be non-negative")
        if n > N:
            raise CountError(f"observed outcomes n={n} exceed reference population N={N}")


@dataclass(frozen=True)
class Bounds:
    N: Optional[int]
    n: int
    y: int
    available: bool
    reason: Optional[str]
    lower: Optional[Fraction] = None
    upper: Optional[Fraction] = None

    @property
    def m(self) -> Optional[int]:
        return None if self.N is None else self.N - self.n

    @property
    def observed(self) -> Optional[Fraction]:
        return None if self.n == 0 else Fraction(self.y, self.n)

    @property
    def coverage(self) -> Optional[Fraction]:
        if self.N is None or self.N == 0:
            return None
        return Fraction(self.n, self.N)


def binary_bounds(N: Optional[int], n: int, y: int) -> Bounds:
    """Exact worst-case bounds on the population positive proportion.

    lower = y / N, upper = (y + m) / N. Requires N to be known and positive.
    """
    validate_counts(N, n, y)
    if N is None:
        return Bounds(N, n, y, False, "Reference population size N is unknown; finite-population bounds cannot be calculated.")
    if N == 0:
        return Bounds(N, n, y, False, "Reference population is empty (N = 0); a population proportion is undefined.")
    m = N - n
    return Bounds(N, n, y, True, None, Fraction(y, N), Fraction(y + m, N))


def restricted_k_range(m: int, rate_min: Fraction | float, rate_max: Fraction | float) -> tuple[int, int]:
    """Integer range of positive unknown outcomes when their positive *rate* lies in [rate_min, rate_max].

    k_min = ceil(rate_min * m), k_max = floor(rate_max * m). May be empty (k_min > k_max).
    """
    lo, hi = to_fraction(rate_min), to_fraction(rate_max)
    if lo < 0 or hi > 1 or lo > hi:
        raise ValueError("rates must satisfy 0 <= rate_min <= rate_max <= 1")
    return math.ceil(lo * m), math.floor(hi * m)


def satisfies(pos: int, N: int, op: str, t: Fraction) -> bool:
    """Exact test of ``pos / N  op  t``."""
    lhs, rhs = Fraction(pos, N), t
    if op == ">=":
        return lhs >= rhs
    if op == ">":
        return lhs > rhs
    if op == "<=":
        return lhs <= rhs
    if op == "<":
        return lhs < rhs
    raise ValueError(f"unsupported operator {op}")


def satisfying_k_interval(N: int, y: int, op: str, t: Fraction) -> tuple[Optional[int], Optional[int]]:
    """Unrestricted integer interval of k (any integer, not yet clipped to [0, m]) with (y+k)/N op t.

    Returns (k_low, k_high) where None means unbounded on that side.
        >=  : k >= ceil(tN - y)
        >   : k >= floor(tN - y) + 1
        <=  : k <= floor(tN - y)
        <   : k <= ceil(tN - y) - 1
    """
    b = t * N - y  # exact rational boundary
    if op == ">=":
        return math.ceil(b), None
    if op == ">":
        return math.floor(b) + 1, None
    if op == "<=":
        return None, math.floor(b)
    if op == "<":
        return None, math.ceil(b) - 1
    raise ValueError(f"unsupported operator {op}")


@dataclass(frozen=True)
class Decision:
    status: str  # guaranteed | impossible | contingent | no_missing
    k_min: int
    k_max: int
    sat_low: Optional[int]   # smallest satisfying k within [k_min, k_max]
    sat_high: Optional[int]  # largest satisfying k within [k_min, k_max]
    raw_required: Optional[int]  # ceil-type boundary before clipping (>=, >) or max allowed (<=, <)
    min_satisfying_k: Optional[int]  # satisfying k closest to the boundary
    max_failing_k: Optional[int]     # failing k closest to the boundary


def decide(N: int, y: int, m: int, op: str, t: Fraction, k_min: int = 0, k_max: Optional[int] = None) -> Decision:
    """Classify a population threshold decision over all feasible k in [k_min, k_max]."""
    if k_max is None:
        k_max = m
    if not (0 <= k_min) or k_max > m:
        raise ValueError("k range must lie within [0, m]")
    if k_min > k_max:
        raise ValueError("empty feasible range")
    lo, hi = satisfying_k_interval(N, y, op, t)
    s_lo = k_min if lo is None else max(lo, k_min)
    s_hi = k_max if hi is None else min(hi, k_max)
    raw = lo if lo is not None else hi
    has_sat = s_lo <= s_hi
    if has_sat and s_lo == k_min and s_hi == k_max:
        status = "guaranteed"
    elif not has_sat:
        status = "impossible"
    else:
        status = "contingent"
    if m == 0:
        status = "no_missing"
    # boundary worlds
    if op in (">=", ">"):
        min_sat = s_lo if has_sat else None
        fail_hi = (s_lo - 1) if has_sat else k_max
        max_fail = fail_hi if fail_hi >= k_min else None
    else:
        min_sat = s_hi if has_sat else None
        fail_lo = (s_hi + 1) if has_sat else k_min
        max_fail = fail_lo if fail_lo <= k_max else None
    return Decision(status, k_min, k_max, s_lo if has_sat else None, s_hi if has_sat else None, raw, min_sat, max_fail)


def tipping_rate(m: int, required_k: Optional[int]) -> Optional[Fraction]:
    """Positive rate among unknown outcomes at the decision boundary, required_k / m."""
    if m == 0 or required_k is None:
        return None
    return Fraction(required_k, m)


def population_rate_at(N: int, y: int, m: int, rate: Fraction | float) -> Fraction:
    """Population rate when a fraction ``rate`` of unknown outcomes is positive (continuous relaxation)."""
    return (y + to_fraction(rate) * m) / N


def mean_bounds(N: Optional[int], n: int, observed_sum: float, lo: Optional[float], hi: Optional[float]) -> tuple[bool, Optional[str], Optional[float], Optional[float]]:
    """Assumption-free finite-population mean bounds for an outcome known to lie in [lo, hi]."""
    if N is None:
        return False, "Reference population size N is unknown.", None, None
    if lo is None or hi is None or not (math.isfinite(lo) and math.isfinite(hi)):
        return False, "Finite outcome limits [a, b] are required for assumption-free mean bounds.", None, None
    if lo > hi:
        return False, "Outcome lower limit exceeds upper limit.", None, None
    if N == 0:
        return False, "Reference population is empty.", None, None
    if n > N:
        raise CountError("observed outcomes exceed population")
    m = N - n
    return True, None, (observed_sum + m * lo) / N, (observed_sum + m * hi) / N


def wilson_interval(y: int, n: int, z: float = 1.959963984540054, N: Optional[int] = None) -> Optional[tuple[float, float]]:
    """Wilson score interval for y/n, optionally with a finite-population correction.

    Only meaningful if the n respondents are a simple random sample of the population
    (i.e. outcomes are missing completely at random). Reported as a *sampling*
    interval, never as an identification bound.
    """
    if n == 0:
        return None
    p = y / n
    fpc = 1.0
    if N is not None and N > 1 and n <= N:
        fpc = math.sqrt(max(0.0, (N - n) / (N - 1)))
    z_eff = z * fpc
    if z_eff == 0:
        return (p, p)
    denom = 1 + z_eff ** 2 / n
    centre = (p + z_eff ** 2 / (2 * n)) / denom
    half = z_eff * math.sqrt(p * (1 - p) / n + z_eff ** 2 / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def frac_str(f: Optional[Fraction]) -> Optional[str]:
    return None if f is None else f"{f.numerator}/{f.denominator}"


def ffloat(f: Optional[Fraction]) -> Optional[float]:
    return None if f is None else float(f)
