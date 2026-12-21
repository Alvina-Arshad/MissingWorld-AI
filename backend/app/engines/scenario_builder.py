"""Interactive Scenario Builder: turn a few numbers about subgroups into a multi-claim reality.

The builder writes ordinary multi-claim specs (app/engines/multiclaim.py), so everything downstream (Z3
consistency check, conflicting sets, minimum repairs, certificates) is the same engine the rest of the app
uses. Every preset is fictional and labelled synthetic. Nothing here recommends a high-stakes decision.

Contradictions are introduced by the smallest shift of one stated rate that the solver confirms makes the
claims inconsistent. If no shift within the search range breaks consistency, that is reported instead.
"""
from __future__ import annotations

from fractions import Fraction
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from . import multiclaim as mc

DOMAINS: dict[str, dict] = {
    "university": {"title": "University student satisfaction", "population": "Enrolled students", "outcome": "satisfied",
                   "groups": [("Engineering", 600, 90), ("Arts", 400, 70)], "threshold": 80, "decision": "Report 'most students satisfied' to the board"},
    "employee": {"title": "Employee engagement survey", "population": "Employees", "outcome": "engaged",
                 "groups": [("Engineering", 600, 90), ("Operations", 400, 50)], "threshold": 80, "decision": "Claim an engaged workforce in the annual report"},
    "policy": {"title": "Public service uptake", "population": "Eligible households", "outcome": "enrolled",
               "groups": [("Urban", 3000, 62), ("Rural", 1200, 41)], "threshold": 55, "decision": "Describe the scheme as reaching most eligible households"},
    "customer": {"title": "Customer satisfaction", "population": "Customers", "outcome": "satisfied",
                 "groups": [("New", 200, 70), ("Returning", 300, 60)], "threshold": 60, "decision": "Advertise a satisfaction rate"},
    "quality": {"title": "Product quality inspection", "population": "Units shipped", "outcome": "defect-free",
                "groups": [("Line A", 5000, 99), ("Line B", 3000, 97)], "threshold": 98, "decision": "State that the product meets the quality target"},
    "research": {"title": "Research study participation", "population": "Invited participants", "outcome": "completed the study",
                 "groups": [("Site 1", 250, 80), ("Site 2", 150, 60)], "threshold": 70, "decision": "Report the study's completion rate"},
}


class BGroup(BaseModel):
    label: str = Field(..., min_length=1, max_length=60)
    size: int = Field(..., ge=1, le=10_000_000)
    rate: str = Field(..., max_length=20)       # stated rate, e.g. "90%", "0.9", "9/10"
    hard_size: bool = True                      # sizes are usually counts from a register: immutable in repairs

    @field_validator("rate")
    @classmethod
    def _rate(cls, v: str) -> str:
        r = _parse_rate(v)
        if not (0 <= r <= 1):
            raise ValueError("Rates must lie between 0% and 100%.")
        return v


class BuildRequest(BaseModel):
    domain: str = "employee"
    groups: Optional[list[BGroup]] = Field(None, min_length=1, max_length=8)
    total: Optional[int] = Field(None, ge=1, le=80_000_000)          # stated population size; default: sum of groups
    overall_rate: Optional[str] = Field(None, max_length=20)          # stated overall rate; default: none stated
    rounding: Literal["exact", "nearest"] = "exact"
    exclusive: bool = True
    exhaustive: bool = True
    threshold: Optional[str] = Field(None, max_length=20)             # decision threshold on the overall rate
    title: Optional[str] = Field(None, max_length=120)

    @model_validator(mode="after")
    def _known(self):
        if self.domain not in DOMAINS:
            raise ValueError(f"Unknown domain '{self.domain}'.")
        for v in (self.overall_rate, self.threshold):
            if v is not None and not (0 <= _parse_rate(v) <= 1):
                raise ValueError("Rates must lie between 0% and 100%.")
        return self


def _parse_rate(v: str) -> Fraction:
    s = str(v).strip().replace(" ", "")
    try:
        return Fraction(s[:-1]) / 100 if s.endswith("%") else Fraction(s)
    except (ValueError, ZeroDivisionError):
        raise ValueError(f"'{v}' is not a rate (use 90%, 0.9 or 9/10).") from None


def _pct(f: Fraction) -> str:
    v = f * 100
    return f"{v.numerator}%" if v.denominator == 1 else f"{float(v):.4g}%"


