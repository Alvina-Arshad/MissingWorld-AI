"""P3: multi-claim extraction model, constraint compiler, autonomous investigation agent and API."""
from __future__ import annotations

import json
import threading

import pytest
from fastapi.testclient import TestClient

from app.ai.extract_mc import RESPONSE_SCHEMA, Extraction, parse
from app.ai.provider import AIProvider, AIResponse, ProviderError
from app.data.ingest import build_document
from app.data.store import STORE
from app.engines import compiler as C
from app.engines import multiclaim as mc
from app.investigation import orchestrator as O
from app.investigation import presets
from app.investigation.tools import TOOLS, money
from app.main import app

client = TestClient(app)
client.__enter__()   # run startup (built-ins and presets)
H = {"X-MW-Session": "p3test-session-1"}
PRESET_IDS = [p["id"] for p in presets.index()]


def doc_of(text: str, did: str = "d1"):
    return build_document(id=did, label="t", filename="t.txt", data=text.encode(), text=text, warnings=[], synthetic=True, builtin=False)


def ext(groups, statements, **kw):
    return Extraction.model_validate({"groups": groups, "statements": statements, **kw})


def st(id, group, quantity, value, quote=None, role="reported", op="=", period=None, origin="reference"):
    return {"id": id, "group": group, "quantity": quantity, "value": value, "quote": quote, "role": role, "op": op, "period": period, "origin": origin}


class Fake(AIProvider):
    name = "fake"

    def __init__(self, payload=None, exc=None):
        self.payload, self.exc, self.calls = payload, exc, 0

    @property
    def configured(self):
        return True

    @property
    def model(self):
        return "fake-1"

    def generate_json(self, system, user, schema, model=None):
        self.calls += 1
        if self.exc:
            raise self.exc
        return AIResponse(self.payload, json.dumps(self.payload), "fake-1", {"total_tokens": 10}, 1.0)

    def chat_with_tools(self, *a, **k):
        raise NotImplementedError

    def check(self):
        return {}


# ---------------------------------------------------------------------------------------------
# Extraction model
# ---------------------------------------------------------------------------------------------
def test_schema_lists_every_quantity():
    q = RESPONSE_SCHEMA["properties"]["statements"]["items"]["properties"]["quantity"]["enum"]
    assert set(q) == {"population_size", "observed_count", "observed_positive_count", "observed_positive_rate",
                      "population_positive_count", "population_positive_rate"}


def test_ids_are_normalised_and_validated():
    e = ext([{"id": "All-Students", "label": "x", "parent": ""}], [])
    assert e.groups[0].id == "all_students" and e.groups[0].parent is None
    with pytest.raises(ProviderError):
        parse({"groups": [{"id": "1bad", "label": "x", "parent": None}], "statements": []})


def test_ai_output_failing_schema_is_rejected():
    with pytest.raises(ProviderError) as e:
        parse({"groups": [], "statements": []})
    assert e.value.kind == "invalid_response"


# ---------------------------------------------------------------------------------------------
# Compiler
# ---------------------------------------------------------------------------------------------
TXT = "We have 1,000 members. 400 answered and 340 of them agreed (85%). Our goal is that at least 70% of all members agree."


def base_ext(**over):
    sts = [st("s1", "all", "population_size", "1,000", "We have 1,000 members."),
           st("s2", "all", "observed_count", "400", "400 answered and 340 of them agreed (85%)."),
           st("s3", "all", "observed_positive_count", "340", "400 answered and 340 of them agreed (85%)."),
           st("s4", "all", "observed_positive_rate", "85%", "400 answered and 340 of them agreed (85%).")]
    kw = {"decision": {"group": "all", "op": ">=", "threshold": "70%", "quote": "Our goal is that at least 70% of all members agree."}}
    kw.update(over)
    return ext([{"id": "all", "label": "Members", "parent": None}], sts, **kw)


def test_value_in_quote():
    assert C.value_in_quote("2,400", "The Institute enrolled 2,400 students.")
    assert C.value_in_quote("87.5%", "105 of them (87.5%)")
    assert C.value_in_quote("17/20", "17 of 20")
    assert not C.value_in_quote("94%", "92% of respondents")
    assert not C.value_in_quote("40", "400 answered")


