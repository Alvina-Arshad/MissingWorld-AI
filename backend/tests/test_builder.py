"""Interactive Scenario Builder: specs built from subgroup numbers, solver-confirmed contradictions."""
from fractions import Fraction

import pytest
from fastapi.testclient import TestClient

from app.engines import multiclaim as mc
from app.engines import scenario_builder as sb
from app.main import app

client = TestClient(app)


@pytest.mark.parametrize("domain", list(sb.DOMAINS))
def test_every_domain_builds_a_consistent_synthetic_spec(domain):
    req = sb.defaults(domain)
    spec = sb.build(req)
    assert spec.synthetic and "synthetic" in spec.title
    assert mc.solve(spec)["status"] == "sat"


def test_employee_signature_example_contradiction():
    req = sb.defaults("employee").model_copy(update={"overall_rate": "85%"})
    assert sb.weighted_rate(req.groups) == Fraction(74, 100)       # 600 x 90% + 400 x 50% = 740 of 1,000
    r = mc.solve(sb.build(req))
    assert r["status"] == "unsat" and "r_all" in (r.get("conflict") or {}).get("claims", [])
    ok = req.model_copy(update={"overall_rate": "74%"})
    assert mc.solve(sb.build(ok))["status"] == "sat"


def test_dropping_exclusivity_changes_what_is_possible():
    base = sb.defaults("employee")
    # Exclusive and exhaustive: the overall rate is exactly 74%, so 78% is impossible.
    assert mc.solve(sb.build(base.model_copy(update={"overall_rate": "78%"})))["status"] == "unsat"
    loose = {"exclusive": False, "exhaustive": False}
    # Overlap allowed: Operations alone has 200 dissatisfied, so at most 80% overall; 78% is possible, 85% is not.
    assert mc.solve(sb.build(base.model_copy(update={"overall_rate": "78%", **loose})))["status"] == "sat"
    assert mc.solve(sb.build(base.model_copy(update={"overall_rate": "85%", **loose})))["status"] == "unsat"


def test_introduced_contradiction_is_minimal_and_solver_confirmed():
    req = sb.defaults("university").model_copy(update={"overall_rate": f"{float(sb.weighted_rate(sb.defaults('university').groups) * 100):g}%"})
    spec = sb.build(req)
    assert mc.solve(spec)["status"] == "sat"
    out = sb.introduce_contradiction(spec)
    assert out["status"] == "introduced" and abs(out["shift_pp"]) == 1
    assert mc.solve(mc.MCSpec(**out["spec"]))["status"] == "unsat"
    # the original spec is untouched
    assert mc.solve(spec)["status"] == "sat"


def test_no_overall_rate_means_no_single_shift_breaks_it():
    spec = sb.build(sb.defaults("customer"))
    out = sb.introduce_contradiction(spec, max_pp=3)
    assert out["status"] == "not_found"


def test_rounded_rates_tolerate_small_differences():
    req = sb.defaults("employee").model_copy(update={"overall_rate": "74%", "rounding": "nearest",
                                                      "groups": [sb.BGroup(label="Eng", size=600, rate="90%"), sb.BGroup(label="Ops", size=400, rate="51%")]})
    # 600 x [89.5%, 90.5%) + 400 x [50.5%, 51.5%) can total 74% after rounding
    assert mc.solve(sb.build(req))["status"] == "sat"


def test_api_build_contradict_and_validation():
    d = client.get("/api/builder/domains").json()
    assert len(d) == 6 and all(x["synthetic"] for x in d)
    b = client.post("/api/builder/build", json={"domain": "employee", "overall_rate": "85%"}, headers={"X-MW-Session": "builder-test-0001"}).json()
    assert b["result"]["status"] == "unsat" and b["implied_overall_rate"]["exact"] == "37/50"
    c = client.post("/api/builder/contradict", json={"domain": "quality", "overall_rate": "98.25%"}).json()
    assert c["status"] == "introduced" and c["result"]["status"] == "unsat"
    bad = client.post("/api/builder/build", json={"domain": "employee", "overall_rate": "140%"})
    assert bad.status_code == 422
    assert client.post("/api/builder/build", json={"domain": "nope"}).status_code == 422
    tl = client.get("/api/replay/timeline", headers={"X-MW-Session": "builder-test-0001"}).json()
    assert any(e["kind"] == "multiclaim_run" and e["payload"].get("source") == "scenario_builder" for e in tl["events"])
