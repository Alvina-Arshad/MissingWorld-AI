"""Multi-Claim Reality Engine: presets, edge cases and agreement with enumeration."""
import random
from fractions import Fraction

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.engines import mc_reference as ref
from app.engines import multiclaim as mc
from app.main import app

client = TestClient(app)


def spec(**kw):
    base = {"groups": [{"id": "all", "label": "All"}], "claims": [], "decisions": []}
    base.update(kw)
    return mc.MCSpec(**base)


# --- signature example -------------------------------------------------------
def test_signature_employee_contradiction_is_derived_not_assumed():
    r = mc.solve(mc.preset("employee-contradiction"))
    assert r["status"] == "unsat"
    sub = r["substantive_conflict"]
    assert sub is not None and set(sub["claims"]) == {"eng_n", "ops_n", "ops_rate", "overall"}
    ex = r["conflict"]["explanations"]["overall"]
    assert ex["basis"] == "all other claims"
    assert ex["n"]["min"] == ex["n"]["max"] == 1000          # 600 + 400, from the partition
    assert ex["q"]["min"] == ex["q"]["max"] == 740           # 540 + 200
    assert Fraction(ex["rate_min"]) == Fraction(74, 100)
    assert Fraction(ex["gap_pp_from_stated_value"]) == 11    # 85% stated vs 74% implied
    assert "11 percentage points" in ex["explanation"]


def test_signature_minimum_repair_is_hypothetical_and_verified():
    r = mc.solve(mc.preset("employee-contradiction"))
    rp = r["repair"]
    assert rp["status"] == "optimal" and Fraction(rp["objective"]) == 110
    first = rp["repairs"][0]
    assert first["verified"]
    assert len(rp["repairs"]) > 1                            # several equally cheap repairs exist
    for alt in rp["repairs"]:
        assert alt["verified"]
        assert sum(c["adjustment"] for c in alt["changes"]) == 110
    assert "not verified replacements" in rp["note"]
    # hard claims are never adjusted
    hard = {c.id for c in mc.preset("employee-contradiction").claims if c.hard}
    assert not any(c["claim_id"] in hard for alt in rp["repairs"] for c in alt["changes"])


def test_eighty_five_percent_impossible_even_if_engineering_were_fully_satisfied():
    s = mc.preset("employee-contradiction")
    s.claims = [c for c in s.claims if c.id != "eng_rate"]
    r = mc.solve(s)
    assert r["status"] == "unsat"     # (600 + 200) / 1000 = 80% < 85%


# --- rounding ----------------------------------------------------------------
def test_rounded_percentages_are_intervals_not_equalities():
    s = mc.preset("rounded-feasible")
    assert mc.solve(s)["status"] == "sat"
    for c in s.claims:
        if c.kind == "rate":
            c.rounding = "exact"
    r = mc.solve(s)
    assert r["status"] == "unsat"                 # 33% of 3 people is 0.99 people
    assert r["conflict"]["integrality_only"]      # the conflict exists only because people are whole


def test_rate_band_models():
    c = mc.MCClaim(id="r", label="r", kind="rate", group="all", value="85%", rounding="nearest")
    b = mc.rate_band(c)
    assert (b.lo, b.hi) == (Fraction(845, 1000), Fraction(855, 1000))
    c2 = mc.MCClaim(id="r", label="r", kind="rate", group="all", value="85.0%", rounding="truncate")
    b2 = mc.rate_band(c2)
    assert b2.lo == Fraction(85, 100) and b2.hi == Fraction(851, 1000) and b2.hi_strict


# --- other presets -----------------------------------------------------------
def test_overlapping_populations_need_the_modelled_intersection():
    r = mc.solve(mc.preset("overlap"))
    assert r["status"] == "sat" and r["witness"]["verified"]
    g = r["groups"]
    assert g["both"]["n"]["min"] == g["both"]["n"]["max"] == 100        # 300 + 250 − 450
    assert (g["all"]["p"]["min"], g["all"]["p"]["max"]) == (290, 350)
    assert r["decisions"][0]["verdict"] == "not_established"


def test_threshold_preset_refutes_one_and_leaves_other_open():
    r = mc.solve(mc.preset("thresholds"))
    v = {d["id"]: d["verdict"] for d in r["decisions"]}
    assert v == {"keep70": "refuted", "keep60": "not_established"}


def test_consistent_and_underspecified_reports():
    r = mc.solve(mc.preset("consistent"))
    assert r["status"] == "sat" and r["decisions"][0]["verdict"] == "established"
    u = mc.solve(mc.preset("underspecified"))
    assert u["status"] == "sat" and set(u["insufficiently_specified"]) == {"all", "free", "paid"}
    assert u["decisions"][0]["verdict"] == "not_established"


def test_jointly_inconsistent_claims_are_individually_feasible():
    r = mc.solve(mc.preset("jointly-inconsistent"))
    assert r["status"] == "unsat"
    assert all(v == "sat" for v in r["individually_feasible"].values())


