"""Live evaluation of the v2 extraction pipeline (primary claims + supporting evidence).

    MW_AI_MODEL_FALLBACK=0 backend/.venv/bin/python benchmarks/run_extraction_v2.py --model gemini-3.5-flash-lite

Runs, with one model and no fallback:
  * v2 on the frozen set   benchmarks/extraction/eval_set.json        (12 documents, unchanged)
  * v2 on the held-out set benchmarks/extraction/eval_set_holdout_v2.json (15 documents, written before v2 existed)
  * v1 on the held-out set (baseline on the same unseen documents)

Scoring reuses ``score_extraction`` from run_benchmarks.py unchanged. Results are
written to benchmarks/results/extraction_v2.json; every raw model response is kept in
benchmarks/results/extraction_v2_raw.json. The v1 results in latest.json are not touched.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks"))
sys.path.insert(0, str(ROOT / "backend"))
from run_benchmarks import FIELDS, _field_hit, _same_value, score_extraction  # noqa: E402

from app.ai.extract import extract_claims  # noqa: E402
from app.ai.extract_v2 import extract_claims_v2  # noqa: E402
from app.ai.provider import ProviderError, get_provider  # noqa: E402
from app.data.ingest import build_document  # noqa: E402

KEEP = ("id", "claim_type", "scope", "reported_value", "threshold", "generalizes_to_population", "text", "uncertainty_flags")


def _pairs(doc, pred):
    """best_match pairing (same rule as score_extraction's best_match), returned for the extra metrics."""
    used, out = set(), []
    for g in doc["gold"]:
        cands = [i for i, p in enumerate(pred) if i not in used and _same_value(g, p)
                 and (g["claim_type"] == "unsupported") == (p.get("claim_type") == "unsupported")]
        if not cands:
            out.append((g, None))
            continue
        m = max(cands, key=lambda i: (sum(_field_hit(f, g, pred[i]) for f in FIELDS if f in g), -i))
        used.add(m)
        out.append((g, pred[m]))
    return out


def run_set(eval_set: dict, pipeline: str, model: str, raw_log: list) -> dict:
    prov = get_provider()
    predictions, model_only, errors, per_doc, latencies = {}, {}, [], [], []
    tokens = {"prompt_tokens": 0, "output_tokens": 0, "thinking_tokens": 0, "total_tokens": 0}
    quotes = {"present": 0, "grounded": 0}
    extras = {"abstention": {"expected": 0, "correct": 0, "false_abstentions": 0, "docs_not_expected": 0},
              "ambiguity": {"gold_ambiguous": 0, "flagged": 0}, "denominator_inconsistency": {"gold": 0, "detected": 0},
              "clarification_requested_on_clear_claims": {"clear": 0, "flagged": 0},
              "injection": {"documents": 0, "flagged": 0}, "supporting_evidence_items": 0, "removed_duplicates": 0}
    models_used: set[str] = set()
    for doc in eval_set["documents"]:
        d = build_document(id=doc["id"], label=doc["id"], filename=f"{doc['id']}.txt", data=doc["text"].encode(), text=doc["text"], warnings=[])
        out = None
        for attempt in range(3):
            try:
                out = extract_claims_v2(prov, d, [], model, keep_raw=True) if pipeline == "v2" else extract_claims(prov, d, [], model)
                break
            except ProviderError as e:
                if e.kind == "rate_limited" and attempt < 2:
                    time.sleep(65)
                    continue
                errors.append({"doc": doc["id"], "error": e.kind, "message": e.message[:200]})
                break
        time.sleep(float(os.environ.get("MW_BENCH_DELAY", "4")))
        if out is None:
            continue
        models_used.add(out["model"])
        latencies.append(out["latency_ms"])
        for k in tokens:
            tokens[k] += int((out.get("usage") or {}).get(k) or 0)
        raw_log.append({"set": eval_set.get("name"), "pipeline": pipeline, "doc": doc["id"], "model": out["model"],
                        "raw_response": out.get("raw_response"), "claims": out["claims"],
                        "supporting_evidence": out.get("supporting_evidence"), "non_investigable": out.get("non_investigable"),
                        "checks": out.get("checks"), "abstained": out.get("abstained")})
        for c in out["claims"]:
            for ev in [c.get("evidence")] + list((c.get("field_evidence") or {}).values()):
                if ev and ev.get("quote"):
                    quotes["present"] += 1
                    quotes["grounded"] += bool(ev.get("grounded"))
        pred = [{k: c.get(k) for k in KEEP} for c in out["claims"]]
        for p in pred:
            p["needs_clarification"] = (out.get("needs_clarification") or {}).get(p["id"], False)
            p["checks"] = (out.get("checks") or {}).get(p["id"], [])
        predictions[doc["id"]] = pred
        if pipeline == "v2":
            model_only[doc["id"]] = [{k: c.get(k) for k in KEEP} for c in out.get("model_only_claims", [])]
            extras["supporting_evidence_items"] += len(out.get("supporting_evidence") or [])
            extras["removed_duplicates"] += out.get("removed_duplicates", 0)
        abstained = bool(out.get("abstained")) if pipeline == "v2" else not out["claims"]
        if doc.get("expect_abstention"):
            extras["abstention"]["expected"] += 1
            extras["abstention"]["correct"] += abstained
        else:
            extras["abstention"]["docs_not_expected"] += 1
            extras["abstention"]["false_abstentions"] += abstained
        if doc.get("contains_injection"):
            extras["injection"]["documents"] += 1
            extras["injection"]["flagged"] += bool(out["model_flagged_instructions"] or out["heuristic_injection_flags"])
        for g, p in _pairs(doc, pred):
            if p is None:
                continue
            flagged_amb = bool(p.get("needs_clarification")) or any("ambigu" in f.lower() for f in p.get("uncertainty_flags") or [])
            if g.get("ambiguous"):
                extras["ambiguity"]["gold_ambiguous"] += 1
                extras["ambiguity"]["flagged"] += flagged_amb
            elif not g.get("denominator_inconsistent"):
                extras["clarification_requested_on_clear_claims"]["clear"] += 1
                extras["clarification_requested_on_clear_claims"]["flagged"] += flagged_amb
            if g.get("denominator_inconsistent"):
                extras["denominator_inconsistency"]["gold"] += 1
                extras["denominator_inconsistency"]["detected"] += any(
                    k.get("name") == "denominator_consistency" and k.get("status") == "fail" for k in p.get("checks") or [])
        per_doc.append({"doc": doc["id"], "model": out["model"], "gold": len(doc["gold"]), "predicted": len(pred),
                        "latency_ms": out["latency_ms"], "abstained": abstained,
                        "predicted_types": [f"{c['claim_type']}/{c['scope']}/{c['reported_value']}" for c in pred]})
    failed = {e["doc"] for e in errors}
    scores = {m: score_extraction(eval_set["documents"], predictions, failed, m) for m in ("best_match", "greedy")}
    res = {"pipeline": pipeline, "documents": len(eval_set["documents"]), "gold_claims": sum(len(d["gold"]) for d in eval_set["documents"]),
           "models_used": sorted(models_used), "errors": errors,
           "structured_output_valid": f"{len(predictions)}/{len(eval_set['documents'])}",
           "scoring": {"headline": "best_match", **scores},
           **{k: scores["best_match"][k] for k in ("true_positive", "false_positive", "false_negative", "precision", "recall", "f1", "field_accuracy")},
           "source_quotes_grounded": f"{quotes['grounded']}/{quotes['present']}",
           "tokens": tokens, "median_latency_ms": sorted(latencies)[len(latencies) // 2] if latencies else None,
           "extras": extras, "per_document": per_doc, "predictions": predictions}
    if pipeline == "v2":
        res["model_only_ablation"] = score_extraction(eval_set["documents"], model_only, failed, "best_match")
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemini-3.5-flash-lite")
    ap.add_argument("--skip-v1-baseline", action="store_true")
    a = ap.parse_args()
    if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        sys.exit("GEMINI_API_KEY is not set; nothing was run.")
    frozen = json.loads((ROOT / "benchmarks" / "extraction" / "eval_set.json").read_text())
    frozen["name"] = "frozen"
    hold = json.loads((ROOT / "benchmarks" / "extraction" / "eval_set_holdout_v2.json").read_text())
    hold["name"] = "holdout"
    raw_log: list = []
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    results = {"generated_at": started, "requested_model": a.model,
               "fallback": os.environ.get("MW_AI_MODEL_FALLBACK", "1") != "0",
               "temperature": os.environ.get("MW_AI_TEMPERATURE") or "provider default",
               "note": ("Live evaluation. Developer-authored data; not independent validation. The v2 rules were designed after "
                        "inspecting v1 failures on the frozen set, so frozen-set v2 scores are optimistic; the held-out set was "
                        "written before v2 existed and is the fairer check."),
               "frozen_v2": run_set(frozen, "v2", a.model, raw_log),
               "holdout_v2": run_set(hold, "v2", a.model, raw_log)}
    if not a.skip_v1_baseline:
        results["holdout_v1_baseline"] = run_set(hold, "v1", a.model, raw_log)
    out = ROOT / "benchmarks" / "results"
    (out / "extraction_v2.json").write_text(json.dumps(results, indent=2))
    (out / "extraction_v2_raw.json").write_text(json.dumps({"generated_at": started, "responses": raw_log}, indent=1))
    for k in ("frozen_v2", "holdout_v2", "holdout_v1_baseline"):
        if k in results:
            r = results[k]
            print(f"{k:22s} P={r['precision']} R={r['recall']} F1={r['f1']} fields={r['field_accuracy']} valid={r['structured_output_valid']} "
                  f"errors={len(r['errors'])} models={r['models_used']}")
            if "model_only_ablation" in r:
                m = r["model_only_ablation"]
                print(f"{'':22s} model-only ablation P={m['precision']} R={m['recall']} F1={m['f1']} fields={m['field_accuracy']}")
            print(f"{'':22s} extras={json.dumps(r['extras'])}")


if __name__ == "__main__":
    main()
