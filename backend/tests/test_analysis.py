"""End-to-end deterministic pipeline on small hand-built and demonstration datasets."""
import random

import pandas as pd
import pytest
from hypothesis import given, settings, strategies as st

from app.demos import DEMOS, load_builtins
from app.data.store import STORE
from app.engines.analysis import run_analysis
from app.engines.population import AnalysisError
from app.models import (AnalysisAssumptions, AnalysisRequest, Claim, ClaimScope, ClaimType, ComparisonOp, DataMapping,
                        DecisionThreshold, GroupBound, OutcomeDefinition, RobustnessClass, Verdict, VerificationStatus)

load_builtins()


def claim(**kw):
    base = dict(id="c", text="t", claim_type=ClaimType.threshold_comparison, scope=ClaimScope.reference_population,
                outcome=OutcomeDefinition(column="out", positive_values=["yes"], negative_values=["no"]),
                threshold=DecisionThreshold(value=0.5, operator=ComparisonOp.ge), generalizes_to_population=True, status="confirmed")
    base.update(kw)
    return Claim(**base)


def run(obs, ref=None, c=None, mapping=None, assumptions=None):
    obs_df = pd.DataFrame(obs, dtype=object)
    ref_df = None if ref is None else pd.DataFrame(ref, dtype=object)
    m = mapping or DataMapping(observed_dataset_id="o", observed_key="id", reference_dataset_id="r" if ref is not None else None,
                               reference_key="id" if ref is not None else None)
    return run_analysis(AnalysisRequest(claim=c or claim(), mapping=m, assumptions=assumptions or AnalysisAssumptions()), obs_df, ref_df, [])


def demo(name, **upd):
    d = DEMOS[name]
    c = d["claim"]().model_copy(update={"status": "confirmed", **upd})
    m = d["mapping"]
    o, r = STORE.builtin_datasets[m.observed_dataset_id], STORE.builtin_datasets[m.reference_dataset_id]
    return run_analysis(AnalysisRequest(claim=c, mapping=m), o.df, r.df, [])


def test_main_demo_matches_specification():
    r = demo("aldermoor")
    v, ms, b, cx = r.verification, r.missingness, r.bounds, r.counterexample
    assert (v.numerator, v.denominator) == (196, 200) and v.status == VerificationStatus.observed_verified
    assert v.engines_agree
    assert ms.reference_total == 1000 and ms.unknown_total == 800 and ms.coverage == pytest.approx(0.2)
    assert ms.duplicate_ids == 2 and ms.unmatched_observations == 1
    assert (b.lower_fraction, b.upper_fraction) == ("49/250", "249/250")
    assert cx.required_positive_missing == 604 and cx.required_rate_among_missing == pytest.approx(0.755)
    worlds = {w.id: w for w in r.worlds}
    assert worlds["upper"].population_rate == pytest.approx(0.996)
    assert worlds["lower"].population_rate == pytest.approx(0.196)
    assert worlds["boundary_satisfy"].hypothetical_positive == 604 and worlds["boundary_satisfy"].satisfies_threshold
    assert worlds["boundary_fail"].hypothetical_positive == 603 and not worlds["boundary_fail"].satisfies_threshold
    assert all(w.verified for w in r.worlds)
    for w in r.worlds:  # subgroup allocations preserve every group total
        assert sum(g.hypothetical_positive + g.hypothetical_negative + g.observed_positive + g.observed_negative for g in w.groups) == 1000
    assert r.verdict == Verdict.not_established
    assert r.robustness.classification == RobustnessClass.sensitive


def test_unconfirmed_claim_requires_review():
    d = DEMOS["aldermoor"]
    m = d["mapping"]
    o, rr = STORE.builtin_datasets[m.observed_dataset_id], STORE.builtin_datasets[m.reference_dataset_id]
    r = run_analysis(AnalysisRequest(claim=d["claim"](), mapping=m), o.df, rr.df, [])
    assert r.verdict == Verdict.review


def test_respondent_scope_claim_supported():
    r = demo("aldermoor", scope=ClaimScope.respondents, generalizes_to_population=False)
    assert r.verdict == Verdict.supported


def test_inconsistent_reported_value():
    r = demo("aldermoor", reported_value=0.95)
    assert r.verification.status == VerificationStatus.observed_inconsistent
    assert r.verdict == Verdict.contradicted


