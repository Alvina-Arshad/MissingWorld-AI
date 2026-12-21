"""Brute-force reference for the Multi-Claim Reality Engine (no solver).

Enumerates every integer world (n_g, p_g) of a *small* specification, checks it
with the exact-arithmetic checker, and answers the same questions as the Z3
engine: consistency, inclusion-minimal and minimum-cardinality conflicts,
decision verdicts, group ranges and the minimum weighted repair.

It shares only the plain-Python checker (``claim_holds``, ``required_slack``,
``relation_violations``, ``decision_holds``) with the engine, never the Z3
encoding, so agreement is evidence that the encoding is right. Used by the unit
tests and by benchmarks/run_multiclaim_benchmark.py.
"""
from __future__ import annotations

import itertools
import random
from fractions import Fraction
from typing import Optional

from .multiclaim import (MCSpec, _int_value, claim_holds, decision_holds, parse_rational, relation_violations,
                         required_slack)

MAX_WORLDS = 400_000


def worlds(spec: MCSpec, nmax: int):
    """Every world with all sizes <= nmax that satisfies the group relations.
    The spec must declare max_group_size = nmax so that both sides search the
    same finite space."""
    assert spec.max_group_size == nmax, "reference needs the spec's declared max_group_size"
    gids = [g.id for g in spec.groups]
    per_group = []
    for g in gids:
        ns = range(nmax + 1)
        per_group.append([(n, p) for n in ns for p in range(n + 1)])
    total = 1
    for opts in per_group:
        total *= len(opts)
    if total > MAX_WORLDS:
        raise ValueError(f"reference enumeration too large ({total} worlds)")
    for combo in itertools.product(*per_group):
        w = {g: {"n": n, "p": p} for g, (n, p) in zip(gids, combo)}
        if not relation_violations(spec, w):
            yield w


def analyse(spec: MCSpec, nmax: int) -> dict:
    ids = [c.id for c in spec.claims]
    by_id = {c.id: c for c in spec.claims}
    masks: set[frozenset] = set()
    ranges = {g.id: {"n": [None, None], "p": [None, None]} for g in spec.groups}
    dec = {d.id: {"pass": False, "fail": False} for d in spec.decisions}
    best_repair: Optional[Fraction] = None
    soft = [c for c in spec.claims if not c.hard]
    hard = [c for c in spec.claims if c.hard]
    weights = {c.id: parse_rational(c.weight, allow_percent=False) for c in soft}
    rcost = {c.id: parse_rational(c.removal_cost, allow_percent=False) for c in soft}
    count = 0
    for w in worlds(spec, nmax):
        count += 1
        held = frozenset(c.id for c in spec.claims if claim_holds(c, w))
        masks.add(held)
        if len(held) == len(ids):
            for g in spec.groups:
                for k in ("n", "p"):
                    v = w[g.id][k]
                    lo, hi = ranges[g.id][k]
                    ranges[g.id][k] = [v if lo is None else min(lo, v), v if hi is None else max(hi, v)]
            for d in spec.decisions:
                r = decision_holds(d, w)
                if r is True:
                    dec[d.id]["pass"] = True
                elif r is False:
                    dec[d.id]["fail"] = True
        # repair cost of this world
        if all(c.id in held for c in hard):
            cost = Fraction(0)
            ok = True
            for c in soft:
                s = required_slack(c, w)
                opts = []
                if s is not None:
                    opts.append(weights[c.id] * s)
                if c.removable:
                    opts.append(rcost[c.id])
                if not opts:
                    ok = False
                    break
                cost += min(opts)
            if ok and (best_repair is None or cost < best_repair):
                best_repair = cost

    def sat(subset) -> bool:
        s = set(subset)
        return any(s <= m for m in masks)

    consistent = sat(ids)
    out = {"worlds": count, "consistent": consistent, "sat": sat, "best_repair": best_repair}
    if consistent:
        out["ranges"] = ranges
        out["decisions"] = {k: ("not_established" if v["pass"] and v["fail"] else "established" if v["pass"]
                                else "refuted" if v["fail"] else "undefined") for k, v in dec.items()}
    else:
        min_card = None
        for k in range(1, len(ids) + 1):
            for combo in itertools.combinations(ids, k):
                if not sat(combo):
                    min_card = k
                    break
            if min_card:
                break
        out["min_conflict_size"] = min_card
    out["by_id"] = by_id
    return out


def is_mus(ref: dict, subset: list[str]) -> bool:
    if ref["sat"](subset):
        return False
    return all(ref["sat"]([x for x in subset if x != c]) for c in subset)


# ---------------------------------------------------------------------------
# Random small specifications (for tests and the benchmark)
# ---------------------------------------------------------------------------
RATE_VALUES = ["0%", "25%", "1/3", "40%", "50%", "60%", "2/3", "75%", "80%", "100%"]
ROUNDED_VALUES = ["30%", "35%", "40%", "50%", "65%", "70%", "85%"]


