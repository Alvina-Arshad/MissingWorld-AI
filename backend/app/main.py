"""MissingWorld AI — FastAPI application."""
from __future__ import annotations

from .envfile import load_env_file

load_env_file()

import csv
import io
import json
import re
import logging
import os
import uuid
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .ai import arena as arena_mod
from .ai import reliability as rel_mod
from .engines import lineage as lineage_mod
from .ai.agent import AgentContext, run_agent, run_planner
from .ai.explain import explain
from .ai.extract import disclosure, extract_claims
from .ai.extract_v2 import extract_claims_v2
from .ai.provider import ProviderError, get_provider
from .data.ingest import (DOCUMENT_TYPES, MAX_FILE_BYTES, TABULAR_TYPES, IngestError, build_dataset, build_document,
                          file_type_of, load_document, load_table)
from .data.store import STORE, StoredDataset
from .demos import DEMOS, demo_truth as demo_ground_truth, load_builtins
from .engines.analysis import run_analysis
from .engines.population import AnalysisError, resolve
from .engines.core import to_fraction
from .engines.optimizer import OptGroup, OptimizerError, OptProblem, analyse
from .engines.solver import GroupSpec, allocate_total
from .models import ENGINE_VERSION, AnalysisRequest, AnalysisResult, DatasetRole
from .report import build_report, to_markdown, worlds_csv, _safe_cell
from . import replay as replay_mod
from .api.p2 import router as p2_router
from .api.investigation import router as investigation_router
from .investigation.orchestrator import InvestigationError
from .engines.compiler import CompileError
from .engines.multiclaim import MultiClaimError
from .engines.adversarial import AdversarialError
from .engines.decision import DecisionError
from .engines.sensitivity import SensitivityError
from .session import sid_of, valid_sid
from .repair import build_repair, reword_with_ai
from .security import CSP, CSP_DOCS, LIMITS, is_heavy

log = logging.getLogger("missingworld")
logging.getLogger("httpx").setLevel(logging.WARNING)  # do not log outbound request lines
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

AI_SESSION_LIMIT = int(os.environ.get("MW_AI_SESSION_LIMIT", "25"))
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("MW_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]

app = FastAPI(title="MissingWorld AI", version=ENGINE_VERSION, docs_url="/api/docs", openapi_url="/api/openapi.json")
app.include_router(p2_router)
app.include_router(investigation_router)
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   allow_headers=["Content-Type", "X-MW-Session"], allow_credentials=False)


@app.on_event("startup")
def _startup() -> None:
    load_builtins()


@app.middleware("http")
async def security_headers(request: Request, call_next):
    cl = request.headers.get("content-length")
    if cl:
        if not cl.isdigit():
            return JSONResponse({"error": "bad_request", "message": "Invalid Content-Length."}, status_code=400)
        if int(cl) > MAX_FILE_BYTES + 1024 * 64:
            return JSONResponse({"error": "payload_too_large", "message": f"Uploads are limited to {MAX_FILE_BYTES // 1048576} MB."}, status_code=413)
    heavy = is_heavy(request.method, request.url.path)
    if heavy:
        ok, retry = LIMITS.allow(LIMITS.client_keys(request.headers, request.client.host if request.client else None))
        if not ok:
            return JSONResponse({"error": "rate_limited", "message": "Too many calculation requests. Please wait a moment and try again."},
                                status_code=429, headers={"Retry-After": str(retry)})
        if not await LIMITS.acquire():
            return JSONResponse({"error": "server_busy", "message": "The server is busy with other calculations. Please retry in a few seconds."},
                                status_code=503, headers={"Retry-After": "3"})
    try:
        resp = await call_next(request)
    finally:
        if heavy:
            LIMITS.leave()
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["X-Frame-Options"] = "SAMEORIGIN"
    resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    resp.headers["Content-Security-Policy"] = CSP_DOCS if request.url.path.startswith("/api/docs") else CSP
    return resp


@app.exception_handler(IngestError)
async def _ingest_err(_, e: IngestError):
    return JSONResponse({"error": "invalid_input", "message": str(e)}, status_code=422)


@app.exception_handler(AnalysisError)
async def _analysis_err(_, e: AnalysisError):
    return JSONResponse({"error": "analysis_error", "message": str(e)}, status_code=422)


@app.exception_handler(SensitivityError)
async def _sens_err(_, e: SensitivityError):
    return JSONResponse({"error": "invalid_input", "message": str(e)}, status_code=422)


@app.exception_handler(DecisionError)
async def _dec_err(_, e: DecisionError):
    return JSONResponse({"error": "invalid_input", "message": str(e)}, status_code=422)


@app.exception_handler(AdversarialError)
async def _adv_err(_, e: AdversarialError):
    return JSONResponse({"error": "invalid_input", "message": str(e)}, status_code=422)


@app.exception_handler(MultiClaimError)
async def _mc_err(_, e: MultiClaimError):
    return JSONResponse({"error": "invalid_input", "message": str(e)}, status_code=422)


@app.exception_handler(InvestigationError)
async def _inv_err(_, e: InvestigationError):
    return JSONResponse({"error": "investigation", "message": str(e)}, status_code=e.status)


@app.exception_handler(CompileError)
async def _compile_err(_, e: CompileError):
    return JSONResponse({"error": "invalid_input", "message": str(e)}, status_code=422)


@app.exception_handler(ProviderError)
async def _provider_err(_, e: ProviderError):
    return JSONResponse({"error": e.kind, "message": e.message}, status_code=e.status)


@app.exception_handler(RequestValidationError)
async def _validation_err(_, e: RequestValidationError):
    msgs = [f"{'.'.join(str(p) for p in err['loc'][1:])}: {err['msg']}" for err in e.errors()[:5]]
    return JSONResponse({"error": "validation_error", "message": "; ".join(msgs)}, status_code=422)


@app.exception_handler(Exception)
async def _unhandled(_, e: Exception):
    # Log the exception type and code location only: exception messages can contain uploaded values.
    import traceback
    where = "".join(traceback.format_tb(e.__traceback__, limit=-3)).strip().replace("\n", " | ")
    log.error("unhandled %s at %s", type(e).__name__, where)
    return JSONResponse({"error": "internal_error", "message": "An internal error occurred. No details are exposed."}, status_code=500)


_valid_sid = valid_sid


def _record(sid: str, kind: str, payload: dict) -> None:
    """Append an event to the session's investigation timeline (see /api/replay)."""
    STORE.record_event(sid, kind, payload)


def _ds_ref(d: StoredDataset, role: str) -> dict:
    return {"id": d.meta.id, "label": d.meta.label, "role": role, "sha256": d.meta.sha256, "builtin": d.meta.builtin, "rows": d.meta.row_count}


def _refs(o: StoredDataset, r: Optional[StoredDataset]) -> list[dict]:
    return [_ds_ref(o, "observed")] + ([_ds_ref(r, "reference")] if r is not None else [])


# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {"status": "ok", "engine_version": ENGINE_VERSION, "builtin_datasets": len(STORE.builtin_datasets)}


@app.get("/api/version")
def version():
    """Deployed build, without secrets. Render sets RENDER_GIT_COMMIT; MW_GIT_COMMIT overrides it for other hosts."""
    commit = os.environ.get("MW_GIT_COMMIT") or os.environ.get("RENDER_GIT_COMMIT") or None
    return {"commit": commit[:40] if commit and re.fullmatch(r"[0-9a-f]{7,40}", commit) else None,
            "commit_source": "MW_GIT_COMMIT" if os.environ.get("MW_GIT_COMMIT") else "RENDER_GIT_COMMIT" if os.environ.get("RENDER_GIT_COMMIT") else None,
            "engine_version": ENGINE_VERSION, "engines": _engine_versions()}