def test_rounding_tolerance_boundary():
    obs = [{"id": str(i), "out": "yes" if i < 2 else "no"} for i in range(3)]  # 2/3 = 66.67%
    assert run(obs, c=claim(reported_value=0.67, reported_decimals=0)).verification.status == VerificationStatus.observed_verified
    assert run(obs, c=claim(reported_value=0.667, reported_decimals=1)).verification.status == VerificationStatus.observed_verified
    assert run(obs, c=claim(reported_value=0.6, reported_decimals=0)).verification.status == VerificationStatus.observed_inconsistent


def test_guaranteed_and_contradicted_population_claims():
    ref = [{"id": str(i)} for i in range(10)]
    obs = [{"id": str(i), "out": "yes"} for i in range(9)]
    r = run(obs, ref, claim(threshold=DecisionThreshold(value=0.8, operator=ComparisonOp.ge)))
    assert r.verdict == Verdict.supported and r.counterexample.status == "guaranteed"
    obs2 = [{"id": str(i), "out": "no"} for i in range(9)]
    r2 = run(obs2, ref, claim(threshold=DecisionThreshold(value=0.5, operator=ComparisonOp.ge)))
    assert r2.verdict == Verdict.contradicted and r2.counterexample.status == "impossible"


def test_unknown_population_is_insufficient_not_false():
    obs = [{"id": str(i), "out": "yes"} for i in range(5)]
    r = run(obs, None, mapping=DataMapping(observed_dataset_id="o", observed_key="id"))
    assert not r.bounds.available
    assert r.verdict == Verdict.insufficient
    assert r.verification.status == VerificationStatus.observed_not_reported


def test_zero_denominator():
    ref = [{"id": str(i)} for i in range(5)]
    obs = [{"id": "1", "out": ""}]
    r = run(obs, ref)
    assert r.verification.status == VerificationStatus.not_computable
    assert r.verdict == Verdict.insufficient
    assert r.missingness.missing_outcomes_matched == 1


def test_missing_values_vs_missing_records_distinguished():
    ref = [{"id": str(i)} for i in range(10)]
    obs = [{"id": "0", "out": "yes"}, {"id": "1", "out": ""}, {"id": "2", "out": "maybe"}]
    r = run(obs, ref)
    ms = r.missingness
    assert ms.observed_valid == 1 and ms.missing_outcomes_matched == 1 and ms.invalid_outcomes == 1
    assert ms.unobserved_reference == 7 and ms.unknown_total == 9


def test_conflicting_duplicates_become_unknown():
    ref = [{"id": str(i)} for i in range(4)]
    obs = [{"id": "0", "out": "yes"}, {"id": "0", "out": "no"}, {"id": "1", "out": "yes"}, {"id": "1", "out": "yes"}]
    r = run(obs, ref)
    assert r.missingness.conflicting_duplicates == 1 and r.missingness.duplicate_ids == 2
    assert r.verification.denominator == 1 and r.verification.numerator == 1
    assert r.verification.engines_agree


def test_duplicate_reference_ids_rejected():
    with pytest.raises(AnalysisError):
        run([{"id": "1", "out": "yes"}], [{"id": "1"}, {"id": "1"}])


def test_manual_population_total_and_invalid_total():
    obs = [{"id": str(i), "out": "yes"} for i in range(5)]
    r = run(obs, None, mapping=DataMapping(observed_dataset_id="o", observed_key="id", manual_population_total=20))
    assert r.bounds.available and r.bounds.lower == pytest.approx(0.25)
    with pytest.raises(AnalysisError):
        run(obs, None, mapping=DataMapping(observed_dataset_id="o", observed_key="id", manual_population_total=3))


def test_filters_apply_to_both_datasets():
    ref = [{"id": str(i), "campus": "A" if i < 6 else "B"} for i in range(10)]
    obs = [{"id": str(i), "campus": "A" if i < 6 else "B", "out": "yes"} for i in range(0, 10, 2)]
    from app.models import Filter, FilterOp
    r = run(obs, ref, claim(filters=[Filter(column="campus", op=FilterOp.eq, value="A")]))
    assert r.missingness.reference_total == 6 and r.verification.denominator == 3
    assert r.verification.engines_agree


def _aldermoor_with(A):
    d = DEMOS["aldermoor"]
    m = d["mapping"]
    o, rr = STORE.builtin_datasets[m.observed_dataset_id], STORE.builtin_datasets[m.reference_dataset_id]
    c = d["claim"]().model_copy(update={"status": "confirmed"})
    return run_analysis(AnalysisRequest(claim=c, mapping=m, assumptions=A), o.df, rr.df, [])


