"""Evidence Repair Studio: turn an unsupported conclusion into an evidence-qualified statement.

The corrected statement is assembled from templates whose every number is an output of the
deterministic engine (verification, bounds, counterexample, optimizer). Each number is listed
with its source. ``validate_numbers`` then re-extracts every number from the final text and
refuses any that is not one of those engine values. An optional AI rewording passes through
the same validator, so the AI cannot introduce a statistic.
"""
from __future__ import annotations

import re
from typing import Optional

from .engines.optimizer import OptGroup, OptProblem, solve
from .models import AnalysisResult, VerificationStatus
from .replay import canonical, sha256

OP_WORDS = {">=": "at least", ">": "more than", "<=": "at most", "<": "less than"}
RATE_TOL = 0.0005  # a percentage written with one decimal place


def _pct(x: float, d: int = 1) -> str:
    return f"{x * 100:.{d}f}%"


def _n(x: int) -> str:
    return f"{x:,}"


class Facts:
    """Every number the statement may contain, with the engine output it comes from."""

    def __init__(self) -> None:
        self.items: list[dict] = []

    def rate(self, value: float, source: str, d: int = 1) -> str:
        t = _pct(value, d)
        self.items.append({"text": t, "value": value, "kind": "rate", "source": source})
        return t

    def count(self, value: int, source: str) -> str:
        t = _n(value)
        self.items.append({"text": t, "value": value, "kind": "count", "source": source})
        return t

    def context(self, value: float, source: str) -> None:
        self.items.append({"text": str(value), "value": value, "kind": "context", "source": source})


_NUM = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(\s?%| percent| per cent)?")


def numbers_in(text: str) -> list[tuple[str, float, bool]]:
    out = []
    for m in _NUM.finditer(text):
        raw, unit = m.group(1), m.group(2)
        v = float(raw.replace(",", ""))
        out.append((m.group(0).strip(), v / 100 if unit else v, bool(unit)))
    return out


def validate_numbers(text: str, facts: list[dict]) -> dict:
    """Every number in ``text`` must equal an engine value (percentages to display precision)."""
    checks, bad = [], []
    for raw, v, is_pct in numbers_in(text):
        if is_pct:
            hit = next((f for f in facts if f["kind"] == "rate" and abs(f["value"] - v) <= RATE_TOL), None)
            if hit is None:  # a rate written as a fraction-free percentage of a count fact is still a rate: no match
                hit = next((f for f in facts if f["kind"] == "context" and abs(f["value"] - v * 100) < 1e-9), None)
        else:
            hit = next((f for f in facts if f["kind"] in ("count", "context") and abs(f["value"] - v) < 1e-9), None)
        checks.append({"text": raw, "value": v, "ok": hit is not None, "source": hit["source"] if hit else None})
        if hit is None:
            bad.append(raw)
    return {"all_numbers_grounded": not bad, "numbers": checks, "ungrounded": bad}


def _min_collection(N: int, y: int, m: int, op: str, t, side: str) -> Optional[int]:
    """Fewest follow-up outcomes after which the decision *could* become established (single group, no assumption)."""
    if m == 0:
        return None
    p = OptProblem(N=N, y=y, groups=[OptGroup("All", m)], objective="min_cost_decision_reachable", operator=op, threshold=t, decision_side=side)
    r = solve(p)
    return r["plan"]["All"] if r["status"] == "optimal" else None