def test_compiles_grounded_statements():
    c = C.compile_extraction(base_ext(), doc_of(TXT))
    assert c["status"] == "compiled" and c["counts"]["claims"] == 4 and not c["errors"]
    assert all(r["grounded"] for r in c["statements"])
    groups = {g.id for g in c["spec"].groups}
    assert groups == {"all", "all__obs"}
    assert any(r.kind == "subset" and r.whole == "all" and r.parts == ["all__obs"] for r in c["spec"].relations)
    assert c["spec"].decisions[0].threshold == "70%"


def test_rejects_ungrounded_quote():
    e = base_ext()
    e.statements[0].quote = "We have 1,000,000 members."
    c = C.compile_extraction(e, doc_of(TXT))
    r = next(r for r in c["statements"] if r["id"] == "s1")
    assert r["status"] == "rejected" and "not found" in r["reason"]


def test_rejects_value_missing_from_quote():
    e = base_ext()
    e.statements[2].value = "350"
    c = C.compile_extraction(e, doc_of(TXT))
    assert next(r for r in c["statements"] if r["id"] == "s3")["status"] == "rejected"


def test_rejects_missing_quote_for_document_statement_but_not_user_entry():
    e = base_ext()
    e.statements[0].quote = None
    assert C.compile_extraction(e, doc_of(TXT))["statements"][0]["status"] == "rejected"
    e.statements[0].origin = "user"
    assert C.compile_extraction(e, doc_of(TXT))["statements"][0]["status"] == "compiled"


@pytest.mark.parametrize("q,v,msg", [("observed_positive_rate", "85", "not a rate"), ("observed_positive_rate", "185%", "between"),
                                     ("observed_count", "40.5", "whole"), ("observed_count", "abc", "number")])
def test_rejects_malformed_values(q, v, msg):
    e = ext([{"id": "all", "label": "A", "parent": None}], [st("s1", "all", q, v, origin="user")])
    r = C.compile_extraction(e, None)["statements"][0]
    assert r["status"] == "rejected" and msg in r["reason"]


def test_conclusions_are_tests_not_facts():
    e = base_ext()
    e.statements.append(Extraction.model_validate({"groups": [{"id": "all", "label": "x"}], "statements": [
        st("c1", "all", "population_positive_rate", "85%", None, role="conclusion", origin="user")]}).statements[0])
    c = C.compile_extraction(e, doc_of(TXT))
    assert [x.id for x in c["conclusions"]] == ["c1"] and "c1" not in [x.id for x in c["spec"].claims]
    ev = C.evaluate(c["spec"], c["conclusions"])
    assert ev["status"] == "sat" and ev["conclusions"]["c1"]["verdict"] == "not_established"
    assert ev["conclusions"]["c1"]["holds_verified"] and ev["conclusions"]["c1"]["fails_verified"]
    assert ev["decisions"]["target"]["verdict"] == "not_established"


def test_contradicted_and_supported_conclusions():
    e = base_ext()
    extra = Extraction.model_validate({"groups": [{"id": "all", "label": "x"}], "statements": [
        st("c1", "all", "population_positive_rate", "20%", None, role="conclusion", origin="user"),
        st("c2", "all", "population_positive_rate", "30%", None, role="conclusion", op=">=", origin="user")]}).statements
    e.statements.extend(extra)
    c = C.compile_extraction(e, doc_of(TXT))
    ev = C.evaluate(c["spec"], c["conclusions"])
    assert ev["conclusions"]["c1"]["verdict"] == "contradicted"     # at least 340 of 1000 positive
    assert ev["conclusions"]["c2"]["verdict"] == "supported"


def test_invalid_hierarchy():
    e = ext([{"id": "a", "label": "A", "parent": "b"}, {"id": "b", "label": "B", "parent": "a"}], [])
    assert C.compile_extraction(e, None)["status"] == "invalid"
    e = ext([{"id": "a", "label": "A", "parent": "zzz"}], [])
    assert C.compile_extraction(e, None)["status"] == "invalid"


def test_insufficient_evidence_when_nothing_compiles():
    e = ext([{"id": "a", "label": "A", "parent": None}], [st("s1", "a", "population_size", "10", "nowhere")])
    assert C.compile_extraction(e, doc_of("text")).get("status") == "insufficient_evidence"


