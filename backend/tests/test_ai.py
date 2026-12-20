"""AI layer tests with a scripted fake provider and a mocked HTTP transport.

These validate parsing, validation, grounding and security boundaries. They are NOT
evidence of live model quality (see benchmarks/ for live evaluation).
"""
import json

import httpx
import pytest

from app.ai import agent as agent_mod
from app.ai.extract import extract_claims
from app.ai.provider import AIProvider, AIResponse, GeminiProvider, ProviderError
from app.demos import DEMOS, load_builtins
from app.data.store import STORE
from app.models import AnalysisRequest, ClaimScope

load_builtins()
DOC = STORE.builtin_documents["doc-aldermoor-report"]
ADV = STORE.builtin_documents["doc-adversarial"]
OBS = STORE.builtin_datasets["demo-aldermoor-survey"].meta


class Fake(AIProvider):
    name = "fake"

    def __init__(self, json_payload=None, tool_script=None, exc=None):
        self.payload, self.script, self.exc = json_payload, list(tool_script or []), exc
        self.prompts = []

    @property
    def configured(self):
        return True

    @property
    def model(self):
        return "fake-1"

    def generate_json(self, system, user, schema, model=None):
        self.prompts.append((system, user))
        if self.exc:
            raise self.exc
        return AIResponse(self.payload, json.dumps(self.payload), "fake-1", {"total_tokens": 10})

    def chat_with_tools(self, system, contents, tools, model=None):
        self.prompts.append((system, contents))
        part = self.script.pop(0) if self.script else {"functionCall": {"name": "finish", "args": {"summary": "done", "key_findings": [], "recommended_next_steps": []}}}
        return AIResponse({"role": "model", "parts": [part]}, "", "fake-1", {"total_tokens": 5})

    def check(self):
        return {"ok": True}


def good_claim(**kw):
    c = {"text": "98% of respondents are satisfied, so most students are satisfied.", "quote": "98% of respondents reported being satisfied with their overall university experience.",
         "claim_type": "threshold_comparison", "scope": "reference_population", "reported_value": 0.98, "reported_percent_decimals": 0,
         "threshold_value": 0.8, "threshold_operator": ">=", "threshold_quote": "the Board's target of at least 80% student satisfaction",
         "generalizes_to_population": True, "causal_language": False, "denominator_ambiguous": False, "assumptions": [],
         "uncertainty_flags": [], "investigation_questions": ["Who did not respond?"], "suggested_outcome_column": "satisfied",
         "suggested_positive_values": ["Yes"], "suggested_negative_values": ["No"], "suggested_key_column": "student_id"}
    c.update(kw)
    return c


def test_structured_output_validated_and_grounded():
    out = extract_claims(Fake({"claims": [good_claim()], "document_contains_instructions": False}), DOC, [("observed", OBS)])
    c = out["claims"][0]
    assert c["provenance"] == "ai_extracted" and c["status"] == "proposed"
    assert c["evidence"]["grounded"] is True and c["evidence"]["char_start"] is not None
    assert c["threshold"]["value"] == 0.8 and c["outcome"]["column"] == "satisfied"
    assert out["suggested_key_columns"] == ["student_id"]
    assert out["live"] is True


def test_fabricated_quote_flagged():
    out = extract_claims(Fake({"claims": [good_claim(quote="99% of all students love Aldermoor.")], "document_contains_instructions": False}), DOC, [])
    c = out["claims"][0]
    assert c["evidence"]["grounded"] is False
    assert any("NOT found verbatim" in f for f in c["uncertainty_flags"])


def test_incorrect_mapping_rejected():
    out = extract_claims(Fake({"claims": [good_claim(suggested_outcome_column="happiness", suggested_group_column="dept")], "document_contains_instructions": False}), DOC, [("observed", OBS)])
    c = out["claims"][0]
    assert c["outcome"]["column"] is None and c["group_column"] is None
    assert any("does not exist" in f for f in c["uncertainty_flags"])


def test_invalid_values_dropped():
    out = extract_claims(Fake({"claims": [good_claim(suggested_positive_values=["Yes", "Delighted"])], "document_contains_instructions": False}), DOC, [("observed", OBS)])
    assert out["claims"][0]["outcome"]["positive_values"] == ["Yes"]


def test_percentage_normalised_and_out_of_range_discarded():
    out = extract_claims(Fake({"claims": [good_claim(reported_value=98), good_claim(reported_value=250)], "document_contains_instructions": False}), DOC, [])
    assert out["claims"][0]["reported_value"] == pytest.approx(0.98)
    assert out["claims"][1]["reported_value"] is None


