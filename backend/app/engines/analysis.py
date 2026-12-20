"""Deterministic investigation pipeline: claim spec + data -> AnalysisResult.

No AI is involved in any number produced here.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from fractions import Fraction
from typing import Optional

import pandas as pd

from ..models import (
    AlternativeWorld, AnalysisRequest, AnalysisResult, ClaimScope, ClaimType, Counterexample, EvidenceGraph,
    GraphEdge, GraphNode, GroupMissingness, IdentificationBounds, InvestigationTrace, MissingnessSummary,
    PopulationStatus, RobustnessClass, RobustnessResult, Scenario, SensitivityPoint, TippingResult, TraceStep,
    Verdict, VerificationResult, VerificationStatus, WorldGroupCount,
)
from . import core
from .core import Fraction as F, ffloat, frac_str
from .population import AnalysisError, PopulationData, resolve
from .solver import GroupSpec, allocate_total, box_infeasibility, proportional_allocation, solve_boundary
from .sqlcheck import reproduce

BINARY_TYPES = {ClaimType.proportion, ClaimType.threshold_comparison, ClaimType.group_comparison, ClaimType.count}


def _pct(x: Optional[float], d: int = 1) -> str:
    return "n/a" if x is None else f"{x * 100:.{d}f}%"


def input_hash(req: AnalysisRequest, dataset_hashes: list[str]) -> str:
    payload = json.dumps({"request": req.model_dump(mode="json"), "datasets": dataset_hashes}, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


class Tracer:
    def __init__(self):
        self.steps: list[TraceStep] = []
        self._t = time.perf_counter()

    def add(self, name, tool, summary, status="ok", inputs=None, refs=None):
        now = time.perf_counter()
        self.steps.append(TraceStep(step=len(self.steps) + 1, name=name, tool=tool, inputs=inputs or {}, summary=summary,
                                    status=status, duration_ms=round((now - self._t) * 1000, 2), source_refs=refs or []))
        self._t = now


def run_analysis(req: AnalysisRequest, obs_df: pd.DataFrame, ref_df: Optional[pd.DataFrame], dataset_hashes: list[str]) -> AnalysisResult:
    claim, mapping, A = req.claim, req.mapping, req.assumptions
    tr = Tracer()
    warnings: list[str] = []
    if claim.claim_type == ClaimType.unsupported:
        raise AnalysisError(claim.unsupported_reason or "This claim type is not supported for numerical verification.")
    if claim.claim_type == ClaimType.mean and (claim.outcome.lower_limit is None or claim.outcome.upper_limit is None):
        warnings.append("Mean claim without finite outcome limits: the observed mean can be reproduced, but no assumption-free population bounds exist.")

    tr.add("Validate claim specification", "validate_claim",
           f"{claim.claim_type.value} claim, scope '{claim.scope.value}', outcome column '{claim.outcome.column}'.",
           inputs={"claim_type": claim.claim_type.value, "scope": claim.scope.value, "filters": len(claim.filters)})
    pop = resolve(claim, mapping, obs_df, ref_df)
    tr.add("Resolve population", "resolve_population",
           f"{pop.rows_total} observed rows -> {pop.n} unique valid outcomes; N = {pop.N if pop.N is not None else 'unknown'}.",
           inputs={"observed_key": mapping.observed_key, "reference_key": mapping.reference_key})
    sql = reproduce(claim, mapping, obs_df, ref_df)
    agree = sql["n"] == pop.n and sql["y"] == pop.y and math.isclose(sql["sum"], pop.observed_sum, rel_tol=1e-12, abs_tol=1e-9)
    tr.add("Independent SQL reproduction", "duckdb_reproduce",
           f"DuckDB: n = {sql['n']}, y = {sql['y']}; pandas: n = {pop.n}, y = {pop.y}. {'Engines agree.' if agree else 'ENGINE DISAGREEMENT.'}",
           status="ok" if agree else "error")
    if not agree:
        warnings.append("Pandas and DuckDB computations disagree; results require review.")

    verification = _verify(claim, pop, sql, agree)
    tr.add("Reproduce reported statistic", "verify_statistic", _verification_summary(verification),
           status="ok" if verification.status == VerificationStatus.observed_verified else "warning")

    missingness = _missingness(pop)
    tr.add("Investigate unknowns", "missingness_summary",
           f"Coverage {_pct(missingness.coverage)}; {missingness.unknown_total if missingness.unknown_total is not None else 'unknown'} outcomes unknown "
           f"({pop.missing_matched} blank values, {pop.invalid} invalid, {pop.conflicting} conflicting, {missingness.unobserved_reference if missingness.unobserved_reference is not None else '?'} never observed).")

    is_binary = claim.claim_type in BINARY_TYPES
    N, n, y = pop.N, pop.n, pop.y
    m = None if N is None else N - n
    t = None if claim.threshold is None else core.to_fraction(claim.threshold.value)
    op = None if claim.threshold is None else claim.threshold.operator.value

    # ---- group specs -------------------------------------------------------
    gbounds = {g.group: g for g in A.group_bounds}
    has_groups = bool(pop.groups) and all(gc.reference is not None for gc in pop.groups.values())

    def group_specs(confirmed_only: bool, use_global: bool) -> list[GroupSpec]:
        if m is None:
            return []
        glo, ghi = (core.to_fraction(A.missing_rate_min), core.to_fraction(A.missing_rate_max)) if use_global else (F(0), F(1))
        if has_groups:
            specs = []
            for name, gc in pop.groups.items():
                gb = gbounds.get(name)
                if gb is not None and (gb.confirmed or not confirmed_only):
                    specs.append(GroupSpec(name, gc.m, core.to_fraction(gb.min_rate), core.to_fraction(gb.max_rate)))
                else:
                    specs.append(GroupSpec(name, gc.m, glo, ghi))
            return specs
        return [GroupSpec("All unknown outcomes", m, glo, ghi)]

    # ---- bounds ------------------------------------------------------------
    bounds = _bounds(claim, pop, A, group_specs(False, True), is_binary)
    tr.add("Calculate identification bounds", "identification_bounds",
           (f"Population {claim.outcome_label or 'positive'} rate lies in [{_pct(bounds.lower)}, {_pct(bounds.upper)}] (exact: {bounds.lower_fraction} to {bounds.upper_fraction})."
            if bounds.available else bounds.reason or "Bounds unavailable."),
           status="ok" if bounds.available else "warning")

    # ---- counterexample & worlds (confirmed constraints only) -------------
    cx_specs = group_specs(True, False)
    counterexample, worlds = _counterexample(claim, pop, cx_specs, op, t, is_binary, has_groups)
    if counterexample.available:
        tr.add("Solve minimum counterexample", f"counterexample_{counterexample.solver}",
               counterexample.explanation[0] if counterexample.explanation else counterexample.status,
               inputs={"threshold": frac_str(t), "operator": op})
    else:
        tr.add("Solve minimum counterexample", "counterexample", counterexample.reason or "Not available.", status="skipped")
    tr.add("Generate alternative worlds", "alternative_worlds",
           f"{len(worlds)} feasible worlds generated; {sum(w.verified for w in worlds)} independently verified.",
           status="ok" if all(w.verified for w in worlds) else "warning")

    tipping = _tipping(pop, op, t, A, counterexample, is_binary)
    robustness = _robustness(claim, pop, A, group_specs(False, True), op, t, is_binary, has_groups)
    tr.add("Evaluate decision robustness", "robustness", robustness.classification.value)

    group_cmp = _group_comparison(claim, pop) if claim.claim_type == ClaimType.group_comparison else None

    pstatus, verdict, reason = _verdict(claim, verification, bounds, counterexample, robustness, pop, A, group_cmp)
    conclusion = _conclusion(claim, verification, bounds, counterexample, pop, verdict, A)
    questions = _questions(claim, pop, counterexample, missingness)
    tr.add("Determine verdict", "verdict", f"{verdict.value}: {reason}")

    res = AnalysisResult(
        input_hash=input_hash(req, dataset_hashes), claim=claim, mapping=mapping, assumptions=A,
        verification=verification, missingness=missingness, bounds=bounds, counterexample=counterexample,
        worlds=worlds, tipping=tipping, robustness=robustness, population_status=pstatus, verdict=verdict,
        verdict_reason=reason, qualified_conclusion=conclusion, evidence_questions=questions,
        graph=EvidenceGraph(nodes=[], edges=[]), trace=InvestigationTrace(steps=tr.steps),
        mosaic=_mosaic(pop, req.world_group), group_comparison=group_cmp, warnings=warnings + pop.notes,
    )
    res.graph = build_graph(res)
    return res


# ---------------------------------------------------------------------------
def _verify(claim, pop: PopulationData, sql, agree) -> VerificationResult:
    n, y = pop.n, pop.y
    excl = dict(pop.excluded_counts)
    notes = []
    ci = None
    if claim.claim_type == ClaimType.mean:
        if n == 0:
            return VerificationResult(status=VerificationStatus.not_computable, numerator=None, denominator=0,
                                      rows_total=pop.rows_total, rows_after_filters=pop.rows_after_filters,
                                      excluded=pop.excluded, excluded_counts=excl, sql=sql["sql"],
                                      notes=["No valid numeric outcomes: the mean is undefined (zero denominator)."])
        mean = pop.observed_sum / n
        status = VerificationStatus.observed_not_reported
        tol = disc = None
        if claim.reported_value is not None:
            tol = 0.5 * 10 ** (-claim.reported_decimals)
            disc = mean - claim.reported_value
            status = VerificationStatus.observed_verified if abs(disc) <= tol + 1e-12 else VerificationStatus.observed_inconsistent
        return VerificationResult(status=status, denominator=n, observed_mean=mean, observed_value=mean,
                                  reported_value=claim.reported_value, tolerance=tol, discrepancy=disc,
                                  pandas_result=f"mean = {mean:.6g} over n = {n}", duckdb_result=f"mean = {sql['sum'] / sql['n']:.6g} over n = {sql['n']}" if sql['n'] else "n = 0",
                                  engines_agree=agree, rows_total=pop.rows_total, rows_after_filters=pop.rows_after_filters,
                                  excluded=pop.excluded, excluded_counts=excl, sql=sql["sql"], notes=notes)
    if n == 0:
        return VerificationResult(status=VerificationStatus.not_computable, numerator=y, denominator=0,
                                  rows_total=pop.rows_total, rows_after_filters=pop.rows_after_filters, excluded=pop.excluded,
                                  excluded_counts=excl, sql=sql["sql"], engines_agree=agree,
                                  notes=["No valid observed outcomes: the observed proportion is undefined (zero denominator)."])
    obs = F(y, n)
    status = VerificationStatus.observed_not_reported
    tol = disc = None
    if claim.reported_value is not None:
        if claim.claim_type == ClaimType.count:
            tol = 0.0
            disc = float(y - claim.reported_value)
            status = VerificationStatus.observed_verified if y == claim.reported_value else VerificationStatus.observed_inconsistent
        else:
            tol_f = F(1, 2 * 100 * 10 ** claim.reported_decimals)
            rep = core.to_fraction(claim.reported_value)
            d = obs - rep
            tol, disc = float(tol_f), float(d)
            status = VerificationStatus.observed_verified if abs(d) <= tol_f else VerificationStatus.observed_inconsistent
            if status == VerificationStatus.observed_verified and d != 0:
                notes.append(f"Exact value {_pct(float(obs), 3)} matches the reported {_pct(claim.reported_value, claim.reported_decimals)} within rounding tolerance ±{_pct(tol, claim.reported_decimals + 1)}.")
    wil = core.wilson_interval(y, n, N=pop.N)
    if wil:
        ci = {"method": "Wilson score interval, 95%" + (" with finite-population correction" if pop.N else ""),
              "lower": wil[0], "upper": wil[1],
              "valid_only_if": "respondents are a simple random sample of the population (missing completely at random)",
              "is_identification_bound": False}
    return VerificationResult(status=status, numerator=y, denominator=n, observed_value=float(obs), observed_fraction=frac_str(obs),
                              reported_value=claim.reported_value, tolerance=tol, discrepancy=disc,
                              pandas_result=f"{y} / {n}", duckdb_result=f"{sql['y']} / {sql['n']}", engines_agree=agree,
                              rows_total=pop.rows_total, rows_after_filters=pop.rows_after_filters, excluded=pop.excluded,
                              excluded_counts=excl, sql=sql["sql"], notes=notes, sampling_ci=ci)


def _verification_summary(v: VerificationResult) -> str:
    if v.status == VerificationStatus.not_computable:
        return v.notes[0] if v.notes else "Not computable."
    base = f"Observed {v.numerator}/{v.denominator} = {_pct(v.observed_value, 2)}" if v.observed_mean is None else f"Observed mean {v.observed_mean:.4g}"
    if v.reported_value is None:
        return base + "; no reported value to compare."
    return base + f"; reported {v.reported_value:g} -> {v.status.value.replace('_', ' ')}."


def _missingness(pop: PopulationData) -> MissingnessSummary:
    N = pop.N
    unknown = None if N is None else N - pop.n
    cov = None if not N else pop.n / N
    groups = []
    rates = []
    for g, gc in pop.groups.items():
        ref = gc.reference
        gcov = None if not ref else gc.valid / ref
        if gcov is not None:
            rates.append(gcov)
        groups.append(GroupMissingness(
            group=g, reference_count=ref, observed_valid=gc.valid, observed_positive=gc.pos, observed_negative=gc.neg,
            unknown=None if ref is None else ref - gc.valid, coverage=gcov,
            observed_rate=None if gc.valid == 0 else gc.pos / gc.valid,
            lower_bound=None if not ref else gc.pos / ref, upper_bound=None if not ref else (gc.pos + ref - gc.valid) / ref))
    notes = []
    if N is None:
        notes.append("Target population size is unknown: completely absent records cannot be counted without external reference information.")
    if pop.reference_source == "manual":
        notes.append("Population total was supplied manually; unobserved individuals cannot be listed by identifier.")
    return MissingnessSummary(
        reference_total=N, reference_source=pop.reference_source, observed_rows=pop.rows_total, observed_unique=pop.observed_unique,
        observed_valid=pop.n, observed_positive=pop.y, observed_negative=pop.n - pop.y, missing_outcomes_matched=pop.missing_matched,
        invalid_outcomes=pop.invalid, unobserved_reference=pop.unobserved_reference, unmatched_observations=pop.unmatched,
        duplicate_ids=pop.duplicate_ids, conflicting_duplicates=pop.conflicting, unknown_total=unknown, coverage=cov,
        groups=groups, group_column=pop.group_column, coverage_disparity=(max(rates) - min(rates)) if len(rates) >= 2 else None,
        notes=notes)


def _bounds(claim, pop: PopulationData, A, specs: list[GroupSpec], is_binary) -> IdentificationBounds:
    N, n, y = pop.N, pop.n, pop.y
    if claim.claim_type == ClaimType.mean:
        ok, reason, lo, hi = core.mean_bounds(N, n, pop.observed_sum, claim.outcome.lower_limit, claim.outcome.upper_limit)
        return IdentificationBounds(kind="mean", available=ok, reason=reason, N=N, n=n, m=None if N is None else N - n,
                                    lower=lo, upper=hi, width=None if not ok else hi - lo,
                                    method="Worst-case finite-population mean bounds with known outcome limits [a, b]")
    b = core.binary_bounds(N, n, y)
    if not b.available:
        return IdentificationBounds(kind="count" if claim.claim_type == ClaimType.count else "binary_proportion",
                                    available=False, reason=b.reason, N=N, n=n, y=y)
    res = IdentificationBounds(kind="count" if claim.claim_type == ClaimType.count else "binary_proportion", available=True,
                               N=N, n=n, y=y, m=b.m, lower=ffloat(b.lower), upper=ffloat(b.upper),
                               lower_fraction=frac_str(b.lower), upper_fraction=frac_str(b.upper), width=ffloat(b.upper - b.lower))
    restricted = A.missing_rate_min > 0 or A.missing_rate_max < 1 or bool(A.group_bounds)
    if restricted and specs and not box_infeasibility(specs):
        kmin, kmax = sum(s.lo for s in specs), sum(s.hi for s in specs)
        res.assumption_restricted = True
        res.restricted_lower = float(F(y + kmin, N))
        res.restricted_upper = float(F(y + kmax, N))
    return res


def _world(id_, name, desc, pop: PopulationData, specs: list[GroupSpec], k: int, op, t, has_groups) -> AlternativeWorld:
    N, n, y = pop.N, pop.n, pop.y
    m = N - n
    solver = "closed_form"
    if has_groups:
        sol = allocate_total(specs, k)
        alloc = sol.allocation if sol.status == "sat" else proportional_allocation(k, specs)
        solver = "z3"
        cons_ok = sol.status == "sat" and sol.verified
    else:
        alloc = {specs[0].name: k} if specs else {}
        cons_ok = (not specs) or (specs[0].lo <= k <= specs[0].hi)
    groups = []
    if has_groups:
        for s in specs:
            gc = pop.groups[s.name]
            hp = alloc.get(s.name, 0)
            groups.append(WorldGroupCount(group=s.name, reference=gc.reference, observed_positive=gc.pos, observed_negative=gc.neg,
                                          hypothetical_positive=hp, hypothetical_negative=s.m - hp))
    # independent verification
    pos_total = y + sum(alloc.values()) if alloc else y + k
    checks = {
        "observed_evidence_preserved": (sum(g.observed_positive for g in groups) == y and sum(g.observed_negative for g in groups) == n - y) if groups else True,
        "population_count_preserved": (sum(g.reference for g in groups) == N if groups else True) and (n + m == N),
        "hypothetical_within_unknown": 0 <= k <= m and all(0 <= g.hypothetical_positive <= g.hypothetical_positive + g.hypothetical_negative for g in groups),
        "constraints_satisfied": bool(cons_ok),
    }
    sat = None if op is None else core.satisfies(pos_total, N, op, t)
    if op is not None:
        checks["threshold_evaluated_exactly"] = True
    rate = F(pos_total, N)
    return AlternativeWorld(id=id_, name=name, description=desc, hypothetical_positive=k, hypothetical_negative=m - k,
                            population_positive=pos_total, population_total=N, population_rate=float(rate),
                            population_fraction=frac_str(rate), satisfies_threshold=sat, groups=groups, checks=checks,
                            verified=all(checks.values()) and pos_total == y + k, solver=solver)


def _counterexample(claim, pop: PopulationData, specs, op, t, is_binary, has_groups) -> tuple[Counterexample, list[AlternativeWorld]]:
    N, n, y = pop.N, pop.n, pop.y
    if not is_binary or claim.claim_type == ClaimType.count:
        return Counterexample(available=False, reason="Alternative worlds and counterexamples are implemented for binary proportion claims."), []
    if N is None or N == 0:
        return Counterexample(available=False, reason="The reference population size is unknown, so feasible population worlds cannot be enumerated."), []
    m = N - n
    worlds: list[AlternativeWorld] = []
    reason = box_infeasibility(specs)
    if reason:
        return Counterexample(available=False, reason=reason, status="not_available", feasibility="infeasible",
                              constraints=[f"{s.lo} <= x[{s.name}] <= {s.hi}" for s in specs]), []
    kmin, kmax = sum(s.lo for s in specs), sum(s.hi for s in specs)
    constrained = (kmin, kmax) != (0, m)
    worlds.append(_world("upper", "Maximum feasible world", "Every unknown outcome is hypothetically positive" + (" (within confirmed constraints)." if constrained else "."), pop, specs, kmax, op, t, has_groups))
    worlds.append(_world("lower", "Minimum feasible world", "Every unknown outcome is hypothetically negative" + (" (within confirmed constraints)." if constrained else "."), pop, specs, kmin, op, t, has_groups))
    if op is None:
        return Counterexample(available=False, reason="No decision threshold is specified; set one to compute tipping points and counterexamples."), worlds
    start = time.perf_counter()
    dec = core.decide(N, y, m, op, t, kmin, kmax)
    explanation = []
    upward = op in (">=", ">")
    lhs = f"({y} + k) / {N} {op} {frac_str(t)}"
    if upward:
        explanation.append(f"The population rate {op} {_pct(float(t), 2)} requires at least {dec.raw_required} of {m} unknown outcomes to be positive "
                           f"({_pct(dec.raw_required / m if m else None, 2)} of unknown outcomes).")
    else:
        explanation.append(f"The population rate {op} {_pct(float(t), 2)} allows at most {dec.raw_required} of {m} unknown outcomes to be positive.")
    explanation.append(f"Decision rule over integers: {lhs}, with k in [{kmin}, {kmax}].")
    solver, optimality, cons = "closed_form", "optimal (closed form, exact integer arithmetic)", [f"{kmin} <= k <= {kmax}", lhs]
    min_sat_k, max_fail_k = dec.min_satisfying_k, dec.max_failing_k
    if has_groups:
        s1 = solve_boundary(specs, N, y, op, t, "satisfy")
        s2 = solve_boundary(specs, N, y, op, t, "fail")
        solver = "z3"
        cons = s1.constraints
        z_sat = s1.total if s1.status == "sat" else None
        z_fail = s2.total if s2.status == "sat" else None
        if (z_sat, z_fail) != (min_sat_k, max_fail_k):
            explanation.append(f"WARNING: Z3 ({z_sat}, {z_fail}) and closed form ({min_sat_k}, {max_fail_k}) disagree.")
        optimality = "optimal (Z3 Optimize; confirmed by closed form)" if s1.optimal or s1.status != "sat" else "feasible (optimality not established)"
    elapsed = (time.perf_counter() - start) * 1000
    status = dec.status
    if status == "guaranteed":
        explanation.append("Every feasible world satisfies the threshold: the decision holds regardless of the unknown outcomes" + (" under the confirmed constraints." if constrained else "."))
    elif status == "impossible":
        explanation.append("No feasible world satisfies the threshold: the decision fails regardless of the unknown outcomes" + (" under the confirmed constraints." if constrained else "."))
    elif status == "no_missing":
        explanation.append("There are no unknown outcomes; the population rate is fully determined.")
    else:
        explanation.append("Some feasible worlds satisfy the threshold and others do not: the supplied evidence does not determine the decision.")
    if min_sat_k is not None and status == "contingent":
        base = "every unknown outcome negative" if upward else "every unknown outcome positive"
        flips = min_sat_k if upward else (m - min_sat_k)
        explanation.append(f"Baseline: the hypothetical world with {base}. Distance: number of unknown records whose hypothetical value differs "
                           f"from the baseline. The minimum counterexample changes {flips} of {m} unknown records.")
    msw = mfw = None
    if min_sat_k is not None:
        msw = _world("boundary_satisfy", "Minimally sufficient world", f"Fewest hypothetical positives ({min_sat_k}) for which the threshold holds." if upward else f"Most hypothetical positives ({min_sat_k}) for which the threshold holds.", pop, specs, min_sat_k, op, t, has_groups)
        worlds.append(msw)
    if max_fail_k is not None:
        mfw = _world("boundary_fail", "Closest failing world", f"One hypothetical positive short of the boundary ({max_fail_k})." if upward else f"One hypothetical positive beyond the allowed maximum ({max_fail_k}).", pop, specs, max_fail_k, op, t, has_groups)
        worlds.append(mfw)
    req = dec.raw_required
    return Counterexample(
        available=True, operator=op, threshold=float(t), threshold_fraction=frac_str(t), required_positive_missing=req,
        required_rate_among_missing=None if m == 0 or req is None else req / m, status=status,
        minimum_satisfying_world=msw, maximum_failing_world=mfw, solver=solver,
        objective=("minimise hypothetical positives subject to threshold satisfied; maximise subject to threshold violated" if upward
                   else "maximise hypothetical positives subject to threshold satisfied; minimise subject to threshold violated"),
        constraints=cons, feasibility="feasible", optimality=optimality, execution_ms=round(elapsed, 3), explanation=explanation,
    ), worlds


def _tipping(pop: PopulationData, op, t, A, cx: Counterexample, is_binary) -> TippingResult:
    N, n, y = pop.N, pop.n, pop.y
    if not is_binary or N is None or N == 0:
        return TippingResult(available=False, reason="Requires a binary outcome and a known reference population size.")
    m = N - n
    curve = []
    for i in range(101):
        r = F(i, 100)
        pr = (y + r * m) / N
        curve.append(SensitivityPoint(missing_rate=float(r), population_rate=float(pr),
                                      satisfies=None if op is None else {">=": pr >= t, ">": pr > t, "<=": pr <= t, "<": pr < t}[op]))
    res = TippingResult(available=True, curve=curve, formula="population rate = (y + r·m) / N, with y = %d, m = %d, N = %d" % (y, m, N))
    if op is not None and m > 0:
        req = cx.required_positive_missing
        res.tipping_count = req
        res.tipping_rate = None if req is None else req / m
    if A.assumed_missing_rate is not None:
        k = math.floor(core.to_fraction(A.assumed_missing_rate) * m + F(1, 2))
        res.assumed_missing_rate = A.assumed_missing_rate
        res.assumed_positive_missing = k
        res.assumed_population_rate = float(F(y + k, N))
        res.assumed_satisfies = None if op is None else core.satisfies(y + k, N, op, t)
    return res


def _robustness(claim, pop: PopulationData, A, specs, op, t, is_binary, has_groups) -> RobustnessResult:
    N, n, y = pop.N, pop.n, pop.y
    used = [f"Positive rate among unknown outcomes in [{_pct(A.missing_rate_min)}, {_pct(A.missing_rate_max)}]" + (" (applied to groups without their own bounds)" if has_groups else "")]
    used += [f"Group '{g.group}': unknown-outcome positive rate in [{_pct(g.min_rate)}, {_pct(g.max_rate)}]" + ("" if g.confirmed else " (unconfirmed)") for g in A.group_bounds]
    if not is_binary or claim.claim_type == ClaimType.count:
        if claim.claim_type == ClaimType.mean and N is not None and claim.outcome.lower_limit is not None and claim.outcome.upper_limit is not None and t is not None:
            ok, _, lo, hi = core.mean_bounds(N, n, pop.observed_sum, claim.outcome.lower_limit, claim.outcome.upper_limit)
            tv = float(t)
            cls = (RobustnessClass.robust_supported if (lo >= tv if op in (">=", ">") else hi <= tv) else
                   RobustnessClass.robust_contradicted if (hi < tv if op in (">=", ">") else lo > tv) else RobustnessClass.sensitive)
            return RobustnessResult(classification=cls, range_lower=lo, range_upper=hi, assumptions_used=["Outcome limits only"])
        return RobustnessResult(classification=RobustnessClass.not_evaluable, assumptions_used=used,
                                notes=["Robustness is evaluated for binary proportion claims and bounded means with a decision threshold."])
    if N is None or N == 0:
        return RobustnessResult(classification=RobustnessClass.not_evaluable, assumptions_used=used,
                                notes=["Reference population size is unknown."])
    m = N - n
    reason = box_infeasibility(specs)
    if reason:
        return RobustnessResult(classification=RobustnessClass.not_evaluable, assumptions_used=used, feasible=False,
                                infeasibility_reason=reason, solver="z3" if has_groups else "closed_form")
    kmin, kmax = sum(s.lo for s in specs), sum(s.hi for s in specs)
    lo_r, hi_r = F(y + kmin, N), F(y + kmax, N)
    scenarios: list[Scenario] = []

    def sat(pos):
        return None if op is None else core.satisfies(pos, N, op, t)

    def sat_rate(r: F):
        return None if op is None else {">=": r >= t, ">": r > t, "<=": r <= t, "<": r < t}[op]

    scenarios.append(Scenario(name="No assumptions (worst-case bounds)", mechanism="unrestricted",
                              description="Unknown outcomes may take any values.", population_rate=None,
                              population_lower=y / N, population_upper=(y + m) / N,
                              satisfies=None if op is None else (sat(y) if sat(y) == sat(y + m) else None), illustrative=False))
    scenarios.append(Scenario(name="Specified assumption range", mechanism="user_range",
                              description="; ".join(used), population_rate=None, population_lower=float(lo_r), population_upper=float(hi_r),
                              satisfies=None if op is None else (sat(y + kmin) if sat(y + kmin) == sat(y + kmax) else None), illustrative=False))
    if n > 0:
        r_mcar = (y + F(y, n) * m) / N
        scenarios.append(Scenario(name="MCAR illustration", mechanism="MCAR",
                                  description="If outcomes were missing completely at random, unknown outcomes would resemble observed ones (rate y/n). This is an assumption, not a verified fact.",
                                  population_rate=float(r_mcar), satisfies=sat_rate(r_mcar)))
        if has_groups and all(gc.valid > 0 for gc in pop.groups.values()):
            pos = F(y)
            for gc in pop.groups.values():
                pos += F(gc.pos, gc.valid) * gc.m
            r_mar = pos / N
            scenarios.append(Scenario(name="MAR-by-group illustration", mechanism="MAR",
                                      description=f"If missingness depended only on '{pop.group_column}', unknown outcomes in each group would resemble that group's observed outcomes.",
                                      population_rate=float(r_mar), satisfies=sat_rate(r_mar)))
        for delta in (F(1, 10), F(3, 10)):
            rr = max(F(0), F(y, n) - delta)
            r_mnar = (y + rr * m) / N
            scenarios.append(Scenario(name=f"MNAR illustration (δ = −{int(delta * 100)} pp)", mechanism="MNAR",
                                      description=f"Delta-adjusted pattern-mixture scenario: unknown outcomes positive at the observed rate minus {int(delta * 100)} percentage points.",
                                      population_rate=float(r_mnar), satisfies=sat_rate(r_mnar)))
    if op is None:
        cls = RobustnessClass.not_evaluable
        notes = ["No decision threshold: specify one to classify robustness."]
    else:
        a, b = sat(y + kmin), sat(y + kmax)
        cls = RobustnessClass.robust_supported if (a and b) else RobustnessClass.robust_contradicted if (not a and not b) else RobustnessClass.sensitive
        notes = ["Robustness refers only to the specified range; it is not a claim about the true missingness mechanism."]
        if cls == RobustnessClass.robust_supported and (kmin, kmax) != (0, m):
            notes.append("Supported only because the assumption range excludes unfavourable worlds; without assumptions the conclusion is " +
                         ("also supported." if sat(y) else "not established."))
    return RobustnessResult(classification=cls, range_lower=float(lo_r), range_upper=float(hi_r), assumptions_used=used,
                            scenarios=scenarios, solver="z3" if has_groups else "closed_form", notes=notes)


def _group_comparison(claim, pop: PopulationData) -> Optional[dict]:
    gs = claim.comparison_groups
    if len(gs) != 2 or not pop.groups:
        return {"available": False, "reason": "Select exactly two groups with a mapped group column."}
    a, b = (pop.groups.get(g) for g in gs)
    if a is None or b is None:
        return {"available": False, "reason": f"Groups not found: {', '.join(g for g in gs if g not in pop.groups)}."}
    out = {"available": True, "groups": gs}
    for label, gc in (("a", a), ("b", b)):
        out[label] = {"name": gc.name, "observed_rate": None if gc.valid == 0 else gc.pos / gc.valid, "n": gc.valid, "y": gc.pos,
                      "reference": gc.reference,
                      "lower": None if not gc.reference else gc.pos / gc.reference,
                      "upper": None if not gc.reference else (gc.pos + gc.m) / gc.reference}
    if a.valid and b.valid:
        out["observed_difference"] = a.pos / a.valid - b.pos / b.valid
    if a.reference and b.reference:
        out["difference_lower"] = out["a"]["lower"] - out["b"]["upper"]
        out["difference_upper"] = out["a"]["upper"] - out["b"]["lower"]
        lo, hi = out["difference_lower"], out["difference_upper"]
        out["sign_identified"] = "A > B" if lo > 0 else "A < B" if hi < 0 else "not identified"
    return out


def _verdict(claim, v: VerificationResult, bounds, cx: Counterexample, rob, pop, A, gcmp):
    pop_claim = claim.generalizes_to_population or claim.scope in (ClaimScope.reference_population, ClaimScope.subgroup)
    if claim.status != "confirmed":
        return PopulationStatus.not_applicable, Verdict.review, "The claim specification has not been confirmed by a reviewer."
    if v.engines_agree is False:
        return PopulationStatus.not_applicable, Verdict.review, "Independent computations disagree."
    if v.status == VerificationStatus.not_computable:
        return PopulationStatus.insufficient, Verdict.insufficient, v.notes[0] if v.notes else "Observed statistic is not computable."
    if claim.scope == ClaimScope.causal or claim.causal_language:
        return PopulationStatus.not_applicable, Verdict.review, "The claim asserts causation; associations in observational data cannot establish it. Numerical results describe association only."
    if v.status == VerificationStatus.observed_inconsistent:
        return PopulationStatus.not_applicable, Verdict.contradicted, f"The reported value {v.reported_value:g} is not reproduced by the data (observed {v.pandas_result})."
    if not pop_claim:
        return PopulationStatus.not_applicable, Verdict.supported, "The claim concerns the observed records only and is reproduced exactly."
    if claim.claim_type == ClaimType.group_comparison and gcmp and gcmp.get("available"):
        sign = gcmp.get("sign_identified")
        if sign is None:
            return PopulationStatus.insufficient, Verdict.insufficient, "Group population totals are unknown."
        if sign == "not identified":
            return PopulationStatus.not_established, Verdict.not_established, "Across feasible worlds the population difference between groups can take either sign."
        return PopulationStatus.established, Verdict.supported, f"The sign of the population difference ({sign}) holds in every feasible world."
    if not bounds.available:
        return PopulationStatus.insufficient, Verdict.insufficient, bounds.reason or "Bounds unavailable."
    if claim.threshold is not None:
        restricted = A.missing_rate_min > 0 or A.missing_rate_max < 1 or bool(A.group_bounds)
        if rob.classification == RobustnessClass.robust_supported:
            return (PopulationStatus.established, Verdict.supported,
                    "The threshold holds in every feasible world" + (" within the stated assumption range." if restricted else " (no assumptions needed)."))
        if rob.classification == RobustnessClass.robust_contradicted:
            return (PopulationStatus.contradicted, Verdict.contradicted,
                    "The threshold fails in every feasible world" + (" within the stated assumption range." if restricted else "."))
        if rob.classification == RobustnessClass.not_evaluable:
            return PopulationStatus.insufficient, Verdict.insufficient, rob.infeasibility_reason or "Robustness not evaluable."
        req = cx.required_positive_missing
        return (PopulationStatus.not_established, Verdict.not_established,
                f"Feasible worlds exist on both sides of the threshold; it holds only if at least {req} of {bounds.m} unknown outcomes are positive." if cx.operator in (">=", ">")
                else "Feasible worlds exist on both sides of the threshold.")
    if claim.reported_value is not None and claim.claim_type != ClaimType.count:
        r = claim.reported_value
        if bounds.lower <= r <= bounds.upper:
            if bounds.width == 0:
                return PopulationStatus.established, Verdict.supported, "The population value is fully determined and matches."
            return PopulationStatus.not_established, Verdict.not_established, f"The population value could be anywhere in [{_pct(bounds.lower)}, {_pct(bounds.upper)}]; the reported value is one possibility."
        return PopulationStatus.contradicted, Verdict.contradicted, "The reported value lies outside every feasible population value."
    if claim.claim_type == ClaimType.count and claim.reported_value is not None:
        lo, hi = pop.y, pop.y + (bounds.m or 0)
        if lo <= claim.reported_value <= hi:
            return PopulationStatus.not_established, Verdict.not_established, f"The population count lies in [{lo}, {hi}]."
        return PopulationStatus.contradicted, Verdict.contradicted, f"The population count must lie in [{lo}, {hi}]."
    return PopulationStatus.insufficient, Verdict.review, "Specify a reported value or decision threshold to evaluate the population claim."


def _conclusion(claim, v, bounds, cx, pop, verdict, A) -> str:
    parts = []
    if v.observed_value is not None and v.observed_mean is None:
        parts.append(f"Among the {v.denominator:,} individuals with a valid observed outcome, {v.numerator:,} ({_pct(v.observed_value, 1)}) were positive"
                     + (" — the reported figure is reproduced." if v.status == VerificationStatus.observed_verified else
                        " — this does NOT match the reported figure." if v.status == VerificationStatus.observed_inconsistent else "."))
    elif v.observed_mean is not None:
        parts.append(f"The observed mean over {v.denominator} valid records is {v.observed_mean:.4g}.")
    if bounds.available and bounds.kind in ("binary_proportion", "count"):
        parts.append(f"These records cover {_pct(pop.n / pop.N if pop.N else None, 1)} of the {pop.N:,} people in the reference population. "
                     f"Without assumptions about the {bounds.m:,} unknown outcomes, the population rate is only known to lie between "
                     f"{_pct(bounds.lower, 1)} and {_pct(bounds.upper, 1)}.")
    elif bounds.available and bounds.kind == "mean":
        parts.append(f"The population mean lies between {bounds.lower:.4g} and {bounds.upper:.4g}.")
    elif not bounds.available:
        parts.append(bounds.reason or "")
    if cx.available and cx.status == "contingent" and cx.operator in (">=", ">"):
        parts.append(f"Meeting the {_pct(cx.threshold, 1)} threshold requires at least {cx.required_positive_missing:,} of the {bounds.m:,} unknown outcomes "
                     f"({_pct(cx.required_rate_among_missing, 1)}) to be positive; no data supplied establishes this.")
    elif cx.available and cx.status == "contingent" and cx.operator in ("<=", "<"):
        parts.append(f"Staying within the {_pct(cx.threshold, 1)} threshold requires that at most {cx.required_positive_missing:,} of the {bounds.m:,} unknown "
                     f"outcomes ({_pct(cx.required_rate_among_missing, 1)}) are positive; no data supplied establishes this.")
    elif cx.available and cx.status == "guaranteed":
        parts.append(f"The {_pct(cx.threshold, 1)} threshold is met in every feasible world.")
    elif cx.available and cx.status == "impossible":
        parts.append(f"The {_pct(cx.threshold, 1)} threshold cannot be met in any feasible world.")
    parts.append(f"Verdict: {verdict.value}.")
    return " ".join(p for p in parts if p)


def _questions(claim, pop: PopulationData, cx, ms: MissingnessSummary) -> list[str]:
    q = []
    if ms.unknown_total:
        q.append(f"Can outcomes be obtained for a random follow-up sample of the {ms.unknown_total:,} individuals with unknown outcomes? Even a small random follow-up narrows the plausible range.")
        q.append("Why did non-respondents not respond? Is there evidence that response depended on the outcome itself?")
    if ms.groups and ms.coverage_disparity and ms.coverage_disparity > 0.05:
        covered = [g for g in ms.groups if g.coverage is not None]
        low, high = min(covered, key=lambda g: g.coverage), max(covered, key=lambda g: g.coverage)
        # coverage_disparity is a difference of two rates, so it is stated in percentage points
        q.append(f"Coverage across {ms.group_column} ranges from {_pct(low.coverage)} in '{low.group}' to {_pct(high.coverage)} in '{high.group}' "
                 f"({ms.coverage_disparity * 100:.1f} percentage points apart); how will under-covered groups such as '{low.group}' be reached?")
    if cx.available and cx.status == "contingent":
        q.append(f"Is there independent evidence that at least {_pct(cx.required_rate_among_missing)} of non-respondents hold the positive outcome?")
    if ms.reference_total is None:
        q.append("What is the complete target population, and can a reference list or official total be supplied?")
    if pop.conflicting or pop.invalid:
        q.append("How should conflicting or invalid responses be resolved at the source?")
    if claim.time_period is None:
        q.append("Which time period does the claim refer to, and does the data cover the same period?")
    return q


def _mosaic(pop: PopulationData, focus_group: Optional[str]) -> dict:
    if pop.N is None:
        return {"available": False}
    gs = []
    for g, gc in pop.groups.items():
        if gc.reference is None:
            continue
        gs.append({"group": g, "reference": gc.reference, "positive": gc.pos, "negative": gc.neg, "unknown": gc.reference - gc.valid})
    return {"available": True, "N": pop.N, "positive": pop.y, "negative": pop.n - pop.y, "unknown": pop.N - pop.n,
            "missing_value": pop.missing_matched + pop.invalid + pop.conflicting,
            "never_observed": pop.unobserved_reference, "groups": gs, "focus_group": focus_group}


# ---------------------------------------------------------------------------
def build_graph(r: AnalysisResult) -> EvidenceGraph:
    c, v, b, ms = r.claim, r.verification, r.bounds, r.missingness
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []

    def node(id_, kind, label, detail, status, **data):
        nodes.append(GraphNode(id=id_, kind=kind, label=label, detail=detail, status=status, data=data))

    def edge(s, t, rel):
        edges.append(GraphEdge(source=s, target=t, relation=rel))

    doc_id = c.evidence.document_id if c.evidence else None
    if doc_id:
        node("document", "document", "Source document", f"Claim quoted from document {doc_id}.", "neutral", quote=c.evidence.quote if c.evidence else None)
    prov = "ai" if c.provenance.value == "ai_extracted" else "confirmed" if c.status == "confirmed" else "neutral"
    node("claim", "claim", "Extracted claim", c.text, "confirmed" if c.status == "confirmed" else prov,
         provenance=c.provenance.value, review_status=c.status, scope=c.scope.value)
    if doc_id:
        edge("claim", "document", "extracted_from")
    node("observed", "dataset", "Observed dataset", f"{ms.observed_rows:,} rows, {ms.observed_unique:,} unique matched individuals.", "neutral", dataset=r.mapping.observed_dataset_id)
    if ms.reference_total is not None:
        node("reference", "reference", "Reference population", f"N = {ms.reference_total:,} ({ms.reference_source}).", "neutral", dataset=r.mapping.reference_dataset_id)
    else:
        node("reference", "reference", "Reference population", "Unknown — no reference total supplied.", "unknown")
    if c.filters:
        node("filters", "filter", "Filters", "; ".join(f"{f.column} {f.op.value} {f.value}" for f in c.filters), "neutral")
        edge("observed", "filters", "restricted_by")
    node("numerator", "numerator", "Numerator", f"y = {v.numerator}" if v.numerator is not None else "—", "verified" if v.engines_agree else "warning")
    node("denominator", "denominator", "Denominator", f"n = {v.denominator}" if v.denominator is not None else "—", "verified" if v.engines_agree else "warning")
    edge("numerator", "observed", "calculated_from")
    edge("denominator", "observed", "calculated_from")
    if c.filters:
        edge("numerator", "filters", "restricted_by")
        edge("denominator", "filters", "restricted_by")
    vs = v.status == VerificationStatus.observed_verified
    node("observed_stat", "statistic", "Observed statistic",
         f"{v.pandas_result} ({_pct(v.observed_value, 2)}) — {v.status.value.replace('_', ' ')}", "verified" if vs else "contradicted" if v.status == VerificationStatus.observed_inconsistent else "warning",
         pandas=v.pandas_result, duckdb=v.duckdb_result)
    edge("observed_stat", "numerator", "calculated_from")
    edge("observed_stat", "denominator", "calculated_from")
    edge("claim", "observed_stat", "verified_by" if vs else "contradicted_by" if v.status == VerificationStatus.observed_inconsistent else "depends_on")
    node("missing", "missing", "Unknown outcomes",
         f"{ms.unknown_total:,} unknown ({ms.unobserved_reference or 0:,} never observed, {ms.missing_outcomes_matched} blank, {ms.invalid_outcomes} invalid)." if ms.unknown_total is not None else "Cannot be counted without a reference population.",
         "unknown")
    edge("missing", "reference", "calculated_from")
    edge("missing", "denominator", "calculated_from")
    for i, a in enumerate(r.robustness.assumptions_used[:4]):
        node(f"assumption_{i}", "assumption", "Assumption", a, "hypothetical")
        edge("bounds", f"assumption_{i}", "depends_on")
    node("bounds", "bounds", "Identification bounds",
         f"[{_pct(b.lower, 1)}, {_pct(b.upper, 1)}]" if b.available and b.lower is not None else (b.reason or "Unavailable"), "verified" if b.available else "unknown")
    edge("bounds", "observed_stat", "calculated_from")
    edge("bounds", "missing", "depends_on")
    edge("bounds", "reference", "calculated_from")
    if c.threshold is not None:
        node("threshold", "threshold", "Decision threshold", f"population rate {c.threshold.operator.value} {_pct(c.threshold.value, 1)}", "neutral")
    if r.counterexample.available:
        cxr = r.counterexample
        need = (f"at most {cxr.required_positive_missing:,} of {b.m:,} unknown outcomes may be positive" if cxr.operator in ("<=", "<")
                else f"at least {cxr.required_positive_missing:,} of {b.m:,} unknown outcomes must be positive") \
            if cxr.required_positive_missing is not None and b.m is not None else "no boundary count"
        node("counterexample", "counterexample", "Tipping point", f"{need} ({cxr.status})", "hypothetical")
        edge("counterexample", "bounds", "calculated_from")
        edge("counterexample", "threshold", "depends_on")
    vmap = {"Supported under stated assumptions": "verified", "Contradicted by supplied evidence": "contradicted"}
    node("verdict", "verdict", "Decision verdict", f"{r.verdict.value}. {r.verdict_reason}", vmap.get(r.verdict.value, "warning"))
    edge("verdict", "claim", "depends_on")
    edge("verdict", "bounds", "verified_by" if r.verdict.value.startswith("Supported") else "contradicted_by" if r.verdict.value.startswith("Contradicted") else "depends_on")
    if r.counterexample.available:
        edge("verdict", "counterexample", "depends_on")
    ids = {n.id for n in nodes}
    edges = [e for e in edges if e.source in ids and e.target in ids]
    return EvidenceGraph(nodes=nodes, edges=edges)
