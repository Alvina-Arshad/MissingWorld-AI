"""Autonomous Evidence Discovery Agent: a bounded, resumable state machine.

Each call to ``advance`` performs exactly one step and returns its record, so the progress a
user sees is the progress that happened. The agent pauses for human confirmation of material
assumptions and before building any hypothetical corrected model. There are no loops: the step
queue only shrinks, except for a single inserted confirmation, and a hard step limit applies.
Model reasoning is never shown: the AI's outputs (extraction, plan) are shown with their
validation results.
"""
from __future__ import annotations

import json
import os
import threading
import logging
import time
import traceback
import uuid
from dataclasses import dataclass, field
from typing import Optional

from ..ai import extract_mc
from ..ai.extract import dataset_summaries
from ..ai.extract_mc import Extraction, XStatement
from ..ai.provider import ProviderError, get_provider
from ..data.store import STORE
from ..engines import compiler as C
from ..engines import consistency
from ..engines import multiclaim as mc
from . import presets
from .tools import POPULATION_TOOLS, TOOLS, RunCtx, h, run_tool

AI_SESSION_LIMIT = int(os.environ.get("MW_AI_SESSION_LIMIT", "25"))
MAX_STEPS = 60
MAX_PER_SESSION = 6
TTL_SECONDS = 2 * 60 * 60
AGENT_VERSION = "evidence-agent/1.0"

STATES = ["initialized", "ingested", "claims_extracted", "relationships_identified", "ambiguities_identified", "constraints_proposed",
          "awaiting_confirmation", "compiled", "plan_created", "executing_tools", "awaiting_repair_confirmation", "independently_checked",
          "contradictions_analyzed", "worlds_generated", "decision_analyzed", "evidence_recommended", "certificate_generated", "completed"]
TERMINAL = {"completed", "partial", "unsupported", "insufficient_evidence", "invalid_input", "solver_timeout", "solver_unknown",
            "quota_exhausted", "provider_failure", "cancelled", "internal_error"}
RECOVERABLE = {"quota_exhausted", "provider_failure"}
WAITING = {"awaiting_confirmation", "awaiting_repair_confirmation"}

# Canonical order of analysis tools after compilation (prerequisites always come earlier).
CANON = ["verify_statistical_claim", "solve_multi_claim_consistency", "identify_conflicting_constraints", "compute_minimum_repair",
         "test_report_conclusions", "calculate_identification_bounds", "generate_feasible_world", "generate_adversarial_counterexample",
         "calculate_tipping_point", "evaluate_sensitivity", "optimize_evidence_collection", "compare_decision_strategies",
         "calculate_worst_case_loss", "calculate_minimax_regret", "identify_decision_conditions"]
MANDATORY = {"solve_multi_claim_consistency", "identify_conflicting_constraints", "compute_minimum_repair", "test_report_conclusions"}
FINAL = ["verify_world_assignment", "build_dependency_graph", "generate_certificate", "verify_certificate"]
STATE_AFTER = {"identify_conflicting_constraints": "contradictions_analyzed", "compute_minimum_repair": "contradictions_analyzed",
               "calculate_identification_bounds": "worlds_generated", "generate_feasible_world": "worlds_generated",
               "generate_adversarial_counterexample": "worlds_generated", "calculate_tipping_point": "decision_analyzed",
               "evaluate_sensitivity": "decision_analyzed", "compare_decision_strategies": "decision_analyzed",
               "calculate_worst_case_loss": "decision_analyzed", "calculate_minimax_regret": "decision_analyzed",
               "identify_decision_conditions": "decision_analyzed", "optimize_evidence_collection": "evidence_recommended",
               "verify_world_assignment": "independently_checked", "generate_certificate": "certificate_generated",
               "verify_certificate": "certificate_generated"}


class InvestigationError(ValueError):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


