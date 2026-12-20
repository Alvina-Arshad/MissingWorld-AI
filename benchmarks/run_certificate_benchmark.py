"""Proof-certificate benchmark: issue, verify, then tamper.

    backend/.venv/bin/python benchmarks/run_certificate_benchmark.py

Certificates are issued for randomly generated problems of the three P2 engines (fixed
seeds; the same generators as the engine benchmarks) and checked with the standalone
verifier (backend/app/certificates/verify_certificate.py, standard library only).

Part 1, genuine certificates: none may fail. The report counts how many were fully
verified (exit 0) and how many contain results only the solver establishes (exit 3).

Part 2, tampering. Each genuine certificate is altered in two ways:
  * content edit without resealing: the digest check must fail;
  * a semantic edit WITH the digest recomputed (as a forger would do): the mathematical
    checks must fail. Semantic edits change a number the certificate claims (a witness
    value, a Farkas multiplier, a flip count, a loss total, the true-count range, or
    the recommendation). An edit that leaves the claim still true is not counted as
    tampering; such cases are reported separately.
Results: benchmarks/results/certificates.json.
"""
from __future__ import annotations

import copy
import json
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "benchmarks"))
from app.certificates import issue  # noqa: E402
from app.certificates import verify_certificate as V  # noqa: E402
from app.engines import adversarial as adv  # noqa: E402
from app.engines import decision as dec  # noqa: E402
from app.engines import mc_reference as mref  # noqa: E402
from app.engines import multiclaim as mc  # noqa: E402
from run_adversarial_benchmark import random_problem as adv_problem  # noqa: E402
from run_decision_benchmark import random_problem as dec_problem  # noqa: E402

SEED = 20261224
ADV_OBJ = ["min_changes", "max_deterioration", "min_threshold_violation", "min_weighted_change", "min_groups_affected", "max_world_difference"]


def semantic_edits(cert: dict, rng: random.Random) -> list[tuple[str, dict]]:
    """Candidate forgeries: copies with one claimed number changed."""
    out = []
    r = cert["result"]
    k = cert["kind"]

    def mk(name, f):
        c = copy.deepcopy(cert)
        if f(c) is not False:
            out.append((name, issue.reseal(c)))

    if k == "multiclaim":
        if r.get("witness"):
            g = rng.choice(list(r["witness"]))
            mk("witness_value", lambda c: c["result"]["witness"][g].__setitem__("p", c["result"]["witness"][g]["p"] + 1))
        fk = (r.get("substantive_conflict") or {}).get("farkas") or (r.get("conflict") or {}).get("farkas")
        if fk:
            key = "substantive_conflict" if (r.get("substantive_conflict") or {}).get("farkas") else "conflict"
            row = rng.choice(list(fk))

            def f(c, key=key, row=row):
                v = V.Q(c["result"][key]["farkas"][row])
                c["result"][key]["farkas"][row] = str(v * 2 + 1)
            mk("farkas_multiplier", f)
        if (r.get("repair") or {}).get("repairs"):
            mk("repair_objective", lambda c: c["result"]["repair"].__setitem__("objective", str(V.Q(c["result"]["repair"]["objective"]) - 1)))
        for d in r.get("decisions", []):
            if d.get("pass_world"):
                g = rng.choice(list(d["pass_world"]))

                def f(c, did=d["id"], g=g):
                    dd = next(x for x in c["result"]["decisions"] if x["id"] == did)
                    dd["pass_world"][g]["n"] += 7
                mk("decision_world", f)
                break
    elif k == "adversarial":
        for side in ("pass", "fail"):
            s = r.get(side)
            if s and s.get("world"):
                g = rng.choice(list(s["world"]))
                mk(f"{side}_world_value", lambda c, side=side, g=g: c["result"][side]["world"].__setitem__(g, c["result"][side]["world"][g] + 50))
        cx = r.get("counterexample")
        if cx and cx.get("flips") is not None and cx.get("status") == "sat":
            mk("flip_count", lambda c: c["result"]["counterexample"].__setitem__("flips", c["result"]["counterexample"]["flips"] - 1))
        if r.get("verdict") == "contested":
            mk("verdict", lambda c: c["result"].__setitem__("verdict", "always_passes"))
    else:
        mk("identification", lambda c: c["result"]["identification"].__setitem__("T_min", c["result"]["identification"]["T_min"] - 1))
        s0 = next(s for s in r["strategies"] if s["id"] == "approve")
        if "exact_total" in s0:
            def f(c):
                s = next(s for s in c["result"]["strategies"] if s["id"] == "approve")
                s["exact_total"] = str(V.Q(s["exact_total"]) + 1)
            mk("loss_total", f)
        others = [a for a in ("approve", "reject", "collect") if a != r["recommended"] and any(s["id"] == a for s in r["strategies"])]
        if others:
            mk("recommendation", lambda c: c["result"].__setitem__("recommended", rng.choice(others)))
    return out