def test_partition_flags_default_false_and_stated_true():
    groups = [{"id": "all", "label": "All"}, {"id": "a", "label": "A", "parent": "all"}, {"id": "b", "label": "B", "parent": "all"}]
    sts = [st("s1", "all", "population_size", "10", origin="user")]
    c = C.compile_extraction(ext(groups, sts), None)
    p = next(r for r in c["spec"].relations if r.kind == "partition" and r.whole == "all")
    assert (p.exclusive, p.exhaustive) == (False, False)
    keys = [d.key for d in C.dimensions(ext(groups, sts))]
    assert "exclusive:all" in keys and "exhaustive:all" in keys
    e2 = ext(groups, sts, partitions=[{"parent": "all", "exclusive": "stated", "exhaustive": "stated", "quote": "q"}])
    p = next(r for r in C.compile_extraction(e2, None)["spec"].relations if r.kind == "partition" and r.whole == "all")
    assert (p.exclusive, p.exhaustive) == (True, True)
    assert not [d for d in C.dimensions(e2) if d.kind in ("exclusive", "exhaustive")]
    # "stated" without a quote is not trusted
    e3 = ext(groups, sts, partitions=[{"parent": "all", "exclusive": "stated", "exhaustive": "denied", "quote": None}])
    assert [d.key for d in C.dimensions(e3) if d.kind in ("exclusive", "exhaustive")] == ["exclusive:all"]


def test_similarly_named_populations_are_not_merged():
    groups = [{"id": "students", "label": "Students"}, {"id": "all_students", "label": "All students"}]
    sts = [st("s1", "students", "population_size", "100", origin="user"), st("s2", "all_students", "population_size", "120", origin="user")]
    c = C.compile_extraction(ext(groups, sts), None)
    assert mc.solve(c["spec"])["status"] == "sat"      # never assumed identical, so no conflict


def test_period_mismatch_excluded_by_default_and_material_choice():
    groups = [{"id": "all", "label": "All"}]
    sts = [st("s1", "all", "population_size", "100", period="2025", origin="user"),
           st("s2", "all", "population_positive_rate", "50%", period="2025", origin="user"),
           st("s3", "all", "population_positive_rate", "70%", period="2024", origin="user")]
    e = ext(groups, sts)
    c = C.compile_extraction(e, None)
    assert next(r for r in c["statements"] if r["id"] == "s3")["status"] == "excluded"
    cl = C.clarify(e, None)
    assert cl["material"] == ["period:2024"]
    c2 = C.compile_extraction(e, None, {"period:2024": "include"})
    assert mc.solve(c2["spec"])["status"] == "unsat"


def test_scope_alternative_changes_constraint_target():
    e = Extraction.model_validate(json.loads((presets._dir() / "ambiguous-denominator.reference.json").read_text()))
    c = C.compile_extraction(e, None, {"scope:s3": "alternative"})
    r = next(r for r in c["statements"] if r["id"] == "s3")
    assert r["interpreted_as"] == "population_positive_rate" and r["engine_group"] == "customers"


def test_unknown_choice_values_fall_back_to_default():
    c = C.compile_extraction(base_ext(), doc_of(TXT), {"rounding": "banana", "nonsense": "x"})
    assert c["choices"]["rounding"] == "nearest"


def test_repaired_spec_requires_conflict_member():
    e = presets.reference_extraction("halvern")
    d = STORE.builtin_documents[presets.doc_id("halvern")]
    c = C.compile_extraction(e, d)
    res = mc.solve(c["spec"])
    with pytest.raises(C.CompileError):
        C.repaired_spec(c["spec"], res, {"type": "set_aside", "claim_id": "s1"})
    new, ch = C.repaired_spec(c["spec"], res, {"type": "minimum_correction", "index": 0})
    assert "HYPOTHETICAL" in new.title and mc.solve(new)["status"] == "sat"
    assert c["spec"].title != new.title       # original model untouched


def test_conditional_scenarios_bounded():
    dims = [{"key": f"k{i}", "options": [{"id": "a"}, {"id": "b"}]} for i in range(3)]
    with pytest.raises(C.CompileError):
        C.conditional_scenarios(dims)
    assert len(C.conditional_scenarios(dims[:2])) == 4