def test_groups_are_never_assumed_exclusive_or_exhaustive():
    # Without a partition, A's and B's sizes say nothing about the whole.
    s = spec(groups=[{"id": "all", "label": "All"}, {"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
             claims=[{"id": "n", "label": "n", "kind": "size", "group": "all", "value": "10"},
                     {"id": "na", "label": "na", "kind": "size", "group": "a", "value": "8"},
                     {"id": "nb", "label": "nb", "kind": "size", "group": "b", "value": "8"}])
    assert mc.solve(s)["status"] == "sat"
    s.relations = [mc.MCRelation(kind="partition", whole="all", parts=["a", "b"], exclusive=True)]
    assert mc.solve(s)["status"] == "unsat"     # 8 + 8 > 10 only once exclusivity is stated


def test_empty_group_rate_is_not_satisfiable_and_decision_undefined():
    s = spec(claims=[{"id": "n", "label": "n", "kind": "size", "group": "all", "value": "0"},
                     {"id": "r", "label": "r", "kind": "rate", "group": "all", "value": "50%"}])
    assert mc.solve(s)["status"] == "unsat"
    s2 = spec(claims=[{"id": "n", "label": "n", "kind": "size", "group": "all", "value": "0"}],
              decisions=[{"id": "d", "label": "d", "group": "all", "threshold": "50%"}])
    r = mc.solve(s2)
    assert r["decisions"][0]["verdict"] == "undefined" and r["decisions"][0]["group_may_be_empty"]


def test_strict_inequality_boundary():
    s = spec(claims=[{"id": "n", "label": "n", "kind": "size", "group": "all", "value": "10"},
                     {"id": "r", "label": "r", "kind": "rate", "group": "all", "op": ">", "value": "80%"},
                     {"id": "c", "label": "c", "kind": "count", "group": "all", "op": "<=", "value": "8"}])
    assert mc.solve(s)["status"] == "unsat"     # > 80% of 10 needs at least 9
    s.claims[2].value = "9"
    assert mc.solve(s)["status"] == "sat"


# --- honesty about the solver ------------------------------------------------
def test_solver_unknown_is_never_reported_as_contradiction(monkeypatch):
    monkeypatch.setattr(mc, "_status", lambda r: "unknown")
    r = mc.solve(mc.preset("employee-contradiction"))
    assert r["status"] in ("unknown", "timeout")
    assert "not evidence of a contradiction" in r["message"]
    assert "conflict" not in r


def test_checker_rejects_tampered_world():
    s = mc.preset("consistent")
    r = mc.solve(s)
    w = {k: dict(v) for k, v in r["witness"]["world"].items()}
    assert mc.check_world(s, w) == []
    w["a"]["p"] += 1
    assert mc.check_world(s, w)


# --- validation --------------------------------------------------------------
@pytest.mark.parametrize("claim", [
    {"id": "x", "label": "x", "kind": "rate", "group": "nope", "value": "5%"},
    {"id": "x", "label": "x", "kind": "count", "group": "all", "value": "5", "rounding": "nearest"},
    {"id": "x", "label": "x", "kind": "compare", "group": "all", "other_group": "all", "op": ">"},
    {"id": "bad id!", "label": "x", "kind": "size", "group": "all", "value": "5"},
])
def test_invalid_specs_are_rejected(claim):
    with pytest.raises(ValidationError):
        spec(claims=[claim])


@pytest.mark.parametrize("value,kind", [("150%", "rate"), ("2.5", "count"), ("-3", "size"), ("abc", "rate"), ("1e9999", "size")])
def test_invalid_numbers_raise_multiclaim_error(value, kind):
    with pytest.raises(mc.MultiClaimError):
        mc.solve(spec(claims=[{"id": "x", "label": "x", "kind": kind, "group": "all", "value": value}]))


# --- agreement with brute-force enumeration (seed differs from the benchmark) --
def test_random_specs_agree_with_enumeration():
    rng = random.Random(4242)
    compared = 0
    for i in range(40):
        s, nmax = ref.random_spec(rng, i)
        r = mc.solve(s)
        R = ref.analyse(s, nmax)
        assert r["status"] in ("sat", "unsat")
        assert (r["status"] == "sat") == R["consistent"], s.model_dump()
        if r["status"] == "unsat":
            if r["conflict"]["inclusion_minimal"]:
                assert ref.is_mus(R, r["conflict"]["claims"])
            if r["minimum_conflict"]["status"] == "minimum":
                assert r["minimum_conflict"]["size"] == R["min_conflict_size"]
            if r["repair"]["status"] == "optimal":
                assert Fraction(r["repair"]["objective"]) == R["best_repair"]
        else:
            assert {d["id"]: d["verdict"] for d in r["decisions"]} == R["decisions"]
        compared += 1
    assert compared == 40


# --- API ---------------------------------------------------------------------
def test_api_presets_solve_and_replay_event():
    lst = client.get("/api/multiclaim/presets").json()
    assert {p["id"] for p in lst} >= {"employee-contradiction", "overlap", "rounded-feasible"}
    assert all(p["synthetic"] for p in lst)
    body = client.get("/api/multiclaim/presets/employee-contradiction").json()
    h = {"X-MW-Session": "mc-test-session-1"}
    r = client.post("/api/multiclaim/solve", json=body, headers=h).json()
    assert r["status"] == "unsat" and len(r["spec_sha256"]) == 64
    events = client.get("/api/replay/timeline", headers=h).json()
    kinds = [e["kind"] for e in events.get("events", [])]
    assert "multiclaim_run" in kinds
    assert client.get("/api/multiclaim/presets/nope").status_code == 404


def test_api_rejects_invalid_numbers_with_422():
    body = {"groups": [{"id": "all", "label": "All"}], "claims": [{"id": "x", "label": "x", "kind": "rate", "group": "all", "value": "150%"}]}
    res = client.post("/api/multiclaim/solve", json=body)
    assert res.status_code == 422 and res.json()["error"] == "invalid_input"