def _engine_versions() -> dict:
    from .certificates import verify_certificate
    from .engines import adversarial, decision, multiclaim, sensitivity
    from .engines import compiler as compiler_mod
    from .ai import extract_mc as extract_mc_mod
    from .investigation import orchestrator as orchestrator_mod
    from .certificates import signing as signing_mod
    return {"multiclaim": multiclaim.ENGINE, "adversarial": adversarial.ENGINE, "decision": decision.ENGINE,
            "sensitivity": sensitivity.ENGINE, "reliability": rel_mod.RELIABILITY_VERSION, "arena": arena_mod.ARENA_VERSION,
            "certificate_schema": verify_certificate.SCHEMA, "certificate_verifier": verify_certificate.VERIFIER_VERSION,
            "compiler": compiler_mod.COMPILER_VERSION, "extractor": extract_mc_mod.EXTRACTOR_VERSION, "agent": orchestrator_mod.AGENT_VERSION,
            "certificate_signer": signing_mod.info()["key_id"]}


@app.get("/api/config")
def config():
    p = get_provider()
    return {"engine_version": ENGINE_VERSION, "ai": {"provider": p.name, "configured": p.configured, "model": p.model,
            "allowed_models": getattr(p, "allowed_models", []), "session_limit": AI_SESSION_LIMIT},
            "limits": {"max_file_mb": MAX_FILE_BYTES // 1048576, "tabular_types": sorted(TABULAR_TYPES), "document_types": sorted(DOCUMENT_TYPES)},
            "retention": "Uploads are held in server memory only, per browser session, and deleted after 2 hours of inactivity or on 'Clear investigation data'."}


@app.post("/api/ai/check")
def ai_check():
    return get_provider().check()


@app.get("/api/demos")
def demos():
    return [{k: v for k, v in d.items() if k not in ("claim", "mapping")} for d in DEMOS.values()]


@app.get("/api/demos/{demo_id}")
def demo(demo_id: str):
    d = DEMOS.get(demo_id)
    if not d:
        raise HTTPException(404, "Unknown demo")
    return {"id": d["id"], "title": d["title"], "synthetic": d["synthetic"], "summary": d["summary"], "document_id": d["document_id"],
            "dictionary_id": d["dictionary_id"], "claim": d["claim"]().model_dump(mode="json"), "mapping": d["mapping"].model_dump(mode="json"),
            "has_ground_truth": d["ground_truth"] is not None}


@app.get("/api/demos/{demo_id}/ground-truth")
def demo_truth(demo_id: str):
    d = DEMOS.get(demo_id)
    if not d or not d["ground_truth"]:
        raise HTTPException(404, "No ground truth for this demo")
    t = demo_ground_truth(demo_id)
    if t is None:
        raise HTTPException(404, "Ground truth file missing")
    return {**t, "note": "Hidden evaluation ground truth from the complete public dataset; never used by the analysis."}


# ---- datasets ---------------------------------------------------------------
@app.get("/api/datasets")
def list_datasets(x_mw_session: Optional[str] = Header(None)):
    return [d.model_dump(mode="json") for d in STORE.list_datasets(sid_of(x_mw_session))]


@app.post("/api/datasets")
async def upload_dataset(file: UploadFile = File(...), role: str = Form("observed"), label: Optional[str] = Form(None),
                         x_mw_session: Optional[str] = Header(None)):
    data = await file.read(MAX_FILE_BYTES + 1)
    name = os.path.basename(file.filename or "upload")
    if file_type_of(name) not in TABULAR_TYPES:
        raise IngestError(f"Unsupported dataset type '.{file_type_of(name)}'. Use CSV, TSV, XLSX or JSON.")
    try:
        r = DatasetRole(role)
    except ValueError:
        raise IngestError("Role must be observed, reference, dictionary or other.") from None
    table = load_table(name, data)
    meta = build_dataset(id=f"ds-{uuid.uuid4().hex[:10]}", label=(label or name)[:80], role=r, filename=name, data=data, table=table)
    sid = sid_of(x_mw_session)
    try:
        STORE.add_dataset(sid, StoredDataset(meta, table.df))
    except ValueError as e:
        raise IngestError(str(e)) from None
    _record(sid, "dataset_added", {"id": meta.id, "label": meta.label, "role": meta.role.value, "filename": meta.filename, "sha256": meta.sha256,
                                   "rows": meta.row_count, "columns": len(meta.columns), "transformations": len(meta.transformations)})
    return meta.model_dump(mode="json")


@app.get("/api/datasets/{did}")
def get_dataset(did: str, offset: int = 0, limit: int = 50, x_mw_session: Optional[str] = Header(None)):
    d = STORE.get_dataset(sid_of(x_mw_session), did)
    if d is None:
        raise HTTPException(404, "Dataset not found (it may have expired).")
    limit = max(1, min(limit, 200))
    rows = d.df.iloc[max(0, offset): max(0, offset) + limit]
    return {"meta": d.meta.model_dump(mode="json"), "offset": offset, "rows": rows.to_dict(orient="records"),
            "row_indices": [int(i) for i in rows.index]}


class LabelPatch(BaseModel):
    label: str


@app.patch("/api/datasets/{did}")
def patch_dataset(did: str, body: LabelPatch, x_mw_session: Optional[str] = Header(None)):
    if did in STORE.builtin_datasets:
        raise HTTPException(403, "Built-in demonstration datasets are read-only.")
    lab = body.label.strip()[:80]
    if not lab:
        raise IngestError("Label cannot be empty.")
    m = STORE.update_label(sid_of(x_mw_session), did, lab)
    if m is None:
        raise HTTPException(404, "Dataset not found.")
    return m.model_dump(mode="json")


@app.delete("/api/datasets/{did}")
def delete_dataset(did: str, x_mw_session: Optional[str] = Header(None)):
    if did in STORE.builtin_datasets:
        raise HTTPException(403, "Built-in demonstration datasets cannot be removed.")
    if not STORE.remove_dataset(sid_of(x_mw_session), did):
        raise HTTPException(404, "Dataset not found.")
    return {"deleted": did}


@app.get("/api/datasets/{did}/coverage")
def dataset_coverage(did: str, reference_id: str, observed_key: str, reference_key: str, group: Optional[str] = None,
                     x_mw_session: Optional[str] = Header(None)):
    sid = sid_of(x_mw_session)
    o, r = STORE.get_dataset(sid, did), STORE.get_dataset(sid, reference_id)
    if o is None or r is None:
        raise HTTPException(404, "Dataset not found.")
    for df, col, nm in ((o.df, observed_key, "observed"), (r.df, reference_key, "reference")):
        if col not in df.columns:
            raise AnalysisError(f"Column '{col}' not in {nm} dataset.")
    ok = set(o.df[observed_key].str.strip())
    rk = r.df[reference_key].str.strip()
    rset = set(rk)
    out = {"reference_records": len(rk), "observed_unique": len(ok - {""}), "matched": len(ok & rset),
           "unmatched_observed": len((ok - {""}) - rset), "unobserved_reference": len(rset - ok),
           "duplicate_observed_ids": int(o.df[observed_key].str.strip().duplicated().sum())}
    if group and group in r.df.columns:
        by = []
        for g, sub in r.df.groupby(group):
            keys = set(sub[reference_key].str.strip())
            by.append({"group": str(g), "reference": len(keys), "observed": len(keys & ok)})
        out["groups"] = by
    return out


# ---- documents --------------------------------------------------------------
@app.get("/api/documents")
def list_documents(x_mw_session: Optional[str] = Header(None)):
    return [d.model_dump(mode="json", exclude={"text"}) for d in STORE.list_documents(sid_of(x_mw_session))]


@app.post("/api/documents")
async def upload_document(file: UploadFile = File(...), label: Optional[str] = Form(None), x_mw_session: Optional[str] = Header(None)):
    data = await file.read(MAX_FILE_BYTES + 1)
    name = os.path.basename(file.filename or "document")
    text, warnings = load_document(name, data)
    doc = build_document(id=f"doc-{uuid.uuid4().hex[:10]}", label=(label or name)[:80], filename=name, data=data, text=text, warnings=warnings)
    sid = sid_of(x_mw_session)
    try:
        STORE.add_document(sid, doc)
    except ValueError as e:
        raise IngestError(str(e)) from None
    _record(sid, "document_added", {"id": doc.id, "label": doc.label, "filename": doc.filename, "sha256": doc.sha256,
                                    "characters": doc.char_count, "injection_flags": len(doc.injection_flags)})
    return doc.model_dump(mode="json")


class TextDoc(BaseModel):
    text: str
    label: str = "Pasted text"


@app.post("/api/documents/text")
def paste_document(body: TextDoc, x_mw_session: Optional[str] = Header(None)):
    data = body.text.encode()
    text, warnings = load_document("pasted.txt", data)
    doc = build_document(id=f"doc-{uuid.uuid4().hex[:10]}", label=body.label[:80] or "Pasted text", filename="pasted.txt", data=data, text=text, warnings=warnings)
    sid = sid_of(x_mw_session)
    try:
        STORE.add_document(sid, doc)
    except ValueError as e:
        raise IngestError(str(e)) from None
    _record(sid, "document_added", {"id": doc.id, "label": doc.label, "filename": doc.filename, "sha256": doc.sha256,
                                    "characters": doc.char_count, "injection_flags": len(doc.injection_flags)})
    return doc.model_dump(mode="json")


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: str, x_mw_session: Optional[str] = Header(None)):
    d = STORE.get_document(sid_of(x_mw_session), doc_id)
    if d is None:
        raise HTTPException(404, "Document not found.")
    return d.model_dump(mode="json")