def build_repair(res: AnalysisResult) -> dict:
    from .engines.core import to_fraction

    c, v, b, cx, ms = res.claim, res.verification, res.bounds, res.counterexample, res.missingness
    F = Facts()      # numbers the corrected statement may contain
    FF = Facts()     # numbers used only in the findings list (never allowed into the statement)
    label = (c.outcome_label or "positive").strip()
    lab = f"\u201c{label}\u201d"
    target = (c.target_population or "the reference population").strip()
    if target.split(" ", 1)[0] in ("All", "The", "Every", "Each"):
        target = target[0].lower() + target[1:]
    th = c.threshold
    op_w = OP_WORDS.get(th.operator.value if th else "", "")
    problems: list[dict] = []
    findings: list[dict] = []
    evidence: list[dict] = []

    binary = b.kind in ("binary_proportion", "count")
    have_obs = v.numerator is not None and v.denominator and v.observed_value is not None and v.observed_mean is None
    coverage = (b.n / b.N) if b.available and b.N else None
    if c.time_period:
        for _, val, _ in numbers_in(c.time_period):
            F.context(val, "claim time period (from the source text)")

    # ---- problems --------------------------------------------------------------------------
    wide = c.generalizes_to_population or c.scope.value in ("reference_population", "subgroup")
    if wide and coverage is not None and coverage < 1:
        problems.append({"id": "generalisation", "severity": "critical", "title": "A statistic about respondents is presented as a fact about the population",
                         "detail": f"The claim is about {target}, but outcomes are known for only {_n(b.n)} of {_n(b.N)} ({_pct(coverage)})."})
    if v.status == VerificationStatus.observed_inconsistent:
        problems.append({"id": "reported_mismatch", "severity": "critical", "title": "The reported figure is not reproduced by the data",
                         "detail": f"Reported {_pct(v.reported_value)}; the data give {_pct(v.observed_value)}."})
    if c.causal_language:
        problems.append({"id": "causal", "severity": "major", "title": "Causal wording",
                         "detail": "Descriptive outcome data cannot show that one thing caused another."})
    zero = [g for g in ms.groups if g.coverage == 0 and (g.reference_count or 0) > 0]
    if zero:
        problems.append({"id": "missing_group", "severity": "critical", "title": "A population group has no observed outcomes",
                         "detail": ", ".join(f"{g.group} ({_n(g.reference_count)} people)" for g in zero) + " contributed no outcomes."})
    elif ms.coverage_disparity and ms.coverage_disparity > 0.05 and ms.groups:
        low = min((g for g in ms.groups if g.coverage is not None), key=lambda g: g.coverage)
        problems.append({"id": "uneven_coverage", "severity": "major", "title": "Coverage differs between groups",
                         "detail": f"Coverage ranges down to {_pct(low.coverage)} in '{low.group}'."})
    if ms.invalid_outcomes or ms.duplicate_ids:
        problems.append({"id": "data_quality", "severity": "minor", "title": "Invalid or duplicate records",
                         "detail": f"{_n(ms.invalid_outcomes)} invalid outcome(s) treated as unknown; {_n(ms.duplicate_ids)} duplicate identifier(s)."})
    if th and cx.available and cx.status == "contingent":
        problems.append({"id": "threshold_not_established", "severity": "critical", "title": "The decision threshold is not established",
                         "detail": "Whether it is met depends on outcomes nobody has observed."})
    if binary and not b.available:
        problems.append({"id": "population_unknown", "severity": "critical", "title": "The population size is unknown",
                         "detail": b.reason or "No reference population was supplied."})

    # ---- corrected statement -------------------------------------------------------------------
    parts: list[str] = []
    if binary and have_obs:
        obs = F.rate(v.observed_value, "Statistical verification: observed rate (pandas and DuckDB)")
        num = F.count(v.numerator, "Statistical verification: numerator")
        den = F.count(v.denominator, "Statistical verification: denominator (records with a known outcome)")
        if b.available and b.m == 0:
            parts.append(f"Every outcome is known for {target}: {num} of {den} ({obs}) were recorded as {lab}.")
        else:
            parts.append(f"Among the {den} people with a known outcome, {num} ({obs}) were recorded as {lab}.")
        findings.append({"text": f"{num} of {den} records with a known outcome were recorded as {lab} ({obs}).",
                         "source": "Statistical verification" + (" (pandas and DuckDB agree)" if v.engines_agree else "")})
    if binary and b.available and b.N:
        if b.m:
            cov = F.rate(coverage, "Population analysis: coverage n / N")
            Nn = F.count(b.N, "Population analysis: reference population size N")
            mm = F.count(b.m, "Population analysis: unknown outcomes m = N - n")
            lo = F.rate(b.lower, "Identification bounds: lower = y / N")
            hi = F.rate(b.upper, "Identification bounds: upper = (y + m) / N")
            where = f"of {target}" if _n(b.N) in target else f"of the {Nn} people in {target}"
            if _n(b.N) in target:
                F.count(b.N, "Population analysis: reference population size N")
            parts.append(f"They are {cov} {where}; the outcomes of the other {mm} are unknown. "
                         f"Without assuming anything about those unknown outcomes, the population rate can only be said to lie between {lo} and {hi}.")
            findings.append({"text": f"Outcomes are unknown for {mm} of {Nn} ({FF.rate(1 - coverage, 'Population analysis: share unknown')}).", "source": "Population analysis"})
            findings.append({"text": f"Worst-case identification interval: {lo} to {hi}.", "source": "Identification bounds (exact rational arithmetic)"})
            if b.assumption_restricted and b.restricted_lower is not None and b.restricted_upper is not None:
                rl = FF.rate(b.restricted_lower, "Assumption-restricted bounds (user-confirmed assumption)")
                ru = FF.rate(b.restricted_upper, "Assumption-restricted bounds (user-confirmed assumption)")
                findings.append({"text": f"Under the confirmed assumption about unknown outcomes the interval narrows to {rl} to {ru}.",
                                 "source": "Assumption-restricted bounds (user-confirmed, not evidence)"})
        if th and cx.available:
            t = F.rate(th.value, "Decision threshold (confirmed claim specification)")
            if cx.status == "contingent" and cx.required_positive_missing is not None:
                k = F.count(cx.required_positive_missing, "Minimum counterexample solver: boundary count")
                kr = F.rate(cx.required_rate_among_missing, "Tipping point: boundary count / m")
                mm = F.count(b.m, "Population analysis: unknown outcomes m = N - n")
                lim = "at least" if th.operator.value in (">=", ">") else "at most"
                parts.append(f"The target of {op_w} {t} is therefore not established: it would hold only if {lim} {k} of the {mm} unknown outcomes ({kr}) turned out {lab}.")
                findings.append({"text": f"The decision flips at {k} of {mm} unknown outcomes being {lab} ({kr}).", "source": "Minimum counterexample solver (Z3) and closed form agree"})
            elif cx.status == "guaranteed" or (cx.status == "no_missing" and res.population_status.value == "population_claim_established"):
                parts.append(f"The target of {op_w} {t} holds whatever the unknown outcomes are." if b.m else f"The target of {op_w} {t} is met.")
            elif cx.status == "impossible" or (cx.status == "no_missing" and res.population_status.value == "population_claim_contradicted"):
                if b.m:
                    up = th.operator.value in (">=", ">")
                    ext = F.rate(b.upper if up else b.lower, "Identification bounds: the most favourable extreme")
                    parts.append(f"The target of {op_w} {t} cannot be met: even if every unknown outcome were {'' if up else 'not '}{lab}, "
                                 f"the rate would be {'at most' if up else 'at least'} {ext}.")
                else:
                    parts.append(f"The target of {op_w} {t} is not met.")
    if binary and not b.available and have_obs:
        parts.append(f"The size of {target} is not stated, so this describes only those records and cannot establish a conclusion about {target}.")
    if not parts:
        parts.append(res.qualified_conclusion)
    statement = " ".join(parts)

    # ---- remaining uncertainty and the evidence that would reduce it ---------------------------------
    if binary and b.available and b.m:
        remaining = (f"The population rate is identified only within {_pct(b.lower)} to {_pct(b.upper)} "
                     f"(a width of {(b.upper - b.lower) * 100:.1f} percentage points) because {_n(b.m)} outcomes are unknown.")
    elif binary and b.available:
        remaining = "None from missing outcomes: every outcome in the population is known."
    else:
        remaining = "The population size is unknown, so no population-level range can be computed."
    additional = list(res.evidence_questions[:4])
    collection: dict = {}
    if binary and b.available and b.m and th:
        t_frac = to_fraction(th.value)
        for side in ("met", "not_met"):
            collection[side] = _min_collection(b.N, b.y, b.m, th.operator.value, t_frac, side)
        if collection["met"] is not None and res.population_status.value != "population_claim_established":
            additional.insert(0, f"At least {_n(collection['met'])} more outcomes must be collected before the target could be established as met, "
                                 f"and only if every one of them is {lab}.")
        if collection["not_met"] is not None and res.population_status.value != "population_claim_contradicted":
            additional.insert(1 if collection.get("met") is not None else 0,
                              f"At least {_n(collection['not_met'])} more outcomes must be collected before it could be established as not met.")

    agree = {True: "pandas and DuckDB agree", False: "pandas and DuckDB disagree"}.get(v.engines_agree, "engine agreement not checked")
    source = {"dataset": "reference dataset (one row per member)", "manual": "population size entered by the user"}.get(ms.reference_source, ms.reference_source)
    for kind, detail in (("Verification", f"{v.status.value.replace('_', ' ')}; {agree}"),
                         ("Population source", source),
                         ("Bounds method", b.method),
                         ("Counterexample", f"{cx.status} · solver {cx.solver}"),
                         ("Engine", f"MissingWorld {res.engine_version} · input {res.input_hash[:12]}")):
        evidence.append({"label": kind, "detail": detail})

    validation = validate_numbers(statement, F.items)
    return {
        "original_claim": c.text, "verdict": res.verdict.value, "problems": problems, "findings": findings,
        "corrected_statement": statement, "numbers": F.items, "validation": validation,
        "supporting_evidence": evidence, "remaining_uncertainty": remaining, "additional_evidence": additional,
        "collection_needed": collection, "statement_fingerprint": sha256(canonical({"statement": statement, "numbers": F.items})),
        "engine_version": res.engine_version, "input_hash": res.input_hash,
        "method": "Template assembled from deterministic engine outputs; every number re-validated against those outputs.",
    }


