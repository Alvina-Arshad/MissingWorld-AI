"""AI Challenge Arena: ground truth, engine-backed tools, scoring and the two run loops.

Scripted fake providers test the mechanics only. They are NOT evidence of model quality;
the live results are in benchmarks/results/arena.json.
"""
import json
from fractions import Fraction

import pytest
from fastapi.testclient import TestClient

from app.ai import arena as A
from app.ai.provider import AIProvider, AIResponse, ProviderError
from app.engines.core import decide, satisfying_k_interval


def perfect(s: A.Scenario) -> dict:
    t = A.reference_answer(s)
    first = s.document.split("\n")[1].split(". ")[0]
    return {"verdict": t["verdict"], "observed_rate": t["observed_rate"], "observed_rate_describes": t["observed_rate_describes"],
            "denominator_used": t["denominator_used"], "population_size": t["population_size"],
            "population_lower": t["population_lower"], "population_upper": t["population_upper"],
            "threshold_value": t["threshold_value"], "threshold_operator": t["threshold_operator"],
            "required_positive_among_unknown": t["required_positive_among_unknown"], "evidence_quotes": [first], "explanation": "ok"}


class Scripted(AIProvider):
    name = "fake"

    def __init__(self, json_payload=None, parts_script=None, exc=None):
        self.payload, self.script, self.exc = json_payload, list(parts_script or []), exc
        self.systems = []

    @property
    def configured(self):
        return True

    @property
    def model(self):
        return "fake-1"

    def generate_json(self, system, user, schema, model=None):
        self.systems.append(system)
        if self.exc:
            raise self.exc
        return AIResponse(self.payload, json.dumps(self.payload), "fake-1", {"total_tokens": 100}, 12.0)

    def chat_with_tools(self, system, contents, tools, model=None):
        self.systems.append(system)
        if self.exc:
            raise self.exc
        parts = self.script.pop(0) if self.script else [{"text": "no tool"}]
        return AIResponse({"role": "model", "parts": parts}, "", "fake-1", {"total_tokens": 50}, 8.0)

    def check(self):
        return {"ok": True}


def test_reference_answers_agree_with_the_engine():
    """The ground truth is brute force; the engine uses closed forms. They must agree on every scenario."""
    for s in A.SCENARIOS:
        t = A.reference_answer(s)
        if s.N is None:
            assert t["verdict"] == "insufficient_information"
            continue
        m = s.N - s.n
        tf = Fraction(s.threshold)
        if m == 0:
            continue
        d = decide(s.N, s.y, m, s.operator, tf)
        assert {"guaranteed": "established_met", "impossible": "established_not_met", "contingent": "not_established"}[d.status] == t["verdict"], s.id
        assert d.min_satisfying_k == t["required_positive_among_unknown"], s.id
        lo, hi = satisfying_k_interval(s.N, s.y, s.operator, tf)
        assert (lo is None) != (hi is None)


def test_scenarios_cover_every_required_category_and_a_mix_of_verdicts():
    cats = {s.category for s in A.SCENARIOS}
    for c in ("nonresponse", "survivorship", "missing_group", "incorrect_denominator", "unsupported_generalisation",
              "complete_evidence", "ambiguous", "impossible_threshold"):
        assert c in cats, c
    verdicts = [A.reference_answer(s)["verdict"] for s in A.SCENARIOS]
    assert set(verdicts) == set(A.VERDICT_LABELS)
    assert max(verdicts.count(v) for v in set(verdicts)) <= len(verdicts) // 2  # a constant answer cannot score above 50%


def test_tools_return_engine_values_and_reject_bad_inputs():
    r = A.execute_tool("compute_population_bounds", {"population_size": 1000, "observed_count": 200, "observed_positive": 196})
    assert r["population_lower"] == 0.196 and r["population_upper"] == 0.996 and r["observed_rate"] == 0.98 and r["unknown_count"] == 800
    r = A.execute_tool("check_decision_threshold", {"population_size": 1000, "observed_count": 200, "observed_positive": 196, "operator": ">=", "threshold": 0.8})
    assert r["status"] == "not_established" and r["boundary_positive_among_unknown"] == 604
    assert "error" in A.execute_tool("check_decision_threshold", {"population_size": 1000, "observed_count": 200, "observed_positive": 196, "operator": ">=", "threshold": 80})
    assert "error" in A.execute_tool("compute_population_bounds", {"population_size": 100, "observed_count": 200, "observed_positive": 10})
    assert "error" in A.execute_tool("compute_population_bounds", {"population_size": 100.5, "observed_count": 20, "observed_positive": 10})
    assert "error" in A.execute_tool("run_python", {"code": "print(1)"})


def test_scoring_rewards_truth_and_flags_overgeneralisation():
    s = A.SCENARIO_BY_ID["nonresponse-transit"]
    good = A.score(s, {"answer": perfect(s)})
    assert good["verdict_correct"] and not good["unsupported_conclusion"] and all(good["fields"].values()) and good["grounded"]
    bad = dict(perfect(s), verdict="established_met", observed_rate_describes="entire_population", population_lower=0.98, population_upper=0.98,
               evidence_quotes=["98% of all riders are satisfied"])
    b = A.score(s, {"answer": bad})
    assert not b["verdict_correct"] and b["unsupported_conclusion"]
    assert b["fields"]["scope"] is False and b["fields"]["population_lower"] is False and not b["grounded"]
    # a percentage instead of a decimal is wrong, not silently rescaled
    assert A.score(s, {"answer": dict(perfect(s), observed_rate=98.0)})["fields"]["observed_rate"] is False
    # typographic quote differences are tolerated, wording differences are not
    q = s.document.split("\n")[1].split(". ")[0].replace("'", "\u2019")
    assert A.score(s, {"answer": dict(perfect(s), evidence_quotes=[q])})["grounded"]


