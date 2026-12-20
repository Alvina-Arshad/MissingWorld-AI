"""Investigation Replay: an auditable, hash-chained timeline of one investigation.

Every step the server performs for a session is recorded as an event (datasets and documents
with their SHA-256, AI responses with the provider and the model that actually answered,
confirmed claim specifications and assumptions, deterministic analyses, optimizer plans,
evidence repairs, reports). A bundle exported from the timeline can be verified anywhere
this engine runs:

* deterministic events (analysis, optimizer, repair) are re-computed and compared with the
  stored result fingerprint;
* AI events are never re-run: the stored response is shown and labelled as a replay, not a
  new inference;
* every event is chained by SHA-256 (hash_i = sha256(hash_{i-1} + canonical(event_i))), so any
  edit to a bundle is detected.
"""
from __future__ import annotations

import hashlib
import io
import json
from typing import Any, Callable, Optional

from .models import ENGINE_VERSION, AnalysisRequest, AnalysisResult

BUNDLE_FORMAT = "missingworld-replay"
BUNDLE_VERSION = 1
MAX_EMBED_BYTES = 5 * 1024 * 1024
AI_KINDS = {"ai_extraction", "agent_run", "ai_explanation", "arena_run", "repair_ai_wording"}
DETERMINISTIC_KINDS = {"analysis_run", "optimizer_run", "evidence_repair"}


def _num_stable(x: Any) -> Any:
    """Make the canonical form survive a JavaScript JSON round trip.

    A browser that parses and re-serialises a bundle (JSON.parse / JSON.stringify) writes the
    float 1.0 as 1 and -0.0 as 0. Integral floats are therefore hashed as integers, so an
    untouched bundle verifies the same whether it went through Python or a browser.
    """
    if isinstance(x, float):
        return int(x) if x.is_integer() and abs(x) < 2 ** 53 else x
    if isinstance(x, dict):
        return {k: _num_stable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_num_stable(v) for v in x]
    return x


def canonical(x: Any) -> str:
    return json.dumps(_num_stable(x), sort_keys=True, separators=(",", ":"), default=str)


def sha256(s: str | bytes) -> str:
    return hashlib.sha256(s.encode() if isinstance(s, str) else s).hexdigest()


# ---- analysis summaries --------------------------------------------------------------------
def analysis_summary(res: AnalysisResult) -> dict:
    v, b, cx, tp = res.verification, res.bounds, res.counterexample, res.tipping
    return {
        "verdict": res.verdict.value, "population_status": res.population_status.value,
        "robustness": res.robustness.classification.value,
        "verification": {"status": v.status.value if hasattr(v.status, "value") else v.status, "numerator": v.numerator,
                         "denominator": v.denominator, "observed_fraction": v.observed_fraction, "engines_agree": v.engines_agree},
        "bounds": {"available": b.available, "N": b.N, "n": b.n, "y": b.y, "m": b.m,
                   "lower_fraction": b.lower_fraction, "upper_fraction": b.upper_fraction},
        "counterexample": {"status": cx.status, "required_positive_missing": cx.required_positive_missing},
        "tipping": {"tipping_count": tp.tipping_count},
        "worlds": [{"id": w.id, "population_positive": w.population_positive, "population_total": w.population_total,
                    "satisfies": w.satisfies_threshold} for w in res.worlds],
    }


def fingerprint(summary: dict) -> str:
    return sha256(canonical(summary))


def analysis_event(req: AnalysisRequest, res: AnalysisResult, datasets: list[dict]) -> dict:
    s = analysis_summary(res)
    return {"request": req.model_dump(mode="json"), "datasets": datasets, "engine_version": res.engine_version,
            "input_hash": res.input_hash, "summary": s, "result_fingerprint": fingerprint(s)}


