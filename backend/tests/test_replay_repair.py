"""Investigation Replay and Evidence Repair Studio."""
import copy
import io
import json

import pytest
from fastapi.testclient import TestClient

from app.ai.provider import AIProvider, AIResponse, set_provider
from app.data.store import MAX_EVENT_BYTES_PER_SESSION, STORE
from app.demos import load_builtins
from app.main import app
from app.repair import build_repair, numbers_in, reword_with_ai, validate_numbers

load_builtins()
A0 = {"missing_rate_min": 0, "missing_rate_max": 1, "assumed_missing_rate": None, "group_bounds": [],
      "treat_invalid_as_unknown": True, "rounding_mode": "half_up"}


@pytest.fixture()
def c():
    return TestClient(app)


def req_for(c, demo="aldermoor", sid="rr-test-0000001", **claim_patch):
    d = c.get(f"/api/demos/{demo}", headers={"X-MW-Session": sid}).json()
    claim = {**d["claim"], "status": "confirmed", **claim_patch}
    return {"claim": claim, "mapping": d["mapping"], "assumptions": dict(A0)}


def H(sid):
    return {"X-MW-Session": sid}


# ---- Evidence Repair --------------------------------------------------------------------------
@pytest.mark.parametrize("op", [">=", ">", "<=", "<"])
@pytest.mark.parametrize("t", [0.1, 0.19, 0.5, 0.8, 0.95, 0.999])
def test_every_number_in_the_corrected_statement_comes_from_the_engine(c, op, t):
    sid = "rr-grid-000001"
    base = req_for(c, sid=sid)
    req = {**base, "claim": {**base["claim"], "threshold": {"value": t, "operator": op}}}
    r = c.post("/api/repair", json=req, headers=H(sid))
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["validation"]["all_numbers_grounded"], (op, t, out["validation"]["ungrounded"], out["corrected_statement"])
    assert any(p["id"] == "generalisation" for p in out["problems"])
    st = out["corrected_statement"]
    a = c.post("/api/analysis", json=req, headers=H(sid)).json()
    status = a["counterexample"]["status"]
    if status == "contingent":
        assert "not established" in st
    elif status == "guaranteed":
        assert "holds whatever the unknown outcomes are" in st
    elif status == "impossible":
        assert "cannot be met" in st
    # numbers listed with sources, and the statement never contains a number not in that list
    texts = {n["text"] for n in out["numbers"]}
    for raw, _, _ in numbers_in(st):
        assert raw.replace(" ", "") in {x.replace(" ", "") for x in texts}, raw


def test_repair_states_collection_needed_from_the_optimizer(c):
    sid = "rr-collect-0001"
    out = c.post("/api/repair", json=req_for(c, sid=sid), headers=H(sid)).json()
    assert out["collection_needed"] == {"met": 604, "not_met": 197}
    assert out["additional_evidence"][0].startswith("At least 604 more outcomes")


def test_coverage_gap_is_stated_in_percentage_points_not_percent(c):
    # coverage_disparity is max - min of two coverage rates: a difference of rates, i.e. percentage points
    sid = "rr-coverage-pp-01"
    res = c.post("/api/analysis", json=req_for(c, sid=sid), headers=H(sid)).json()
    ms = res["missingness"]
    covs = [g["coverage"] for g in ms["groups"] if g["coverage"] is not None]
    gap = (max(covs) - min(covs)) * 100
    q = next(x for x in res["evidence_questions"] if x.startswith("Coverage across"))
    assert f"({gap:.1f} percentage points apart)" in q
    assert f"{min(covs) * 100:.1f}%" in q and f"{max(covs) * 100:.1f}%" in q
    assert not any("differs by" in x for x in res["evidence_questions"])


def test_repair_requires_a_confirmed_claim(c):
    sid = "rr-unconf-0001"
    r = c.post("/api/repair", json=req_for(c, sid=sid, status="proposed"), headers=H(sid))
    assert r.status_code == 422


def test_validator_rejects_invented_or_rounded_statistics():
    facts = [{"text": "98.0%", "value": 0.98, "kind": "rate", "source": "x"}, {"text": "75.5%", "value": 0.755, "kind": "rate", "source": "x"},
             {"text": "1,000", "value": 1000, "kind": "count", "source": "x"}]
    assert validate_numbers("98% of 1,000", facts)["all_numbers_grounded"]
    bad = validate_numbers("98% of 1,000, so about 75% of the rest", facts)
    assert not bad["all_numbers_grounded"] and bad["ungrounded"] == ["75%"]
    assert validate_numbers("85% of students", facts)["ungrounded"] == ["85%"]
    assert validate_numbers("1000 students", facts)["all_numbers_grounded"]
    assert not validate_numbers("1,001 students", facts)["all_numbers_grounded"]