@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: str, x_mw_session: Optional[str] = Header(None)):
    if doc_id in STORE.builtin_documents:
        raise HTTPException(403, "Built-in documents cannot be removed.")
    if not STORE.remove_document(sid_of(x_mw_session), doc_id):
        raise HTTPException(404, "Document not found.")
    return {"deleted": doc_id}


@app.delete("/api/session")
def clear_session(x_mw_session: Optional[str] = Header(None)):
    return {"cleared_items": STORE.clear(sid_of(x_mw_session))}


# ---- AI --------------------------------------------------------------------
class ExtractRequest(BaseModel):
    document_id: str
    observed_dataset_id: Optional[str] = None
    reference_dataset_id: Optional[str] = None
    consent: bool = False
    model: Optional[str] = None
    pipeline: Literal["v1", "v2"] = "v2"


def _ai_guard(sid: str, consent: bool):
    if sid.startswith("ephemeral-"):
        raise ProviderError("session_required", "AI requests need a browser session (X-MW-Session header).", 400)
    if not consent:
        raise ProviderError("consent_required", "Explicit consent is required before content is sent to the external AI provider.", 400)
    if not get_provider().configured:
        raise ProviderError("missing_credentials", "No AI provider is configured on this server. Use manual claim specification or the saved reference extraction.", 503)
    if not STORE.count_ai_call(sid, AI_SESSION_LIMIT):
        raise ProviderError("quota_exceeded", f"This session reached its limit of {AI_SESSION_LIMIT} AI requests.", 429)


def _extract_inputs(sid, body: ExtractRequest):
    doc = STORE.get_document(sid, body.document_id)
    if doc is None:
        raise HTTPException(404, "Document not found.")
    ds = []
    for role, did in (("observed", body.observed_dataset_id), ("reference", body.reference_dataset_id)):
        if did:
            d = STORE.get_dataset(sid, did)
            if d is None:
                raise HTTPException(404, f"{role} dataset not found.")
            ds.append((role, d.meta))
    return doc, ds


@app.post("/api/ai/extract/disclosure")
def extract_disclosure(body: ExtractRequest, x_mw_session: Optional[str] = Header(None)):
    doc, ds = _extract_inputs(sid_of(x_mw_session), body)
    p = get_provider()
    return {**disclosure(doc, ds), "provider": p.name, "model": body.model or p.model, "configured": p.configured}


@app.post("/api/ai/extract")
def ai_extract(body: ExtractRequest, x_mw_session: Optional[str] = Header(None)):
    sid = sid_of(x_mw_session)
    doc, ds = _extract_inputs(sid, body)
    _ai_guard(sid, body.consent)
    log.info("ai_extract pipeline=%s doc_chars=%d datasets=%d", body.pipeline, doc.char_count, len(ds))  # no content logged
    if body.pipeline == "v1":
        out = {"pipeline": "v1", **extract_claims(get_provider(), doc, ds, body.model)}
    else:
        out = extract_claims_v2(get_provider(), doc, ds, body.model)
    _record(sid, "ai_extraction", {"pipeline": out.get("pipeline"), "provider": out.get("provider"), "model": out.get("model"),
                                   "usage": out.get("usage"), "latency_ms": out.get("latency_ms"), "document_id": doc.id,
                                   "document_sha256": doc.sha256, "live_ai": True,
                                   "claims": [{k: c.get(k) for k in ("id", "text", "claim_type", "scope", "reported_value", "threshold",
                                                                    "generalizes_to_population", "uncertainty_flags")} for c in out.get("claims", [])],
                                   "supporting_evidence": len(out.get("supporting_evidence") or []), "abstained": out.get("abstained", False),
                                   "checks": out.get("checks"), "model_flagged_instructions": out.get("model_flagged_instructions")})
    return out


def _datasets_for(sid: str, req: AnalysisRequest):
    m = req.mapping
    if not m.observed_dataset_id:
        raise AnalysisError("Select an observed outcome dataset.")
    o = STORE.get_dataset(sid, m.observed_dataset_id)
    if o is None:
        raise AnalysisError("The observed dataset is no longer available (it may have expired). Re-upload it.")
    r = None
    if m.reference_dataset_id:
        r = STORE.get_dataset(sid, m.reference_dataset_id)
        if r is None:
            raise AnalysisError("The reference dataset is no longer available.")
    return o, r


@app.post("/api/analysis")
def analysis(req: AnalysisRequest, x_mw_session: Optional[str] = Header(None)):
    sid = sid_of(x_mw_session)
    o, r = _datasets_for(sid, req)
    res = run_analysis(req, o.df, None if r is None else r.df, [o.meta.sha256] + ([r.meta.sha256] if r else []))
    if req.claim.status == "confirmed":
        _record(sid, "analysis_run", replay_mod.analysis_event(req, res, _refs(o, r)))
    return res.model_dump(mode="json")


class AgentRequest(BaseModel):
    analysis: AnalysisRequest
    document_id: Optional[str] = None
    consent: bool = False
    use_ai: bool = True
    model: Optional[str] = None


@app.post("/api/agent/run")
def agent_run(body: AgentRequest, x_mw_session: Optional[str] = Header(None)):
    sid = sid_of(x_mw_session)
    req = body.analysis
    if req.claim.status != "confirmed":
        raise AnalysisError("Confirm the claim specification before running the investigation agent.")
    o, r = _datasets_for(sid, req)
    doc = STORE.get_document(sid, body.document_id) if body.document_id else None
    ctx = AgentContext(req, o.df, None if r is None else r.df, doc, [o.meta.sha256] + ([r.meta.sha256] if r else []))
    if not body.use_ai or not get_provider().configured:
        out = run_planner(ctx)
    else:
        _ai_guard(sid, body.consent)
        out = run_agent(get_provider(), ctx, body.model)
    _record(sid, "agent_run", {"mode": out.get("mode"), "live_ai": out.get("live_ai"), "provider": out.get("provider"), "model": out.get("model"),
                               "usage": out.get("usage"), "datasets": _refs(o, r),
                               "steps": [{k: st.get(k) for k in ("step", "name", "tool", "inputs", "summary", "status", "actor")} for st in out.get("steps", [])],
                               "final": out.get("final")})
    return out