def defaults(domain: str) -> BuildRequest:
    d = DOMAINS[domain]
    return BuildRequest(domain=domain, groups=[BGroup(label=l, size=n, rate=f"{r}%") for l, n, r in d["groups"]],
                        threshold=f"{d['threshold']}%")


def weighted_rate(groups: list[BGroup]) -> Fraction:
    """Exact overall rate implied by the subgroup rates when the groups are exclusive and exhaustive."""
    return sum((g.size * _parse_rate(g.rate) for g in groups), Fraction(0)) / sum(g.size for g in groups)


def build(req: BuildRequest) -> mc.MCSpec:
    d = DOMAINS[req.domain]
    groups = req.groups or defaults(req.domain).groups
    total = req.total if req.total is not None else sum(g.size for g in groups)
    gids = [f"g{i + 1}" for i in range(len(groups))]
    spec = {
        "title": req.title or f"{d['title']} (synthetic)", "synthetic": True,
        "groups": [{"id": "all", "label": d["population"]}] + [{"id": gid, "label": g.label} for gid, g in zip(gids, groups)],
        "relations": [{"kind": "partition", "whole": "all", "parts": gids, "exclusive": req.exclusive, "exhaustive": req.exhaustive}],
        "claims": [{"id": "n_all", "label": f"{total:,} {d['population'].lower()}", "kind": "size", "group": "all", "value": str(total), "hard": True}],
        "decisions": [],
    }
    for gid, g in zip(gids, groups):
        spec["claims"].append({"id": f"{gid}_n", "label": f"{g.size:,} in {g.label}", "kind": "size", "group": gid, "value": str(g.size), "hard": g.hard_size})
        spec["claims"].append({"id": f"{gid}_r", "label": f"{g.rate} of {g.label} {d['outcome']}", "kind": "rate", "group": gid,
                               "value": g.rate, "rounding": req.rounding})
    if req.overall_rate is not None:
        spec["claims"].append({"id": "r_all", "label": f"{req.overall_rate} overall {d['outcome']}", "kind": "rate", "group": "all",
                               "value": req.overall_rate, "rounding": req.rounding})
    if req.threshold is not None:
        spec["decisions"].append({"id": "goal", "label": f"{d['decision']}: at least {req.threshold} {d['outcome']}", "group": "all",
                                  "op": ">=", "threshold": req.threshold})
    return mc.MCSpec(**spec)


def _with_rate(spec: mc.MCSpec, claim_id: str, value: Fraction) -> mc.MCSpec:
    s = spec.model_copy(deep=True)
    for c in s.claims:
        if c.id == claim_id:
            c.value = _pct(value)
            c.label = f"{_pct(value)} " + c.label.split(" ", 1)[1] if " " in c.label else c.label
    return s


def introduce_contradiction(spec: mc.MCSpec, claim_id: Optional[str] = None, max_pp: int = 50) -> dict:
    """Shift one rate claim by the smallest whole number of percentage points (up or down) that the solver
    confirms makes the claims inconsistent. Original spec unchanged; the result is a new, labelled spec."""
    base = mc.solve(spec)
    if base["status"] != "sat":
        return {"status": "already_inconsistent" if base["status"] == "unsat" else base["status"], "spec": spec.model_dump(mode="json")}
    rates = [c for c in spec.claims if c.kind == "rate" and not c.hard]
    if claim_id:
        rates = [c for c in rates if c.id == claim_id]
        if not rates:
            raise mc.MultiClaimError("That claim is not a soft rate claim.")
    order = sorted(rates, key=lambda c: (c.group != "all", c.id))     # prefer the headline overall rate
    for step in range(1, max_pp + 1):
        for c in order:
            v = _parse_rate(c.value)
            for sign in (+1, -1):
                nv = v + sign * Fraction(step, 100)
                if not (0 <= nv <= 1):
                    continue
                s2 = _with_rate(spec, c.id, nv)
                r = mc.solve(s2)
                if r["status"] == "unsat":
                    return {"status": "introduced", "claim_id": c.id, "from": _pct(v), "to": _pct(nv), "shift_pp": sign * step,
                            "spec": s2.model_dump(mode="json"), "solver_status": r["status"],
                            "note": "Hypothetical edit made by the builder to demonstrate a contradiction. It is the smallest whole-point shift "
                                    "of a single rate that the solver confirmed inconsistent."}
    return {"status": "not_found", "searched_pp": max_pp, "spec": spec.model_dump(mode="json"),
            "note": "No single rate shift within the search range makes these claims inconsistent (for example, no overall rate is stated)."}
