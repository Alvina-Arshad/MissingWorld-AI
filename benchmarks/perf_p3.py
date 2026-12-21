"""P3 performance and concurrency measurement against a running server (no AI calls).

    python benchmarks/perf_p3.py http://127.0.0.1:8011 local
    python benchmarks/perf_p3.py https://missingworld-ai.onrender.com production --gentle

Measures end-to-end autonomous investigations (Halvern, reference extraction, correction
accepted) sequentially and in parallel, plus a few single endpoints. --gentle limits the
production run to a handful of requests (no load testing of the shared free instance).
Writes benchmarks/results/p3_performance_<label>.json.
"""
from __future__ import annotations

import json
import statistics
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

RES = Path(__file__).resolve().parent / "results"


def pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))], 1) if xs else None


def summary(ms):
    return {"n": len(ms), "p50_ms": pct(ms, .5), "p95_ms": pct(ms, .95), "max_ms": round(max(ms), 1) if ms else None,
            "mean_ms": round(statistics.mean(ms), 1) if ms else None}


def investigation(base: str) -> dict:
    t0 = time.perf_counter()
    try:
        return _investigation(base, t0)
    except (httpx.HTTPError, KeyError) as e:
        status = getattr(getattr(e, "response", None), "status_code", None)
        return {"ms": (time.perf_counter() - t0) * 1000, "state": f"http_{status}" if status else type(e).__name__, "verdict": None,
                "checks_failed": 0, "steps": 0}


def _post(c, path, **kw):
    r = c.post(path, **kw)
    r.raise_for_status()
    return r


def _investigation(base: str, t0: float) -> dict:
    h = {"X-MW-Session": f"perf-{uuid.uuid4().hex[:20]}"}
    with httpx.Client(base_url=base, headers=h, timeout=120) as c:
        r = c.post("/api/investigations", json={"preset_id": "halvern", "mode": "reference", "auto_confirm": True})
        r.raise_for_status()
        iid = r.json()["id"]
        inv = _post(c, f"/api/investigations/{iid}/run").json()["investigation"]
        if inv["state"] == "awaiting_repair_confirmation":
            _post(c, f"/api/investigations/{iid}/repair", json={"option": {"type": "minimum_correction", "index": 0}})
            inv = _post(c, f"/api/investigations/{iid}/run").json()["investigation"]
        rep = c.get(f"/api/investigations/{iid}/report").json()
        c.delete("/api/session")
    ms = (time.perf_counter() - t0) * 1000
    checks = [x["status"] for x in (rep.get("checks") or inv.get("checks") or [])]
    return {"ms": ms, "state": inv["state"], "verdict": (rep.get("verdict") or {}).get("code"), "checks_failed": checks.count("fail"),
            "steps": len(inv.get("steps") or [])}


def endpoint(base: str, method: str, path: str, body=None) -> float:
    t0 = time.perf_counter()
    r = httpx.request(method, base + path, json=body, headers={"X-MW-Session": f"perf-{uuid.uuid4().hex[:20]}"}, timeout=120)
    r.raise_for_status()
    return (time.perf_counter() - t0) * 1000


def main(argv):
    base, label = argv[0].rstrip("/"), argv[1]
    gentle = "--gentle" in argv
    out = {"base": base, "label": label, "gentle": gentle, "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    out["warmup"] = investigation(base)                 # wakes a sleeping free instance; not counted
    seq_n = 5 if gentle else 20
    seq = [investigation(base) for _ in range(seq_n)]
    out["sequential"] = {**summary([r["ms"] for r in seq]), "states": sorted({r["state"] for r in seq}),
                         "verdicts": sorted({str(r["verdict"]) for r in seq}), "checks_failed": sum(r["checks_failed"] for r in seq),
                         "steps": seq[0]["steps"]}
    out["parallel"] = []
    for workers in ((4,) if gentle else (4, 8, 16)):
        t0 = time.perf_counter()
        with ThreadPoolExecutor(workers) as ex:
            rs = list(ex.map(lambda _: investigation(base), range(workers if gentle else workers * 2)))
        wall = (time.perf_counter() - t0) * 1000
        out["parallel"].append({"workers": workers, "runs": len(rs), "wall_ms": round(wall, 1), **summary([r["ms"] for r in rs]),
                                "all_completed": all(r["state"] == "completed" for r in rs),
                                "states": {st: sum(r["state"] == st for r in rs) for st in sorted({r["state"] for r in rs})},
                                "identical_verdicts": len({str(r["verdict"]) for r in rs}) == 1,
                                "checks_failed": sum(r["checks_failed"] for r in rs),
                                "throughput_per_min": round(len(rs) / (wall / 60000), 1)})
    reps = 3 if gentle else 10
    out["endpoints"] = {
        "GET /api/health": summary([endpoint(base, "GET", "/api/health") for _ in range(reps)]),
        "GET /api/investigations/presets": summary([endpoint(base, "GET", "/api/investigations/presets") for _ in range(reps)]),
    }
    RES.mkdir(exist_ok=True)
    p = RES / f"p3_performance_{label}.json"
    p.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "warmup"}, indent=1))
    print("wrote", p)


if __name__ == "__main__":
    main(sys.argv[1:])