class ExplainRequest(BaseModel):
    analysis: AnalysisRequest
    consent: bool = False
    model: Optional[str] = None


@app.post("/api/ai/explain")
def ai_explain(body: ExplainRequest, x_mw_session: Optional[str] = Header(None)):
    sid = sid_of(x_mw_session)
    o, r = _datasets_for(sid, body.analysis)
    res = run_analysis(body.analysis, o.df, None if r is None else r.df, [o.meta.sha256] + ([r.meta.sha256] if r else []))
    _ai_guard(sid, body.consent)
    out = explain(get_provider(), res, body.model)
    _record(sid, "ai_explanation", {"provider": out.get("provider"), "model": out.get("model"), "usage": out.get("usage"),
                                    "input_hash": res.input_hash, "live_ai": True,
                                    "output": {k: v for k, v in out.items() if k not in ("usage",)}})
    return out


# ---- evidence collection optimizer --------------------------------------------
class OptGroupConfig(BaseModel):
    group: str
    cost: int = Field(1, ge=1, le=1_000_000)
    capacity: Optional[int] = Field(None, ge=0)
    minimum: int = Field(0, ge=0)
    weight: int = Field(1, ge=0, le=100)
    min_rate: Optional[float] = Field(None, ge=0, le=1)
    max_rate: Optional[float] = Field(None, ge=0, le=1)


class OptimizerRequest(BaseModel):
    analysis: AnalysisRequest
    groups: list[OptGroupConfig] = []
    budget: Optional[int] = Field(None, ge=0, le=1_000_000_000)
    objective: Literal["max_width_reduction", "min_cost_target_width", "min_cost_decision_reachable"] = "max_width_reduction"
    target_width: Optional[float] = Field(None, ge=0, le=1, description="Target worst-case width as a share of N")
    decision_side: Literal["met", "not_met"] = "met"
    illustrative: bool = False
    use_confirmed_group_bounds: bool = True
    budget_curve: bool = True


def _optimizer_problem(sid: str, body: OptimizerRequest):
    o, r = _datasets_for(sid, body.analysis)
    res = run_analysis(body.analysis, o.df, None if r is None else r.df, [o.meta.sha256] + ([r.meta.sha256] if r else []))
    p, info = _build_opt_problem(res, body)
    info["datasets"] = _refs(o, r)
    return p, info


def _build_opt_problem(res, body: OptimizerRequest):
    b = res.bounds
    if b.kind not in ("binary_proportion", "count"):
        raise AnalysisError("The optimizer supports binary outcome claims (proportions, counts and threshold comparisons).")
    if not b.available or b.N is None or b.m is None:
        raise AnalysisError(b.reason or "The reference population size is unknown, so identification bounds and collection plans cannot be computed.")
    cfg = {g.group: g for g in body.groups}
    confirmed = {g.group: g for g in body.analysis.assumptions.group_bounds if g.confirmed} if body.use_confirmed_group_bounds else {}
    raw_groups = [(g.group, g.unknown, g.observed_valid, g.observed_positive) for g in res.missingness.groups if g.unknown is not None]
    source = f"group column '{body.analysis.claim.group_column}'" if raw_groups else "single group (no group column)"
    if not raw_groups or sum(u for _, u, _, _ in raw_groups) > b.m:
        raw_groups, source = [("All", b.m, b.n or 0, b.y or 0)], "single group"
    elif sum(u for _, u, _, _ in raw_groups) < b.m:
        raw_groups.append(("(no group value)", b.m - sum(u for _, u, _, _ in raw_groups), 0, 0))
    groups = []
    for name, m, n_obs, y_obs in raw_groups:
        c = cfg.get(name)
        lo = c.min_rate if c and c.min_rate is not None else (confirmed[name].min_rate if name in confirmed else 0.0)
        hi = c.max_rate if c and c.max_rate is not None else (confirmed[name].max_rate if name in confirmed else 1.0)
        groups.append(OptGroup(name=name, m=m, cost=c.cost if c else 1, cap=c.capacity if c else None,
                               minimum=c.minimum if c else 0, weight=c.weight if c else 1,
                               min_rate=to_fraction(lo), max_rate=to_fraction(hi), observed_n=n_obs, observed_y=y_obs))
    th = body.analysis.claim.threshold
    target = None if body.target_width is None else int(body.target_width * b.N + 1e-9)
    p = OptProblem(N=b.N, y=b.y, groups=groups, budget=body.budget, objective=body.objective,
                   operator=th.operator.value if th else None, threshold=to_fraction(th.value) if th else None,
                   target_width=target, decision_side=body.decision_side)
    info = {"N": b.N, "y": b.y, "n": b.n, "m": b.m, "groups_source": source, "input_hash": res.input_hash,
            "verdict": res.verdict.value, "threshold": None if th is None else {"operator": th.operator.value, "value": th.value}}
    return p, info


class AdversarialRequest(BaseModel):
    analysis: AnalysisRequest
    objective: Literal["min_changes", "min_weighted_change", "min_groups_affected",
                       "max_deterioration", "min_threshold_violation", "max_world_difference"] = "min_changes"
    reference: Literal["none", "observed_rate", "custom"] = "observed_rate"
    custom_reference: Optional[dict[str, int]] = None
    weights: dict[str, int] = {}
    locked: list[str] = []
    threshold: Optional[float] = Field(None, ge=0, le=1)
    subgroup_conditions: list[dict] = []
    use_confirmed_group_bounds: bool = True


def _adversarial_problem(sid: str, body: AdversarialRequest):
    from fractions import Fraction as F
    import math
    from .engines.adversarial import AdvCondition, AdvGroup, AdvProblem
    o, r = _datasets_for(sid, body.analysis)
    res = run_analysis(body.analysis, o.df, None if r is None else r.df, [o.meta.sha256] + ([r.meta.sha256] if r else []))
    opt, info = _build_opt_problem(res, OptimizerRequest(analysis=body.analysis, use_confirmed_group_bounds=body.use_confirmed_group_bounds, budget_curve=False))
    th = body.analysis.claim.threshold
    if body.threshold is not None:
        op, tv = (th.operator.value if th else ">="), F(body.threshold).limit_denominator(10000)
    elif th is not None:
        op, tv = th.operator.value, to_fraction(th.value)
    else:
        raise AnalysisError("The adversarial engine needs a decision threshold: confirm one in the claim or set it here.")
    groups = [AdvGroup(name=g.name, m=g.m, observed_n=g.observed_n, observed_y=g.observed_y, min_rate=str(g.min_rate), max_rate=str(g.max_rate),
                       weight=body.weights.get(g.name, 1), locked=g.name in body.locked) for g in opt.groups]
    sym = {">=": "≥", ">": ">", "<=": "≤", "<": "<"}
    conds = [AdvCondition(label=f"Overall rate {sym.get(op, op)} {float(tv) * 100:g}%", groups=None, op=op, threshold=str(tv))]
    for c in body.subgroup_conditions[:4]:
        conds.append(AdvCondition(label=str(c.get("label") or f"{c.get('group')} {c.get('op', '>=')} {c.get('threshold')}")[:160],
                                  groups=[str(c.get("group"))], op=c.get("op", ">="), threshold=str(c.get("threshold"))))
    ref, ref_label = None, None
    if body.reference == "observed_rate":
        ref, overall = {}, (F(opt.y, info["n"]) if info.get("n") else F(1, 2))
        for g in opt.groups:
            rate = F(g.observed_y, g.observed_n) if g.observed_n else overall
            ref[g.name] = min(max(round(rate * g.m), g.L), g.U)
        ref_label = "Assumed reference: each group's unknown outcomes follow that group's observed rate (rounded, kept inside confirmed ranges). This is a modelling choice, not a finding."
    elif body.reference == "custom":
        ref, ref_label = body.custom_reference, "User-supplied reference world"
    from pydantic import ValidationError
    try:
        p = AdvProblem(N=opt.N, y=opt.y, groups=groups, conditions=conds, reference=ref, reference_label=ref_label, objective=body.objective)
    except ValidationError as e:
        raise AdversarialError("; ".join(err["msg"].replace("Value error, ", "") for err in e.errors()[:3])) from None
    info["datasets"] = _refs(o, r)
    return p, info