def run() -> dict:
    rng = random.Random(SEED)
    certs = []
    t0 = time.perf_counter()
    for i in range(200):
        spec, _ = mref.random_spec(rng, i)
        certs.append(issue.multiclaim_certificate(spec, mc.solve(spec)))
    made = 0
    while made < 300:
        try:
            p = adv_problem(rng, ADV_OBJ[made % len(ADV_OBJ)])
        except Exception:
            continue
        certs.append(issue.adversarial_certificate(p, adv.solve(p)))
        made += 1
    for i in range(200):
        p = dec_problem(rng, "worst_case" if i % 2 == 0 else "expected")
        certs.append(issue.decision_certificate(p, dec.solve(p, include_frontier=False, include_sensitivity=False)))
    issue_s = time.perf_counter() - t0

    by_kind: dict = {}
    levels: dict = {}
    failures = []
    tamper = {"digest_only": [0, 0], "semantic": {}}
    not_harmful = 0
    undetected = []
    t1 = time.perf_counter()
    for c in certs:
        k = c["kind"]
        o = V.verify(c)
        b = by_kind.setdefault(k, {"issued": 0, "verified": 0, "unverified_parts": 0, "failed": 0})
        b["issued"] += 1
        b[o["status"]] += 1
        for ch in o["checks"]:
            levels[ch["level"]] = levels.get(ch["level"], 0) + 1
        if o["status"] == "failed" and len(failures) < 10:
            failures.append({"kind": k, "failed": [x for x in o["checks"] if x["level"] == "failed"][:3]})
        # tamper 1: edit content, keep the old digest
        t = copy.deepcopy(c)
        t["summary"] = t["summary"] + " (edited)"
        tamper["digest_only"][1] += 1
        if V.verify(t)["status"] == "failed":
            tamper["digest_only"][0] += 1
        # tamper 2: semantic edit, digest recomputed
        for name, forged in semantic_edits(c, rng):
            v = V.verify(forged)
            digest_ok = v["checks"][0]["level"] != "failed"
            rec = tamper["semantic"].setdefault(f"{k}:{name}", [0, 0])
            if not digest_ok:
                raise AssertionError("reseal failed")
            rec[1] += 1
            if v["status"] == "failed":
                rec[0] += 1
            else:
                # not caught: the altered value is not independently checked, or the claim is still true
                not_harmful += 1
                if len(undetected) < 15:
                    undetected.append({"edit": f"{k}:{name}", "status": v["status"],
                                       "not_checked": [x["check"] for x in v["checks"] if x["level"] == "not_independently_checked"][:3]})
    verify_s = time.perf_counter() - t1
    sem_total = sum(v[0] for v in tamper["semantic"].values())
    return {
        "benchmark": "certificates_issue_verify_tamper", "seed": SEED, "verifier": V.VERIFIER_VERSION,
        "certificates": len(certs), "by_kind": by_kind, "check_levels": levels,
        "genuine_failed": sum(b["failed"] for b in by_kind.values()),
        "tamper_digest_only": {"detected": tamper["digest_only"][0], "attempted": tamper["digest_only"][1]},
        "tamper_semantic_resealed": {k: {"detected": v[0], "attempted": v[1]} for k, v in sorted(tamper["semantic"].items())},
        "tamper_semantic_detected_total": sem_total, "tamper_semantic_attempted_total": sum(v[1] for v in tamper["semantic"].values()),
        "semantic_edits_not_detected": not_harmful, "undetected_examples": undetected,
        "issue_seconds": round(issue_s, 2), "verify_seconds": round(verify_s, 2), "failures": failures,
        "notes": ("Undetected semantic edits are edits whose altered value is not checked independently "
                  "(for example a flip count on an objective whose optimality only the solver establishes) "
                  "or that leave the claim true. They are reported, not hidden."),
    }


if __name__ == "__main__":
    res = run()
    (ROOT / "benchmarks" / "results" / "certificates.json").write_text(json.dumps(res, indent=2))
    print(json.dumps({k: v for k, v in res.items() if k != "failures"}, indent=2))
    if res["failures"]:
        print("FIRST FAILURE:", json.dumps(res["failures"][0])[:1500])
