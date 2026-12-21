"""Blind external evaluation (docs/INDEPENDENT_EVALUATION.md).

Step 2-4  run the frozen application on inputs that contain no expected answers, then seal the answers:
    MW_AI_MODEL_FALLBACK=0 backend/.venv/bin/python benchmarks/run_external_blind.py run inputs.json sealed.json --model gemini-3.5-flash-lite
Step 5-6  after the evaluator reveals the expected answers (import format), score the sealed answers:
    backend/.venv/bin/python benchmarks/run_external_blind.py score sealed.json expected.json report.json

The sealed file records the application version, a hash of the inputs and every answer, including failed
requests, under one SHA-256 digest. Scoring refuses a sealed file whose digest no longer matches.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.envfile import load_env_file  # noqa: E402

load_env_file()  # GEMINI_API_KEY from the git-ignored .env; never printed
from app.ai import arena as A  # noqa: E402
from app.ai import reliability as R  # noqa: E402


def _commit() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def cmd_run(a) -> None:
    if os.environ.get("MW_AI_MODEL_FALLBACK", "1") != "0":
        sys.exit("Set MW_AI_MODEL_FALLBACK=0 so every answer comes from the requested model.")
    from app.ai.provider import get_provider
    prov = get_provider()
    if not prov.configured:
        sys.exit("GEMINI_API_KEY is not configured.")
    inputs = R.blind_inputs(json.loads(Path(a.inputs).read_text()))
    answers = []
    for c in inputs:
        s = A.Scenario(id=c["id"], category="external", title=c["id"], document=c["document"], criterion=c["criterion"],
                       N=None, n=None, y=None, operator=">=", threshold="0")   # counts unknown to the pipeline: only text is sent
        row = {"id": c["id"]}
        for fn, cond in ((A.run_unassisted, "unassisted"), (A.run_assisted, "assisted")):
            try:
                r = fn(prov, s, a.model)
                row[cond] = {"model": r.get("model"), "verdict": (r.get("answer") or {}).get("verdict"), "answer": r.get("answer"),
                             "tool_calls": r.get("tool_calls"), "calls": r.get("calls"), "error": r.get("error")}
            except Exception as e:  # noqa: BLE001 - provider failures are recorded, never retried into another model
                row[cond] = {"model": a.model, "verdict": None, "provider_error": getattr(e, "kind", type(e).__name__), "error": str(e)[:300]}
        answers.append(row)
        print(c["id"], {k: row[k].get("verdict") for k in ("unassisted", "assisted")}, flush=True)
        time.sleep(a.pause)
    version = {"commit": _commit(), "requested_model": a.model, "run_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
               "reliability_version": R.RELIABILITY_VERSION}
    Path(a.sealed).write_text(json.dumps(R.seal(answers, version, inputs), indent=1))
    print("sealed", a.sealed)


def cmd_score(a) -> None:
    rep = R.score_blind(json.loads(Path(a.sealed).read_text()), json.loads(Path(a.expected).read_text()))
    Path(a.report).write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: rep[k] for k in ("label", "cases_expected", "cases_without_answers", "author_vs_reference_disagreements", "conditions")}, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("inputs"); r.add_argument("sealed"); r.add_argument("--model", required=True); r.add_argument("--pause", type=float, default=5)
    s = sub.add_parser("score")
    s.add_argument("sealed"); s.add_argument("expected"); s.add_argument("report")
    a = ap.parse_args()
    {"run": cmd_run, "score": cmd_score}[a.cmd](a)


if __name__ == "__main__":
    main()
