"""Statistical Sensitivity Laboratory: how a verdict depends on what is assumed about missing outcomes.

Notation. N people; y observed positives; subgroup g has n_g respondents (y_g positive) and m_g
non-respondents whose outcomes are unknown, with confirmed bounds L_g <= x_g <= U_g on how many of
them are positive. The overall rate is (y + sum x_g) / N; the decision condition is "rate op t".

Assumptions (each is a choice the user makes; selecting one does not make it true):
  * worst case       x_g anywhere in [0, m_g]                      (Manski-style bounds)
  * confirmed ranges x_g in [L_g, U_g]
  * MCAR             non-respondents are positive at the overall respondent rate
  * MAR (by group)   non-respondents in g are positive at g's respondent rate
  * MNAR, odds ratio gamma: odds(positive | non-respondent in g) = gamma * odds(positive | respondent in g)
  * MNAR, difference delta: rate(non-respondent in g) = rate(respondent in g) + delta (defined only while
                            every resulting rate stays within [0, 1]; never clamped)
  * user rate ranges  non-respondent rate in g within [a_g, b_g]  (intersected with confirmed bounds;
                      an empty intersection is reported, not clamped)

Interval assumptions give identification intervals: every whole-number world allowed by the assumption.
Point assumptions give the expected count under the assumption (a rational number). Neither is a
confidence interval: no sampling model is involved. The respondent-rate confidence interval shown
separately is a different quantity (sampling uncertainty of the respondents' rate, under random sampling).

All rates are exact fractions; floats are only added for display.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

ENGINE = "sensitivity/1.0"
MAX_RES = 61
GAMMAS = [Fraction(1, 8), Fraction(1, 4), Fraction(1, 3), Fraction(1, 2), Fraction(2, 3), Fraction(1),
          Fraction(3, 2), Fraction(2), Fraction(3), Fraction(4), Fraction(8)]


class SensitivityError(ValueError):
    pass


class SGroup(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    m: int = Field(..., ge=0, le=10**8)
    observed_n: int = Field(0, ge=0, le=10**8)
    observed_y: int = Field(0, ge=0)
    lo: int = Field(0, ge=0)
    hi: Optional[int] = None
    rate_range: Optional[tuple[str, str]] = None      # user range for the non-respondent rate

    @model_validator(mode="after")
    def _c(self):
        if self.hi is None:
            self.hi = self.m
        if not 0 <= self.lo <= self.hi <= self.m:
            raise ValueError(f"Group '{self.name}': need 0 <= lower <= upper <= unknown outcomes.")
        if self.observed_y > self.observed_n:
            raise ValueError(f"Group '{self.name}': more observed positives than respondents.")
        return self


class SProblem(BaseModel):
    N: int = Field(..., ge=1, le=10**9)
    y: int = Field(..., ge=0)
    groups: list[SGroup] = Field(..., min_length=1, max_length=12)
    op: Literal[">=", ">", "<=", "<"] = ">="
    threshold: str = Field(..., max_length=24)
    resolution: int = Field(25, ge=5, le=MAX_RES)
    pair: Optional[tuple[str, str]] = None             # groups for the two-way surface (default: two largest)

    @model_validator(mode="after")
    def _c(self):
        if self.y + sum(g.m for g in self.groups) > self.N:
            raise ValueError("Observed positives plus unknown outcomes exceed the population.")
        if sum(g.observed_y for g in self.groups) > self.y:
            raise ValueError("Group observed positives exceed the total observed positives.")
        names = [g.name for g in self.groups]
        if len(set(names)) != len(names):
            raise ValueError("Group names must be unique.")
        return self


def Q(s) -> Fraction:
    t = str(s).strip().replace(",", "")
    pct = t.endswith("%")
    try:
        v = Fraction(t.rstrip("%").strip())
    except (ValueError, ZeroDivisionError):
        raise SensitivityError(f"'{s}' is not a number.") from None
    return v / 100 if pct else v


@dataclass(frozen=True)
class G:
    name: str
    m: int
    n: int
    y: int
    lo: int
    hi: int


class Model:
    def __init__(self, p: SProblem):
        self.p = p
        self.N, self.y = p.N, p.y
        self.t = Q(p.threshold)
        if not 0 <= self.t <= 1:
            raise SensitivityError("The threshold must lie between 0% and 100%.")
        self.gs = [G(g.name, g.m, g.observed_n, g.observed_y, g.lo, g.hi) for g in p.groups]
        # respondents overall: everyone whose outcome is known
        self.known = p.N - sum(g.m for g in self.gs)
        self.r_all = Fraction(p.y, self.known) if self.known else None
        self.notes: list[str] = []

    # condition helpers -------------------------------------------------
    def holds(self, rate: Fraction) -> bool:
        op, t = self.p.op, self.t
        return {">=": rate >= t, ">": rate > t, "<=": rate <= t, "<": rate < t}[op]

    def r_obs(self, g: G) -> Optional[Fraction]:
        return Fraction(g.y, g.n) if g.n else None

    # assumptions -------------------------------------------------------
    def interval(self, ranges: dict[str, tuple[int, int]]) -> dict:
        lo = self.y + sum(ranges[g.name][0] for g in self.gs)
        hi = self.y + sum(ranges[g.name][1] for g in self.gs)
        a, b = Fraction(lo, self.N), Fraction(hi, self.N)
        ha, hb = self.holds(a), self.holds(b)
        verdict = "established" if ha and hb else "refuted" if not ha and not hb else "not_established"
        return {"kind": "interval", "lo": a, "hi": b, "verdict": verdict, "T": (lo, hi)}

    def point(self, expected: Fraction) -> dict:
        r = (self.y + expected) / self.N
        return {"kind": "point", "lo": r, "hi": r, "verdict": "met" if self.holds(r) else "not_met"}

    def rate_range_counts(self, g: G, a: Fraction, b: Fraction) -> Optional[tuple[int, int]]:
        lo, hi = max(g.lo, math.ceil(a * g.m)), min(g.hi, math.floor(b * g.m))
        return (lo, hi) if lo <= hi else None

    def mar_rate(self, g: G) -> Optional[Fraction]:
        r = self.r_obs(g)
        return r if r is not None else self.r_all

    def odds(self, r: Fraction, gamma: Fraction) -> Fraction:
        """Non-respondent rate with odds ratio gamma relative to respondent rate r (exact)."""
        if r in (0, 1):
            return r
        return gamma * r / (1 - r + gamma * r)

    def expected_mnar(self, gamma: dict[str, Fraction] | Fraction) -> Optional[Fraction]:
        tot = Fraction(0)
        for g in self.gs:
            r = self.mar_rate(g)
            if r is None:
                return None
            gm = gamma[g.name] if isinstance(gamma, dict) else gamma
            tot += self.odds(r, gm) * g.m
        return tot

    def expected_shift(self, delta: Fraction) -> Optional[Fraction]:
        tot = Fraction(0)
        for g in self.gs:
            r = self.mar_rate(g)
            if r is None or not 0 <= r + delta <= 1:
                return None
            tot += (r + delta) * g.m
        return tot

    def in_confirmed(self, g: G, expected_x: Fraction) -> bool:
        return g.lo <= expected_x <= g.hi


def _f(x: Optional[Fraction]) -> Optional[float]:
    return None if x is None else float(x)


def _s(x: Optional[Fraction]) -> Optional[str]:
    return None if x is None else str(x)


def _ser(d: dict) -> dict:
    out = dict(d)
    for k in ("lo", "hi"):
        out[k] = _s(d[k])
        out[k + "_pct"] = None if d[k] is None else float(d[k]) * 100
    out.pop("T", None)
    if d["lo"] is not None:
        out["width_pp"] = float(d["hi"] - d["lo"]) * 100
    return out


def _tipping_gamma(M: Model, gamma_of, lo=Fraction(1, 1000), hi=Fraction(1000)) -> Optional[dict]:
    """Smallest change of gamma away from 1 (in log scale) that flips the point verdict.
    The expected rate is increasing in gamma, so the verdict switches once. Found by bisection
    on exact rationals to relative width 1e-6; the bracket is checked exactly on both sides."""
    def met(gm):
        e = gamma_of(gm)
        return None if e is None else M.holds((M.y + e) / M.N)
    base = met(Fraction(1))
    if base is None:
        return None
    up = M.p.op in (">=", ">")          # raising gamma raises the rate
    target_dir = "down" if (base == up) else "up"   # which direction of gamma flips it
    a, b = (lo, Fraction(1)) if target_dir == "down" else (Fraction(1), hi)
    if met(a if target_dir == "down" else b) == base:
        return {"exists": False, "direction": target_dir, "bound": str(a if target_dir == "down" else b)}
    # invariant: met(near) == base, met(far) != base
    near, far = (b, a) if target_dir == "down" else (a, b)
    for _ in range(200):
        mid = Fraction(math.sqrt(near * far)).limit_denominator(10**9) if near > 0 and far > 0 else (near + far) / 2
        if mid in (near, far):
            break
        if met(mid) == base:
            near = mid
        else:
            far = mid
        if abs(far - near) <= Fraction(1, 10**6) * max(near, far):
            break
    return {"exists": True, "direction": target_dir, "gamma_inner": str(near), "gamma_outer": str(far),
            "gamma": float(far), "verified": met(near) == base and met(far) != base}


def _tipping_delta(M: Model) -> Optional[dict]:
    """Exact: the expected rate under a shift delta is (y + sum (r_g + delta) m_g)/N, linear in delta."""
    rs = [M.mar_rate(g) for g in M.gs]
    if any(r is None for r in rs):
        return None
    mtot = sum(g.m for g in M.gs)
    base = M.y + sum(r * g.m for r, g in zip(rs, M.gs))
    dmin, dmax = -min(rs), 1 - max(rs)
    if mtot == 0:
        return {"exists": False, "reason": "no unknown outcomes", "domain": [str(dmin), str(dmax)]}
    # boundary: (base + delta * mtot) / N == t  ->  delta* = (t N - base) / mtot
    d = (M.t * M.N - base) / mtot
    met0 = M.holds(base / M.N)
    ok = dmin <= d <= dmax
    # the verdict changes just past d (strict / non-strict handled by checking both sides)
    return {"exists": ok, "delta": str(d), "delta_pp": float(d) * 100, "domain": [str(dmin), str(dmax)],
            "domain_pp": [float(dmin) * 100, float(dmax) * 100], "verdict_at_zero": "met" if met0 else "not_met",
            "note": None if ok else "No shift within the valid range of the model changes the verdict."}


def _ckey(p: SProblem) -> str:
    return hashlib.sha256(json.dumps(p.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()


@lru_cache(maxsize=64)
def _solve_cached(key: str, payload: str) -> str:
    return json.dumps(_solve(SProblem.model_validate_json(payload)))


def solve(p: SProblem) -> dict:
    out = json.loads(_solve_cached(_ckey(p), p.model_dump_json()))
    return out


def _solve(p: SProblem) -> dict:
    t0 = time.perf_counter()
    M = Model(p)
    gs = M.gs
    notes = []
    for g in gs:
        if g.n == 0 and g.m > 0:
            notes.append(f"{g.name} has no respondents: MAR and MNAR use the overall respondent rate for it (an extra assumption).")
    models = []

    def add(mid, label, assumption, res, extra=None):
        d = _ser(res)
        d.update({"id": mid, "label": label, "assumption": assumption})
        if extra:
            d.update(extra)
        models.append(d)

    add("worst_case", "Worst case (no assumption)", "Every unknown outcome may be positive or negative.",
        M.interval({g.name: (0, g.m) for g in gs}))
    add("confirmed", "Confirmed ranges", "Each group's unknown positives lie within the ranges you confirmed.",
        M.interval({g.name: (g.lo, g.hi) for g in gs}))
    if M.r_all is not None:
        e = sum(M.r_all * g.m for g in gs)
        conflict = [g.name for g in gs if not M.in_confirmed(g, M.r_all * g.m)]
        add("mcar", "MCAR", "Non-respondents are positive at the overall respondent rate (missing completely at random).",
            M.point(e), {"conflicts_with_confirmed": conflict})
    e = M.expected_mnar(Fraction(1))
    if e is not None:
        conflict = [g.name for g in gs if not M.in_confirmed(g, M.mar_rate(g) * g.m)]
        add("mar", "MAR (by group)", "Within each group, non-respondents are positive at that group's respondent rate.",
            M.point(e), {"conflicts_with_confirmed": conflict})
    for gm in (Fraction(1, 2), Fraction(2)):
        e = M.expected_mnar(gm)
        if e is not None:
            add(f"mnar_or_{gm}", f"MNAR, odds ratio {gm}",
                f"Non-respondents' odds of being positive are {gm} times respondents' odds, in every group.", M.point(e))
    # user ranges
    if any(g.rate_range for g in p.groups):
        rng, empty = {}, []
        for pg, g in zip(p.groups, gs):
            if pg.rate_range:
                c = M.rate_range_counts(g, Q(pg.rate_range[0]), Q(pg.rate_range[1]))
                if c is None:
                    empty.append(g.name)
                rng[g.name] = c
            else:
                rng[g.name] = (g.lo, g.hi)
        if empty:
            models.append({"id": "user", "label": "Your rate ranges", "kind": "interval", "lo": None, "hi": None, "verdict": "infeasible",
                           "assumption": "Non-respondent rates within the ranges you entered.",
                           "message": f"No whole-number world fits both your range and the confirmed range in: {', '.join(empty)}."})
        else:
            add("user", "Your rate ranges", "Non-respondent rates within the ranges you entered (and the confirmed ranges).", M.interval(rng))

    # thresholds for the assumption-versus-verdict matrix (exact rationals, claim threshold +- steps)
    tv = M.t
    ths = sorted({min(Fraction(1), max(Fraction(0), tv + Fraction(k, 100))) for k in (-15, -10, -5, 0, 5, 10, 15)})
    matrix = []
    for md in models:
        row = []
        for th in ths:
            if md.get("lo") is None:
                row.append("infeasible")
                continue
            a, b = Fraction(md["lo"]), Fraction(md["hi"])
            hold = lambda r: {">=": r >= th, ">": r > th, "<=": r <= th, "<": r < th}[p.op]  # noqa: E731
            if md["kind"] == "point":
                row.append("met" if hold(a) else "not_met")
            else:
                row.append("established" if hold(a) and hold(b) else "refuted" if not hold(a) and not hold(b) else "not_established")
        matrix.append({"id": md["id"], "cells": row})

    # gamma x threshold heatmap (point MNAR, common gamma)
    R = p.resolution
    # odds ratios 1/8 .. 8 on a log grid; rounded to exact rationals, and 1 (MAR) is always on the grid when R is odd
    gam = [Fraction(2 ** (k * 6 / (R - 1) - 3)).limit_denominator(10**6) for k in range(R)]
    tgrid = [Fraction(k, R - 1) for k in range(R)]
    heat_rates = []
    for gm in gam:
        e = M.expected_mnar(gm)
        heat_rates.append(None if e is None else (M.y + e) / M.N)
    heat = {"gammas": [float(g) for g in gam], "thresholds": [float(t) for t in tgrid],
            "rate": [_f(r) for r in heat_rates],
            "met": [[None if r is None else {">=": r >= t, ">": r > t, "<=": r <= t, "<": r < t}[p.op] for t in tgrid] for r in heat_rates]}

    # two-way tipping surface over two groups' odds ratios (others at MAR)
    pair = p.pair
    if pair is None:
        big = sorted(gs, key=lambda g: -g.m)
        pair = (big[0].name, big[1].name) if len(big) > 1 else None
    surface = None
    if pair and all(any(g.name == x for g in gs) for x in pair) and pair[0] != pair[1]:
        cells = []
        for ga in gam:
            row = []
            for gb in gam:
                e = M.expected_mnar({g.name: (ga if g.name == pair[0] else gb if g.name == pair[1] else Fraction(1)) for g in gs})
                row.append(None if e is None else float((M.y + e) / M.N - M.t) * 100)
            cells.append(row)
        surface = {"groups": list(pair), "gammas": [float(g) for g in gam], "margin_pp": cells,
                   "note": "Cell value: expected rate minus threshold, in percentage points; other groups at MAR."}

    # feasible region for the pair: non-respondent rates (r_A, r_B) within confirmed ranges, boundary line
    region = None
    if pair and surface:
        A = next(g for g in gs if g.name == pair[0])
        B = next(g for g in gs if g.name == pair[1])
        rest = [g for g in gs if g.name not in pair]
        rest_e = sum(M.mar_rate(g) * g.m for g in rest) if all(M.mar_rate(g) is not None for g in rest) else None
        if rest_e is not None and A.m and B.m:
            # boundary: y + rA mA + rB mB + rest_e = t N  ->  rB = (tN - y - rest_e - rA mA) / mB
            def rb(ra):
                return (M.t * M.N - M.y - rest_e - ra * A.m) / B.m
            region = {"groups": list(pair),
                      "box": {"a": [float(Fraction(A.lo, A.m)), float(Fraction(A.hi, A.m))], "b": [float(Fraction(B.lo, B.m)), float(Fraction(B.hi, B.m))]},
                      "boundary": [{"a": float(ra), "b": float(rb(ra))} for ra in (Fraction(0), Fraction(1))],
                      "mar_point": {"a": _f(M.mar_rate(A)), "b": _f(M.mar_rate(B))},
                      "condition_side": "above" if p.op in (">=", ">") else "below",
                      "note": "Axes: positive rate among non-respondents in each group. Other groups at MAR. The shaded side of the line meets the condition."}

    # subgroup sensitivity: one group varies over its confirmed range, others at MAR
    subgroup = []
    for g in gs:
        others = [h for h in gs if h is not g]
        if any(M.mar_rate(h) is None for h in others) or M.mar_rate(g) is None:
            continue
        rest_e = sum(M.mar_rate(h) * h.m for h in others)
        lo_r, hi_r = (M.y + rest_e + g.lo) / M.N, (M.y + rest_e + g.hi) / M.N
        tip = _tipping_gamma(M, lambda gm, g=g: M.expected_mnar({h.name: (gm if h is g else Fraction(1)) for h in gs}))
        r_g = M.mar_rate(g)
        subgroup.append({"group": g.name, "m": g.m, "odds_model_degenerate": r_g in (0, 1), "share_of_population": g.m / M.N, "rate_lo_pct": float(lo_r) * 100, "rate_hi_pct": float(hi_r) * 100,
                         "swing_pp": float(hi_r - lo_r) * 100, "changes_verdict": M.holds(lo_r) != M.holds(hi_r), "tipping_gamma": tip,
                         "pp_per_10pp": float(Fraction(g.m, M.N)) * 10})
    subgroup.sort(key=lambda s: -s["swing_pp"])

    tip_all = _tipping_gamma(M, lambda gm: M.expected_mnar(gm))
    tip_delta = _tipping_delta(M)

    # respondent-rate confidence interval (different quantity), Wilson 95%
    ci = None
    if M.known:
        n, k = M.known, M.y
        z = 1.959963984540054
        ph = k / n
        den = 1 + z * z / n
        c = (ph + z * z / (2 * n)) / den
        h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
        ci = {"lo_pct": (c - h) * 100, "hi_pct": (c + h) * 100, "n": n,
              "label": "95% confidence interval for the respondents' rate (Wilson). Sampling uncertainty only, assuming respondents are a random sample; it says nothing about non-respondents."}

    explain = _explain(M, models, tip_all, tip_delta, subgroup)
    return {
        "engine": ENGINE, "threshold": str(M.t), "threshold_pct": float(M.t) * 100, "op": p.op, "N": M.N,
        "respondent_rate_pct": _f(M.r_all * 100) if M.r_all is not None else None,
        "models": models, "matrix": {"thresholds_pct": [float(t) * 100 for t in ths], "rows": matrix},
        "heatmap": heat, "surface": surface, "region": region, "subgroups": subgroup,
        "tipping": {"odds_ratio": tip_all, "difference": tip_delta}, "confidence_interval": ci,
        "explanation": explain, "notes": notes,
        "interval_note": ("Identification intervals contain every value allowed by the evidence and the assumption. "
                          "They are not confidence intervals (sampling uncertainty) or prediction intervals (future observations)."),
        "mechanism_note": "Choosing MCAR, MAR or MNAR does not make it true: the data cannot tell these mechanisms apart.",
        "execution_ms": round((time.perf_counter() - t0) * 1000, 2), "resolution": R,
    }


def _explain(M: Model, models, tip_all, tip_delta, subgroup) -> list[str]:
    out = []
    by = {m["id"]: m for m in models}
    names = {"established": "established", "refuted": "ruled out", "not_established": "not established", "met": "met", "not_met": "not met"}
    w, c = by.get("worst_case"), by.get("confirmed")
    if w:
        out.append(f"With no assumption the rate lies between {w['lo_pct']:.1f}% and {w['hi_pct']:.1f}%: the condition is {names[w['verdict']]}.")
    if c and c["verdict"] != w["verdict"]:
        out.append(f"Your confirmed ranges narrow this to {c['lo_pct']:.1f}%–{c['hi_pct']:.1f}%, so the condition becomes {names[c['verdict']]}.")
    mar = by.get("mar")
    if mar:
        out.append(f"If non-respondents resemble respondents within each group (MAR), the expected rate is {mar['lo_pct']:.1f}%: condition {names[mar['verdict']]}.")
    if tip_all and tip_all.get("exists"):
        g = tip_all["gamma"]
        frac = f"about 1/{1 / g:.0f}" if g < 1 and 1 / g >= 2 else f"about {g:.2f}"
        side = "below" if tip_all["direction"] == "down" else "above"
        out.append(f"The MAR verdict reverses if, in every group, non-respondents' odds of being positive are {side} {g:.3g} times "
                   f"respondents' odds ({frac}).")
    elif tip_all is not None:
        out.append("No odds ratio between 1/1000 and 1000 reverses the MAR verdict.")
    if tip_delta and tip_delta.get("exists"):
        out.append(f"Under the difference model, the threshold is reached when non-respondents' rate is {tip_delta['delta_pp']:+.1f} percentage points "
                   "from respondents' in every group.")
    degen = [s["group"] for s in subgroup if s.get("odds_model_degenerate")]
    if degen:
        out.append(f"The odds-ratio model cannot move {', '.join(degen)}: every respondent there has the same outcome, so any odds ratio keeps it at 0% or 100%.")
    flips = [s for s in subgroup if s["changes_verdict"]]
    if flips:
        s = flips[0]
        out.append(f"{s['group']} alone can change the verdict: with other groups at MAR, its unknown outcomes move the rate across {s['rate_lo_pct']:.1f}%–{s['rate_hi_pct']:.1f}%.")
    elif subgroup:
        out.append("No single group can change the MAR verdict on its own within its confirmed range.")
    return out