class Rewriter(AIProvider):
    name = "fake"

    def __init__(self, text):
        self.text = text

    @property
    def configured(self):
        return True

    @property
    def model(self):
        return "fake-1"

    def generate_json(self, system, user, schema, model=None):
        return AIResponse({"statement": self.text(user)}, "", "fake-1", {"total_tokens": 9}, 5.0)

    def chat_with_tools(self, *a, **k):
        raise NotImplementedError

    def check(self):
        return {"ok": True}


def _aldermoor_repair(c):
    sid = "rr-reword-00001"
    req = req_for(c, sid=sid)
    from app.engines.analysis import run_analysis
    o = STORE.get_dataset(sid, req["mapping"]["observed_dataset_id"])
    r = STORE.get_dataset(sid, req["mapping"]["reference_dataset_id"])
    from app.models import AnalysisRequest
    return build_repair(run_analysis(AnalysisRequest.model_validate(req), o.df, r.df, [o.meta.sha256, r.meta.sha256]))


def test_ai_rewording_cannot_add_or_drop_statistics(c):
    rep = _aldermoor_repair(c)
    faithful = reword_with_ai(Rewriter(lambda u: u.split("STATEMENT:\n", 1)[1]), rep)
    assert faithful["accepted"]
    invented = reword_with_ai(Rewriter(lambda u: "Most students (about 85%) are satisfied; 98.0% of respondents said so."), rep)
    assert not invented["accepted"] and "85%" in invented["reason"]
    dropped = reword_with_ai(Rewriter(lambda u: "196 of 200 respondents (98.0%) were satisfied."), rep)
    assert not dropped["accepted"] and "Dropped" in dropped["reason"]


def test_ai_wording_endpoint_needs_consent_and_records_the_model(c):
    sid = "rr-wording-0001"
    req = req_for(c, sid=sid)
    assert c.post("/api/repair/ai-wording", json={"analysis": req, "consent": False}, headers=H(sid)).status_code == 400
    set_provider(Rewriter(lambda u: u.split("STATEMENT:\n", 1)[1]))
    try:
        r = c.post("/api/repair/ai-wording", json={"analysis": req, "consent": True}, headers=H(sid))
    finally:
        set_provider(None)
    assert r.status_code == 200 and r.json()["accepted"]
    ev = [e for e in STORE.events(sid) if e["kind"] == "repair_ai_wording"]
    assert ev and ev[-1]["payload"]["model"] == "fake-1"


# ---- Investigation Replay ---------------------------------------------------------------------------
def test_export_verify_round_trip_and_tamper_detection(c):
    sid = "rr-replay-00001"
    req = req_for(c, sid=sid)
    assert c.post("/api/analysis", json=req, headers=H(sid)).status_code == 200
    assert c.post("/api/optimizer/plan", json={"analysis": req, "budget": 120}, headers=H(sid)).status_code == 200
    assert c.post("/api/repair", json=req, headers=H(sid)).status_code == 200
    tl = c.get("/api/replay/timeline", headers=H(sid)).json()
    assert [e["kind"] for e in tl["events"]] == ["analysis_run", "optimizer_run", "evidence_repair"]
    assert tl["events"][0]["payload"]["datasets"][0]["sha256"]
    bundle = c.post("/api/replay/export", json={"include_data": False}, headers=H(sid)).json()
    v = c.post("/api/replay/verify", content=json.dumps(bundle)).json()
    assert v["chain_intact"] and v["counts"] == {"reproduced": 3}
    # verification works from any session (it uses only the bundle and built-in data)
    t = copy.deepcopy(bundle)
    t["events"][0]["payload"]["summary"]["verdict"] = "Supported under stated assumptions"
    v2 = c.post("/api/replay/verify", content=json.dumps(t)).json()
    assert v2["chain_intact"] is False
    t = copy.deepcopy(bundle)
    t["events"][0]["payload"]["result_fingerprint"] = "0" * 64
    t["chain_head"] = None
    v3 = c.post("/api/replay/verify", content=json.dumps(t)).json()
    assert v3["events"][0]["status"] == "differs"


