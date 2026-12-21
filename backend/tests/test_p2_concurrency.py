"""P2 engines under concurrent sessions: same answers as sequential runs, no cross-session leakage."""
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app.demos import load_builtins
from app.engines import multiclaim as mc
from app.main import app

load_builtins()
client = TestClient(app)
A0 = {"missing_rate_min": 0, "missing_rate_max": 1, "assumed_missing_rate": None, "group_bounds": [],
      "treat_invalid_as_unknown": True, "rounding_mode": "half_up"}


def _req(sid):
    d = client.get("/api/demos/aldermoor", headers={"X-MW-Session": sid}).json()
    return {"claim": {**d["claim"], "status": "confirmed"}, "mapping": d["mapping"], "assumptions": dict(A0)}


def _work(i: int) -> dict:
    sid = f"p2-conc-{i:010d}"
    h = {"X-MW-Session": sid}
    req = _req(sid)
    # each session uses a different threshold, so a leaked result would show up as a wrong number
    t = [0.6, 0.7, 0.8, 0.9][i % 4]
    req["claim"]["threshold"] = {**(req["claim"].get("threshold") or {}), "value": t, "operator": ">="}
    out = {"sid": sid, "t": t}
    out["analysis"] = client.post("/api/analysis", json=req, headers=h).json()["verdict"]
    adv = client.post("/api/adversarial/plan", json={"analysis": req, "objective": "min_changes", "reference": "observed_rate"}, headers=h).json()
    out["adv"] = (adv["verdict"], (adv.get("counterexample") or {}).get("flips"))
    out["mc"] = client.post("/api/multiclaim/solve", json=mc.preset("employee-contradiction").model_dump(mode="json"), headers=h).json()["status"]
    out["builder"] = client.post("/api/builder/build", json={"domain": "employee", "overall_rate": f"{70 + i % 10}%"}, headers=h).json()["result"]["status"]
    cert = client.post("/api/certificates/adversarial", json={"problem": adv["problem"]}, headers=h).json()
    out["cert"] = cert["investigation_id"]
    g = client.get("/api/lineage", headers=h).json()
    out["lineage_certs"] = sorted(n["data"].get("problem_id") for n in g["nodes"] if n["kind"] == "certificate")
    out["events"] = [e["kind"] for e in client.get("/api/replay/timeline", headers=h).json()["events"]]
    return out


def test_concurrent_p2_sessions_match_sequential_and_stay_isolated():
    seq = {i: _work(i) for i in range(4)}
    with ThreadPoolExecutor(max_workers=8) as ex:
        par = list(ex.map(_work, range(100, 116)))
    for r in par:
        ref = seq[(int(r["sid"].split("-")[-1]) - 100) % 4]
        assert r["t"] == ref["t"]
        for k in ("analysis", "adv", "mc", "cert"):
            assert r[k] == ref[k], (k, r[k], ref[k])
        assert r["lineage_certs"] == [r["cert"]]          # only this session's certificate
        assert r["events"].count("certificate_issued") == 1 and r["events"].count("analysis_run") == 1
    assert {r["builder"] for r in par} == {"sat", "unsat"}  # 74% is consistent, every other stated rate is not