@dataclass
class Investigation:
    id: str
    sid: str
    document_id: str
    mode: str                         # ai | reference | user
    preset_id: Optional[str] = None
    dataset_id: Optional[str] = None
    consent: bool = False
    model: Optional[str] = None
    ai_planner: bool = False
    auto_confirm: bool = False
    state: str = "initialized"
    created: float = field(default_factory=time.time)
    touched: float = field(default_factory=time.time)
    revision: int = 1
    queue: list = field(default_factory=list)
    steps: list = field(default_factory=list)
    waiting: Optional[dict] = None
    plan: Optional[dict] = None
    checks: list = field(default_factory=list)
    report: Optional[dict] = None
    ai_calls: list = field(default_factory=list)
    error: Optional[dict] = None
    ctx: Optional[RunCtx] = None
    lock: threading.Lock = field(default_factory=threading.Lock)
    user_extraction: Optional[Extraction] = None

    def public(self) -> dict:
        c = self.ctx
        return {"id": self.id, "state": self.state, "terminal": self.state in TERMINAL, "waiting": self.waiting,
                "recoverable": self.state in RECOVERABLE, "mode": self.mode, "preset_id": self.preset_id, "document_id": self.document_id,
                "dataset_id": self.dataset_id, "revision": self.revision, "steps": self.steps,
                "pending": [q["name"] for q in self.queue], "plan": self.plan, "checks": self.checks, "error": self.error,
                "ai_calls": self.ai_calls, "agent": AGENT_VERSION, "max_steps": MAX_STEPS,
                "extraction": c.extraction.model_dump(mode="json") if c and c.extraction else None,
                "extraction_meta": c.extraction_meta if c else None,
                "compiled": _compiled_view(c) if c and c.clarify else None,
                "choices": c.choices if c else {}, "repair_option": c.repair_option if c else None,
                "repair_changes": c.repair_changes if c else [],
                "report_ready": self.report is not None}


def _compiled_view(c: RunCtx) -> dict:
    cl = c.clarify
    k = cl["compiled"]
    return {"status": k["status"], "counts": k.get("counts"), "errors": k["errors"], "assumptions": k["assumptions"],
            "statements": k["statements"], "decision": k["decision"], "unresolved_notes": k["unresolved_notes"],
            "dimensions": cl["dimensions"], "material": cl["material"], "immaterial": cl["immaterial"],
            "base": {"status": cl["base"]["status"], "decisions": {kk: v["verdict"] for kk, v in cl["base"]["decisions"].items()},
                     "conclusions": {kk: v["verdict"] for kk, v in cl["base"]["conclusions"].items()}} if cl.get("base") else None,
            "spec": c.spec.model_dump(mode="json") if c.spec else None, "spec_sha256": h(c.spec.model_dump(mode="json")) if c.spec else None}


# ---------------------------------------------------------------------------------------------
# Session-scoped registry
# ---------------------------------------------------------------------------------------------
_LOCK = threading.Lock()
_REG: dict[str, dict[str, Investigation]] = {}


def _gc() -> None:
    now = time.time()
    for sid in list(_REG):
        for iid in list(_REG[sid]):
            if now - _REG[sid][iid].touched > TTL_SECONDS:
                del _REG[sid][iid]
        if not _REG[sid]:
            del _REG[sid]


def get(sid: str, iid: str) -> Investigation:
    with _LOCK:
        inv = _REG.get(sid, {}).get(iid)
    if inv is None:
        raise InvestigationError("Investigation not found (it may have expired).", 404)
    inv.touched = time.time()
    return inv


def create(sid: str, *, document_id: str, mode: str, preset_id: Optional[str] = None, dataset_id: Optional[str] = None,
           consent: bool = False, model: Optional[str] = None, ai_planner: bool = False, auto_confirm: bool = False,
           extraction: Optional[Extraction] = None) -> Investigation:
    if sid.startswith("ephemeral-"):
        raise InvestigationError("Investigations need a browser session (X-MW-Session header).", 400)
    doc = STORE.get_document(sid, document_id)
    if doc is None:
        raise InvestigationError("Document not found.", 404)
    if dataset_id and STORE.get_dataset(sid, dataset_id) is None:
        raise InvestigationError("Dataset not found.", 404)
    if mode == "reference" and extraction is None and (preset_id is None or presets.reference_extraction(preset_id) is None):
        raise InvestigationError("A saved reference extraction exists only for the built-in presets.", 422)
    if mode == "user" and extraction is None:
        raise InvestigationError("Manual mode needs the claims you entered.", 422)
    if (mode == "ai" or ai_planner) and not consent:
        raise InvestigationError("Explicit consent is required before the document is sent to the external AI provider.", 400)
    inv = Investigation(id=uuid.uuid4().hex[:12], sid=sid, document_id=document_id, mode=mode, preset_id=preset_id, dataset_id=dataset_id,
                        consent=consent, model=model, ai_planner=ai_planner, auto_confirm=auto_confirm, user_extraction=extraction)
    inv.ctx = RunCtx(doc=doc)
    inv.queue = [{"kind": "stage", "name": n} for n in ("ingest", "extract", "relationships", "ambiguities")]
    with _LOCK:
        _gc()
        mine = _REG.setdefault(sid, {})
        if len(mine) >= MAX_PER_SESSION:
            oldest = min(mine.values(), key=lambda i: i.touched)
            del mine[oldest.id]
        mine[inv.id] = inv
    STORE.record_event(sid, "investigation_started", {"investigation_id": inv.id, "mode": mode, "preset": preset_id,
                                                      "document_sha256": doc.sha256, "agent": AGENT_VERSION})
    return inv