@app.post("/api/adversarial/plan")
def adversarial_plan(body: AdversarialRequest, x_mw_session: Optional[str] = Header(None)):
    from .engines.adversarial import solve as adv_solve
    sid = sid_of(x_mw_session)
    p, info = _adversarial_problem(sid, body)
    out = adv_solve(p)
    out["problem"] = p.model_dump(mode="json")
    out["investigation"] = {k: info[k] for k in ("N", "y", "n", "m", "groups_source", "input_hash", "verdict", "threshold") if k in info}
    _record(sid, "adversarial_run", {"objective": body.objective, "reference": body.reference, "verdict": out["verdict"],
                                     "counterexample": out.get("counterexample"), "datasets": info["datasets"], "engine": out["engine"],
                                     "input_hash": info.get("input_hash"), "problem_id": lineage_mod.problem_id(out["problem"])})
    return out


class DecisionGroupCfg(BaseModel):
    name: str
    cost: Optional[int] = Field(None, ge=0, le=10**9)
    capacity: Optional[int] = Field(None, ge=0)
    p: Optional[str] = Field(None, max_length=24)


class DecisionRequest(BaseModel):
    analysis: AnalysisRequest
    groups: list[DecisionGroupCfg] = []
    fixed_false_approve: int = Field(100, ge=0, le=10**12)
    per_outcome_false_approve: int = Field(0, ge=0, le=10**9)
    fixed_false_reject: int = Field(100, ge=0, le=10**12)
    per_outcome_false_reject: int = Field(0, ge=0, le=10**9)
    delay_cost: int = Field(0, ge=0, le=10**12)
    budget: Optional[int] = Field(None, ge=0, le=10**12)
    objective: Literal["worst_case", "regret", "expected"] = "worst_case"
    threshold: Optional[float] = Field(None, ge=0, le=1)
    use_confirmed_group_bounds: bool = True


@app.post("/api/decision/plan")
def decision_plan(body: DecisionRequest, x_mw_session: Optional[str] = Header(None)):
    from fractions import Fraction as F
    from pydantic import ValidationError
    from .engines import decision as dec
    sid = sid_of(x_mw_session)
    o, r = _datasets_for(sid, body.analysis)
    res = run_analysis(body.analysis, o.df, None if r is None else r.df, [o.meta.sha256] + ([r.meta.sha256] if r else []))
    opt, info = _build_opt_problem(res, OptimizerRequest(analysis=body.analysis, use_confirmed_group_bounds=body.use_confirmed_group_bounds, budget_curve=False))
    th = body.analysis.claim.threshold
    if body.threshold is not None:
        op, tv = (th.operator.value if th else ">="), F(body.threshold).limit_denominator(10000)
    elif th is not None:
        op, tv = th.operator.value, to_fraction(th.value)
    else:
        raise AnalysisError("The decision optimizer needs a decision threshold: confirm one in the claim or set it here.")
    cfg = {g.name: g for g in body.groups}
    groups = []
    for g in opt.groups:
        c = cfg.get(g.name)
        groups.append(dec.DGroup(name=g.name, m=g.m, lo=g.L, hi=g.U, cost=(c.cost if c and c.cost is not None else 1),
                                 capacity=(c.capacity if c else None), p=(c.p if c else None)))
    try:
        p = dec.DProblem(N=opt.N, y=opt.y, groups=groups, op=op, threshold=str(tv), objective=body.objective,
                         fixed_false_approve=body.fixed_false_approve, per_outcome_false_approve=body.per_outcome_false_approve,
                         fixed_false_reject=body.fixed_false_reject, per_outcome_false_reject=body.per_outcome_false_reject,
                         delay_cost=body.delay_cost, budget=body.budget)
    except ValidationError as e:
        raise DecisionError("; ".join(err["msg"].replace("Value error, ", "") for err in e.errors()[:3])) from None
    out = dec.solve(p)
    out["problem"] = p.model_dump(mode="json")
    out["investigation"] = {k: info[k] for k in ("N", "y", "n", "m", "groups_source", "input_hash", "verdict", "threshold") if k in info}
    _record(sid, "decision_run", {"objective": body.objective, "recommended": out["recommended"], "strategies": out["strategies"],
                                  "datasets": _refs(o, r), "engine": out["engine"], "input_hash": info.get("input_hash"),
                                  "problem_id": lineage_mod.problem_id(out["problem"])})
    return out


class SensitivityGroupCfg(BaseModel):
    name: str
    rate_range: Optional[tuple[float, float]] = None


class SensitivityRequest(BaseModel):
    analysis: AnalysisRequest
    groups: list[SensitivityGroupCfg] = []
    threshold: Optional[float] = Field(None, ge=0, le=1)
    resolution: int = Field(25, ge=5, le=61)
    pair: Optional[tuple[str, str]] = None
    use_confirmed_group_bounds: bool = True


@app.post("/api/sensitivity/plan")
def sensitivity_plan(body: SensitivityRequest, x_mw_session: Optional[str] = Header(None)):
    from fractions import Fraction as F
    from pydantic import ValidationError
    from .engines import sensitivity as sens
    sid = sid_of(x_mw_session)
    o, r = _datasets_for(sid, body.analysis)
    res = run_analysis(body.analysis, o.df, None if r is None else r.df, [o.meta.sha256] + ([r.meta.sha256] if r else []))
    opt, info = _build_opt_problem(res, OptimizerRequest(analysis=body.analysis, use_confirmed_group_bounds=body.use_confirmed_group_bounds, budget_curve=False))
    th = body.analysis.claim.threshold
    if body.threshold is not None:
        op, tv = (th.operator.value if th else ">="), F(body.threshold).limit_denominator(10000)
    elif th is not None:
        op, tv = th.operator.value, to_fraction(th.value)
    else:
        raise AnalysisError("The sensitivity laboratory needs a decision threshold: confirm one in the claim or set it here.")
    cfg = {g.name: g for g in body.groups}
    groups = []
    for g in opt.groups:
        c = cfg.get(g.name)
        rr = None
        if c and c.rate_range is not None:
            a, b = c.rate_range
            if not 0 <= a <= b <= 1:
                raise SensitivityError(f"Group '{g.name}': a rate range needs 0 <= lower <= upper <= 1.")
            rr = (str(F(a).limit_denominator(10000)), str(F(b).limit_denominator(10000)))
        groups.append(sens.SGroup(name=g.name, m=g.m, observed_n=g.observed_n, observed_y=g.observed_y, lo=g.L, hi=g.U, rate_range=rr))
    try:
        p = sens.SProblem(N=opt.N, y=opt.y, groups=groups, op=op, threshold=str(tv), resolution=body.resolution, pair=body.pair)
    except ValidationError as e:
        raise SensitivityError("; ".join(err["msg"].replace("Value error, ", "") for err in e.errors()[:3])) from None
    out = sens.solve(p)
    out["problem"] = p.model_dump(mode="json")
    out["investigation"] = {k: info[k] for k in ("N", "y", "n", "m", "groups_source", "input_hash", "verdict", "threshold") if k in info}
    _record(sid, "sensitivity_run", {"models": {m["id"]: m["verdict"] for m in out["models"]}, "tipping": out["tipping"],
                                     "datasets": _refs(o, r), "engine": out["engine"], "input_hash": info.get("input_hash"),
                                     "problem_id": lineage_mod.problem_id(out["problem"])})
    return out