def _changes(prev: Optional[dict], cur: dict) -> list[str]:
    """Human-readable differences between two consecutive analysis requests."""
    if prev is None:
        return ["First verified analysis of this claim."]
    a, b = prev["request"], cur["request"]
    out = []
    ca, cb = a["claim"], b["claim"]
    if ca.get("id") != cb.get("id"):
        return ["A different claim was analysed."]
    ta, tb = ca.get("threshold") or {}, cb.get("threshold") or {}
    if (ta.get("operator"), ta.get("value")) != (tb.get("operator"), tb.get("value")):
        out.append(f"Decision threshold {ta.get('operator', '')} {ta.get('value')} → {tb.get('operator', '')} {tb.get('value')}")
    for k in ("scope", "claim_type", "group_column", "reported_value"):
        if ca.get(k) != cb.get(k):
            out.append(f"Claim {k.replace('_', ' ')}: {ca.get(k)} → {cb.get(k)}")
    if a["mapping"] != b["mapping"]:
        out.append("Data mapping changed")
    aa, ab = a["assumptions"], b["assumptions"]
    if (aa.get("missing_rate_min"), aa.get("missing_rate_max")) != (ab.get("missing_rate_min"), ab.get("missing_rate_max")):
        out.append(f"Assumed positive rate among unknown outcomes: [{aa.get('missing_rate_min')}, {aa.get('missing_rate_max')}] → "
                   f"[{ab.get('missing_rate_min')}, {ab.get('missing_rate_max')}]")
    if aa.get("assumed_missing_rate") != ab.get("assumed_missing_rate"):
        out.append(f"Tipping-lab scenario rate: {aa.get('assumed_missing_rate')} → {ab.get('assumed_missing_rate')}")
    if aa.get("group_bounds") != ab.get("group_bounds"):
        out.append("Group-specific rate ranges changed")
    for k in ("treat_invalid_as_unknown", "rounding_mode"):
        if aa.get(k) != ab.get(k):
            out.append(f"{k.replace('_', ' ').capitalize()}: {aa.get(k)} → {ab.get(k)}")
    va, vb = prev["summary"]["verdict"], cur["summary"]["verdict"]
    if va != vb:
        out.append(f"Verdict changed: {va} → {vb}")
    return out or ["Re-run with identical inputs"]


def timeline(events: list[dict]) -> list[dict]:
    """Events with derived 'changes' for analysis steps and the running hash chain."""
    out, prev_analysis, h = [], None, ""
    for e in events:
        item = dict(e)
        if e["kind"] == "analysis_run":
            item["changes"] = _changes(prev_analysis, e["payload"])
            prev_analysis = e["payload"]
        item["ai_generated"] = e["kind"] in AI_KINDS and _is_live_ai(e)
        h = sha256(h + canonical({k: e[k] for k in ("seq", "kind", "at", "payload")}))
        item["chain_hash"] = h
        out.append(item)
    return out


def _is_live_ai(e: dict) -> bool:
    p = e["payload"]
    if e["kind"] == "agent_run":
        return bool(p.get("live_ai"))
    return True


# ---- export ------------------------------------------------------------------------------
def export_bundle(events: list[dict], datasets: dict[str, dict], include_data: bool,
                  canonical_csv: Callable[[str], Optional[bytes]]) -> dict:
    """datasets: id -> {label, role, sha256, builtin, rows}. canonical_csv(id) returns the CSV bytes of an uploaded dataset."""
    used = {d["id"] for e in events if e["kind"] in ("analysis_run", "optimizer_run", "evidence_repair")
            for d in (e["payload"].get("datasets") or [])}
    ds_out, total = {}, 0
    for did in sorted(used | {k for k, v in datasets.items() if not v.get("builtin")}):
        meta = datasets.get(did)
        if meta is None:
            continue
        entry = dict(meta)
        if not meta.get("builtin"):
            if include_data:
                raw = canonical_csv(did)
                if raw is not None:
                    total += len(raw)
                    if total > MAX_EMBED_BYTES:
                        raise ValueError(f"Embedded data would exceed {MAX_EMBED_BYTES // (1024 * 1024)} MB; export without data instead.")
                    entry["canonical_csv"] = raw.decode("utf-8")
                    entry["canonical_sha256"] = sha256(raw)
            else:
                entry["embedded"] = False
        ds_out[did] = entry
    tl = timeline(events)
    body = {"format": BUNDLE_FORMAT, "version": BUNDLE_VERSION, "engine_version": ENGINE_VERSION,
            "events": [{k: e[k] for k in ("seq", "kind", "at", "payload")} for e in events],
            "datasets": ds_out, "includes_uploaded_data": include_data,
            "chain_head": tl[-1]["chain_hash"] if tl else sha256("")}
    return body


