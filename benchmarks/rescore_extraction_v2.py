"""Re-score stored raw v2 model responses with the CURRENT deterministic post-processing.

No API calls. Used after a post-processing change, so the effect of the change can be
measured on exactly the same model outputs. Any result produced this way is labelled
``post_hoc``: when the change was motivated by held-out results, the re-scored held-out
number is no longer a held-out measurement.

    backend/.venv/bin/python benchmarks/rescore_extraction_v2.py "reason for the re-score"
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks"))
sys.path.insert(0, str(ROOT / "backend"))
from run_benchmarks import score_extraction  # noqa: E402

from app.ai.extract_v2 import _RawExtractionV2, postprocess  # noqa: E402
from app.data.ingest import build_document  # noqa: E402

KEEP = ("id", "claim_type", "scope", "reported_value", "threshold", "generalizes_to_population", "text", "uncertainty_flags")


def main() -> None:
    reason = sys.argv[1] if len(sys.argv) > 1 else "unspecified"
    res_path = ROOT / "benchmarks" / "results" / "extraction_v2.json"
    results = json.loads(res_path.read_text())
    raw = json.loads((ROOT / "benchmarks" / "results" / "extraction_v2_raw.json").read_text())["responses"]
    sets = {"frozen": json.loads((ROOT / "benchmarks" / "extraction" / "eval_set.json").read_text()),
            "holdout": json.loads((ROOT / "benchmarks" / "extraction" / "eval_set_holdout_v2.json").read_text())}
    out = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "reason": reason, "post_hoc": True,
           "note": "Same stored model responses, current deterministic post-processing. Not a new inference."}
    for name, es in sets.items():
        texts = {d["id"]: d["text"] for d in es["documents"]}
        preds = {}
        for r in raw:
            if r["set"] != name or r["pipeline"] != "v2" or r.get("raw_response") is None:
                continue
            doc = build_document(id=r["doc"], label=r["doc"], filename=f"{r['doc']}.txt", data=texts[r["doc"]].encode(),
                                 text=texts[r["doc"]], warnings=[])
            pp = postprocess(_RawExtractionV2.model_validate(r["raw_response"]), doc)
            preds[r["doc"]] = [{k: c.model_dump(mode="json").get(k) for k in KEEP} for c in pp["claims"]]
        failed = {d["id"] for d in es["documents"]} - set(preds)
        out[f"{name}_v2"] = score_extraction(es["documents"], preds, failed, "best_match")
    # v1 baseline excluding the document whose call failed with a provider error (not a model failure)
    base = results.get("holdout_v1_baseline")
    if base:
        failed_docs = {e["doc"] for e in base["errors"]}
        docs = [d for d in sets["holdout"]["documents"] if d["id"] not in failed_docs]
        out["holdout_v1_baseline_valid_documents_only"] = {
            "excluded_documents": sorted(failed_docs),
            **score_extraction(docs, base["predictions"], set(), "best_match")}
    results["post_hoc_rescore"] = out
    res_path.write_text(json.dumps(results, indent=2))
    for k, v in out.items():
        if isinstance(v, dict) and "precision" in v:
            print(f"{k:42s} P={v['precision']} R={v['recall']} F1={v['f1']} fields={v['field_accuracy']}")


if __name__ == "__main__":
    main()