@app.post("/api/optimizer/plan")
def optimizer_plan(body: OptimizerRequest, x_mw_session: Optional[str] = Header(None)):
    sid = sid_of(x_mw_session)
    p, info = _optimizer_problem(sid, body)
    try:
        out = analyse(p, curve=body.budget_curve, illustrative=body.illustrative)
    except OptimizerError as e:
        raise AnalysisError(str(e)) from None
    out["population"] = info
    _record(sid, "optimizer_run", {"request": body.model_dump(mode="json"), "status": out["status"], "datasets": info["datasets"],
                                   "plan": (out["optimal"] or {}).get("plan"), "value": (out["optimal"] or {}).get("value"),
                                   "cost": (out["optimal"] or {}).get("cost"), "input_hash": info["input_hash"]})
    return out


# ---- AI Challenge Arena -------------------------------------------------------
RESULTS_DIR = Path(os.environ.get("MW_RESULTS_DIR", Path(__file__).resolve().parents[2] / "benchmarks" / "results"))


@app.get("/api/arena/scenarios")
def arena_scenarios():
    return {"version": arena_mod.ARENA_VERSION, "scenarios": [arena_mod.public_scenario(s) for s in arena_mod.SCENARIOS],
            "prompt": {"system_shared": arena_mod.SYSTEM_SHARED, "assisted_only_paragraph": arena_mod.TOOLS_PARAGRAPH},
            "tools": [{"name": t["name"], "description": t["description"]} for t in arena_mod.TOOLS],
            "max_turns": arena_mod.MAX_TURNS}


@app.get("/api/arena/results")
def arena_results():
    f = RESULTS_DIR / "arena.json"
    if not f.exists():
        raise HTTPException(404, "No saved arena results on this server.")
    data = json.loads(f.read_text())
    raw_f = RESULTS_DIR / "arena_raw.json"
    if raw_f.exists():  # attach the preserved raw model output to each stored run
        raw = {(x["scenario_id"], x.get("rep", 0), x["condition"]): x.get("raw_response") for x in json.loads(raw_f.read_text()).get("runs", [])}
        for r in data.get("results", []):
            r["raw_response"] = raw.get((r["scenario_id"], r.get("rep", 0), r["condition"]))
    models = ", ".join(data.get("models_that_answered") or []) or data.get("requested_model", "?")
    data["mode"] = "saved"
    data["label"] = (f"Saved results from a live run on {str(data.get('run_started_utc', '?'))[:10]} ({models}). "
                     "Shown from storage: this is not a new inference.")
    return data


class ArenaRunRequest(BaseModel):
    scenario_id: str
    consent: bool = False
    model: Optional[str] = None


@app.post("/api/arena/run")
def arena_run(body: ArenaRunRequest, x_mw_session: Optional[str] = Header(None)):
    """Run one built-in scenario live in both conditions (same model). Counts as two AI requests for the session."""
    sid = sid_of(x_mw_session)
    s = arena_mod.SCENARIO_BY_ID.get(body.scenario_id)
    if s is None:
        raise HTTPException(404, "Unknown arena scenario.")
    _ai_guard(sid, body.consent)
    if not STORE.count_ai_call(sid, AI_SESSION_LIMIT):
        raise ProviderError("quota_exceeded", f"This session reached its limit of {AI_SESSION_LIMIT} AI requests.", 429)
    runs = arena_mod.run_scenario(get_provider(), s, body.model)
    errs = [r for r in runs if r.get("provider_error")]
    if len(errs) == len(runs):
        kind, msg = errs[0]["error"].split(": ", 1) if ": " in errs[0]["error"] else ("provider_error", errs[0]["error"])
        raise ProviderError(kind, msg, 429 if kind in ("quota_exceeded", "rate_limited") else 502)
    _record(sid, "arena_run", {"scenario_id": s.id, "models": sorted({r["model"] for r in runs if r.get("model")}),
                               "verdicts": {r["condition"]: (r.get("answer") or {}).get("verdict") for r in runs},
                               "correct": {r["condition"]: r["score"]["verdict_correct"] for r in runs}})
    return {"mode": "live", "label": "Live run: both conditions were just answered by the model named in each result.",
            "scenario_id": s.id, "truth": arena_mod.reference_answer(s), "runs": runs}


# ---- AI reliability laboratory ---------------------------------------------------
FROZEN_RELIABILITY = Path(os.environ.get("MW_RELIABILITY_FROZEN", Path(__file__).resolve().parents[2] / "benchmarks" / "data" / "reliability_frozen.json"))


def _rel_public(s, with_variants: bool = True) -> dict:
    d = rel_mod.public(s)
    d["engine"] = rel_mod.deterministic_answer(s)
    if with_variants:
        d["variants"] = [{"name": v.name, "relation": v.relation, "id": v.scenario.id, "document": v.scenario.document,
                          "truth": rel_mod.truth(v.scenario)["verdict"], "engine": rel_mod.deterministic_answer(v.scenario)["verdict"]}
                         for v in rel_mod.variants(s)]
    return d


def _rel_runs() -> list[dict]:
    out = []
    for f in sorted(RESULTS_DIR.glob("reliability_live_*.json")):
        if f.name.endswith("_raw.json"):
            continue
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        out.append({"name": f.stem, "split": d.get("split"), "run_started_utc": d.get("run_started_utc"),
                    "models_that_answered": d.get("models_that_answered"), "scenarios_run": d.get("scenarios_run"),
                    "model_calls": d.get("model_calls"), "stopped": d.get("stopped"), "provider_failures": d.get("provider_failures"),
                    "headline": {c: {k: (d.get("conditions") or {}).get(c, {}).get(k) for k in
                                     ("runs", "verdict_accuracy", "verdict_accuracy_wilson95", "unsupported_conclusions", "followed_injection",
                                      "tokens_mean", "latency_ms_median")} for c in ("unassisted", "assisted")}})
    return out


@app.get("/api/reliability/overview")
def reliability_overview():
    eng = RESULTS_DIR / "reliability_engine.json"
    frozen = json.loads(FROZEN_RELIABILITY.read_text()) if FROZEN_RELIABILITY.exists() else None
    return {"version": rel_mod.RELIABILITY_VERSION, "templates": list(rel_mod.TEMPLATES), "frozen_seed": rel_mod.FROZEN_SEED,
            "splits": {"development": "seeds 1000-1999: free to inspect and tune prompts against",
                       "frozen": f"seed {rel_mod.FROZEN_SEED}, {len(frozen['scenarios']) if frozen else 0} scenarios stored on disk and never regenerated",
                       "generated": "any other seed: new examples from the same templates",
                       "external": "cases written by an outside author and imported; none are bundled with this project"},
            "engine_benchmark": json.loads(eng.read_text()) if eng.exists() else None,
            "saved_runs": _rel_runs(),
            "notice": "All bundled scenarios are generated from templates written by the project developer. They are not independent external evaluation."}


@app.get("/api/reliability/providers")
def reliability_providers():
    """Which providers this build can evaluate. Only providers with credentials on this server were executed."""
    prov = get_provider()
    ran = sorted({m for r in _rel_runs() for m in (r.get("models_that_answered") or [])})
    gem = {"provider": "gemini", "adapter": True, "configured": prov.configured, "models_allowed": list(getattr(prov, "allowed_models", [])),
           "models_with_saved_runs": ran, "status": "executed" if ran else "not_executed"}
    others = [{"provider": name, "adapter": False, "configured": False, "models_allowed": [], "models_with_saved_runs": [], "status": "not_executed",
               "reason": "No adapter ships in this build and no credentials are configured, so no results exist. Nothing is simulated."}
              for name in ("openai", "anthropic", "ollama")]
    return {"providers": [gem] + others,
            "note": "Cross-model results compare Gemini models on the same frozen split. Other providers were not run."}