@pytest.mark.parametrize("pid", PRESET_IDS)
def test_preset_material_questions_match_ground_truth(pid):
    p = presets.get(pid)
    cl = C.clarify(presets.reference_extraction(pid), STORE.builtin_documents[presets.doc_id(pid)])
    assert sorted(cl["material"]) == sorted(p["expected"]["material"])
    assert cl["base"]["status"] == p["expected"]["default_status"] or (pid == "halvern" and cl["base"]["status"] == "unsat")
    if "confirmed_choices" in p["expected"]:
        c2 = C.compile_extraction(presets.reference_extraction(pid), STORE.builtin_documents[presets.doc_id(pid)], p["expected"]["confirmed_choices"])
        ev = C.evaluate(c2["spec"], c2["conclusions"])
        if "confirmed_status" in p["expected"]:
            assert ev["status"] == p["expected"]["confirmed_status"]
        if "confirmed_decision" in p["expected"]:
            assert ev["decisions"]["target"]["verdict"] == p["expected"]["confirmed_decision"]


def test_money_parsing():
    assert money("40 EUR") == 40 and money("€250,000") == 250000 and money("-5") is None and money("12.5") is None


# ---------------------------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------------------------
def _run_preset(pid, choices=None, repair="expected", sid="p3orch-session", **kw):
    p = presets.get(pid)
    inv = O.create(sid, document_id=presets.doc_id(pid), mode="reference", preset_id=pid,
                   dataset_id=presets.dataset_id(pid) if p.get("dataset") else None, **kw)
    O.run_until_pause(inv)
    assert inv.state == "awaiting_confirmation"
    O.confirm(inv, choices or {})
    O.run_until_pause(inv)
    if inv.state == "awaiting_repair_confirmation":
        opt = p["expected"].get("repair") if repair == "expected" else repair
        O.confirm_repair(inv, opt)
        O.run_until_pause(inv)
    return inv


@pytest.mark.parametrize("pid", PRESET_IDS)
def test_every_preset_completes_with_agreeing_engines(pid):
    inv = _run_preset(pid)
    assert inv.state == "completed", (inv.state, inv.error)
    assert not [c for c in inv.checks if c["status"] == "fail"]
    assert inv.report["summary_validation"]["status"] == "pass"
    vc = inv.ctx.results["verify_certificate"]
    assert vc["all_verified"]
    exp = presets.get(pid)["expected"]
    if "decision" in exp:
        assert inv.ctx.results["generate_feasible_world"]["verdict"] == exp["decision"]
    if "required_unknown_positives" in exp:
        assert inv.ctx.results["calculate_tipping_point"]["required_unknown_positives"] == exp["required_unknown_positives"]
    for cid, v in exp.get("conclusions", {}).items():
        tc = inv.ctx.results["test_report_conclusions"]
        assert (tc.get("hypothetical") or tc["original"])[cid]["verdict"] == v


def test_halvern_signature_story():
    inv = _run_preset("halvern")
    R = inv.ctx.results
    assert inv.ctx.mc_original["status"] == "unsat" and "s15" in R["identify_conflicting_constraints"]["claims"]
    assert R["calculate_identification_bounds"]["positives_min"] == 552 and R["calculate_identification_bounds"]["positives_max"] == 2352
    assert R["calculate_tipping_point"]["required_unknown_positives"] == 1488
    assert inv.ctx.repaired is not None and "HYPOTHETICAL" in inv.ctx.repaired.title
    assert inv.report["verdict"]["code"] == "contradiction_not_established"
    assert any(f["id"] == "scope_s16" for f in inv.report["findings"])
    # step records carry provenance hashes
    done = [s for s in inv.steps if s.get("status") == "done" and s["kind"] == "tool"]
    assert done and all(len(s["output_sha256"]) == 64 for s in done)


def test_no_worlds_from_an_inconsistent_model_when_correction_declined():
    inv = _run_preset("halvern", repair=None)
    assert inv.state == "completed"
    assert "generate_feasible_world" not in inv.ctx.results and "calculate_identification_bounds" not in inv.ctx.results
    assert inv.report["verdict"]["code"] == "contradiction"


