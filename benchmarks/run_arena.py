"""AI Challenge Arena: live run of every scenario in both conditions, with one model and no fallback.

    MW_AI_MODEL_FALLBACK=0 backend/.venv/bin/python benchmarks/run_arena.py --model gemini-3.5-flash-lite [--reps 1]

Condition A: the model answers alone (one structured-output call).
Condition B: the same model, prompt and evidence, plus MissingWorld's verified calculation tools.

Ground truth is computed independently (app/ai/arena.py: reference_answer). Every raw model output
is kept in benchmarks/results/arena_raw.json; scores and aggregates go to benchmarks/results/arena.json.
If a scenario fails for a provider reason (quota, outage), the failure is recorded, not retried
into a different model, and the summary states how many runs were affected.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.envfile import load_env_file  # noqa: E402

load_env_file()  # GEMINI_API_KEY from the git-ignored .env; never printed
from app.ai.arena import ARENA_VERSION, SCENARIOS, SYSTEM_SHARED, TOOLS_PARAGRAPH, aggregate, public_scenario, run_scenario  # noqa: E402
from app.ai.provider import get_provider  # noqa: E402

OUT = ROOT / "benchmarks" / "results"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--only", nargs="*", help="scenario ids (default: all)")
    ap.add_argument("--pause", type=float, default=4.0, help="seconds between scenarios (respect free-tier rate limits)")
    ap.add_argument("--fill", action="store_true",
                    help="re-run ONLY the runs in arena.json that failed for a provider reason (rate limit, outage); "
                         "answered runs are never repeated or replaced")
    args = ap.parse_args()
    if args.fill:
        return fill(args)
    if os.environ.get("MW_AI_MODEL_FALLBACK", "1") != "0":
        sys.exit("Set MW_AI_MODEL_FALLBACK=0 so both conditions use exactly the requested model.")
    prov = get_provider()
    if not prov.configured:
        sys.exit("GEMINI_API_KEY is not configured.")
    scen = [s for s in SCENARIOS if not args.only or s.id in args.only]
    results, raw = [], []
    started = dt.datetime.now(dt.timezone.utc)
    for rep in range(args.reps):
        for s in scen:
            for r in run_scenario(prov, s, args.model):
                r["rep"] = rep
                raw.append({k: r[k] for k in ("scenario_id", "rep", "condition", "model", "raw_response", "tool_calls", "error")})
                results.append({k: v for k, v in r.items() if k != "raw_response"})
                a = r.get("answer") or {}
                print(f"[{rep}] {s.id:26s} {r['condition']:10s} {str(a.get('verdict')):26s} correct={r['score']['verdict_correct']} "
                      f"calls={r['calls']} tokens={r['usage'].get('total_tokens', 0)} {r.get('error') or ''}", flush=True)
            time.sleep(args.pause)
    models = sorted({r["model"] for r in results if r.get("model")})
    provider_failures = sum(1 for r in results if r.get("provider_error"))
    summary = {
        "arena_version": ARENA_VERSION, "mode": "live", "run_started_utc": started.isoformat(timespec="seconds"),
        "run_finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "requested_model": args.model, "models_that_answered": models, "fallback": False, "repetitions": args.reps,
        "scenarios": len(scen), "runs_per_condition": len(scen) * args.reps, "provider_failures": provider_failures,
        "prompt": {"system_shared": SYSTEM_SHARED, "assisted_only_paragraph": TOOLS_PARAGRAPH},
        "conditions": {c: aggregate(results, c) for c in ("unassisted", "assisted")},
        "caveats": [
            "Scenarios are synthetic and written by the project developer; this is not an independent benchmark.",
            f"{len(scen)} scenarios x {args.reps} repetition(s): small samples, so differences of one or two answers are within noise.",
            "Both conditions use the identical system prompt except one paragraph describing the tools; the shared prompt already "
            "defines the verdicts in worst-case terms, which favours the unassisted baseline.",
            "Ground truth is computed by brute force over every possible number of positive unknown outcomes, independently of the engine.",
        ],
        "results": results,
        "scenario_catalogue": [public_scenario(s) for s in scen],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "arena.json").write_text(json.dumps(summary, indent=2))
    (OUT / "arena_raw.json").write_text(json.dumps({"requested_model": args.model, "runs": raw}, indent=2))
    for c in ("unassisted", "assisted"):
        a = summary["conditions"][c]
        print(c, {k: a[k] for k in ("verdict_accuracy", "unsupported_conclusion_rate", "numerical_accuracy", "denominator_accuracy",
                                    "population_scope_accuracy", "threshold_accuracy", "source_grounding", "structured_output_valid",
                                    "latency_ms_median", "tokens_total", "model_calls")})
    print("models:", models, "provider failures:", provider_failures)


def fill(args) -> None:
    from app.ai.arena import SCENARIO_BY_ID, run_assisted, run_unassisted, score
    from app.ai.provider import ProviderError

    if os.environ.get("MW_AI_MODEL_FALLBACK", "1") != "0":
        sys.exit("Set MW_AI_MODEL_FALLBACK=0 so both conditions use exactly the requested model.")
    summary = json.loads((OUT / "arena.json").read_text())
    rawdoc = json.loads((OUT / "arena_raw.json").read_text())
    if summary["requested_model"] != args.model:
        sys.exit(f"arena.json was produced with {summary['requested_model']}; fill must use the same model.")
    prov = get_provider()
    retried = 0
    for i, r in enumerate(summary["results"]):
        if not r.get("provider_error"):
            continue
        s = SCENARIO_BY_ID[r["scenario_id"]]
        fn = run_unassisted if r["condition"] == "unassisted" else run_assisted
        time.sleep(args.pause)
        try:
            new = fn(prov, s, args.model)
        except ProviderError as e:
            print(f"still failing: {s.id} {r['condition']} rep {r['rep']}: {e.kind}", flush=True)
            continue
        new.update(scenario_id=s.id, rep=r["rep"], retried_after_provider_error=True, original_error=r.get("error"))
        new["score"] = score(s, new)
        for j, x in enumerate(rawdoc["runs"]):
            if (x["scenario_id"], x["rep"], x["condition"]) == (s.id, r["rep"], r["condition"]):
                rawdoc["runs"][j] = {k: new[k] for k in ("scenario_id", "rep", "condition", "model", "raw_response", "tool_calls", "error")}
                rawdoc["runs"][j]["retried_after_provider_error"] = True
        summary["results"][i] = {k: v for k, v in new.items() if k != "raw_response"}
        retried += 1
        a = new.get("answer") or {}
        print(f"filled [{r['rep']}] {s.id:26s} {r['condition']:10s} {str(a.get('verdict')):26s} correct={new['score']['verdict_correct']}", flush=True)
    summary["models_that_answered"] = sorted({r["model"] for r in summary["results"] if r.get("model")})
    summary["provider_failures"] = sum(1 for r in summary["results"] if r.get("provider_error"))
    summary["retried_after_provider_error"] = sum(1 for r in summary["results"] if r.get("retried_after_provider_error"))
    summary["fill_finished_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    summary["conditions"] = {c: aggregate(summary["results"], c) for c in ("unassisted", "assisted")}
    note = ("Runs that failed for a provider reason (HTTP 429/503) were re-run once later with the same model and prompt; "
            "runs the model answered were never repeated or replaced.")
    if note not in summary["caveats"]:
        summary["caveats"].append(note)
    (OUT / "arena.json").write_text(json.dumps(summary, indent=2))
    (OUT / "arena_raw.json").write_text(json.dumps(rawdoc, indent=2))
    print("retried", retried, "remaining provider failures", summary["provider_failures"])


if __name__ == "__main__":
    main()