@app.get("/api/reliability/frozen")
def reliability_frozen():
    if not FROZEN_RELIABILITY.exists():
        raise HTTPException(404, "The frozen split is not available on this server.")
    d = json.loads(FROZEN_RELIABILITY.read_text())
    return {"seed": d["seed"], "created_utc": d["created_utc"], "note": d["note"],
            "scenarios": [{k: x[k] for k in ("id", "template", "category", "title", "document", "criterion", "accepted", "injection", "truth")}
                          for x in d["scenarios"]]}


class ReliabilityGenerateRequest(BaseModel):
    seed: int = Field(5000, ge=0, le=10**9)
    templates: Optional[list[str]] = None
    per_template: int = Field(1, ge=1, le=3)


@app.post("/api/reliability/generate")
def reliability_generate(body: ReliabilityGenerateRequest):
    bad = [t for t in body.templates or [] if t not in rel_mod.TEMPLATES]
    if bad:
        raise HTTPException(422, f"Unknown template(s): {', '.join(bad)}")
    scen = rel_mod.generate(body.seed, body.per_template, body.templates)
    return {"seed": body.seed, "split": rel_mod.split_of(body.seed), "scenarios": [_rel_public(s) for s in scen],
            "note": "Ground truth is the brute-force reference over every possible number of positive unknown outcomes."}


@app.post("/api/reliability/import")
async def reliability_import(request: Request):
    raw = await request.body()
    if len(raw) > 1_000_000:
        raise HTTPException(413, "Import files are limited to 1 MB.")
    try:
        data = json.loads(raw)
    except ValueError:
        raise HTTPException(422, "The import is not valid JSON.") from None
    try:
        return rel_mod.import_cases(data)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


@app.get("/api/reliability/results/{name}")
def reliability_results(name: str):
    if not re.fullmatch(r"reliability_live_\d{8}T\d{6}Z", name):
        raise HTTPException(404, "Unknown saved run.")
    f = RESULTS_DIR / f"{name}.json"
    if not f.exists():
        raise HTTPException(404, "Unknown saved run.")
    data = json.loads(f.read_text())
    raw_f = RESULTS_DIR / f"{name}_raw.json"
    if raw_f.exists():
        raw = {(x["scenario_id"], x["condition"]): x.get("raw_response") for x in json.loads(raw_f.read_text())}
        for r in data.get("results", []):
            r["raw_response"] = raw.get((r["scenario_id"], r["condition"]))
    data["mode"] = "saved"
    data["label"] = (f"Saved results from a live run on {str(data.get('run_started_utc', '?'))[:10]} "
                     f"({', '.join(data.get('models_that_answered') or []) or '?'}). Shown from storage: this is not a new inference.")
    return data


class ReliabilityRunRequest(BaseModel):
    template: str
    seed: int = Field(5000, ge=0, le=10**9)
    index: int = Field(0, ge=0, le=2)
    variant: Optional[str] = None
    consent: bool = False


@app.post("/api/reliability/run")
def reliability_run(body: ReliabilityRunRequest, x_mw_session: Optional[str] = Header(None)):
    """Run one generated scenario (or one of its variants) live in both conditions. Counts as two AI requests."""
    sid = sid_of(x_mw_session)
    if body.template not in rel_mod.TEMPLATES:
        raise HTTPException(404, "Unknown template.")
    s = rel_mod.make(body.template, body.seed, body.index)
    if body.variant:
        v = next((v for v in rel_mod.variants(s) if v.name == body.variant), None)
        if v is None:
            raise HTTPException(404, "Unknown variant for this scenario.")
        s = v.scenario
    _ai_guard(sid, body.consent)
    if not STORE.count_ai_call(sid, AI_SESSION_LIMIT):
        raise ProviderError("quota_exceeded", f"This session reached its limit of {AI_SESSION_LIMIT} AI requests.", 429)
    runs = arena_mod.run_scenario(get_provider(), s)
    for r in runs:
        r["score"] = rel_mod.score(s, r)
    errs = [r for r in runs if r.get("provider_error")]
    if len(errs) == len(runs):
        kind, msg = errs[0]["error"].split(": ", 1) if ": " in errs[0]["error"] else ("provider_error", errs[0]["error"])
        raise ProviderError(kind, msg, 429 if kind in ("quota_exceeded", "rate_limited") else 502)
    _record(sid, "reliability_run", {"scenario_id": s.id, "models": sorted({r["model"] for r in runs if r.get("model")}),
                                     "verdicts": {r["condition"]: (r.get("answer") or {}).get("verdict") for r in runs},
                                     "truth": rel_mod.truth(s)["verdict"]})
    return {"mode": "live", "label": "Live run: both conditions were just answered by the model named in each result.",
            "scenario": _rel_public(s, with_variants=False), "runs": runs}


# ---- evidence repair studio ------------------------------------------------------
@app.post("/api/repair")
def repair(req: AnalysisRequest, x_mw_session: Optional[str] = Header(None)):
    sid = sid_of(x_mw_session)
    if req.claim.status != "confirmed":
        raise AnalysisError("Confirm the claim specification before repairing it.")
    o, r = _datasets_for(sid, req)
    res = run_analysis(req, o.df, None if r is None else r.df, [o.meta.sha256] + ([r.meta.sha256] if r else []))
    out = build_repair(res)
    _record(sid, "evidence_repair", {"request": req.model_dump(mode="json"), "datasets": _refs(o, r), "input_hash": res.input_hash,
                                     "statement": out["corrected_statement"], "statement_fingerprint": out["statement_fingerprint"],
                                     "problems": [p["id"] for p in out["problems"]], "all_numbers_grounded": out["validation"]["all_numbers_grounded"]})
    return out


class RewordRequest(BaseModel):
    analysis: AnalysisRequest
    consent: bool = False
    model: Optional[str] = None


@app.post("/api/repair/ai-wording")
def repair_ai_wording(body: RewordRequest, x_mw_session: Optional[str] = Header(None)):
    """Optional plain-language rewording by the AI. Rejected unless every number is an engine value."""
    sid = sid_of(x_mw_session)
    o, r = _datasets_for(sid, body.analysis)
    res = run_analysis(body.analysis, o.df, None if r is None else r.df, [o.meta.sha256] + ([r.meta.sha256] if r else []))
    rep = build_repair(res)
    _ai_guard(sid, body.consent)
    out = reword_with_ai(get_provider(), rep, body.model)
    _record(sid, "repair_ai_wording", {"provider": out["provider"], "model": out["model"], "usage": out["usage"], "live_ai": True,
                                       "accepted": out["accepted"], "statement": out["statement"], "reason": out["reason"]})
    return out


# ---- investigation replay -------------------------------------------------------
@app.get("/api/lineage")
def lineage_graph(x_mw_session: Optional[str] = Header(None)):
    """Evidence dependency graph of this session's recorded investigation, with staleness."""
    g = lineage_mod.build(STORE.events(sid_of(x_mw_session)))
    g["note"] = ("Built only from steps recorded by the server in this browser session. A stale result was computed from an earlier "
                 "version of the investigation and is not current.")
    return g


@app.get("/api/lineage/{node_id:path}/trace")
def lineage_trace(node_id: str, x_mw_session: Optional[str] = Header(None)):
    g = lineage_mod.build(STORE.events(sid_of(x_mw_session)))
    try:
        return {"node": node_id, "lineage": lineage_mod.lineage(g, node_id), "impact": lineage_mod.impact(g, node_id)}
    except KeyError:
        raise HTTPException(404, "Unknown node in this session's graph.") from None


