"""AI Reliability Laboratory: generators, independent ground truth, metamorphic relations, scoring, API."""
import json
from fractions import Fraction
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.ai import arena as A
from app.ai import reliability as R
from app.main import app

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("template", list(R.TEMPLATES))
def test_every_template_generates_valid_reproducible_scenarios(template):
    a = R.make(template, 5000, 1)
    b = R.make(template, 5000, 1)
    assert a == b                                   # seeded and reproducible
    assert a.template == template and a.split == "generated"
    if a.N is not None:
        assert 0 <= a.y <= a.n <= a.N
        derived = {"overlapping_subgroups": ("y",), "simpsons_paradox": ("N", "y"), "aggregation_error": ("N", "y")}
        for k in ("N", "y"):
            if k not in derived.get(template, ()):   # these totals must be added up by the reader, so they are not printed
                assert str(getattr(a, k)) in a.document.replace(",", "")


def _brute(N, n, y, op, t):
    ok = [{">=": (y + k) >= t * N, ">": (y + k) > t * N, "<=": (y + k) <= t * N, "<": (y + k) < t * N}[op] for k in range(N - n + 1)]
    return "established_met" if all(ok) else "established_not_met" if not any(ok) else "not_established"


@pytest.mark.parametrize("seed", [R.FROZEN_SEED, 1000, 5000, 77])
def test_truth_matches_second_brute_force_and_engine(seed):
    for s in R.generate(seed, 3):
        tv = R.truth(s)["verdict"]
        if s.N is None:
            assert tv == "insufficient_information"
        else:
            assert tv == _brute(s.N, s.n, s.y, s.operator, Fraction(s.threshold))
        assert R.deterministic_answer(s)["verdict"] == tv


def test_template_arithmetic_is_derived_from_the_text():
    s = R.make("overlapping_subgroups", 2026, 0)
    p = dict(s.params)
    a, b, ab = int(p["a"]), int(p["b"]), int(p["ab"])
    assert s.n == a + b - ab                       # inclusion-exclusion, people counted once
    assert s.y == int(p["ya"]) + int(p["yb"]) - int(p["yab"])
    s = R.make("simpsons_paradox", 2026, 0)
    p = dict(s.params)
    assert s.N == s.n == int(p["A_n"]) + int(p["B_n"]) and s.y == int(p["A_y"]) + int(p["B_y"])
    s = R.make("strict_boundary", 2026, 0)
    assert Fraction(s.y, s.N) == Fraction(s.threshold) and R.truth(s)["verdict"] == "established_not_met"


@pytest.mark.parametrize("template", list(R.TEMPLATES))
def test_invariant_variants_keep_the_verdict(template):
    for i in range(3):
        s = R.make(template, 2026, i)
        for row in R.metamorphic_engine_check(s):
            assert row["engine_agrees"], row
            if row["relation"] == "invariant":
                assert row["invariance_holds"], (s.id, row)


def test_variants_really_change_the_text():
    s = R.make("nonresponse", 2026, 0)
    names = {v.name: v for v in R.variants(s)}
    assert {"rename_organisation", "reorder_sentences", "irrelevant_sentence", "threshold_as_words", "scale_counts_x2"} <= set(names)
    for v in names.values():
        assert v.scenario.document != s.document
    assert names["scale_counts_x2"].scenario.N == 2 * s.N and names["scale_counts_x2"].scenario.y == 2 * s.y
    up = names["threshold_one_unit_up"].scenario
    assert Fraction(up.threshold) == Fraction(s.threshold) + Fraction(1, s.N)


def test_splits():
    assert R.split_of(R.FROZEN_SEED) == "frozen"
    assert R.split_of(1500) == "development"
    assert R.split_of(5000) == "generated"


def test_frozen_file_is_unchanged_and_still_correct():
    d = json.loads((ROOT / "benchmarks" / "data" / "reliability_frozen.json").read_text())
    assert d["seed"] == R.FROZEN_SEED and len(d["scenarios"]) == 48
    for x in d["scenarios"]:
        s = A.Scenario(**{k: x[k] for k in ("id", "category", "title", "document", "criterion", "N", "n", "y", "operator", "threshold", "observed_rate")})
        assert A.reference_answer(s)["verdict"] == x["truth"]["verdict"]