# ---------------------------------------------------------------------------------------------
# Stepping
# ---------------------------------------------------------------------------------------------
def advance(inv: Investigation) -> dict:
    if not inv.lock.acquire(blocking=False):
        raise InvestigationError("This investigation is already running a step.")
    try:
        if inv.state in TERMINAL:
            raise InvestigationError(f"The investigation has ended ({inv.state.replace('_', ' ')}).")
        if inv.state in WAITING:
            raise InvestigationError("Waiting for your confirmation.")
        if not inv.queue:
            raise InvestigationError("Nothing left to run.")
        if len(inv.steps) >= MAX_STEPS:
            _end(inv, "partial", "Step limit reached.")
            raise InvestigationError("Step limit reached.")
        item = inv.queue.pop(0)
        t0 = time.perf_counter()
        rec = {"n": len(inv.steps) + 1, "kind": item["kind"], "name": item["name"], "revision": inv.revision,
               "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        try:
            if item["kind"] == "stage":
                rec.update(_STAGES[item["name"]](inv))
            else:
                rec.update(_tool(inv, item["name"]))
        except ProviderError as e:
            state = "quota_exhausted" if e.kind in ("quota_exceeded", "rate_limited", "quota") or e.status == 429 else "provider_failure"
            rec.update(status="failed", reason=e.message[:300])
            _end(inv, state, e.message[:300], recoverable=True)
        except InvestigationError:
            raise
        except Exception as e:      # a defect must end the run visibly, never crash the server or pass as a result
            # code locations only: the exception message could quote document content
            logging.getLogger("missingworld").error("investigation step %s failed (%s)\n%s", item["name"], type(e).__name__,
                                                    "".join(traceback.format_tb(e.__traceback__)))
            rec.update(status="failed", reason=f"Internal error ({type(e).__name__}).")
            _end(inv, "internal_error", "An internal error stopped this step. The investigation ended without a final result.")
        rec["ms"] = round((time.perf_counter() - t0) * 1000, 2)
        rec["state_after"] = inv.state
        inv.steps.append(rec)
        STORE.record_event(inv.sid, "investigation_step", {"investigation_id": inv.id, "n": rec["n"], "name": rec["name"],
                                                           "status": rec.get("status"), "state": inv.state,
                                                           "output_sha256": rec.get("output_sha256")})
        return rec
    finally:
        inv.lock.release()


def run_until_pause(inv: Investigation, limit: int = MAX_STEPS) -> list[dict]:
    out = []
    while inv.queue and inv.state not in TERMINAL and inv.state not in WAITING and len(out) < limit:
        out.append(advance(inv))
    return out


def _end(inv: Investigation, state: str, message: str, recoverable: bool = False) -> None:
    inv.state = state
    inv.error = {"state": state, "message": message, "recoverable": recoverable}


def _tool(inv: Investigation, name: str) -> dict:
    ctx = inv.ctx
    if name == "solve_multi_claim_consistency" and ctx.mc_original is None:
        ctx.mc_original = mc.solve(ctx.spec)
        STORE.record_event(inv.sid, "multiclaim_run", {"spec_sha256": h(ctx.spec.model_dump(mode="json")), "title": ctx.spec.title,
                                                       "status": ctx.mc_original["status"], "claims": len(ctx.spec.claims),
                                                       "conflict": (ctx.mc_original.get("conflict") or {}).get("claims"),
                                                       "decisions": {d["id"]: d["verdict"] for d in ctx.mc_original.get("decisions", [])},
                                                       "engine": mc.ENGINE, "source": "investigation"})
        if ctx.mc_original["status"] == "sat":
            ctx.mc_working = ctx.mc_original
            ctx.pop = C.population_model(ctx.extraction, ctx.spec, ctx.mc_original)
    rec = run_tool(name, ctx)
    if rec["status"] == "done":
        inv.state = STATE_AFTER.get(name, "executing_tools")
    else:
        inv.state = inv.state if inv.state != "plan_created" else "executing_tools"
    if name == "solve_multi_claim_consistency":
        st = ctx.mc_original["status"]
        if st in ("timeout", "unknown"):
            # no contradiction is claimed; downstream population tools cannot run
            inv.queue = [q for q in inv.queue if q["name"] not in POPULATION_TOOLS]
            inv.error = {"state": "solver_timeout" if st == "timeout" else "solver_unknown",
                         "message": ctx.mc_original.get("message"), "recoverable": False}
    if name == "compute_minimum_repair" and ctx.mc_original and ctx.mc_original["status"] == "unsat":
        rp = rec.get("result") or {}
        inv.state = "awaiting_repair_confirmation"
        inv.waiting = {"kind": "confirm_repair", "options": rp.get("options", []), "set_aside_options": rp.get("set_aside_options", []),
                       "message": ("The reported figures are inconsistent, so no world satisfies them. To explore what would follow, choose a "
                                   "hypothetical correction. It is labelled as hypothetical everywhere and the original evidence is not changed. "
                                   "Or continue without a correction: no worlds, bounds or decision analysis are produced from an inconsistent model.")}
    return rec


def _stage_ingest(inv: Investigation) -> dict:
    ctx = inv.ctx
    if inv.dataset_id:
        ctx.dataset_profile = {"dataset_id": inv.dataset_id, "status": "attached"}
    rec = run_tool("inspect_document", ctx)
    if inv.dataset_id:
        d = STORE.get_dataset(inv.sid, inv.dataset_id)
        ctx.dataset_profile = {"dataset_id": inv.dataset_id, "label": d.meta.label, "rows": d.meta.row_count,
                               "columns": [c.name for c in d.meta.columns][:60], "synthetic": d.meta.synthetic}
        run_tool("profile_dataset", ctx)
    inv.state = "ingested"
    return {**rec, "name": "ingest"}


def _ai_guard(inv: Investigation) -> None:
    if not inv.consent:
        raise ProviderError("consent_required", "Consent is required before the document is sent to the AI provider.", 400)
    p = get_provider()
    if not p.configured:
        raise ProviderError("missing_credentials", "No AI provider is configured on this server. Use the saved reference extraction or enter the claims.", 503)
    if not STORE.count_ai_call(inv.sid, AI_SESSION_LIMIT):
        raise ProviderError("quota_exceeded", f"This session reached its limit of {AI_SESSION_LIMIT} AI requests.", 429)


def _stage_extract(inv: Investigation) -> dict:
    ctx = inv.ctx
    if inv.mode == "ai":
        _ai_guard(inv)
        schema = ""
        if inv.dataset_id:
            d = STORE.get_dataset(inv.sid, inv.dataset_id)
            schema = dataset_summaries([("observed", d.meta)])
        out = extract_mc.extract(get_provider(), ctx.doc, schema, inv.model)
        ext = out["extraction"]
        meta = {k: out[k] for k in ("model", "usage", "latency_ms", "source", "extractor")}
        meta["provider"] = get_provider().name
        inv.ai_calls.append({"purpose": "extraction", **meta})
    elif inv.mode == "reference":
        if inv.user_extraction is not None:      # benchmark fixtures (not reachable through the API)
            ext = inv.user_extraction.model_copy(deep=True)
            for s in ext.statements:
                s.origin = "reference"
        else:
            ext = presets.reference_extraction(inv.preset_id)
        meta = {"source": "reference", "extractor": "saved reference extraction (developer-written, not AI)", "model": None}
    else:
        ext = inv.user_extraction.model_copy(deep=True)
        for s in ext.statements:
            s.origin = "user"
        meta = {"source": "user", "extractor": "entered by the user", "model": None}
    ext = _add_dataset_facts(inv, ext)
    ctx.extraction = ext
    ctx.extraction_meta = meta
    rec = run_tool("extract_claims", ctx)
    inv.state = "claims_extracted"
    if ext.document_contains_instructions or ctx.doc.injection_flags:
        rec["warning"] = "The document contains instruction-like text. It was treated as data and not followed."
    return {**rec, "name": "extract"}


def _add_dataset_facts(inv: Investigation, ext: Extraction) -> Extraction:
    """Observed counts per group, computed from the attached dataset (directly observed facts)."""
    if not inv.dataset_id or ext.mapping is None or not ext.mapping.group_column or not ext.mapping.outcome_column:
        return ext
    d = STORE.get_dataset(inv.sid, inv.dataset_id)
    df = d.df
    gc, oc = ext.mapping.group_column, ext.mapping.outcome_column
    if gc not in df.columns or oc not in df.columns or not ext.mapping.positive_values:
        return ext
    pos = {str(v).strip().lower() for v in ext.mapping.positive_values}
    vals = df[gc].astype(str).str.strip().str.lower()
    outc = df[oc].astype(str).str.strip().str.lower()
    new = list(ext.statements)
    roots = [g for g in ext.groups if not g.parent]
    for g in ext.groups:
        if g.parent is None:
            mask = vals == vals          # every row
            if len(roots) != 1:
                continue
        else:
            keys = {g.label.strip().lower(), g.id.lower()}
            mask = vals.isin(keys)
            if not mask.any():
                continue
        n, y = int(mask.sum()), int((mask & outc.isin(pos)).sum())
        for q, v in (("observed_count", n), ("observed_positive_count", y)):
            new.append(XStatement(id=f"d_{g.id}_{'n' if q == 'observed_count' else 'y'}"[:32], group=g.id, quantity=q, op="=", value=str(v),
                                  role="reported", origin="dataset", quote=None))
    return ext.model_copy(update={"statements": new[:60]})


def _stage_relationships(inv: Investigation) -> dict:
    ctx = inv.ctx
    r1 = run_tool("identify_population", ctx)
    r2 = run_tool("inspect_denominator", ctx)
    inv.state = "relationships_identified"
    return {"status": "done" if r1["status"] == r2["status"] == "done" else "partial", "name": "relationships",
            "result": {"population": r1.get("result"), "denominators": r2.get("result")}, "tools": ["identify_population", "inspect_denominator"]}


def _stage_ambiguities(inv: Investigation) -> dict:
    ctx = inv.ctx
    run_tool("detect_missing_evidence", ctx)
    _recompile(inv)
    run_tool("resolve_source_reference", ctx)
    rec = run_tool("compile_constraints", ctx)
    k = ctx.clarify["compiled"]
    if k["status"] == "invalid":
        _end(inv, "invalid_input", "; ".join(k["errors"])[:400])
        return {**rec, "name": "ambiguities"}
    if k["status"] == "insufficient_evidence":
        _end(inv, "insufficient_evidence", "No statement could be compiled into a constraint.")
        inv.queue = [{"kind": "stage", "name": "report"}]
        inv.state = "insufficient_evidence"
        _finish_report(inv)
        return {**rec, "name": "ambiguities"}
    inv.state = "constraints_proposed"
    if inv.auto_confirm and not ctx.clarify["material"]:
        inv.queue.append({"kind": "stage", "name": "plan"})
        inv.state = "compiled"
        rec["auto_confirmed"] = True
    else:
        inv.state = "awaiting_confirmation"
        inv.waiting = {"kind": "confirm_constraints", "material": ctx.clarify["material"],
                       "questions": [d for d in ctx.clarify["dimensions"] if d["key"] in ctx.clarify["material"]],
                       "message": ("Review the constraints. " + (f"{len(ctx.clarify['material'])} question(s) change the answer and need yours; "
                                                                 "or continue with the defaults, and the report will state what would change."
                                                                 if ctx.clarify["material"] else "No open question changes the answer."))}
    return {**rec, "name": "ambiguities"}


def _recompile(inv: Investigation) -> None:
    ctx = inv.ctx
    ctx.clarify = C.clarify(ctx.extraction, ctx.doc, ctx.choices)
    k = ctx.clarify["compiled"]
    ctx.spec = k["spec"]
    ctx.conclusions = k["conclusions"]


def _stage_plan(inv: Investigation) -> dict:
    ctx = inv.ctx
    det = deterministic_plan(ctx)
    plan = {"source": "deterministic", "tools": det, "proposed": None, "dropped": []}
    if inv.ai_planner:
        try:
            _ai_guard(inv)
            plan = ai_plan(inv, det)
        except ProviderError as e:
            plan["ai_error"] = e.message[:200]
    inv.plan = plan
    inv.queue = [{"kind": "tool", "name": t["name"]} for t in plan["tools"]] + [{"kind": "tool", "name": n} for n in FINAL] + \
                [{"kind": "stage", "name": "checks"}, {"kind": "stage", "name": "report"}]
    inv.state = "plan_created"
    return {"status": "done", "name": "plan", "result": {"source": plan["source"], "tools": [t["name"] for t in plan["tools"]]}}


def deterministic_plan(ctx: RunCtx) -> list[dict]:
    f = ctx.facts()
    e = ctx.extraction
    out = []
    for n in CANON:
        req = set(TOOLS[n].requires)
        why = None
        if "decision" in req and "decision" not in f:
            why = "no decision threshold in the report"
        elif "costs" in req and "costs" not in f:
            why = "no collection costs in the report"
        elif "losses" in req and "losses" not in f:
            why = "no costs of wrong decisions in the report"
        elif n == "test_report_conclusions" and not ctx.conclusions:
            why = "the report draws no numeric conclusion"
        elif n == "verify_statistical_claim" and not any(s.quantity in C.RATE_Q for s in e.statements):
            why = "no reported rate"
        if why is None:
            out.append({"name": n, "reason": TOOLS[n].description})
    return out


PLANNER_SYSTEM = """You plan which analysis tools an evidence-verification agent should run on a report.
You receive a structured summary (no document text). Choose the tools that are relevant, in any order, with a one-sentence reason each.
Only use tool names from the list. Do not invent numbers. Mandatory checks are added automatically."""
PLANNER_SCHEMA = {"type": "OBJECT", "properties": {"tools": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "name": {"type": "STRING"}, "reason": {"type": "STRING"}}, "required": ["name", "reason"]}}}, "required": ["tools"]}