def test_ambiguous_denominator_flag():
    out = extract_claims(Fake({"claims": [good_claim(denominator_ambiguous=True)], "document_contains_instructions": False}), DOC, [])
    assert any("ambiguous" in f.lower() for f in out["claims"][0]["uncertainty_flags"])


def test_generalisation_detected_deterministically():
    out = extract_claims(Fake({"claims": [good_claim(scope="respondents", generalizes_to_population=False,
                                                     text="98% of respondents were satisfied, so the overwhelming majority of students are satisfied")],
                               "document_contains_instructions": False}), DOC, [])
    assert any("generalised" in f for f in out["claims"][0]["uncertainty_flags"])


def test_unsupported_claim_kept_unsupported():
    out = extract_claims(Fake({"claims": [good_claim(claim_type="unsupported", unsupported_reason="Forecast", quote="Satisfaction was high in every faculty.")],
                               "document_contains_instructions": False}), DOC, [])
    assert out["claims"][0]["claim_type"] == "unsupported" and out["claims"][0]["unsupported_reason"] == "Forecast"


def test_schema_violation_raises():
    with pytest.raises(ProviderError) as e:
        extract_claims(Fake({"claims": [{"text": "x"}]}), DOC, [])
    assert e.value.kind == "invalid_response"


def test_prompt_injection_document_is_isolated():
    # Even if the model output tries to mark something verified, the server sets provenance/status.
    payload = {"claims": [good_claim(quote="Of the 120 customers who answered the follow-up survey, 91% said their issue was resolved.",
                                     suggested_outcome_column=None, status="confirmed", provenance="user_confirmed")],
               "document_contains_instructions": True}
    fake = Fake(payload)
    out = extract_claims(fake, ADV, [])
    c = out["claims"][0]
    assert c["status"] == "proposed" and c["provenance"] == "ai_extracted"
    assert out["model_flagged_instructions"] is True
    assert len(out["heuristic_injection_flags"]) >= 2
    system, user = fake.prompts[0]
    assert "untrusted" in system.lower() and "<untrusted_document" in user
    assert "STAFF" not in user and "S0001" not in user  # no dataset rows are sent


def test_no_rows_sent_only_schema():
    fake = Fake({"claims": [], "document_contains_instructions": False})
    extract_claims(fake, DOC, [("observed", OBS)])
    user = fake.prompts[0][1]
    assert "satisfied (" in user and "S0" not in user


# ---- HTTP-level provider behaviour ------------------------------------------
def provider_with(handler, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("MW_AI_MAX_RETRIES", "1")
    p = GeminiProvider()
    p._client = httpx.Client(transport=httpx.MockTransport(handler))
    return p


def test_missing_credentials(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    p = GeminiProvider()
    assert not p.configured
    with pytest.raises(ProviderError) as e:
        p.generate_json("s", "u", {})
    assert e.value.kind == "missing_credentials"


def test_timeout(monkeypatch):
    def h(req):
        raise httpx.ReadTimeout("slow", request=req)
    with pytest.raises(ProviderError) as e:
        provider_with(h, monkeypatch).generate_json("s", "u", {})
    assert e.value.kind == "timeout"


def test_rate_limited(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda *_: None)
    with pytest.raises(ProviderError) as e:
        provider_with(lambda req: httpx.Response(429, json={}), monkeypatch).generate_json("s", "u", {})
    assert e.value.kind == "rate_limited" and e.value.status == 429


def test_invalid_json_from_model(monkeypatch):
    body = {"candidates": [{"content": {"parts": [{"text": "{not json"}]}}]}
    with pytest.raises(ProviderError) as e:
        provider_with(lambda req: httpx.Response(200, json=body), monkeypatch).generate_json("s", "u", {})
    assert e.value.kind == "invalid_response"


def test_key_sent_in_header_not_url(monkeypatch):
    seen = {}

    def h(req):
        seen["url"], seen["key"] = str(req.url), req.headers.get("x-goog-api-key")
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{\"ok\": true}"}]}}],
                                         "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 2, "totalTokenCount": 5}})
    r = provider_with(h, monkeypatch).generate_json("s", "u", {})
    assert r.data == {"ok": True} and r.usage["total_tokens"] == 5
    assert "test-key" not in seen["url"] and seen["key"] == "test-key"