def random_spec(rng: random.Random, idx: int = 0) -> tuple[MCSpec, int]:
    shape = rng.choice(["two", "two", "three", "union", "single"])
    groups = [{"id": "w", "label": "Whole"}]
    relations = []
    if shape == "single":
        nmax = rng.randint(2, 9)
    elif shape == "two":
        groups += [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}]
        relations.append({"kind": "partition", "whole": "w", "parts": ["a", "b"],
                          "exclusive": rng.random() < 0.75, "exhaustive": rng.random() < 0.75})
        nmax = rng.randint(2, 6)
    elif shape == "three":
        groups += [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}, {"id": "c", "label": "C"}]
        relations.append({"kind": "partition", "whole": "w", "parts": ["a", "b", "c"], "exclusive": True,
                          "exhaustive": rng.random() < 0.7})
        nmax = rng.randint(2, 3)
    else:
        groups += [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}, {"id": "i", "label": "A and B"}]
        relations.append({"kind": "union", "whole": "w", "parts": ["a", "b"], "intersection": "i"})
        nmax = rng.randint(2, 3)
    gids = [g["id"] for g in groups]
    n_w = rng.randint(1, nmax)
    hidden = _hidden_world(rng, shape, relations, n_w)
    truthful = rng.random() < 0.5          # half the specs are drawn from one real population
    claims = [{"id": "c0", "label": "whole size", "kind": "size", "group": "w", "op": "=", "value": str(n_w), "hard": True}]
    for k in range(1, rng.randint(3, 6)):
        kind = rng.choices(["size", "count", "rate", "compare"], [2, 2, 4, 1 if len(gids) > 2 else 0])[0]
        g = rng.choice(gids[1:] if len(gids) > 1 and kind == "size" else gids)
        c = {"id": f"c{k}", "label": f"claim {k}", "kind": kind, "group": g,
             "measure": rng.choice(["positive", "positive", "negative"]),
             "hard": rng.random() < 0.15, "weight": str(rng.randint(1, 3)),
             "removable": rng.random() < 0.25, "removal_cost": str(rng.randint(2, 6))}
        if truthful and rng.random() < 0.85 and _true_claim(rng, c, hidden):
            pass
        elif kind == "size":
            c.update(op=rng.choice(["=", "=", "<=", ">=", "<", ">"]), value=str(rng.randint(0, n_w)))
        elif kind == "count":
            c.update(op=rng.choice(["=", "<=", ">=", "<", ">"]), value=str(rng.randint(0, n_w)))
        elif kind == "rate":
            mode = rng.random()
            if mode < 0.45:
                c.update(op="=", value=rng.choice(RATE_VALUES))
            elif mode < 0.7:
                c.update(op="=", value=rng.choice(ROUNDED_VALUES), rounding=rng.choice(["nearest", "truncate"]),
                         resolution=rng.choice(["10%", "5%", "20%"]))
            else:
                c.update(op=rng.choice(["<=", ">=", "<", ">"]), value=rng.choice(RATE_VALUES))
        else:
            others = [x for x in gids if x != g]
            c.update(other_group=rng.choice(others), op=rng.choice(["<=", ">=", "<", ">"]))
        claims.append(c)
    decisions = []
    for k in range(rng.randint(0, 2)):
        decisions.append({"id": f"d{k}", "label": f"decision {k}", "group": rng.choice(gids),
                          "op": rng.choice([">=", ">", "<=", "<"]), "threshold": rng.choice(RATE_VALUES[1:-1])})
    spec = MCSpec(title=f"random-{idx}", groups=groups, relations=relations, claims=claims, decisions=decisions,
                  max_group_size=nmax, timeout_ms=2000)
    return spec, nmax


def _hidden_world(rng: random.Random, shape: str, relations: list, n_w: int) -> dict:
    """Counts of a real population of n_w people whose memberships obey the
    relations by construction (so claims read off it are jointly consistent)."""
    parts = relations[0]["parts"] if relations else []
    people = []
    for _ in range(n_w):
        if shape == "union":
            m = rng.choice([{"a"}, {"b"}, {"a", "b"}])
        elif parts:
            r = relations[0]
            opts = []
            for k in range(len(parts) + 1):
                for sub in itertools.combinations(parts, k):
                    if r["exclusive"] and len(sub) > 1:
                        continue
                    if r["exhaustive"] and len(sub) == 0:
                        continue
                    opts.append(set(sub))
            m = rng.choice(opts)
        else:
            m = set()
        people.append((m, rng.random() < 0.6))
    w = {"w": {"n": n_w, "p": sum(o for _, o in people)}}
    for g in parts:
        mem = [o for m, o in people if g in m]
        w[g] = {"n": len(mem), "p": sum(mem)}
    if shape == "union":
        mem = [o for m, o in people if m == {"a", "b"}]
        w["i"] = {"n": len(mem), "p": sum(mem)}
    return w


def _true_claim(rng: random.Random, c: dict, hidden: dict) -> bool:
    """Fill claim c with a value that is true of the hidden world."""
    g = hidden[c["group"]]
    q = g["p"] if c["measure"] == "positive" else g["n"] - g["p"]
    if c["kind"] == "size":
        c.update(op="=", value=str(g["n"]))
    elif c["kind"] == "count":
        op = rng.choice(["=", "<=", ">="])
        c.update(op=op, value=str(q))
    elif c["kind"] == "rate":
        if g["n"] == 0:
            return False
        r = Fraction(q, g["n"])
        if rng.random() < 0.6:
            c.update(op="=", value=f"{r.numerator}/{r.denominator}")
        else:
            pct = round(float(r) * 100 / 10) * 10      # nearest 10%: true under 'nearest', resolution 10%
            c.update(op="=", value=f"{pct}%", rounding="nearest", resolution="10%")
    else:
        c.setdefault("other_group", rng.choice([x for x in hidden if x != c["group"]]))
        o = hidden[c["other_group"]]
        if g["n"] == 0 or o["n"] == 0:
            return False
        qo = o["p"] if c["measure"] == "positive" else o["n"] - o["p"]
        ra, rb = Fraction(q, g["n"]), Fraction(qo, o["n"])
        c.update(op=">=" if ra >= rb else "<=")
    return True