def test_identical_reanalysis_after_other_steps_is_not_a_new_step(c):
    sid = "rr-reload-00001"
    req = req_for(c, sid=sid)
    assert c.post("/api/analysis", json=req, headers=H(sid)).status_code == 200
    assert c.post("/api/optimizer/plan", json={"analysis": req, "budget": 50}, headers=H(sid)).status_code == 200
    assert c.post("/api/analysis", json=req, headers=H(sid)).status_code == 200      # e.g. a page reload
    kinds = [e["kind"] for e in c.get("/api/replay/timeline", headers=H(sid)).json()["events"]]
    assert kinds == ["analysis_run", "optimizer_run"]


def _js_round_trip(x):
    """What JSON.parse + JSON.stringify in a browser does to numbers: 1.0 becomes 1."""
    if isinstance(x, float) and x.is_integer():
        return int(x)
    if isinstance(x, dict):
        return {k: _js_round_trip(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_js_round_trip(v) for v in x]
    return x


def test_bundle_survives_a_browser_json_round_trip(c):
    # Regression: the Replay page re-serialises the exported bundle in JavaScript before verifying it.
    sid = "rr-jsround-0001"
    req = req_for(c, sid=sid)
    assert c.post("/api/analysis", json=req, headers=H(sid)).status_code == 200
    body = {"analysis": req, "budget": 200, "objective": "max_width_reduction", "decision_side": "met", "illustrative": True,
            "use_confirmed_group_bounds": True, "budget_curve": True,
            "groups": [{"group": "Engineering", "cost": 1, "min_rate": 0.0, "max_rate": 1.0}, {"group": "Arts", "cost": 2, "capacity": 50}]}
    r = c.post("/api/optimizer/plan", json=body, headers=H(sid))
    assert r.status_code == 200, r.text
    bundle = c.post("/api/replay/export", json={"include_data": True}, headers=H(sid)).json()
    assert any(isinstance(v, float) and v.is_integer() for v in _floats(bundle)), "test needs an integral float to be meaningful"
    v = c.post("/api/replay/verify", content=json.dumps(_js_round_trip(bundle))).json()
    assert v["chain_intact"], v
    assert v["counts"] == {"reproduced": 2}, v["events"]


def _floats(x):
    if isinstance(x, float):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _floats(v)
    elif isinstance(x, list):
        for v in x:
            yield from _floats(v)


def test_equally_optimal_recorded_plan_is_reported_as_equivalent_not_hidden(c):
    sid = "rr-equiv-00001"
    req = req_for(c, sid=sid)
    assert c.post("/api/analysis", json=req, headers=H(sid)).status_code == 200
    assert c.post("/api/optimizer/plan", json={"analysis": req, "budget": 120}, headers=H(sid)).status_code == 200
    bundle = c.post("/api/replay/export", json={"include_data": False}, headers=H(sid)).json()
    ev = next(e for e in bundle["events"] if e["kind"] == "optimizer_run")
    plan = dict(ev["payload"]["plan"])
    a, b = [k for k, v in plan.items() if v > 0][:2]
    alt = copy.deepcopy(bundle)
    alt_ev = next(e for e in alt["events"] if e["kind"] == "optimizer_run")
    alt_ev["payload"]["plan"] = {**plan, a: plan[a] - 1, b: plan[b] + 1}   # same total cost and width reduction
    v = c.post("/api/replay/verify", content=json.dumps(alt)).json()
    row = next(r for r in v["events"] if r["kind"] == "optimizer_run")
    assert v["chain_intact"] is False          # the edit is still visible in the chain
    assert row["status"] == "equivalent", row  # and the plan is re-checked, not silently accepted
    bad = copy.deepcopy(bundle)
    bad_ev = next(e for e in bad["events"] if e["kind"] == "optimizer_run")
    bad_ev["payload"]["plan"] = {**plan, a: plan[a] + 10_000}              # infeasible: exceeds the group's unknowns
    v = c.post("/api/replay/verify", content=json.dumps(bad)).json()
    assert next(r for r in v["events"] if r["kind"] == "optimizer_run")["status"] == "differs"


def test_uploaded_data_is_verifiable_only_when_embedded(c):
    sid = "rr-upload-00001"
    csv = "id,ok\n" + "\n".join(f"{i},{'Yes' if i % 4 else 'No'}" for i in range(1, 41))
    ref = "id\n" + "\n".join(str(i) for i in range(1, 101))
    o = c.post("/api/datasets", files={"file": ("obs.csv", csv, "text/csv")}, data={"role": "observed"}, headers=H(sid)).json()
    r = c.post("/api/datasets", files={"file": ("ref.csv", ref, "text/csv")}, data={"role": "reference"}, headers=H(sid)).json()
    claim = {"id": "c-up", "text": "Most people are ok.", "claim_type": "threshold_comparison", "scope": "reference_population",
             "outcome": {"column": "ok", "positive_values": ["Yes"], "negative_values": ["No"]}, "reported_decimals": 0, "filters": [],
             "comparison_groups": [], "threshold": {"value": 0.5, "operator": ">="}, "generalizes_to_population": True,
             "causal_language": False, "uncertainty_flags": [], "field_evidence": {}, "provenance": "manual", "status": "confirmed"}
    mapping = {"observed_dataset_id": o["id"], "observed_key": "id", "reference_dataset_id": r["id"], "reference_key": "id",
               "manual_group_totals": {}, "apply_filters_to_reference": True}
    a = c.post("/api/analysis", json={"claim": claim, "mapping": mapping, "assumptions": A0}, headers=H(sid))
    assert a.status_code == 200, a.text
    kinds = [e["kind"] for e in c.get("/api/replay/timeline", headers=H(sid)).json()["events"]]
    assert kinds == ["dataset_added", "dataset_added", "analysis_run"]
    without = c.post("/api/replay/export", json={"include_data": False}, headers=H(sid)).json()
    v = c.post("/api/replay/verify", content=json.dumps(without)).json()
    assert v["events"][-1]["status"] == "not_recomputable"
    with_data = c.post("/api/replay/export", json={"include_data": True}, headers=H(sid)).json()
    v = c.post("/api/replay/verify", content=json.dumps(with_data)).json()
    assert v["events"][-1]["status"] == "reproduced", v
    bad = copy.deepcopy(with_data)
    bad["datasets"][o["id"]]["canonical_csv"] = bad["datasets"][o["id"]]["canonical_csv"].replace("No", "Yes", 1)
    v = c.post("/api/replay/verify", content=json.dumps(bad)).json()
    assert v["datasets"][o["id"]]["ok"] is False and v["events"][-1]["status"] == "not_recomputable"


def test_ai_steps_are_replayed_never_reinferred():
    from app.replay import verify_bundle
    ev = [{"seq": 1, "kind": "ai_extraction", "at": "2026-12-20T10:00:00Z",
           "payload": {"provider": "gemini", "model": "gemini-3.5-flash-lite", "live_ai": True, "claims": []}}]
    from app.replay import canonical, sha256
    bundle = {"format": "missingworld-replay", "version": 1, "events": ev, "datasets": {},
              "chain_head": sha256("" + canonical({k: ev[0][k] for k in ("seq", "kind", "at", "payload")}))}
    called = []
    out = verify_bundle(bundle, lambda d: None, lambda *a: called.append(a), lambda *a: called.append(a))
    assert out["chain_intact"] and not called
    assert out["events"][0]["status"] == "replayed_stored_response"
    assert "no new inference" in out["events"][0]["detail"]


def test_timeline_is_isolated_per_session_and_bounded(c):
    sid_a, sid_b = "rr-iso-aaaa0001", "rr-iso-bbbb0001"
    req = req_for(c, sid=sid_a)
    c.post("/api/analysis", json=req, headers=H(sid_a))
    assert c.get("/api/replay/timeline", headers=H(sid_b)).json()["count"] == 0
    assert c.get("/api/replay/timeline").json()["count"] == 0  # header-less requests get a throwaway session
    # slider drags coalesce into one step; the budget bounds memory
    for i in range(30):
        r2 = {**req, "claim": {**req["claim"], "threshold": {"value": 0.5 + i / 100, "operator": ">="}}}
        c.post("/api/analysis", json=r2, headers=H(sid_a))
    evs = STORE.events(sid_a)
    assert len([e for e in evs if e["kind"] == "analysis_run"]) == 1
    assert evs[-1]["payload"]["request"]["claim"]["threshold"]["value"] == pytest.approx(0.79)
    big = {"blob": "x" * 50_000}
    for _ in range(20):
        STORE.record_event(sid_a, "report_generated", big)
    s = STORE._sessions[sid_a]
    assert sum(s.event_bytes) <= MAX_EVENT_BYTES_PER_SESSION and len(s.events) == len(s.event_bytes)


def test_bundle_rejects_garbage(c):
    assert c.post("/api/replay/verify", content=b"not json").status_code == 422
    assert c.post("/api/replay/verify", content=json.dumps({"format": "other"})).status_code == 422
    assert c.post("/api/replay/export", json={}, headers=H("rr-empty-000001")).status_code == 422