def ai_plan(inv: Investigation, det: list[dict]) -> dict:
    ctx = inv.ctx
    e = ctx.extraction
    summary = {"groups": len(e.groups), "subgroups": sum(1 for g in e.groups if g.parent), "statements": len(e.statements),
               "conclusions": len(ctx.conclusions), "decision_threshold": e.decision is not None, "collection_costs": bool(e.costs),
               "wrong_decision_costs": e.losses is not None, "material_questions": len(ctx.clarify["material"]),
               "respondent_to_population_flags": len((ctx.results.get("inspect_denominator") or {}).get("flags", [])),
               "available_tools": [{"name": n, "description": TOOLS[n].description, "requires": list(TOOLS[n].requires)} for n in CANON]}
    resp = get_provider().generate_json(PLANNER_SYSTEM, json.dumps(summary), PLANNER_SCHEMA, inv.model)
    inv.ai_calls.append({"purpose": "planning", "model": resp.model, "usage": resp.usage, "latency_ms": resp.latency_ms, "provider": get_provider().name})
    proposed = [t for t in (resp.data or {}).get("tools", []) if isinstance(t, dict)][:30]
    allowed = {t["name"] for t in det}
    chosen, dropped = {}, []
    for t in proposed:
        n = str(t.get("name", ""))
        if n in allowed:
            chosen[n] = str(t.get("reason", ""))[:200]
        else:
            dropped.append({"name": n[:60], "why": "unknown tool" if n not in TOOLS else "prerequisites not available for this report"})
    for n in MANDATORY & allowed:
        chosen.setdefault(n, "Mandatory check (added by validation).")
    tools = [{"name": n, "reason": chosen[n]} for n in CANON if n in chosen]   # canonical order keeps prerequisites first
    skipped = [{"name": t["name"], "why": "not selected by the planner"} for t in det if t["name"] not in chosen]
    return {"source": "ai", "model": resp.model, "tools": tools, "proposed": proposed, "dropped": dropped, "not_selected": skipped}