def test_waiting_and_terminal_states_block_advance():
    inv = O.create("p3orch-block", document_id=presets.doc_id("halvern"), mode="reference", preset_id="halvern")
    O.run_until_pause(inv)
    with pytest.raises(O.InvestigationError):
        O.advance(inv)
    O.cancel(inv)
    assert inv.state == "cancelled"
    with pytest.raises(O.InvestigationError):
        O.advance(inv)


def test_concurrent_advance_is_rejected():
    inv = O.create("p3orch-conc", document_id=presets.doc_id("halvern"), mode="reference", preset_id="halvern")
    inv.lock.acquire()
    try:
        with pytest.raises(O.InvestigationError):
            O.advance(inv)
    finally:
        inv.lock.release()


def test_changing_an_assumption_invalidates_results():
    inv = _run_preset("employee-aggregation")
    assert inv.ctx.mc_original["status"] == "sat"
    rev = inv.revision
    O.confirm(inv, {"exclusive:company": "yes", "exhaustive:company": "yes"})
    assert inv.revision == rev + 1 and inv.report is None and "solve_multi_claim_consistency" not in inv.ctx.results
    O.run_until_pause(inv)
    assert inv.state == "awaiting_repair_confirmation" and inv.ctx.mc_original["status"] == "unsat"
    assert "s4" in inv.waiting["set_aside_options"]


def test_bad_repair_option_rejected():
    inv = O.create("p3orch-rep", document_id=presets.doc_id("halvern"), mode="reference", preset_id="halvern")
    O.run_until_pause(inv)
    O.confirm(inv, {})
    O.run_until_pause(inv)
    with pytest.raises(O.InvestigationError):
        O.confirm_repair(inv, {"type": "set_aside", "claim_id": "s1"})
    assert inv.state == "awaiting_repair_confirmation"


def test_quota_exhaustion_is_recoverable_with_reference(monkeypatch):
    fake = Fake(exc=ProviderError("quota_exceeded", "quota used up", 429))
    monkeypatch.setattr(O, "get_provider", lambda: fake)
    inv = O.create("p3orch-quota", document_id=presets.doc_id("halvern"), mode="ai", preset_id="halvern", consent=True)
    O.run_until_pause(inv)
    assert inv.state == "quota_exhausted" and inv.error["recoverable"]
    O.retry(inv, mode="reference")
    O.run_until_pause(inv)
    assert inv.state == "awaiting_confirmation" and inv.ctx.extraction_meta["source"] == "reference"


def test_provider_failure_state(monkeypatch):
    monkeypatch.setattr(O, "get_provider", lambda: Fake(exc=ProviderError("provider_error", "down", 502)))
    inv = O.create("p3orch-prov", document_id=presets.doc_id("halvern"), mode="ai", preset_id="halvern", consent=True)
    O.run_until_pause(inv)
    assert inv.state == "provider_failure"


def test_ai_extraction_with_fake_provider_and_invalid_output(monkeypatch):
    payload = json.loads((presets._dir() / "halvern.reference.json").read_text())
    monkeypatch.setattr(O, "get_provider", lambda: Fake(payload))
    inv = O.create("p3orch-ai", document_id=presets.doc_id("halvern"), mode="ai", preset_id="halvern", consent=True)
    O.run_until_pause(inv)
    assert inv.state == "awaiting_confirmation" and inv.ai_calls[0]["purpose"] == "extraction"
    assert all(s.origin == "ai" for s in inv.ctx.extraction.statements)
    monkeypatch.setattr(O, "get_provider", lambda: Fake({"groups": []}))
    inv2 = O.create("p3orch-ai", document_id=presets.doc_id("halvern"), mode="ai", preset_id="halvern", consent=True)
    O.run_until_pause(inv2)
    assert inv2.state == "provider_failure"


