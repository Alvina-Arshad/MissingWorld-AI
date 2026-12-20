"""Z3 subgroup solver vs. brute-force enumeration of all integer allocations."""
import itertools
from fractions import Fraction as F

from hypothesis import given, settings, strategies as st

from app.engines import core
from app.engines.solver import GroupSpec, allocate_total, solve_boundary, verify_allocation


def brute_totals(groups, N, y, op, t):
    ranges = [range(g.lo, g.hi + 1) for g in groups]
    sat, fail = set(), set()
    for combo in itertools.product(*ranges):
        k = sum(combo)
        (sat if core.satisfies(y + k, N, op, t) else fail).add(k)
    return sat, fail


@settings(max_examples=120, deadline=None)
@given(st.data())
def test_boundary_matches_brute_force(data):
    G = data.draw(st.integers(1, 3))
    groups = []
    for i in range(G):
        m = data.draw(st.integers(0, 6))
        a = data.draw(st.integers(0, 4))
        b = data.draw(st.integers(a, 4))
        groups.append(GroupSpec(f"g{i}", m, F(a, 4), F(b, 4)))
    n = data.draw(st.integers(0, 10))
    y = data.draw(st.integers(0, n))
    N = n + sum(g.m for g in groups)
    if N == 0:
        return
    op = data.draw(st.sampled_from([">=", ">", "<=", "<"]))
    t = F(data.draw(st.integers(0, 10)), 10)
    sat, fail = brute_totals(groups, N, y, op, t)
    up = op in (">=", ">")
    r1 = solve_boundary(groups, N, y, op, t, "satisfy")
    r2 = solve_boundary(groups, N, y, op, t, "fail")
    if any(g.lo > g.hi for g in groups):
        assert r1.status == "unsat" and r1.infeasibility_reason
        return
    if sat:
        assert r1.status == "sat" and r1.verified and r1.optimal
        assert r1.total == (min(sat) if up else max(sat))
        assert verify_allocation(groups, r1.allocation)
    else:
        assert r1.status == "unsat"
    if fail:
        assert r2.status == "sat" and r2.verified
        assert r2.total == (max(fail) if up else min(fail))
    else:
        assert r2.status == "unsat"


def test_infeasible_subgroup_constraints_reported():
    groups = [GroupSpec("Arts", 3, F(1, 2), F(1, 2))]  # needs 1.5 positives: no integer solution
    r = solve_boundary(groups, 10, 5, ">=", F(1, 2), "satisfy")
    assert r.status == "unsat" and "no integer" in r.infeasibility_reason


def test_allocation_respects_boxes_and_total():
    groups = [GroupSpec("A", 10, F(0), F(1, 2)), GroupSpec("B", 10, F(1, 5), F(1))]
    r = allocate_total(groups, 12)
    assert r.status == "sat" and r.verified
    assert sum(r.allocation.values()) == 12
    assert r.allocation["A"] <= 5 and r.allocation["B"] >= 2


def test_allocation_infeasible_total():
    groups = [GroupSpec("A", 4, F(0), F(1, 2))]
    assert allocate_total(groups, 3).status == "unsat"


def test_concurrent_solves_are_safe():
    """Z3's shared context is not thread-safe; requests run in a thread pool."""
    from concurrent.futures import ThreadPoolExecutor
    from fractions import Fraction
    from app.engines.solver import GroupSpec, allocate_total, solve_boundary

    groups = [GroupSpec("a", 400, Fraction(0), Fraction(1)), GroupSpec("b", 400, Fraction(0), Fraction(1))]

    def work(i):
        r = solve_boundary(groups, 1000, 196, ">=", Fraction(4, 5), "satisfy" if i % 2 else "fail")
        a = allocate_total(groups, 604)
        return r.status, sum(a.allocation.values()) if a.allocation else None

    with ThreadPoolExecutor(max_workers=16) as ex:
        results = list(ex.map(work, range(400)))
    assert all(s == "sat" and tot == 604 for s, tot in results)