def _stage_checks(inv: Investigation) -> dict:
    inv.checks = consistency.run_checks(inv.ctx)
    failed = [c for c in inv.checks if c["status"] == "fail"]
    inv.state = "independently_checked"
    return {"status": "failed" if failed else "done", "name": "checks",
            "result": {"passed": sum(1 for c in inv.checks if c["status"] == "pass"), "failed": len(failed),
                       "skipped": sum(1 for c in inv.checks if c["status"] == "skipped")}}


def _finish_report(inv: Investigation) -> None:
    from . import report as R
    inv.report = R.build(inv)


def _stage_report(inv: Investigation) -> dict:
    _finish_report(inv)
    run_tool("generate_integrity_report", inv.ctx)
    run_tool("validate_numerical_summary", inv.ctx)
    failed_checks = any(c["status"] == "fail" for c in inv.checks)
    summary_ok = inv.report["summary_validation"]["status"] == "pass"
    tool_fail = any(s.get("status") == "failed" for s in inv.steps)
    if inv.error and inv.error.get("state") in ("solver_timeout", "solver_unknown"):
        inv.state = inv.error["state"]
    elif failed_checks or not summary_ok or tool_fail:
        inv.state = "partial"
    else:
        inv.state = "completed"
    from . import report as R
    inv.report["state"] = inv.state
    inv.report["report_sha256"] = R.seal(inv.report)
    STORE.record_event(inv.sid, "investigation_completed", {"investigation_id": inv.id, "state": inv.state,
                                                            "verdict": inv.report["verdict"]["code"], "report_sha256": inv.report["report_sha256"]})
    return {"status": "done", "name": "report", "result": {"verdict": inv.report["verdict"], "summary_validation": inv.report["summary_validation"]["status"]}}


