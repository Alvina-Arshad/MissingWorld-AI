"""Measured performance of the main endpoints, in-process (no network), on this machine.

    backend/.venv/bin/python benchmarks/run_performance.py

Latency: median and 95th percentile over repeated calls. Concurrency: sessions run in parallel threads,
and every concurrent result is compared with the sequential result for the same input.
Numbers describe the machine they were measured on; the free Render instance is slower.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import platform
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["GEMINI_API_KEY"] = ""          # no AI calls in a performance run

from fastapi.testclient import TestClient  # noqa: E402

from app.demos import load_builtins  # noqa: E402
from app.engines import multiclaim as mc  # noqa: E402
from app.engines import scenario_builder as sb  # noqa: E402
from app.main import app  # noqa: E402

load_builtins()
C = TestClient(app)
A0 = {"missing_rate_min": 0, "missing_rate_max": 1, "assumed_missing_rate": None, "group_bounds": [], "treat_invalid_as_unknown": True, "rounding_mode": "half_up"}


def H(sid):
    return {"X-MW-Session": sid}


def demo_req(sid):
    d = C.get("/api/demos/aldermoor", headers=H(sid)).json()
    return {"claim": {**d["claim"], "status": "confirmed"}, "mapping": d["mapping"], "assumptions": dict(A0)}


def timed(fn, reps):
    xs = []
    for _ in range(reps):
        t0 = time.perf_counter()
        r = fn()
        xs.append((time.perf_counter() - t0) * 1000)
        assert r.status_code == 200, r.text[:300]
    xs.sort()
    return {"reps": reps, "median_ms": round(statistics.median(xs), 1), "p95_ms": round(xs[max(0, int(0.95 * len(xs)) - 1)], 1), "max_ms": round(xs[-1], 1)}


def builder_spec(k: int):
    groups = [sb.BGroup(label=f"G{i}", size=100 + 37 * i, rate=f"{50 + (7 * i) % 45}%") for i in range(k)]
    req = sb.BuildRequest(domain="employee", groups=groups)
    rate = sb.weighted_rate(groups)
    return sb.build(req.model_copy(update={"overall_rate": f"{float(rate * 100) + 1:.4f}%"}))   # inconsistent by 1 pp: conflict + repair search


def main():
    sid = "perf-session-000001"
    req = demo_req(sid)
    adv = C.post("/api/adversarial/plan", json={"analysis": req, "objective": "min_changes", "reference": "observed_rate"}, headers=H(sid)).json()
    cert = C.post("/api/certificates/adversarial", json={"problem": adv["problem"]}, headers=H(sid)).json()
    lat = {
        "health": timed(lambda: C.get("/api/health"), 50),
        "analysis_aldermoor": timed(lambda: C.post("/api/analysis", json=req, headers=H(sid)), 20),
        "adversarial_min_changes_aldermoor": timed(lambda: C.post("/api/adversarial/plan", json={"analysis": req, "objective": "min_changes", "reference": "observed_rate"}, headers=H(sid)), 10),
        "decision_plan_aldermoor": timed(lambda: C.post("/api/decision/plan", json={"analysis": req}, headers=H(sid)), 5),
        "sensitivity_plan_aldermoor": timed(lambda: C.post("/api/sensitivity/plan", json={"analysis": req}, headers=H(sid)), 5),
        "certificate_issue_adversarial": timed(lambda: C.post("/api/certificates/adversarial", json={"problem": adv["problem"]}, headers=H(sid)), 10),
        "certificate_verify": timed(lambda: C.post("/api/certificates/verify", json=cert), 10),
        "lineage_graph": timed(lambda: C.get("/api/lineage", headers=H(sid)), 20),
        "reliability_generate_16": timed(lambda: C.post("/api/reliability/generate", json={"seed": 5000}), 10),
    }
    sizes = {}
    for k in (2, 4, 8):
        spec = builder_spec(k).model_dump(mode="json")
        sizes[f"multiclaim_{k}_groups_inconsistent"] = timed(lambda: C.post("/api/multiclaim/solve", json=spec), 5)
    sizes["multiclaim_employee_preset"] = timed(lambda: C.post("/api/multiclaim/solve", json=mc.preset("employee-contradiction").model_dump(mode="json")), 10)

    def session(i):
        s = f"perf-conc-{i:010d}"
        r = demo_req(s)
        a = C.post("/api/analysis", json=r, headers=H(s)).json()["verdict"]
        x = C.post("/api/adversarial/plan", json={"analysis": r, "objective": "min_changes", "reference": "observed_rate"}, headers=H(s)).json()
        return a, (x.get("counterexample") or {}).get("flips")

    ref = session(0)
    conc = {}
    for workers in (1, 4, 8, 16):
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=workers) as ex:
            res = list(ex.map(session, range(1000 * workers, 1000 * workers + 2 * workers)))
        secs = time.perf_counter() - t0
        conc[f"{workers}_workers"] = {"sessions": len(res), "seconds": round(secs, 2), "sessions_per_second": round(len(res) / secs, 2),
                                      "all_match_sequential": all(r == ref for r in res)}
    out = {"run_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "machine": {"python": platform.python_version(), "platform": platform.platform(), "cpus": os.cpu_count()},
           "note": "In-process TestClient, no network. Each concurrent session runs a verified analysis and a minimum-counterexample search. "
                   "Z3 work is serialised by design, so throughput is bounded by one solver at a time.",
           "latency": lat, "problem_size": sizes, "concurrency": conc}
    (ROOT / "benchmarks" / "results" / "performance.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
