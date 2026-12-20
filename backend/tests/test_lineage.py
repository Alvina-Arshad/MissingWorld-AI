"""Evidence Dependency Graph: lineage, impact analysis and staleness over a recorded session."""
import pytest
from fastapi.testclient import TestClient

from app.demos import load_builtins
from app.engines import lineage as L
from app.main import app

load_builtins()
A0 = {"missing_rate_min": 0, "missing_rate_max": 1, "assumed_missing_rate": None, "group_bounds": [],
      "treat_invalid_as_unknown": True, "rounding_mode": "half_up"}


@pytest.fixture()
def c():
    return TestClient(app)


def H(sid):
    return {"X-MW-Session": sid}


def _req(c, sid, **ass):
    d = c.get("/api/demos/aldermoor", headers=H(sid)).json()
    return {"claim": {**d["claim"], "status": "confirmed"}, "mapping": d["mapping"], "assumptions": {**A0, **ass}}


def _session(c, sid):
    req = _req(c, sid)
    assert c.post("/api/analysis", json=req, headers=H(sid)).status_code == 200
    adv = c.post("/api/adversarial/plan", json={"analysis": req, "objective": "min_changes", "reference": "observed_rate"}, headers=H(sid)).json()
    cert = c.post("/api/certificates/adversarial", json={"problem": adv["problem"]}, headers=H(sid))
    assert cert.status_code == 200, cert.text
    return req, adv, cert.json()


def _by_kind(g, kind):
    return [n for n in g["nodes"] if n["kind"] == kind]


def test_graph_links_certificate_to_the_result_it_certifies(c):
    sid = "lin-test-000000001"
    _, adv, cert = _session(c, sid)
    g = c.get("/api/lineage", headers=H(sid)).json()
    assert g["counts"]["stale"] == 0
    certs = _by_kind(g, "certificate")
    assert len(certs) == 1 and certs[0]["data"]["problem_id"] == cert["investigation_id"]
    cx = _by_kind(g, "counterexample")[0]
    assert {"source": cx["id"], "target": certs[0]["id"], "relation": "verified_by"} in g["edges"]
    # lineage of the certificate reaches the datasets, the claim and the assumption it rests on
    lin = {x["id"] for x in L.lineage(g, certs[0]["id"])}
    kinds = {n["kind"] for n in g["nodes"] if n["id"] in lin}
    assert {"counterexample", "calculation", "claim", "dataset", "column", "population", "assumption", "constraint"} <= kinds


def test_impact_of_an_assumption_reaches_verdict_and_certificate(c):
    sid = "lin-test-000000002"
    _session(c, sid)
    g = c.get("/api/lineage", headers=H(sid)).json()
    a = _by_kind(g, "assumption")[0]
    hit = {n["kind"] for n in g["nodes"] if n["id"] in {x["id"] for x in L.impact(g, a["id"])}}
    assert {"calculation", "verdict", "counterexample", "certificate"} <= hit
    t = c.get(f"/api/lineage/{a['id']}/trace", headers=H(sid)).json()
    assert len(t["impact"]) >= 4 and t["lineage"] == []


def test_changing_an_assumption_makes_earlier_results_stale(c):
    sid = "lin-test-000000003"
    _session(c, sid)
    req2 = _req(c, sid, missing_rate_min=0.5, missing_rate_max=1)
    assert c.post("/api/analysis", json=req2, headers=H(sid)).status_code == 200
    g = c.get("/api/lineage", headers=H(sid)).json()
    stale = {n["kind"] for n in g["nodes"] if n["stale"]}
    assert {"counterexample", "certificate", "verdict", "calculation"} <= stale
    current = [n for n in _by_kind(g, "verdict") if not n["stale"]]
    assert len(current) == 1 and current[0]["data"]["input_hash"] == g["current_input_hash"]
    assert any(e["relation"] == "invalidated_by" for e in g["edges"])
    # datasets are unchanged by an assumption edit and stay current
    assert not any(n["stale"] for n in _by_kind(g, "dataset"))


def test_sessions_are_isolated_and_unknown_nodes_404(c):
    _session(c, "lin-test-000000004")
    g = c.get("/api/lineage", headers=H("lin-test-000000005")).json()
    assert g["nodes"] == [] and g["current_input_hash"] is None
    assert c.get("/api/lineage/nope/trace", headers=H("lin-test-000000004")).status_code == 404


def test_pure_builder_on_synthetic_events():
    ev = [{"seq": 1, "kind": "multiclaim_run", "payload": {"spec_sha256": "ab" * 32, "title": "T", "status": "unsat"}},
          {"seq": 2, "kind": "certificate_issued", "payload": {"kind": "multiclaim", "digest": "cd" * 32, "investigation_id": ("ab" * 32)[:16]}},
          {"seq": 3, "kind": "certificate_issued", "payload": {"kind": "decision", "digest": "ef" * 32, "investigation_id": "0" * 16}}]
    g = L.build(ev)
    certs = {n["id"]: n for n in _by_kind(g, "certificate")}
    linked = [e for e in g["edges"] if e["relation"] == "verified_by"]
    assert len(linked) == 1
    assert sum(1 for n in certs.values() if n["data"].get("unlinked")) == 1
    assert g["counts"]["stale"] == 0          # nothing tied to an investigation, so nothing can be stale