_STAGES = {"ingest": _stage_ingest, "extract": _stage_extract, "relationships": _stage_relationships, "ambiguities": _stage_ambiguities,
           "plan": _stage_plan, "checks": _stage_checks, "report": _stage_report}


# ---------------------------------------------------------------------------------------------
# Human-in-the-loop actions
# ---------------------------------------------------------------------------------------------
def _invalidate(inv: Investigation, keep_extraction: bool = True) -> None:
    ctx = inv.ctx
    for k in list(ctx.results):
        if k not in ("inspect_document", "profile_dataset", "extract_claims", "identify_population", "inspect_denominator", "detect_missing_evidence"):
            del ctx.results[k]
    ctx.mc_original = ctx.mc_working = ctx.repaired = ctx.pop = None
    ctx.repair_option, ctx.repair_changes = None, []
    inv.checks, inv.report, inv.plan, inv.error, inv.waiting = [], None, None, None, None
    inv.revision += 1
    inv.steps.append({"n": len(inv.steps) + 1, "kind": "event", "name": "invalidated", "status": "done", "revision": inv.revision,
                      "reason": "Assumptions or claims changed: every dependent result was discarded.", "ms": 0})


def confirm(inv: Investigation, choices: dict[str, str]) -> dict:
    """Confirm the constraint model (optionally answering material questions). Can be repeated later: changing
    an assumption invalidates every dependent result."""
    with inv.lock:
        if inv.ctx.extraction is None or inv.ctx.clarify is None:
            raise InvestigationError("Nothing to confirm yet.")
        if inv.state == "cancelled":
            raise InvestigationError("The investigation was cancelled.")
        valid = {d["key"]: {o["id"] for o in d["options"]} for d in inv.ctx.clarify["dimensions"]}
        clean = {k: v for k, v in (choices or {}).items() if k in valid and v in valid[k]}
        changed = clean != {k: v for k, v in inv.ctx.choices.items() if k in valid} or inv.state not in ("awaiting_confirmation",)
        if inv.state != "awaiting_confirmation":
            _invalidate(inv)
        inv.ctx.choices = {**inv.ctx.choices, **clean}
        _recompile(inv)
        k = inv.ctx.clarify["compiled"]
        if k["status"] != "compiled":
            _end(inv, "invalid_input" if k["status"] == "invalid" else "insufficient_evidence", "; ".join(k["errors"]) or "Nothing to analyse.")
            return inv.public()
        inv.waiting = None
        inv.error = None
        inv.state = "compiled"
        inv.queue = [{"kind": "stage", "name": "plan"}]
        inv.steps.append({"n": len(inv.steps) + 1, "kind": "event", "name": "constraints_confirmed", "status": "done", "revision": inv.revision,
                          "result": {"choices": inv.ctx.choices, "unanswered_material": [m for m in inv.ctx.clarify["material"]],
                                     "changed": changed}, "ms": 0})
        return inv.public()