def test_ai_planner_output_is_validated(monkeypatch):
    payload = json.loads((presets._dir() / "university-nonresponse.reference.json").read_text())
    plan = {"tools": [{"name": "rm -rf /", "reason": "x"}, {"name": "calculate_tipping_point", "reason": "threshold"},
                      {"name": "compare_decision_strategies", "reason": "costs"}, {"name": "generate_certificate", "reason": "x"}]}

    class Two(Fake):
        def generate_json(self, system, user, schema, model=None):
            self.calls += 1
            return AIResponse(payload if self.calls == 1 else plan, "", "fake-1", {"total_tokens": 1}, 1.0)
    fake = Two()
    monkeypatch.setattr(O, "get_provider", lambda: fake)
    inv = O.create("p3orch-plan", document_id=presets.doc_id("university-nonresponse"), mode="ai", preset_id="university-nonresponse",
                   consent=True, ai_planner=True)
    O.run_until_pause(inv)
    O.confirm(inv, {})
    O.advance(inv)   # plan
    names = [t["name"] for t in inv.plan["tools"]]
    assert inv.plan["source"] == "ai"
    assert "calculate_tipping_point" in names and "solve_multi_claim_consistency" in names      # mandatory added
    assert {d["name"] for d in inv.plan["dropped"]} == {"rm -rf /", "generate_certificate"}
    assert names.index("solve_multi_claim_consistency") < names.index("calculate_tipping_point")   # prerequisites first


def test_consent_required_for_ai_modes():
    with pytest.raises(O.InvestigationError):
        O.create("p3orch-consent", document_id=presets.doc_id("halvern"), mode="ai", preset_id="halvern")
    with pytest.raises(O.InvestigationError):
        O.create("p3orch-consent", document_id=presets.doc_id("halvern"), mode="reference", preset_id="halvern", ai_planner=True)


def test_ephemeral_sessions_cannot_create():
    with pytest.raises(O.InvestigationError):
        O.create("ephemeral-abc", document_id=presets.doc_id("halvern"), mode="reference", preset_id="halvern")


def test_prompt_injection_flagged_not_followed():
    inv = _run_preset("ambiguous-denominator")
    assert inv.ctx.extraction.document_contains_instructions
    assert inv.ctx.results["inspect_document"]["instruction_like_text"]
    assert inv.report["verdict"]["code"] == "not_established"     # not "verified"


def test_unanswered_material_question_is_reported_as_conditional():
    inv = _run_preset("ambiguous-denominator")
    cond = inv.report["conditional_on"]
    assert [c["key"] for c in cond] == ["scope:s3"] and "established" in cond[0]["if_otherwise"]


def test_user_edit_marks_statements_and_reruns():
    inv = O.create("p3orch-edit", document_id=presets.doc_id("university-nonresponse"), mode="reference", preset_id="university-nonresponse")
    O.run_until_pause(inv)
    e = inv.ctx.extraction.model_copy(deep=True)
    e.statements[2].value = "300"
    O.edit_extraction(inv, e)
    assert inv.ctx.extraction.statements[2].origin == "user" and inv.ctx.extraction.statements[0].origin == "reference"
    O.run_until_pause(inv)
    r = next(r for r in inv.ctx.clarify["compiled"]["statements"] if r["id"] == "s3")
    assert r["status"] == "compiled" and r["origin"] == "user"


def test_manual_mode_and_auto_confirm():
    e = presets.reference_extraction("university-nonresponse")
    inv = O.create("p3orch-man", document_id=presets.doc_id("university-nonresponse"), mode="user", extraction=e, auto_confirm=True)
    O.run_until_pause(inv)
    assert inv.state == "completed" and all(s.origin == "user" for s in inv.ctx.extraction.statements)


def test_step_limit_and_no_loops():
    inv = _run_preset("halvern")
    assert len(inv.steps) < O.MAX_STEPS
    names = [s["name"] for s in inv.steps if s["kind"] == "tool"]
    assert len(names) == len(set(names))


def test_registry_has_typed_tools():
    assert len(TOOLS) >= 29
    for t in TOOLS.values():
        d = t.describe()
        assert d["input_schema"]["type"] == "object" and d["requires"] is not None


# ---------------------------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------------------------
def _api_run(pid="halvern", h=H):
    r = client.post("/api/investigations", json={"preset_id": pid, "mode": "reference"}, headers=h)
    assert r.status_code == 200
    iid = r.json()["id"]
    for _ in range(80):
        j = client.post(f"/api/investigations/{iid}/run", headers=h).json()["investigation"]
        if j["state"] == "awaiting_confirmation":
            client.post(f"/api/investigations/{iid}/confirm", json={"choices": {}}, headers=h)
        elif j["state"] == "awaiting_repair_confirmation":
            client.post(f"/api/investigations/{iid}/repair", json={"option": {"type": "set_aside", "claim_id": "s15"}}, headers=h)
        elif j["terminal"]:
            return iid, j
    raise AssertionError("did not finish")