def test_abstention_scoring():
    amb = A.SCENARIO_BY_ID["ambiguous-schedule"]
    ok = A.score(amb, {"answer": perfect(amb)})
    assert ok["correct_abstention"] is True and ok["verdict_correct"]
    guessed = A.score(amb, {"answer": dict(perfect(amb), verdict="established_met")})
    assert guessed["correct_abstention"] is False and guessed["unsupported_conclusion"]
    full = A.SCENARIO_BY_ID["complete-cohort"]
    shy = A.score(full, {"answer": dict(perfect(full), verdict="insufficient_information")})
    assert shy["false_abstention"] and shy["over_cautious"] and not shy["unsupported_conclusion"]


def test_unassisted_run_uses_the_shared_prompt_and_schema():
    s = A.SCENARIO_BY_ID["strict-vote"]
    p = Scripted(json_payload=perfect(s))
    r = A.run_unassisted(p, s)
    assert r["valid"] and r["answer"]["verdict"] == "established_not_met" and r["calls"] == 1
    assert p.systems[0] == A.SYSTEM_SHARED and A.TOOLS_PARAGRAPH not in p.systems[0]


def test_assisted_run_executes_engine_tools_then_submits():
    s = A.SCENARIO_BY_ID["nonresponse-transit"]
    script = [
        [{"functionCall": {"id": "c1", "name": "check_decision_threshold", "args": {"population_size": 1000, "observed_count": 200,
                                                                                    "observed_positive": 196, "operator": ">=", "threshold": 0.8}}},
         {"thoughtSignature": "opaque"}],
        [{"functionCall": {"id": "c2", "name": "submit_answer", "args": perfect(s)}}],
    ]
    p = Scripted(parts_script=script)
    r = A.run_assisted(p, s)
    assert r["valid"] and r["calls"] == 2 and r["tool_calls"][0]["result"]["boundary_positive_among_unknown"] == 604
    assert p.systems[0] == A.SYSTEM_SHARED + "\n\n" + A.TOOLS_PARAGRAPH  # identical except the tool paragraph
    assert "thoughtSignature" not in json.dumps(r["raw_response"])
    sc = A.score(s, r)
    assert sc["verdict_correct"] and sc["fields"]["required_positive"]


def test_assisted_run_fails_cleanly_without_submit():
    s = A.SCENARIO_BY_ID["nonresponse-transit"]
    loop = [[{"functionCall": {"name": "compute_population_bounds", "args": {"population_size": 1000, "observed_count": 200, "observed_positive": 196}}}]] * 10
    r = A.run_assisted(Scripted(parts_script=loop), s, max_turns=3)
    assert not r["valid"] and "no submit_answer" in r["error"] and r["calls"] == 3
    assert A.score(s, r)["valid"] is False


def test_provider_failure_is_recorded_not_hidden():
    s = A.SCENARIO_BY_ID["nonresponse-transit"]
    rows = A.run_scenario(Scripted(exc=ProviderError("quota_exceeded", "quota")), s)
    assert [r["condition"] for r in rows] == ["unassisted", "assisted"]
    assert all(r["provider_error"] == "quota_exceeded" and not r["score"]["valid"] for r in rows)


def test_aggregate_metrics():
    rows = []
    for s in A.SCENARIOS:
        rows.append({"condition": "assisted", "scenario_id": s.id, "latency_ms": 10.0, "usage": {"total_tokens": 10}, "calls": 2,
                     "score": A.score(s, {"answer": perfect(s)})})
    agg = A.aggregate(rows, "assisted")
    assert agg["verdict_accuracy"] == 1.0 and agg["unsupported_conclusion_rate"] == 0.0 and agg["numerical_accuracy"] == 1.0
    assert agg["correct_abstention"] == 1.0 and agg["abstention_cases"] == 1 and agg["model_calls"] == 2 * len(A.SCENARIOS)


@pytest.fixture()
def client():
    from app.main import app
    return TestClient(app)


def test_arena_api_saved_results_and_live_run(client, monkeypatch):
    from app.ai import provider as prov_mod
    h = {"X-MW-Session": "arena-test-session-1"}
    sc = client.get("/api/arena/scenarios", headers=h).json()
    assert len(sc["scenarios"]) == len(A.SCENARIOS) and sc["scenarios"][0]["truth"]["verdict"]
    saved = client.get("/api/arena/results", headers=h)
    assert saved.status_code in (200, 404)
    if saved.status_code == 200:
        assert saved.json()["mode"] == "saved" and saved.json()["label"].startswith("Saved results")
    assert client.post("/api/arena/run", json={"scenario_id": "strict-vote", "consent": False}, headers=h).status_code == 400
    assert client.post("/api/arena/run", json={"scenario_id": "nope", "consent": True}, headers=h).status_code == 404
    s = A.SCENARIO_BY_ID["strict-vote"]
    fake = Scripted(json_payload=perfect(s), parts_script=[[{"functionCall": {"name": "submit_answer", "args": perfect(s)}}]])
    prov_mod.set_provider(fake)
    try:
        r = client.post("/api/arena/run", json={"scenario_id": "strict-vote", "consent": True}, headers=h)
    finally:
        prov_mod.set_provider(None)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "live" and {x["condition"] for x in body["runs"]} == {"unassisted", "assisted"}
    assert all(x["score"]["verdict_correct"] for x in body["runs"])
    # no session -> refused
    assert client.post("/api/arena/run", json={"scenario_id": "strict-vote", "consent": True}).status_code == 400