def confirm_repair(inv: Investigation, option: Optional[dict]) -> dict:
    with inv.lock:
        if inv.state != "awaiting_repair_confirmation":
            raise InvestigationError("No correction is awaiting confirmation.")
        ctx = inv.ctx
        inv.waiting = None
        if option is None:
            ctx.repair_option = {"type": "none"}
            inv.queue = [q for q in inv.queue if q["name"] not in POPULATION_TOOLS]
            inv.steps.append({"n": len(inv.steps) + 1, "kind": "event", "name": "correction_declined", "status": "done", "revision": inv.revision,
                              "reason": "No hypothetical correction: no worlds or decision analysis from an inconsistent model.", "ms": 0})
        else:
            try:
                new, changes = C.repaired_spec(ctx.spec, ctx.mc_original, option)
            except (C.CompileError, ValueError) as e:
                inv.state = "awaiting_repair_confirmation"
                inv.waiting = inv.waiting or {"kind": "confirm_repair"}
                raise InvestigationError(str(e), 422)
            res = mc.solve(new)
            if res["status"] != "sat":
                inv.state = "awaiting_repair_confirmation"
                raise InvestigationError("That correction does not make the figures consistent. Choose another option.", 422)
            ctx.repaired, ctx.repair_changes, ctx.repair_option, ctx.mc_working = new, changes, option, res
            ctx.pop = C.population_model(ctx.extraction, new, res)
            STORE.record_event(inv.sid, "multiclaim_run", {"spec_sha256": h(new.model_dump(mode="json")), "title": new.title, "status": res["status"],
                                                           "claims": len(new.claims), "decisions": {d["id"]: d["verdict"] for d in res.get("decisions", [])},
                                                           "engine": mc.ENGINE, "source": "investigation (hypothetical corrected model)"})
            inv.steps.append({"n": len(inv.steps) + 1, "kind": "event", "name": "correction_confirmed", "status": "done", "revision": inv.revision,
                              "result": {"option": option, "changes": changes, "label": "HYPOTHETICAL corrected model"}, "ms": 0})
        inv.state = "executing_tools"
        return inv.public()