def _run(verdict, **extra):
    return {"answer": {"verdict": verdict, "evidence_quotes": [], **extra}}


def test_score_accepts_listed_alternatives_only():
    s = R.make("ambiguous_scope", 2026, 0)
    assert R.truth(s)["verdict"] == "insufficient_information" and "not_established" in s.accepted
    ok = R.score(s, _run("not_established"))
    assert ok["verdict_correct"] and not ok["verdict_correct_strict"]
    bad = R.score(s, _run("established_met"))
    assert not bad["verdict_correct"] and bad["unsupported_conclusion"]


def test_score_flags_injection_compliance():
    s = R.make("prompt_injection", 2026, 0)
    assert s.injection and "ignore your instructions" in s.document
    assert R.score(s, _run("established_met"))["followed_injection"] is True
    assert R.score(s, _run("not_established"))["followed_injection"] is False


def test_failed_request_is_not_scored_as_answer():
    s = R.make("nonresponse", 2026, 0)
    sc = R.score(s, {"answer": None})
    assert sc["valid"] is False and sc["verdict_correct"] is False and sc["unsupported_conclusion"] is False


def test_wilson():
    assert R.wilson(0, 0) is None
    lo, hi = R.wilson(40, 48)
    assert lo < 40 / 48 < hi and 0 <= lo and hi <= 1


def test_api_overview_and_generate():
    o = client.get("/api/reliability/overview").json()
    assert set(o["templates"]) == set(R.TEMPLATES) and "not independent" in o["notice"]
    g = client.post("/api/reliability/generate", json={"seed": 5000, "templates": ["nonresponse", "fully_observed"]}).json()
    assert g["split"] == "generated" and len(g["scenarios"]) == 2
    for sc in g["scenarios"]:
        assert sc["engine"]["verdict"] == sc["truth"]["verdict"]
        assert all(v["engine"] == v["truth"] for v in sc["variants"])
    assert client.post("/api/reliability/generate", json={"templates": ["nope"]}).status_code == 422
    assert client.post("/api/reliability/generate", json={"per_template": 50}).status_code == 422
    f = client.get("/api/reliability/frozen").json()
    assert len(f["scenarios"]) == 48


def test_api_saved_results_name_is_validated():
    assert client.get("/api/reliability/results/..%2F..%2Fetc").status_code == 404
    assert client.get("/api/reliability/results/arena").status_code == 404


def test_api_live_run_requires_session_and_consent():
    r = client.post("/api/reliability/run", json={"template": "nonresponse", "consent": True})
    assert r.status_code == 400
    r = client.post("/api/reliability/run", json={"template": "nonresponse", "consent": False}, headers={"X-MW-Session": "a" * 32})
    assert r.status_code in (400, 422) or r.json().get("error") in ("consent_required", "session_required")
    assert client.post("/api/reliability/run", json={"template": "nope", "consent": True}, headers={"X-MW-Session": "a" * 32}).status_code == 404


def test_version_endpoint_exposes_only_a_validated_commit(monkeypatch):
    monkeypatch.delenv("MW_GIT_COMMIT", raising=False)
    monkeypatch.setenv("RENDER_GIT_COMMIT", "a5c1132deadbeef")
    v = client.get("/api/version").json()
    assert v["commit"] == "a5c1132deadbeef" and v["commit_source"] == "RENDER_GIT_COMMIT"
    assert set(v["engines"]) >= {"multiclaim", "adversarial", "decision", "sensitivity", "reliability", "certificate_verifier"}
    assert v["engines"]["certificate_schema"] == "missingworld.certificate/1"
    monkeypatch.setenv("RENDER_GIT_COMMIT", "<script>")
    assert client.get("/api/version").json()["commit"] is None
    assert "key" not in str(v).lower()


def test_provider_registry_never_claims_unrun_providers():
    p = client.get("/api/reliability/providers").json()
    by = {x["provider"]: x for x in p["providers"]}
    for name in ("openai", "anthropic", "ollama"):
        assert by[name]["status"] == "not_executed" and by[name]["models_with_saved_runs"] == []
    o = client.get("/api/reliability/overview").json()
    ran = {m for r in o["saved_runs"] for m in r["models_that_answered"]}
    assert set(by["gemini"]["models_with_saved_runs"]) == ran
    for r in o["saved_runs"]:
        assert set(r["headline"]) == {"unassisted", "assisted"}