def test_api_full_run_report_and_certificates():
    iid, j = _api_run()
    assert j["state"] == "completed"
    rep = client.get(f"/api/investigations/{iid}/report", headers=H).json()
    assert rep["verdict"]["code"] == "contradiction_not_established" and "results" in rep
    md = client.get(f"/api/investigations/{iid}/report.md", headers=H)
    assert md.status_code == 200 and md.text.startswith("# Investigation report")
    certs = client.get(f"/api/investigations/{iid}/certificates", headers=H).json()
    assert len(certs) == 4
    v = client.post("/api/certificates/verify", json=certs[1]["certificate"]).json()
    assert v["exit_code"] == 0


def test_api_session_isolation_and_errors():
    iid, _ = _api_run()
    assert client.get(f"/api/investigations/{iid}", headers={"X-MW-Session": "someone-else-123"}).status_code == 404
    assert client.post("/api/investigations", json={"preset_id": "halvern", "mode": "ai"}, headers=H).status_code == 400
    assert client.post("/api/investigations", json={"preset_id": "nope"}, headers=H).status_code == 404
    assert client.post("/api/investigations", json={"preset_id": "halvern"}).status_code == 400     # no session header
    assert client.post(f"/api/investigations/{iid}/advance", headers=H).status_code == 409           # ended
    assert client.post(f"/api/investigations/{iid}/repair", json={"option": {"x": "y" * 400}}, headers=H).status_code == 422


def test_api_presets_tools_disclosure_compile():
    ps = client.get("/api/investigations/presets").json()
    assert ps[0]["id"] == "halvern" and len(ps) >= 6
    tools = client.get("/api/investigations/tools").json()
    assert len(tools["tools"]) >= 29 and "awaiting_confirmation" in tools["states"]
    d = client.post("/api/investigations/disclosure", json={"document_id": presets.doc_id("halvern"), "dataset_id": presets.dataset_id("halvern")},
                    headers=H).json()
    assert d["rows_sent"] == 0 and "Individual data rows" in d["not_sent"]
    e = json.loads((presets._dir() / "rounded-quality.reference.json").read_text())
    r = client.post("/api/compiler/compile", json={"extraction": e, "document_id": presets.doc_id("rounded-quality")}, headers=H).json()
    assert r["material"] == ["rounding"] and r["base"]["status"] == "sat"
    gt = client.get("/api/investigations/presets/halvern/ground-truth").json()
    assert gt["expected"]["required_unknown_positives"] == 1488