def edit_extraction(inv: Investigation, ext: Extraction) -> dict:
    """The user corrects or adds statements. Edited statements are marked as user-entered."""
    with inv.lock:
        if inv.ctx.extraction is None:
            raise InvestigationError("Nothing extracted yet.")
        old = {s.id: s for s in inv.ctx.extraction.statements}
        for s in ext.statements:
            o = old.get(s.id)
            if o is None or o.model_dump(exclude={"origin"}) != s.model_dump(exclude={"origin"}):
                s.origin = "user"
            else:
                s.origin = o.origin
        _invalidate(inv)
        inv.ctx.extraction = ext
        inv.ctx.choices = {}
        inv.queue = [{"kind": "stage", "name": n} for n in ("relationships", "ambiguities")]
        inv.state = "claims_extracted"
        return inv.public()


def cancel(inv: Investigation) -> dict:
    with inv.lock:
        if inv.state in TERMINAL and inv.state != "cancelled":
            raise InvestigationError("The investigation has already ended.")
        inv.queue = []
        inv.waiting = None
        _end(inv, "cancelled", "Cancelled by the user.")
        return inv.public()


def retry(inv: Investigation, mode: Optional[str] = None, consent: Optional[bool] = None) -> dict:
    """After a quota or provider failure: retry, or switch to the saved reference extraction / manual entry."""
    with inv.lock:
        if inv.state not in RECOVERABLE:
            raise InvestigationError("Only an AI quota or provider failure can be retried.")
        if mode:
            if mode == "reference" and (inv.preset_id is None or presets.reference_extraction(inv.preset_id) is None):
                raise InvestigationError("No saved reference extraction for this document.", 422)
            inv.mode = mode
        if consent is not None:
            inv.consent = consent
        pending = [q for q in inv.queue]
        failed = inv.steps[-1]["name"] if inv.steps else "extract"
        inv.queue = [{"kind": "stage", "name": "extract"}] + [q for q in pending if q["name"] != "extract"] if failed == "extract" else \
            [{"kind": "stage", "name": failed}] + pending
        inv.state = "ingested" if failed == "extract" else "compiled"
        inv.error = None
        return inv.public()


def rerun(inv: Investigation) -> dict:
    """Re-run the analysis from the confirmed constraint model (same extraction and choices)."""
    with inv.lock:
        if inv.ctx.extraction is None or inv.ctx.spec is None:
            raise InvestigationError("Nothing to re-run yet.")
        _invalidate(inv)
        _recompile(inv)
        inv.state = "compiled"
        inv.queue = [{"kind": "stage", "name": "plan"}]
        return inv.public()