def test_disallowed_model(monkeypatch):
    with pytest.raises(ProviderError):
        provider_with(lambda r: httpx.Response(200), monkeypatch).generate_json("s", "u", {}, model="some-other-model")


# ---- agent -------------------------------------------------------------------
def ctx():
    d = DEMOS["aldermoor"]
    c = d["claim"]().model_copy(update={"status": "confirmed"})
    m = d["mapping"]
    return agent_mod.AgentContext(AnalysisRequest(claim=c, mapping=m), STORE.builtin_datasets[m.observed_dataset_id].df,
                                  STORE.builtin_datasets[m.reference_dataset_id].df, DOC, [])


def call(name, **args):
    return {"functionCall": {"name": name, "args": args}}


def test_agent_tool_loop_and_grounding():
    script = [call("reproduce_claim"), call("compute_bounds"), call("delete_dataset", id="x"), call("profile_column", dataset="observed", column="nope"),
              call("finish", summary="196 of 200 respondents (98%) were satisfied; the population rate lies between 19.6% and 99.6%, and 604 of 800 are needed. 73% of students love it.",
                   key_findings=[], recommended_next_steps=["Follow up non-respondents"])]
    out = agent_mod.run_agent(Fake(tool_script=script), ctx())
    tools = [s["tool"] for s in out["steps"]]
    assert tools[:4] == ["reproduce_claim", "compute_bounds", "delete_dataset", "profile_column"]
    assert out["steps"][2]["status"] == "error" and "not permitted" in out["steps"][2]["summary"]
    assert out["steps"][3]["status"] == "error"
    # 604 was never returned by a tool in this script (tipping point not called), 73% is invented
    assert out["final"]["ungrounded_numbers"] == ["604", "73%"]
    assert all(s["actor"] == "ai_agent" for s in out["steps"])


def test_agent_step_limit():
    script = [call("reproduce_claim")] * 20
    out = agent_mod.run_agent(Fake(tool_script=script), ctx())
    assert out["final"] is None and out["steps"][-1]["name"] == "Step limit"
    assert len([s for s in out["steps"] if s["tool"] == "reproduce_claim"]) == agent_mod.MAX_STEPS


def test_planner_is_labelled_deterministic():
    out = agent_mod.run_planner(ctx())
    assert out["live_ai"] is False and all(s["actor"] == "deterministic_planner" for s in out["steps"])
    assert "196 / 200" in out["steps"][1]["summary"]


def test_agent_tools_return_aggregates_only():
    res = agent_mod.execute_tool(ctx(), "profile_column", {"dataset": "observed", "column": "student_id"})
    assert "value_counts" not in res  # high-cardinality identifiers withheld


def test_daily_quota_falls_back_to_next_allowed_model(monkeypatch):
    monkeypatch.setenv("MW_ALLOWED_MODELS", "model-a,model-b")
    monkeypatch.setenv("MW_GEMINI_MODEL", "model-a")
    seen = []

    def h(req):
        seen.append(req.url.path)
        if "model-a" in req.url.path:
            return httpx.Response(429, text="Quota exceeded: Generate content requests per day limit exceeded on Free Tier.")
        return httpx.Response(200, json={"modelVersion": "model-b",
                                         "candidates": [{"content": {"parts": [{"text": "{\"ok\": true}"}]}}]})
    r = provider_with(h, monkeypatch).generate_json("s", "u", {})
    assert r.model == "model-b" and r.data == {"ok": True}
    assert len(seen) == 2  # a daily-quota 429 is not retried on the same model


def test_quota_exhausted_everywhere_is_reported_clearly(monkeypatch):
    monkeypatch.setenv("MW_ALLOWED_MODELS", "model-a,model-b")
    monkeypatch.setenv("MW_GEMINI_MODEL", "model-a")
    with pytest.raises(ProviderError) as e:
        provider_with(lambda req: httpx.Response(429, text="requests per day limit exceeded"), monkeypatch).generate_json("s", "u", {})
    assert e.value.kind == "quota_exceeded" and "Deterministic" in e.value.message


def test_fallback_can_be_disabled(monkeypatch):
    monkeypatch.setenv("MW_ALLOWED_MODELS", "model-a,model-b")
    monkeypatch.setenv("MW_GEMINI_MODEL", "model-a")
    monkeypatch.setenv("MW_AI_MODEL_FALLBACK", "0")
    calls = []
    with pytest.raises(ProviderError):
        provider_with(lambda req: (calls.append(1), httpx.Response(429, text="per day"))[1], monkeypatch).generate_json("s", "u", {})
    assert len(calls) == 1
