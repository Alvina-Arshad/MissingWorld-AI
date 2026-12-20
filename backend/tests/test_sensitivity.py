"""Sensitivity Laboratory: hand-checked values, honesty about assumptions, validation, API."""
from fractions import Fraction

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.engines import sensitivity as S
from app.main import app


def prob(**kw):
    base = dict(N=10, y=4, groups=[{"name": "a", "m": 4, "observed_n": 4, "observed_y": 3},
                                   {"name": "b", "m": 2, "observed_n": 0, "observed_y": 0}], op=">=", threshold="1/2", resolution=9)
    base.update(kw)
    return S.SProblem(**base)


def by(r):
    return {m["id"]: m for m in r["models"]}


def test_hand_checked_intervals_and_points():
    r = S.solve(prob())
    m = by(r)
    # 4 positives known; up to 6 unknown: rate in [4/10, 10/10]
    assert (Fraction(m["worst_case"]["lo"]), Fraction(m["worst_case"]["hi"])) == (Fraction(2, 5), Fraction(1))
    assert m["worst_case"]["verdict"] == "not_established"
    # respondents: 4 known outcomes (all positives counted in y=4; 4 respondents in a... known = 10 - 6 = 4) -> MCAR rate 1
    assert Fraction(m["mcar"]["lo"]) == Fraction(4 + 6, 10)
    # MAR: a at 3/4 -> 3 expected; b has no respondents -> overall respondent rate 4/4 = 1 -> 2 expected
    assert Fraction(m["mar"]["lo"]) == Fraction(4 + 3 + 2, 10)
    assert any("no respondents" in n for n in r["notes"])


def test_point_assumptions_never_claim_identification():
    r = S.solve(prob())
    assert "not confidence intervals" in r["interval_note"]
    assert "does not make it true" in r["mechanism_note"]
    assert all(m["kind"] == "point" for m in r["models"] if m["id"] in ("mcar", "mar"))


def test_user_range_infeasible_is_reported_not_clamped():
    p = prob(groups=[{"name": "a", "m": 4, "observed_n": 4, "observed_y": 3, "lo": 0, "hi": 1, "rate_range": ("3/4", "1")},
                     {"name": "b", "m": 2}])
    u = by(S.solve(p))["user"]
    assert u["verdict"] == "infeasible" and u["lo"] is None and "a" in u["message"]


def test_user_range_interval_exact():
    p = prob(groups=[{"name": "a", "m": 4, "observed_n": 4, "observed_y": 3, "rate_range": ("1/4", "1/2")}, {"name": "b", "m": 2}])
    u = by(S.solve(p))["user"]
    # a: x in [1, 2]; b: [0, 2] -> totals 4+1..4+4
    assert (Fraction(u["lo"]), Fraction(u["hi"])) == (Fraction(5, 10), Fraction(8, 10)) and u["verdict"] == "established"


def test_tipping_delta_reaches_threshold_exactly():
    p = prob(threshold="9/10")
    r = S.solve(p)
    td = r["tipping"]["difference"]
    # MAR expected positives 9 of 10 -> rate exactly at the threshold: delta* = 0
    assert Fraction(td["delta"]) == 0


def test_odds_ratio_tipping_bracket_flips():
    p = prob(threshold="4/5")
    r = S.solve(p)
    tg = r["tipping"]["odds_ratio"]
    assert tg["exists"] and tg["verified"] and tg["direction"] == "down"
    M = S.Model(p)
    met = lambda g: M.holds((M.y + M.expected_mnar(Fraction(g))) / M.N)  # noqa: E731
    assert met(tg["gamma_inner"]) and not met(tg["gamma_outer"])


def test_degenerate_odds_model_explained():
    r = S.solve(prob())     # group b falls back to the overall respondent rate 4/4 = 100%
    assert any(s["odds_model_degenerate"] for s in r["subgroups"])
    assert any("cannot move" in e for e in r["explanation"])


def test_validation():
    with pytest.raises(ValidationError):
        prob(y=6)                                   # 6 + 6 unknown > 10
    with pytest.raises(ValidationError):
        prob(groups=[{"name": "a", "m": 2, "observed_n": 1, "observed_y": 2}])
    with pytest.raises(S.SensitivityError):
        S.solve(prob(threshold="120%"))
    with pytest.raises(ValidationError):
        prob(resolution=500)


def test_grids_have_requested_resolution_and_cache():
    S._solve_cached.cache_clear()
    p = prob(resolution=11)
    r = S.solve(p)
    assert len(r["heatmap"]["gammas"]) == 11 and len(r["heatmap"]["met"][0]) == 11
    assert r["surface"]["groups"] == ["a", "b"] and len(r["surface"]["margin_pp"]) == 11
    S.solve(p)
    assert S._solve_cached.cache_info().hits >= 1


def test_matrix_covers_every_model():
    r = S.solve(prob())
    assert [x["id"] for x in r["matrix"]["rows"]] == [m["id"] for m in r["models"]]
    assert len(r["matrix"]["thresholds_pct"]) == len(r["matrix"]["rows"][0]["cells"])


def test_api_plan_from_aldermoor():
    with TestClient(app) as c:
        h = {"X-MW-Session": "sens-api-1"}
        d = c.get("/api/demos/aldermoor").json()
        req = {"claim": {**d["claim"], "status": "confirmed"}, "mapping": d["mapping"], "assumptions": {}}
        j = c.post("/api/sensitivity/plan", json={"analysis": req}, headers=h).json()
        m = by(j)
        assert m["worst_case"]["verdict"] == "not_established" and m["mar"]["verdict"] == "met"
        assert abs(m["mar"]["lo_pct"] - 97.694) < 0.01           # same reference world as the adversarial engine
        assert j["tipping"]["difference"]["exists"]
        bad = c.post("/api/sensitivity/plan", json={"analysis": req, "groups": [{"name": "Engineering", "rate_range": [0.9, 0.1]}]}, headers=h)
        assert bad.status_code == 422
        kinds = [e["kind"] for e in c.get("/api/replay/timeline", headers=h).json()["events"]]
        assert "sensitivity_run" in kinds
