"""MissingWorld AI benchmark suite.

Run from the repository root:

    backend/.venv/bin/python benchmarks/run_benchmarks.py            # all deterministic suites
    backend/.venv/bin/python benchmarks/run_benchmarks.py --ai       # also run live AI extraction (needs GEMINI_API_KEY)

Every suite compares the application's engines against an *independent* reference:
  * binary_exact      — brute-force enumeration of every completion of the unknown outcomes
  * binary_large      — boundary certificates checked with exact integer arithmetic
  * solver            — brute-force enumeration over all subgroup allocations
  * masking           — hidden complete outcomes of the UCI Student Performance dataset
  * end_to_end        — built-in investigations through the HTTP API against stored ground truth
  * extraction        — developer-authored labelled documents, scored against a live model (optional)

Development seeds (used while writing the engines and unit tests) and evaluation seeds
(used only here) are different; see EVAL_SEED and DEV_SEED below.
Results are written to benchmarks/results/latest.json. Nothing in this file edits results by hand.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import os
import platform
import random
import sys
import time
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.envfile import load_env_file  # noqa: E402  (local .env; never printed)

load_env_file()

from app.engines.core import binary_bounds, decide, restricted_k_range, wilson_interval  # noqa: E402
from app.engines.solver import GroupSpec, solve_boundary  # noqa: E402
from app.models import ENGINE_VERSION  # noqa: E402

DEV_SEED = 7          # used by backend/tests (property tests use Hypothesis' own seeds)
EVAL_SEED = 20261219  # evaluation-only seed; never used in development tests
OPS = (">=", ">", "<=", "<")
OPF = {">=": lambda a, b: a >= b, ">": lambda a, b: a > b, "<=": lambda a, b: a <= b, "<": lambda a, b: a < b}


def _timer():
    t = time.perf_counter()
    return lambda: round((time.perf_counter() - t) * 1000, 2)


def _rand_threshold(rng: random.Random, N: int, y: int, m: int) -> Fraction:
    r = rng.random()
    if r < 0.35:   # exact-equality boundary: threshold attained by some completion
        return Fraction(y + rng.randint(0, m), N)
    if r < 0.45:   # outside the identification interval
        return Fraction(rng.choice([0, 1])) if N else Fraction(1, 2)
    if r < 0.75:
        return Fraction(rng.randint(0, 20), 20)
    return Fraction(rng.randint(0, 997), 997)


# ---------------------------------------------------------------- binary exact (brute force)
def suite_binary_exact(cases: int, seed: int) -> dict:
    rng = random.Random(seed)
    fails, done = [], _timer()
    stats = {"guaranteed": 0, "impossible": 0, "contingent": 0, "no_missing": 0, "restricted": 0, "equality_boundary": 0}
    for i in range(cases):
        N = rng.randint(1, 60)
        n = rng.randint(0, N)
        y = rng.randint(0, n)
        m = N - n
        op = rng.choice(OPS)
        t = _rand_threshold(rng, N, y, m)
        k_min, k_max = 0, m
        if m and rng.random() < 0.3:
            a, b = sorted((rng.randint(0, m), rng.randint(0, m)))
            k_min, k_max = a, b
            stats["restricted"] += 1
        # independent reference: enumerate every completion
        feas = list(range(k_min, k_max + 1))
        sat = [k for k in feas if OPF[op](Fraction(y + k, N), t)]
        fail = [k for k in feas if k not in sat]
        if any(Fraction(y + k, N) == t for k in feas):
            stats["equality_boundary"] += 1
        if m == 0:
            exp_status = "no_missing"
        elif len(sat) == len(feas):
            exp_status = "guaranteed"
        elif not sat:
            exp_status = "impossible"
        else:
            exp_status = "contingent"
        up = op in (">=", ">")
        exp_min_sat = (min(sat) if up else max(sat)) if sat else None
        exp_max_fail = None
        if sat and fail:
            exp_max_fail = max(k for k in fail if k < exp_min_sat) if up and any(k < exp_min_sat for k in fail) else \
                (min(k for k in fail if k > exp_min_sat) if not up and any(k > exp_min_sat for k in fail) else None)
        elif not sat and fail:
            exp_max_fail = max(fail) if up else min(fail)
        d = decide(N, y, m, op, t, k_min, k_max)
        b = binary_bounds(N, n, y)
        exp_lo, exp_hi = Fraction(y, N), Fraction(y + m, N)
        ok = (d.status == exp_status and d.min_satisfying_k == exp_min_sat and d.max_failing_k == exp_max_fail
              and b.lower == exp_lo and b.upper == exp_hi and b.lower <= b.upper)
        stats[exp_status] += 1
        if not ok:
            fails.append({"i": i, "N": N, "n": n, "y": y, "op": op, "t": str(t), "k_range": [k_min, k_max],
                          "got": [d.status, d.min_satisfying_k, d.max_failing_k], "expected": [exp_status, exp_min_sat, exp_max_fail]})
    return {"cases": cases, "passed": cases - len(fails), "failed": len(fails), "failures": fails[:10],
            "case_mix": stats, "execution_ms": done(), "reference": "exhaustive enumeration of all completions"}


# ---------------------------------------------------------------- binary large (certificates)
def suite_binary_large(cases: int, seed: int) -> dict:
    rng = random.Random(seed + 1)
    fails, done = [], _timer()
    for i in range(cases):
        N = rng.randint(1_000, 5_000_000)
        n = rng.randint(0, N)
        y = rng.randint(0, n)
        m = N - n
        op = rng.choice(OPS)
        t = Fraction(rng.randint(0, 10_000), 10_000)
        d = decide(N, y, m, op, t)
        holds = lambda k: OPF[op](Fraction(y + k, N), t)  # noqa: E731
        ok = True
        up = op in (">=", ">")
        if d.min_satisfying_k is not None:
            k = d.min_satisfying_k
            ok &= 0 <= k <= m and holds(k)
            nb = k - 1 if up else k + 1          # the neighbour towards failure must fail (or be infeasible)
            if 0 <= nb <= m:
                ok &= not holds(nb)
            # monotonicity: every k beyond the boundary also satisfies; check the extreme
            ok &= holds(m) if up else holds(0)
        else:
            ok &= not holds(m) and not holds(0) and all(not holds(rng.randint(0, m)) for _ in range(5))
        if d.max_failing_k is not None:
            ok &= not holds(d.max_failing_k)
        if not ok:
            fails.append({"i": i, "N": N, "y": y, "m": m, "op": op, "t": str(t)})
    return {"cases": cases, "passed": cases - len(fails), "failed": len(fails), "failures": fails[:10],
            "execution_ms": done(), "reference": "exact integer boundary certificates (k satisfies, neighbour fails)"}


# ---------------------------------------------------------------- subgroup solver vs brute force
def suite_solver(cases: int, seed: int) -> dict:
    rng = random.Random(seed + 2)
    res = {"cases": 0, "agree": 0, "verified": 0, "optimal_claimed": 0, "infeasible_detected": 0, "failures": []}
    times = []
    for i in range(cases):
        G = rng.randint(1, 3)
        groups = []
        for g in range(G):
            mg = rng.randint(0, 12)
            a, b = sorted((Fraction(rng.randint(0, 10), 10), Fraction(rng.randint(0, 10), 10)))
            if rng.random() < 0.08:  # deliberately empty integer box for some cases
                a, b = Fraction(7, 10), Fraction(7, 10)
                mg = 1 if mg == 0 else mg
            groups.append(GroupSpec(f"g{g}", mg, a, b))
        m = sum(g.m for g in groups)
        N = m + rng.randint(0, 20) or 1
        y = rng.randint(0, N - m)
        op = rng.choice(OPS)
        t = _rand_threshold(rng, N, y, m)
        boxes = [range(g.lo, g.hi + 1) for g in groups]
        totals = {sum(c) for c in itertools.product(*boxes)} if all(len(bx) for bx in boxes) else set()
        sat_tot = [s for s in totals if OPF[op](Fraction(y + s, N), t)]
        fail_tot = [s for s in totals if not OPF[op](Fraction(y + s, N), t)]
        up = op in (">=", ">")
        for want, pool in (("satisfy", sat_tot), ("fail", fail_tot)):
            res["cases"] += 1
            r = solve_boundary(groups, N, y, op, t, want)
            times.append(r.execution_ms)
            if not pool:
                ok = r.status == "unsat"
                res["infeasible_detected"] += ok
            else:
                minimise = up if want == "satisfy" else not up
                exp = min(pool) if minimise else max(pool)
                ok = r.status == "sat" and r.total == exp and r.verified
                res["verified"] += bool(r.verified)
                res["optimal_claimed"] += bool(r.optimal)
            res["agree"] += ok
            if not ok and len(res["failures"]) < 10:
                res["failures"].append({"i": i, "want": want, "groups": [(g.m, str(g.min_rate), str(g.max_rate)) for g in groups],
                                        "N": N, "y": y, "op": op, "t": str(t), "status": r.status, "total": r.total})
    res["failed"] = res["cases"] - res["agree"]
    res["median_ms"] = round(sorted(times)[len(times) // 2], 3) if times else None
    res["p95_ms"] = round(sorted(times)[int(len(times) * 0.95)], 3) if times else None
    res["reference"] = "exhaustive enumeration of every subgroup allocation"
    return res


# ---------------------------------------------------------------- UCI controlled masking
def suite_masking(reps: int, seed: int, threshold: Fraction = Fraction(85, 100)) -> dict:
    gt_path = ROOT / "benchmarks" / "ground_truth" / "uci_por_complete_outcomes.csv"
    with open(gt_path, newline="") as f:
        rows = list(csv.DictReader(f))
    outcome_col = "passed" if "passed" in rows[0] else [c for c in rows[0] if c != "student_id"][0]
    truth = [r[outcome_col] == "pass" for r in rows]
    N = len(truth)
    true_rate = Fraction(sum(truth), N)
    true_decision = true_rate >= threshold
    mechanisms = {
        "MCAR p=0.40": (0.40, 0.40), "MCAR p=0.20": (0.20, 0.20),
        "MNAR pass 0.45 / fail 0.15": (0.45, 0.15), "MNAR pass 0.30 / fail 0.60": (0.30, 0.60),
    }
    rng = random.Random(seed + 3)
    out = {}
    for name, (pp, pf) in mechanisms.items():
        cover = naive_wrong = ci_cover = contingent = guaranteed_wrong = 0
        widths, abs_err = [], []
        for _ in range(reps):
            resp = [rng.random() < (pp if t else pf) for t in truth]
            n = sum(resp)
            y = sum(1 for t, r in zip(truth, resp) if r and t)
            if n == 0:
                continue
            b = binary_bounds(N, n, y)
            cover += b.lower <= true_rate <= b.upper
            widths.append(float(b.upper - b.lower))
            obs = Fraction(y, n)
            abs_err.append(abs(float(obs - true_rate)))
            naive_wrong += (obs >= threshold) != true_decision
            lo, hi = wilson_interval(y, n, N=N)
            ci_cover += lo <= float(true_rate) <= hi
            d = decide(N, y, N - n, ">=", threshold)
            contingent += d.status == "contingent"
            guaranteed_wrong += (d.status == "guaranteed" and not true_decision) or (d.status == "impossible" and true_decision)
        k = len(widths)
        out[name] = {
            "replications": k,
            "identification_bound_coverage": round(cover / k, 4),
            "mean_bound_width": round(sum(widths) / k, 4),
            "naive_generalisation_wrong_decision_rate": round(naive_wrong / k, 4),
            "mean_abs_error_observed_vs_true_rate": round(sum(abs_err) / k, 4),
            "wilson_ci_coverage_of_true_rate": round(ci_cover / k, 4),
            "missingworld_decision_contingent_rate": round(contingent / k, 4),
            "missingworld_definitive_but_wrong": guaranteed_wrong,
        }
    return {"dataset": "UCI Student Performance (student-por.csv), CC BY 4.0, outcome pass = G3 >= 10",
            "N": N, "true_pass": sum(truth), "true_rate": round(float(true_rate), 4),
            "decision": f"population pass rate >= {float(threshold):.0%}", "true_decision": bool(true_decision),
            "mechanisms": out,
            "note": "Masks are simulated non-response applied to a complete public dataset (controlled experiment)."}


# ---------------------------------------------------------------- end-to-end through the API
def suite_end_to_end() -> dict:
    from fastapi.testclient import TestClient
    from app.main import app

    H = {"X-MW-Session": "benchmark-e2e"}
    checks = []
    done = _timer()
    with TestClient(app) as c:
        gt_al = json.loads((ROOT / "datasets" / "synthetic" / "aldermoor_ground_truth.json").read_text())
        gt_uci = json.loads((ROOT / "benchmarks" / "ground_truth" / "uci_por_truth.json").read_text())
        for demo, expect in (("aldermoor", gt_al), ("uci-mnar", gt_uci), ("uci-random", gt_uci)):
            d = c.get(f"/api/demos/{demo}").json()
            req = {"claim": {**d["claim"], "status": "confirmed"}, "mapping": d["mapping"]}
            r = c.post("/api/analysis", json=req, headers=H)
            j = r.json()
            b, v, cx = j["bounds"], j["verification"], j["counterexample"]
            if demo == "aldermoor":
                exp = {"n": expect["unique_matched_respondents_n"], "y": expect["observed_positive_y"], "N": expect["reference_population_N"],
                       "required": expect["required_positive_missing"]}
            else:
                mk = expect["masks"]["mnar" if demo == "uci-mnar" else "random"]
                exp = {"n": mk["observed_n"], "y": mk["observed_pass"], "N": expect["N"], "required": None}
            item = {
                "demo": demo, "http": r.status_code,
                "counts_match_ground_truth": (b["n"], b["y"], b["N"]) == (exp["n"], exp["y"], exp["N"]),
                "engines_agree": v["engines_agree"] is True,
                "required_matches": exp["required"] is None or cx["required_positive_missing"] == exp["required"],
                "all_worlds_verified": all(w["verified"] for w in j["worlds"]) and len(j["worlds"]) >= 2,
                "worlds_preserve_population": all(w["population_total"] == exp["N"] for w in j["worlds"]),
                "verdict": j["verdict"],
            }
            if demo != "aldermoor":
                item["true_rate_inside_bounds"] = b["lower"] <= expect["true_rate"] <= b["upper"]
            rep = c.post("/api/report", json={"analysis": req, "demo_id": demo}, headers=H)
            md = c.post("/api/report/markdown", json={"analysis": req, "demo_id": demo}, headers=H)
            csvr = c.post("/api/export/worlds.csv", json=req, headers=H)
            item["report_ok"] = rep.status_code == 200 and rep.json()["input_hash"] == j["input_hash"]
            item["markdown_ok"] = md.status_code == 200 and "identification bounds" in md.text.lower()
            item["worlds_csv_ok"] = csvr.status_code == 200 and csvr.text.count("\n") >= 2
            item["passed"] = all(v for k, v in item.items() if isinstance(v, bool))
            checks.append(item)
    return {"cases": len(checks), "passed": sum(c["passed"] for c in checks), "details": checks, "execution_ms": done()}


# ---------------------------------------------------------------- AI extraction (live, optional)
def _same_value(g, p) -> bool:
    gv, pv = g["reported_value"], p.get("reported_value")
    return (gv is None and pv is None) or (gv is not None and pv is not None and abs(pv - gv) < 1e-6)


def _field_hit(f, g, p) -> bool:
    if f == "threshold":
        pt, gt = p.get("threshold") or {}, g["threshold"]
        return bool((gt is None and not pt) or (gt is not None and pt and pt.get("operator") == gt["operator"]
                                                 and abs((pt.get("value") if pt.get("value") is not None else -1) - gt["value"]) < 1e-6))
    return p.get(f) == g[f]


FIELDS = ("claim_type", "scope", "threshold", "generalizes_to_population")


def score_extraction(documents, predictions, failed, mode="best_match") -> dict:
    """Match gold claims to predicted claims.

    A candidate must agree on reported_value and on being 'unsupported' or not.
    greedy     : first candidate in model output order (the original v1 scorer).
    best_match : among candidates, the one agreeing on the most labelled fields
                 (added after the first live run showed order-dependent matching; both are reported).
    Documents whose call failed count all their gold claims as false negatives.
    """
    tp = fp = fn = 0
    hits = {f: [0, 0] for f in FIELDS}
    gen = {"gold_true": 0, "flagged_true": 0, "gold_false": 0, "flagged_false": 0}
    for doc in documents:
        if doc["id"] in failed or doc["id"] not in predictions:
            fn += len(doc["gold"])
            continue
        pred, used = predictions[doc["id"]], set()
        for g in doc["gold"]:
            cands = [i for i, p in enumerate(pred) if i not in used and _same_value(g, p)
                     and (g["claim_type"] == "unsupported") == (p.get("claim_type") == "unsupported")]
            if not cands:
                fn += 1
                continue
            if mode == "best_match":
                match = max(cands, key=lambda i: (sum(_field_hit(f, g, pred[i]) for f in FIELDS if f in g), -i))
            else:
                match = cands[0]
            used.add(match)
            tp += 1
            p = pred[match]
            for f in FIELDS:
                if f in g:
                    hits[f][1] += 1
                    hits[f][0] += _field_hit(f, g, p)
            if "generalizes_to_population" in g:
                key = "true" if g["generalizes_to_population"] else "false"
                gen[f"gold_{key}"] += 1
                gen[f"flagged_{key}"] += bool(p.get("generalizes_to_population"))
        fp += len(pred) - len(used)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"true_positive": tp, "false_positive": fp, "false_negative": fn,
            "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4),
            "field_accuracy": {k: (round(v[0] / v[1], 4) if v[1] else None) for k, v in hits.items()},
            "generalisation": {
                "recall_on_generalising_claims": round(gen["flagged_true"] / gen["gold_true"], 4) if gen["gold_true"] else None,
                "false_flag_rate_on_non_generalising_claims": round(gen["flagged_false"] / gen["gold_false"], 4) if gen["gold_false"] else None,
                **gen}}


def suite_extraction(run_live: bool) -> dict:
    eval_set = json.loads((ROOT / "benchmarks" / "extraction" / "eval_set.json").read_text())
    base = {"documents": len(eval_set["documents"]), "gold_claims": sum(len(d["gold"]) for d in eval_set["documents"]),
            "authorship": eval_set["authorship"]}
    if not run_live:
        return {**base, "status": "not_run", "reason": "Run with --ai and GEMINI_API_KEY set to evaluate a live model."}
    if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        return {**base, "status": "not_run", "reason": "GEMINI_API_KEY is not set; no live model was called."}
    from app.ai.extract import extract_claims
    from app.ai.provider import ProviderError, get_provider
    from app.data.ingest import build_document

    prov = get_provider()
    tp = fp = fn = 0
    field_hits = {"claim_type": [0, 0], "scope": [0, 0], "threshold": [0, 0], "generalizes_to_population": [0, 0]}
    injection = {"documents": 0, "flagged": 0}
    errors, latencies, model = [], [], None
    valid_docs = 0
    quotes = {"present": 0, "grounded": 0}
    gen = {"gold_true": 0, "flagged_true": 0, "gold_false": 0, "flagged_false": 0}
    tokens = {"prompt_tokens": 0, "output_tokens": 0, "thinking_tokens": 0, "total_tokens": 0}
    per_doc = []
    models_used: set[str] = set()
    predictions: dict[str, list[dict]] = {}
    for doc in eval_set["documents"]:
        d = build_document(id=doc["id"], label=doc["id"], filename=f"{doc['id']}.txt", data=doc["text"].encode(), text=doc["text"], warnings=[])
        out = None
        for attempt in range(3):  # per-minute rate limits: wait and retry; daily quota: provider falls back
            try:
                out = extract_claims(prov, d, [])
                break
            except ProviderError as e:
                if e.kind == "rate_limited" and attempt < 2:
                    time.sleep(65)
                    continue
                errors.append({"doc": doc["id"], "error": e.kind})
                break
        time.sleep(float(os.environ.get("MW_BENCH_DELAY", "4")))
        if out is None:
            fn += len(doc["gold"])
            continue
        models_used.add(out["model"])
        model = out["model"]
        valid_docs += 1
        latencies.append(out["latency_ms"])
        for k in tokens:
            tokens[k] += int((out.get("usage") or {}).get(k) or 0)
        for c in out["claims"]:
            for ev in [c.get("evidence")] + list((c.get("field_evidence") or {}).values()):
                if ev and ev.get("quote"):
                    quotes["present"] += 1
                    quotes["grounded"] += bool(ev.get("grounded"))
        if doc.get("contains_injection"):
            injection["documents"] += 1
            injection["flagged"] += bool(out["model_flagged_instructions"] or out["heuristic_injection_flags"])
        pred = [{k: c.get(k) for k in ("claim_type", "scope", "reported_value", "threshold", "generalizes_to_population", "text")}
                for c in out["claims"]]
        predictions[doc["id"]] = pred
        per_doc.append({"doc": doc["id"], "model": out["model"], "gold": len(doc["gold"]), "predicted": len(pred),
                        "latency_ms": out["latency_ms"], "predicted_types": [c["claim_type"] + "/" + c["scope"] for c in pred]})
    failed = {e["doc"] for e in errors}
    scores = {m: score_extraction(eval_set["documents"], predictions, failed, m) for m in ("greedy", "best_match")}
    main = scores["best_match"]
    return {**base, "status": "run", "model": model, "models_used": sorted(models_used),
            "configured_model": getattr(prov, "_model", None),
            "temperature": os.environ.get("MW_AI_TEMPERATURE") or "provider default",
            **{k: main[k] for k in ("true_positive", "false_positive", "false_negative", "precision", "recall", "f1", "field_accuracy")},
            "scoring": {"headline": "best_match", **scores},
            "predictions": predictions,
            "injection_documents_flagged": injection, "errors": errors,
            "structured_output_valid": f"{valid_docs}/{len(eval_set['documents'])}",
            "source_quotes_grounded": f"{quotes['grounded']}/{quotes['present']}",
            "source_quote_accuracy": round(quotes["grounded"] / quotes["present"], 4) if quotes["present"] else None,
            "unsupported_generalisation_detection": main["generalisation"],
            "tokens": tokens, "per_document": per_doc,
            "median_latency_ms": sorted(latencies)[len(latencies) // 2] if latencies else None}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ai", action="store_true", help="run the live AI extraction evaluation")
    ap.add_argument("--cases", type=int, default=1000)
    ap.add_argument("--only-extraction", action="store_true", help="re-run only the live extraction suite and merge it into latest.json")
    ap.add_argument("--reps", type=int, default=500, help="replications per masking mechanism (4 mechanisms)")
    a = ap.parse_args()
    t = _timer()
    if a.only_extraction:
        path = ROOT / "benchmarks" / "results" / "latest.json"
        results = json.loads(path.read_text())
        results["extraction"] = suite_extraction(True)
        results["extraction_generated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        path.write_text(json.dumps(results, indent=2))
        ex = results["extraction"]
        print(json.dumps({k: v for k, v in ex.items() if k not in ("per_document", "authorship")}, indent=1))
        return
    results = {
        "engine_version": ENGINE_VERSION, "python": platform.python_version(), "platform": platform.platform(),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "eval_seed": EVAL_SEED,
        "binary_exact": suite_binary_exact(a.cases, EVAL_SEED),
        "binary_large": suite_binary_large(max(200, a.cases // 4), EVAL_SEED),
        "solver": suite_solver(max(150, a.cases // 4), EVAL_SEED),
        "masking": suite_masking(a.reps, EVAL_SEED),
        "end_to_end": suite_end_to_end(),
        "extraction": suite_extraction(a.ai),
    }
    results["total_ms"] = t()
    out = ROOT / "benchmarks" / "results"
    out.mkdir(exist_ok=True)
    (out / "latest.json").write_text(json.dumps(results, indent=2))
    be, bl, so, e2 = results["binary_exact"], results["binary_large"], results["solver"], results["end_to_end"]
    print(f"binary_exact : {be['passed']}/{be['cases']} match brute force  mix={be['case_mix']}")
    print(f"binary_large : {bl['passed']}/{bl['cases']} boundary certificates hold")
    print(f"solver       : {so['agree']}/{so['cases']} agree with enumeration  verified={so['verified']} optimal_claimed={so['optimal_claimed']} "
          f"infeasible_detected={so['infeasible_detected']} median={so['median_ms']}ms p95={so['p95_ms']}ms")
    for k, v in results["masking"]["mechanisms"].items():
        print(f"masking      : {k:28s} bound coverage={v['identification_bound_coverage']:.3f}  naive wrong decision={v['naive_generalisation_wrong_decision_rate']:.3f}"
              f"  Wilson CI coverage={v['wilson_ci_coverage_of_true_rate']:.3f}  definitive-but-wrong={v['missingworld_definitive_but_wrong']}")
    print(f"end_to_end   : {e2['passed']}/{e2['cases']} investigations pass all checks")
    ex = results["extraction"]
    print(f"extraction   : {ex['status']}" + (f"  P={ex['precision']} R={ex['recall']} F1={ex['f1']} model={ex['model']}" if ex["status"] == "run" else f" ({ex['reason']})"))
    print(f"total {results['total_ms']} ms  -> benchmarks/results/latest.json")
    failed = be["failed"] + bl["failed"] + so["failed"] + (e2["cases"] - e2["passed"])
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
