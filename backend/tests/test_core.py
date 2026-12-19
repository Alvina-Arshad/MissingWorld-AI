"""Mathematical core: closed forms checked against brute-force enumeration and invariants."""
from fractions import Fraction as F

import pytest
from hypothesis import given, settings, strategies as st

from app.engines import core

OPS = [">=", ">", "<=", "<"]


def brute(N, y, m, op, t, kmin=0, kmax=None):
    kmax = m if kmax is None else kmax
    sat = [k for k in range(kmin, kmax + 1) if core.satisfies(y + k, N, op, t)]
    fail = [k for k in range(kmin, kmax + 1) if not core.satisfies(y + k, N, op, t)]
    return sat, fail


def test_demo_numbers_exact():
    b = core.binary_bounds(1000, 200, 196)
    assert b.observed == F(98, 100)
    assert b.coverage == F(1, 5)
    assert b.lower == F(196, 1000) and b.upper == F(996, 1000)
    d = core.decide(1000, 196, 800, ">=", F(4, 5))
    assert d.raw_required == 604 and d.min_satisfying_k == 604 and d.max_failing_k == 603
    assert d.status == "contingent"
    assert core.tipping_rate(800, 604) == F(755, 1000)


def test_float_threshold_is_exact_decimal():
    assert core.to_fraction(0.8) == F(4, 5)
    assert core.to_fraction(0.755) == F(151, 200)
    with pytest.raises(ValueError):
        core.to_fraction(float("nan"))


def test_full_population_observed():
    b = core.binary_bounds(50, 50, 30)
    assert b.lower == b.upper == F(3, 5)
    d = core.decide(50, 30, 0, ">=", F(3, 5))
    assert d.status == "no_missing" and d.sat_low == 0


def test_no_outcomes_observed():
    b = core.binary_bounds(100, 0, 0)
    assert b.available and b.observed is None
    assert b.lower == 0 and b.upper == 1


def test_unknown_population():
    b = core.binary_bounds(None, 10, 7)
    assert not b.available and "unknown" in b.reason


def test_zero_population():
    assert not core.binary_bounds(0, 0, 0).available


@pytest.mark.parametrize("N,n,y", [(10, 11, 1), (10, 5, 6), (-1, 0, 0), (10, -1, 0)])
def test_invalid_counts(N, n, y):
    with pytest.raises(core.CountError):
        core.binary_bounds(N, n, y)


def test_threshold_already_guaranteed():
    d = core.decide(100, 90, 5, ">=", F(4, 5))
    assert d.status == "guaranteed" and d.raw_required <= 0


def test_impossible_threshold_not_clamped():
    d = core.decide(100, 10, 20, ">=", F(1, 2))
    assert d.status == "impossible"
    assert d.raw_required == 40 > 20  # reported raw, never clamped to 20
    assert d.min_satisfying_k is None and d.max_failing_k == 20


def test_exact_equality_strict_vs_nonstrict():
    # (y + k)/N = t exactly at k = 30
    d_ge = core.decide(100, 50, 50, ">=", F(4, 5))
    d_gt = core.decide(100, 50, 50, ">", F(4, 5))
    assert d_ge.min_satisfying_k == 30
    assert d_gt.min_satisfying_k == 31
    d_le = core.decide(100, 50, 50, "<=", F(4, 5))
    d_lt = core.decide(100, 50, 50, "<", F(4, 5))
    assert d_le.min_satisfying_k == 30 and d_le.max_failing_k == 31
    assert d_lt.min_satisfying_k == 29 and d_lt.max_failing_k == 30


def test_restricted_k_range():
    assert core.restricted_k_range(800, 0.5, 0.75) == (400, 600)
    assert core.restricted_k_range(3, F(1, 2), F(1, 2)) == (2, 1)  # empty: no integer count
    with pytest.raises(ValueError):
        core.restricted_k_range(10, 0.6, 0.5)


def test_mean_bounds():
    ok, _, lo, hi = core.mean_bounds(10, 4, 20.0, 0.0, 10.0)
    assert ok and lo == pytest.approx(2.0) and hi == pytest.approx(8.0)
    ok, reason, *_ = core.mean_bounds(10, 4, 20.0, None, 10.0)
    assert not ok and "limits" in reason
    assert not core.mean_bounds(None, 4, 20.0, 0, 1)[0]


def test_wilson_is_not_identification_bound():
    lo, hi = core.wilson_interval(196, 200, N=1000)
    assert 0.94 < lo < 0.98 < hi < 1.0
    assert core.wilson_interval(0, 0) is None


@settings(max_examples=400, deadline=None)
@given(st.integers(1, 40), st.data())
def test_decide_matches_brute_force(N, data):
    n = data.draw(st.integers(0, N))
    y = data.draw(st.integers(0, n))
    m = N - n
    op = data.draw(st.sampled_from(OPS))
    t = F(data.draw(st.integers(0, 20)), 20)
    kmin = data.draw(st.integers(0, m))
    kmax = data.draw(st.integers(kmin, m))
    d = core.decide(N, y, m, op, t, kmin, kmax)
    sat, fail = brute(N, y, m, op, t, kmin, kmax)
    if m == 0:
        assert d.status == "no_missing"
    elif not fail:
        assert d.status == "guaranteed"
    elif not sat:
        assert d.status == "impossible"
    else:
        assert d.status == "contingent"
    up = op in (">=", ">")
    assert d.min_satisfying_k == ((min(sat) if up else max(sat)) if sat else None)
    if up:
        cand = [k for k in fail if not sat or k < min(sat)]
        assert d.max_failing_k == (max(cand) if cand else None)
    else:
        cand = [k for k in fail if not sat or k > max(sat)]
        assert d.max_failing_k == (min(cand) if cand else None)


@settings(max_examples=300, deadline=None)
@given(st.integers(1, 500), st.data())
def test_bounds_invariants(N, data):
    n = data.draw(st.integers(0, N))
    y = data.draw(st.integers(0, n))
    b = core.binary_bounds(N, n, y)
    assert 0 <= b.lower <= b.upper <= 1
    assert b.upper - b.lower == F(N - n, N)
    # any complete population consistent with the observations lies inside
    k = data.draw(st.integers(0, N - n))
    assert b.lower <= F(y + k, N) <= b.upper


@settings(max_examples=300, deadline=None)
@given(st.integers(2, 300), st.data())
def test_more_observations_never_widen_bounds(N, data):
    n = data.draw(st.integers(0, N - 1))
    y = data.draw(st.integers(0, n))
    new_pos = data.draw(st.booleans())
    b1 = core.binary_bounds(N, n, y)
    b2 = core.binary_bounds(N, n + 1, y + int(new_pos))
    assert b2.lower >= b1.lower and b2.upper <= b1.upper