def _recorded_plan_checks(problem: Optional[Callable], res: Any, payload: dict, plan: Optional[dict]) -> bool:
    """Plain-integer re-check of a recorded plan: feasible, and the value and cost it claims."""
    if not plan or problem is None:
        return False
    from .engines.optimizer import plan_cost, plan_feasible, plan_value
    prob = problem(res, payload["request"])
    if set(plan) != {g.name for g in prob.groups}:
        return False
    enforce = prob.objective != "min_cost_decision_reachable"
    return (plan_feasible(prob, plan, enforce_budget=enforce) and plan_value(prob, plan) == payload.get("value")
            and plan_cost(prob, plan) == payload.get("cost"))


# ---- verification ----------------------------------------------------------------------------
def verify_bundle(bundle: dict, builtin: Callable[[str], Optional[tuple[str, Any]]],
                  run_analysis: Callable, optimizer: Callable, problem: Optional[Callable] = None) -> dict:
    """Re-compute every deterministic step of a bundle and check the hash chain.

    builtin(id) -> (sha256, dataframe) for datasets this server ships, else None.
    run_analysis(req, obs_df, ref_df, hashes) -> AnalysisResult.
    optimizer(res, request_dict) -> optimizer output dict.
    problem(res, request_dict) -> the OptProblem, used to re-check a recorded plan by plain arithmetic.
    """
    from .data.ingest import load_table

    if bundle.get("format") != BUNDLE_FORMAT:
        raise ValueError("Not a MissingWorld replay bundle.")
    events = bundle.get("events") or []
    # 1. hash chain
    h = ""
    for e in events:
        h = sha256(h + canonical({k: e.get(k) for k in ("seq", "kind", "at", "payload")}))
    chain_ok = h == bundle.get("chain_head", sha256("") if not events else None)

    # 2. datasets
    frames: dict[str, Any] = {}
    ds_status = {}
    for did, d in (bundle.get("datasets") or {}).items():
        if d.get("builtin"):
            b = builtin(did)
            if b is None:
                ds_status[did] = {"ok": False, "detail": "Built-in dataset not available on this server."}
            elif b[0] != d.get("sha256"):
                ds_status[did] = {"ok": False, "detail": "Built-in dataset differs from the one used (SHA-256 mismatch)."}
            else:
                frames[did] = b[1]
                ds_status[did] = {"ok": True, "detail": "Built-in dataset, SHA-256 matches."}
        elif d.get("canonical_csv") is not None:
            raw = d["canonical_csv"].encode("utf-8")
            if sha256(raw) != d.get("canonical_sha256"):
                ds_status[did] = {"ok": False, "detail": "Embedded data was modified after export (hash mismatch)."}
            else:
                frames[did] = load_table(f"{did}.csv", raw).df
                ds_status[did] = {"ok": True, "detail": "Embedded canonical CSV, hash verified. Original upload SHA-256 recorded for provenance."}
        else:
            ds_status[did] = {"ok": False, "detail": "Uploaded dataset not embedded in this bundle; steps that use it cannot be re-computed."}

    def frames_for(payload: dict):
        req = AnalysisRequest.model_validate(payload["request"] if "claim" in payload["request"] else payload["request"]["analysis"])
        m = req.mapping
        if m.observed_dataset_id not in frames or (m.reference_dataset_id and m.reference_dataset_id not in frames):
            return req, None, None
        return req, frames[m.observed_dataset_id], frames.get(m.reference_dataset_id) if m.reference_dataset_id else None

    # 3. events
    results = []
    for e in events:
        k, p = e.get("kind"), e.get("payload") or {}
        row = {"seq": e.get("seq"), "kind": k}
        if k == "analysis_run":
            req, o, r = frames_for(p)
            if o is None:
                row.update(status="not_recomputable", detail="A dataset this step used is not available.")
            else:
                hashes = [d["sha256"] for d in p.get("datasets", [])]
                res = run_analysis(req, o, r, hashes)
                s = analysis_summary(res)
                same = fingerprint(s) == p.get("result_fingerprint")
                row.update(status="reproduced" if same else "differs", detail=(
                    f"Re-computed: {s['verdict']}; bounds [{s['bounds']['lower_fraction']}, {s['bounds']['upper_fraction']}]."
                    if same else _diff(p.get("summary") or {}, s)), input_hash_matches=res.input_hash == p.get("input_hash"))
        elif k == "optimizer_run":
            req, o, r = frames_for(p)
            if o is None:
                row.update(status="not_recomputable", detail="A dataset this step used is not available.")
            else:
                res = run_analysis(req, o, r, [d["sha256"] for d in p.get("datasets", [])])
                out = optimizer(res, p["request"])
                got = {"status": out["status"], "plan": (out.get("optimal") or {}).get("plan"),
                       "value": (out.get("optimal") or {}).get("value"), "cost": (out.get("optimal") or {}).get("cost")}
                want = {"status": p.get("status"), "plan": p.get("plan"), "value": p.get("value"), "cost": p.get("cost")}
                if got == want:
                    row.update(status="reproduced", detail=f"Plan {got['plan']} · value {got['value']} · cost {got['cost']}")
                elif (got["status"] == want["status"] == "optimal" and got["value"] == want["value"] and got["cost"] == want["cost"]
                      and _recorded_plan_checks(problem, res, p, want["plan"])):
                    # a different solver build may pick another plan of identical quality: say so, do not hide it
                    row.update(status="equivalent", detail=f"Re-computed an equally good plan {got['plan']} (value {got['value']}, cost {got['cost']}); "
                                                           f"the recorded plan {want['plan']} was re-checked: feasible with the same value and cost.")
                else:
                    row.update(status="differs", detail=f"Stored {want}, re-computed {got}")
        elif k == "evidence_repair":
            req, o, r = frames_for(p)
            if o is None:
                row.update(status="not_recomputable", detail="A dataset this step used is not available.")
            else:
                res = run_analysis(req, o, r, [d["sha256"] for d in p.get("datasets", [])])
                from .repair import build_repair
                rep = build_repair(res)
                same = rep["statement_fingerprint"] == p.get("statement_fingerprint")
                row.update(status="reproduced" if same else "differs",
                           detail="Corrected statement re-derived identically from engine outputs." if same else "Corrected statement differs.")
        elif k in AI_KINDS:
            live = p.get("live_ai", True)
            row.update(status="replayed_stored_response" if live else "deterministic_planner_replayed",
                       detail=("Stored AI response shown as recorded "
                               f"({p.get('provider', '?')} · {p.get('model') or ', '.join(p.get('models', []) or []) or '?'}). "
                               "Replay of a stored response: no new inference was made.") if live else
                       "Deterministic planner trace shown as recorded (no AI involved).")
        else:
            row.update(status="recorded", detail="Recorded step (inputs and hashes).")
        results.append(row)
    counts: dict[str, int] = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {"chain_intact": chain_ok, "datasets": ds_status, "events": results, "counts": counts,
            "bundle_engine_version": bundle.get("engine_version"), "engine_version": ENGINE_VERSION,
            "note": "Deterministic steps were re-computed by this server. AI steps were not re-run; their stored responses are replays."}


def _diff(a: dict, b: dict) -> str:
    out = []
    for k in ("verdict", "population_status", "robustness"):
        if a.get(k) != b.get(k):
            out.append(f"{k}: stored {a.get(k)} vs re-computed {b.get(k)}")
    if a.get("bounds") != b.get("bounds"):
        out.append(f"bounds: stored {a.get('bounds')} vs re-computed {b.get('bounds')}")
    if a.get("counterexample") != b.get("counterexample"):
        out.append("counterexample differs")
    return "; ".join(out) or "Result fingerprint differs."


def dataframe_csv(df) -> bytes:
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")