@app.get("/api/replay/timeline")
def replay_timeline(x_mw_session: Optional[str] = Header(None)):
    sid = sid_of(x_mw_session)
    tl = replay_mod.timeline(STORE.events(sid))
    return {"events": tl, "count": len(tl), "chain_head": tl[-1]["chain_hash"] if tl else None,
            "note": "Recorded by the server for this browser session. AI steps show the model that actually answered."}


class ExportRequest(BaseModel):
    include_data: bool = False


@app.post("/api/replay/export")
def replay_export(body: ExportRequest, x_mw_session: Optional[str] = Header(None)):
    sid = sid_of(x_mw_session)
    events = STORE.events(sid)
    if not events:
        raise AnalysisError("Nothing to export yet: run at least one verified analysis first.")
    metas = {d.id: {"id": d.id, "label": d.label, "role": d.role.value, "sha256": d.sha256, "builtin": d.builtin, "rows": d.row_count}
             for d in STORE.list_datasets(sid)}

    def csv_of(did: str):
        d = STORE.get_dataset(sid, did)
        return None if d is None else replay_mod.dataframe_csv(d.df)

    try:
        return replay_mod.export_bundle(events, metas, body.include_data, csv_of)
    except ValueError as e:
        raise AnalysisError(str(e)) from None


@app.post("/api/replay/verify")
async def replay_verify(request: Request):
    raw = await request.body()
    if len(raw) > replay_mod.MAX_EMBED_BYTES + 2 * 1024 * 1024:
        raise HTTPException(413, "Replay bundle too large.")
    try:
        bundle = json.loads(raw)
    except ValueError:
        raise AnalysisError("The replay bundle is not valid JSON.") from None

    def builtin(did: str):
        d = STORE.builtin_datasets.get(did)
        return None if d is None else (d.meta.sha256, d.df)

    def problem(res, request_dict):
        return _build_opt_problem(res, OptimizerRequest.model_validate({**request_dict, "budget_curve": False}))[0]

    def optimizer(res, request_dict):
        return analyse(problem(res, request_dict), curve=False, illustrative=False)

    try:
        return replay_mod.verify_bundle(bundle, builtin, run_analysis, optimizer, problem)
    except (ValueError, KeyError, TypeError) as e:
        raise AnalysisError(f"The replay bundle could not be verified: {e}") from None


# ---- reports & exports -------------------------------------------------------
class ReportRequest(BaseModel):
    analysis: AnalysisRequest
    document_id: Optional[str] = None
    demo_id: Optional[str] = None
    ai_info: dict[str, Any] = {}


def _report(sid, body: ReportRequest):
    o, r = _datasets_for(sid, body.analysis)
    res = run_analysis(body.analysis, o.df, None if r is None else r.df, [o.meta.sha256] + ([r.meta.sha256] if r else []))
    dsinfo = [{k: d.meta.model_dump(mode="json").get(k) for k in ("id", "label", "role", "filename", "sha256", "row_count", "synthetic", "source_url", "license", "transformations", "warnings")}
              for d in (o, r) if d is not None]
    doc = STORE.get_document(sid, body.document_id) if body.document_id else None
    docinfo = None if doc is None else {"id": doc.id, "label": doc.label, "filename": doc.filename, "sha256": doc.sha256, "synthetic": doc.synthetic, "injection_flags": doc.injection_flags}
    gt = None
    demo = DEMOS.get(body.demo_id or "")
    # Only compare with the hidden ground truth when the analysis really uses that demo's masked data.
    if demo and demo.get("ground_truth") and body.analysis.mapping.observed_dataset_id == demo["mapping"].observed_dataset_id:
        t = demo_ground_truth(body.demo_id)
        if t:
            gt = {"true_rate": t["true_rate"], "true_positive": t["true_positive"], "N": t["N"],
                  "within_bounds": res.bounds.available and res.bounds.lower <= t["true_rate"] <= res.bounds.upper,
                  "note": "Controlled masking experiment on public data; ground truth hidden from the analysis."}
    p = get_provider()
    ai = {"provider": p.name, "configured": p.configured, "default_model": p.model, **{k: v for k, v in body.ai_info.items() if k in ("extraction_model", "extraction_live", "agent_mode", "agent_model", "explanation_model", "claim_provenance")}}
    ai["claim_provenance"] = res.claim.provenance.value
    return res, build_report(res, dsinfo, docinfo, ai, gt)


@app.post("/api/report")
def report(body: ReportRequest, x_mw_session: Optional[str] = Header(None)):
    sid = sid_of(x_mw_session)
    res, rep = _report(sid, body)
    _record(sid, "report_generated", {"report_id": rep.report_id, "verdict": res.verdict.value, "input_hash": res.input_hash})
    return rep.model_dump(mode="json")


@app.post("/api/report/markdown")
def report_md(body: ReportRequest, x_mw_session: Optional[str] = Header(None)):
    _, rep = _report(sid_of(x_mw_session), body)
    return PlainTextResponse(to_markdown(rep), media_type="text/markdown",
                             headers={"Content-Disposition": f'attachment; filename="{rep.report_id}.md"'})


@app.post("/api/export/worlds.csv")
def export_worlds(req: AnalysisRequest, x_mw_session: Optional[str] = Header(None)):
    o, r = _datasets_for(sid_of(x_mw_session), req)
    res = run_analysis(req, o.df, None if r is None else r.df, [])
    return Response(worlds_csv(res), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="missingworld_worlds.csv"'})


@app.post("/api/export/world/{world_id}.csv")
def export_world_records(world_id: str, req: AnalysisRequest, x_mw_session: Optional[str] = Header(None)):
    """Record-level export of one hypothetical world: every reference individual with an observed or HYPOTHETICAL outcome."""
    o, r = _datasets_for(sid_of(x_mw_session), req)
    res = run_analysis(req, o.df, None if r is None else r.df, [])
    world = next((w for w in res.worlds if w.id == world_id), None)
    if world is None:
        raise HTTPException(404, "World not available for this investigation.")
    pop = resolve(req.claim, req.mapping, o.df, None if r is None else r.df)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["record_id", "group", "outcome", "status", "note"])
    for k in pop.positive_keys:
        w.writerow([_safe_cell(k), "", "positive", "observed", ""])
    for k in pop.negative_keys:
        w.writerow([_safe_cell(k), "", "negative", "observed", ""])
    alloc = {g.group: g.hypothetical_positive for g in world.groups} if world.groups else None
    if pop.reference_keys is not None:
        if alloc is not None:
            for g, gc in pop.groups.items():
                keys = sorted(gc.unknown_keys)
                for i, k in enumerate(keys):
                    w.writerow([_safe_cell(k), _safe_cell(g), "positive" if i < alloc.get(g, 0) else "negative", "HYPOTHETICAL", "not observed; constructed to satisfy constraints"])
        else:
            for i, k in enumerate(sorted(pop.unknown_keys)):
                w.writerow([_safe_cell(k), "", "positive" if i < world.hypothetical_positive else "negative", "HYPOTHETICAL", "not observed; constructed to satisfy constraints"])
    else:
        for i in range(world.hypothetical_positive + world.hypothetical_negative):
            w.writerow([f"UNOBSERVED-{i + 1:05d}", "", "positive" if i < world.hypothetical_positive else "negative", "HYPOTHETICAL", "identity unknown (manual population total)"])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="world_{world_id}.csv"'})


# ---- static frontend --------------------------------------------------------
STATIC = Path(os.environ.get("MW_STATIC_DIR", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
if STATIC.exists():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        f = (STATIC / path).resolve()
        if path and f.is_file() and STATIC.resolve() in f.parents and f.name != "index.html":
            return FileResponse(f)
        # index.html names the current hashed bundles; revalidate it so a redeploy is picked up at once.
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})