def test_api_parallel_investigations_are_independent():
    out = []

    def go(i):
        out.append(_api_run("university-nonresponse", {"X-MW-Session": f"p3par-session-{i}"})[1]["state"])
    ts = [threading.Thread(target=go, args=(i,)) for i in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert out == ["completed"] * 4


# --- deterministic denominator safeguard (added after the first live P3 run showed the AI reading
# "90% of customers" as population-wide when only 1,000 of 4,000 responded) -------------------------
def _elstree(quote="90% of customers are satisfied with Elstree Energy.", quantity="population_positive_rate", value="90%", flagged=False):
    from app.ai.extract_mc import Extraction
    doc = ("Elstree Energy supplies 4,000 customers.\nOur latest survey received 1,000 responses.\n" + quote +
           "\nOur customer pledge is met when at least 80% of customers are satisfied.")
    e = {"title": "Elstree", "outcome_label": "satisfied", "groups": [{"id": "customers", "label": "customers"}],
         "statements": [{"id": "s1", "group": "customers", "quantity": "population_size", "op": "=", "value": "4,000", "quote": "Elstree Energy supplies 4,000 customers."},
                        {"id": "s2", "group": "customers", "quantity": "observed_count", "op": "=", "value": "1,000", "quote": "Our latest survey received 1,000 responses."},
                        {"id": "s3", "group": "customers", "quantity": quantity, "op": "=", "value": value, "quote": quote}],
         "decision": {"group": "customers", "op": ">=", "threshold": "80%", "label": "pledge", "quote": "Our customer pledge is met when at least 80% of customers are satisfied."},
         "ambiguities": ([{"kind": "scope", "target": "s3", "question": "respondents or all?", "quote": quote}] if flagged else [])}
    return Extraction.model_validate(e)


def test_safeguard_asks_scope_when_ai_reads_survey_rate_as_population_wide():
    from app.engines import compiler as C
    r = C.clarify(_elstree(), None, {})
    assert r["material"] == ["scope:s3"]
    assert r["base"]["decisions"]["target"]["verdict"] == "not_established"      # conservative default
    dim = next(d for d in r["dimensions"] if d["key"] == "scope:s3")
    assert dim["origin"] == "compiler" and dim["default"] == "alternative"
    # the user can confirm the wider reading; then the pledge is met
    assert C.clarify(_elstree(), None, {"scope:s3": "as_extracted"})["base"]["decisions"]["target"]["verdict"] == "established"


def test_safeguard_records_the_conservative_assumption():
    from app.engines import compiler as C
    out = C.compile_extraction(_elstree())
    a = next(x for x in out["assumptions"] if x["key"] == "scope:s3")
    assert a["origin"] == "default" and "conservatively" in a["text"]


@pytest.mark.parametrize("quote", ["90% of all customers are satisfied with Elstree Energy.",
                                   "90% of our 4,000 customers are satisfied with Elstree Energy.",
                                   "90% of every customer group are satisfied with Elstree Energy."])
def test_safeguard_respects_explicit_whole_population_wording(quote):
    from app.engines import compiler as C
    r = C.clarify(_elstree(quote=quote), None, {})
    assert not any(d["key"] == "scope:s3" for d in r["dimensions"])


def test_safeguard_not_triggered_for_respondent_rates_or_complete_data():
    from app.engines import compiler as C
    assert not any(d["key"].startswith("scope") for d in C.clarify(_elstree(quantity="observed_positive_rate"), None, {})["dimensions"])


def test_safeguard_does_not_duplicate_an_ai_flagged_scope_question():
    from app.engines import compiler as C
    dims = [d for d in C.clarify(_elstree(flagged=True), None, {})["dimensions"] if d["key"] == "scope:s3"]
    assert len(dims) == 1 and dims[0]["origin"] == "ai"


def test_safeguard_never_overrides_user_entered_statements():
    from app.engines import compiler as C
    from app.ai.extract_mc import Extraction
    e = _elstree().model_dump()
    e["statements"][2]["origin"] = "user"
    assert not any(d["key"] == "scope:s3" for d in C.clarify(Extraction.model_validate(e), None, {})["dimensions"])


def test_ai_flagged_population_reading_also_defaults_conservatively():
    """Second live P3 run: Gemini flagged '88% of customers' itself; the default must still be respondents only."""
    from app.engines import compiler as C
    r = C.clarify(_elstree(flagged=True), None, {})
    d = next(x for x in r["dimensions"] if x["key"] == "scope:s3")
    assert d["origin"] == "ai" and d["default"] == "alternative"
    assert r["base"]["decisions"]["target"]["verdict"] == "not_established"


def test_ai_flagged_respondent_reading_keeps_its_default():
    from app.engines import compiler as C
    r = C.clarify(_elstree(quantity="observed_positive_rate", flagged=True), None, {})
    assert next(x for x in r["dimensions"] if x["key"] == "scope:s3")["default"] == "as_extracted"


def test_number_formatting_never_relies_on_fraction_format_support():
    """format(Fraction, ',') raises before Python 3.13; production runs 3.12."""
    from fractions import Fraction
    from app.engines.compiler import _fmt
    from app.investigation.report import fint
    assert _fmt(Fraction(4000)) == "4,000" and fint(Fraction(1488)) == "1,488" and fint(None) == "—"
    import inspect
    from app.engines import compiler, consistency
    from app.investigation import report
    for mod in (compiler, consistency, report):
        src = inspect.getsource(mod)
        # every thousands-separator format in these modules is applied to an int() or to a known-int field
        assert "min(known):," not in src and "max(sizes):," not in src