def test_subgroup_constraints_respected():
    res = _aldermoor_with(AnalysisAssumptions(group_bounds=[GroupBound(group="Business", min_rate=0.4, max_rate=0.6, confirmed=True)]))
    assert res.counterexample.solver == "z3"
    for w in res.worlds:
        biz = next(g for g in w.groups if g.group == "Business")
        assert 70 <= biz.hypothetical_positive <= 105 and w.verified
    # the boundary is unchanged here because other groups can absorb the difference
    assert res.counterexample.required_positive_missing == 604


def test_infeasible_subgroup_constraint_reported():
    # Business has 175 unknown outcomes; a rate of exactly 50% would need 87.5 positives
    res = _aldermoor_with(AnalysisAssumptions(group_bounds=[GroupBound(group="Business", min_rate=0.5, max_rate=0.5, confirmed=True)]))
    assert not res.counterexample.available and "integer" in res.counterexample.reason
    assert res.robustness.classification == RobustnessClass.not_evaluable and not res.robustness.feasible


def test_robustness_with_assumption_range():
    res = _aldermoor_with(AnalysisAssumptions(missing_rate_min=0.8, missing_rate_max=1.0))
    assert res.robustness.classification == RobustnessClass.robust_supported
    assert res.verdict == Verdict.supported  # supported *under stated assumptions*
    assert any("assumption range" in n for n in res.robustness.notes)
    res2 = _aldermoor_with(AnalysisAssumptions(missing_rate_min=0.0, missing_rate_max=0.7))
    assert res2.robustness.classification == RobustnessClass.robust_contradicted


def test_strict_threshold_in_pipeline():
    res = demo("aldermoor", threshold=DecisionThreshold(value=0.8, operator=ComparisonOp.gt))
    assert res.counterexample.required_positive_missing == 605


def test_mean_claim_bounds():
    ref = [{"id": str(i)} for i in range(10)]
    obs = [{"id": str(i), "out": str(v)} for i, v in enumerate([5, 7, 9, 11])]
    c = claim(claim_type=ClaimType.mean, outcome=OutcomeDefinition(column="out", lower_limit=0, upper_limit=20), reported_value=8.0,
              reported_decimals=0, threshold=DecisionThreshold(value=10, operator=ComparisonOp.ge))
    r = run(obs, ref, c)
    assert r.verification.observed_mean == pytest.approx(8.0) and r.verification.status == VerificationStatus.observed_verified
    assert r.bounds.lower == pytest.approx(3.2) and r.bounds.upper == pytest.approx(15.2)
    assert r.verification.engines_agree
    c2 = c.model_copy(update={"outcome": OutcomeDefinition(column="out")})
    r2 = run(obs, ref, c2)
    assert not r2.bounds.available


def test_group_comparison():
    ref = [{"id": str(i), "g": "A" if i < 10 else "B"} for i in range(20)]
    obs = [{"id": str(i), "g": "A" if i < 10 else "B", "out": "yes" if i < 10 else "no"} for i in range(20) if i % 10 < 9]
    c = claim(claim_type=ClaimType.group_comparison, group_column="g", comparison_groups=["A", "B"], threshold=None)
    r = run(obs, ref, c)
    assert r.group_comparison["sign_identified"] == "A > B"
    assert r.verdict == Verdict.supported


def test_causal_claims_flagged_for_review():
    r = demo("aldermoor", scope=ClaimScope.causal)
    assert r.verdict == Verdict.review


@pytest.mark.parametrize("name", ["uci-mnar", "uci-random"])
def test_public_experiment_truth_within_bounds(name):
    from app.demos import uci_truth
    t = uci_truth()
    r = demo(name)
    assert r.bounds.lower <= t["true_rate"] <= r.bounds.upper
    assert r.verdict == Verdict.not_established


@settings(max_examples=60, deadline=None)
@given(st.integers(20, 200), st.floats(0.05, 0.95), st.floats(0.05, 1.0), st.floats(0.05, 1.0), st.integers(0, 10_000))
def test_true_population_rate_always_within_bounds(N, p_true, resp_pos, resp_neg, seed):
    rng = random.Random(seed)
    truth = ["yes" if rng.random() < p_true else "no" for _ in range(N)]
    ref = [{"id": str(i)} for i in range(N)]
    obs = [{"id": str(i), "out": v} for i, v in enumerate(truth) if rng.random() < (resp_pos if v == "yes" else resp_neg)]
    if not obs:
        return
    r = run(obs, ref)
    true_rate = truth.count("yes") / N
    assert r.bounds.lower - 1e-12 <= true_rate <= r.bounds.upper + 1e-12
    assert all(w.verified for w in r.worlds)
    assert r.verification.engines_agree