REWORD_SYSTEM = """You edit wording only. Rewrite the statement so a non-specialist reader understands it, in at most three sentences.
Rules: keep every number exactly as written (same digits and % signs); do not add any number, estimate, range or statistic; keep the meaning,
including every qualification and the verdict; do not add causes or recommendations. Return JSON {"statement": "..."}."""
REWORD_SCHEMA = {"type": "OBJECT", "properties": {"statement": {"type": "STRING"}}, "required": ["statement"]}


def reword_with_ai(provider, repair: dict, model: Optional[str] = None) -> dict:
    resp = provider.generate_json(REWORD_SYSTEM, "STATEMENT:\n" + repair["corrected_statement"], REWORD_SCHEMA, model)
    text = str((resp.data or {}).get("statement", "")).strip()[:1500]
    val = validate_numbers(text, repair["numbers"])
    # the rewording must keep every engine number that the original statement used
    kept = {n["text"] for n in validate_numbers(repair["corrected_statement"], repair["numbers"])["numbers"]}
    present = {n["text"] for n in val["numbers"]}
    dropped = sorted(kept - present)
    accepted = bool(text) and val["all_numbers_grounded"] and not dropped
    return {"accepted": accepted, "statement": text, "validation": val, "dropped_numbers": dropped,
            "provider": provider.name, "model": resp.model, "usage": resp.usage, "latency_ms": round(resp.latency_ms, 1),
            "reason": None if accepted else ("Introduced numbers not produced by the engine: " + ", ".join(val["ungrounded"]) if val["ungrounded"]
                                             else "Dropped engine numbers: " + ", ".join(dropped) if dropped else "Empty response.")}
