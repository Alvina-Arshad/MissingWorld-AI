"""P3 API: autonomous investigations, the constraint compiler and the tool registry."""
from __future__ import annotations

import json
from typing import Literal, Optional

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from ..ai import extract_mc
from ..ai.extract import dataset_summaries
from ..ai.extract_mc import Extraction
from ..ai.provider import get_provider
from ..data.store import STORE
from ..engines import compiler as C
from ..investigation import orchestrator as O
from ..investigation import presets
from ..investigation import report as R
from ..investigation.tools import TOOLS
from ..session import sid_of

router = APIRouter(prefix="/api")


@router.get("/investigations/presets")
def investigation_presets():
    out = []
    for p in presets.index():
        out.append({k: p.get(k) for k in ("id", "title", "summary", "behaviour", "limitations", "synthetic")}
                   | {"document_id": presets.doc_id(p["id"]), "dataset_id": presets.dataset_id(p["id"]) if p.get("dataset") else None,
                      "has_reference_extraction": True})
    return out


@router.get("/investigations/presets/{pid}/ground-truth")
def investigation_ground_truth(pid: str):
    p = presets.get(pid)
    if p is None:
        raise HTTPException(404, "Unknown preset")
    return {"id": pid, "expected": p["expected"], "behaviour": p["behaviour"], "limitations": p["limitations"]}


@router.get("/investigations/tools")
def investigation_tools():
    return {"agent": O.AGENT_VERSION, "max_steps": O.MAX_STEPS, "tools": [t.describe() for t in TOOLS.values()],
            "states": O.STATES, "terminal_states": sorted(O.TERMINAL)}


class CreateRequest(BaseModel):
    preset_id: Optional[str] = Field(None, max_length=60)
    document_id: Optional[str] = Field(None, max_length=80)
    dataset_id: Optional[str] = Field(None, max_length=80)
    mode: Literal["ai", "reference", "user"] = "reference"
    consent: bool = False
    model: Optional[str] = Field(None, max_length=80)
    ai_planner: bool = False
    auto_confirm: bool = False
    extraction: Optional[Extraction] = None


@router.post("/investigations")
def investigation_create(body: CreateRequest, x_mw_session: Optional[str] = Header(None)):
    sid = sid_of(x_mw_session)
    if body.extraction is not None and body.mode != "user":
        raise HTTPException(422, "Claims you supply are always labelled as entered by you (mode 'user').")
    doc_id, ds_id = body.document_id, body.dataset_id
    if body.preset_id:
        p = presets.get(body.preset_id)
        if p is None:
            raise HTTPException(404, "Unknown preset")
        doc_id = doc_id or presets.doc_id(body.preset_id)
        if ds_id is None and p.get("dataset"):
            ds_id = presets.dataset_id(body.preset_id)
    if not doc_id:
        raise HTTPException(422, "Choose a preset or a document.")
    inv = O.create(sid, document_id=doc_id, mode=body.mode, preset_id=body.preset_id, dataset_id=ds_id, consent=body.consent,
                   model=body.model, ai_planner=body.ai_planner, auto_confirm=body.auto_confirm, extraction=body.extraction)
    return inv.public()


class DisclosureRequest(BaseModel):
    document_id: str = Field(..., max_length=80)
    dataset_id: Optional[str] = Field(None, max_length=80)


@router.post("/investigations/disclosure")
def investigation_disclosure(body: DisclosureRequest, x_mw_session: Optional[str] = Header(None)):
    sid = sid_of(x_mw_session)
    doc = STORE.get_document(sid, body.document_id)
    if doc is None:
        raise HTTPException(404, "Document not found.")
    schema = ""
    if body.dataset_id:
        d = STORE.get_dataset(sid, body.dataset_id)
        if d is None:
            raise HTTPException(404, "Dataset not found.")
        schema = dataset_summaries([("observed", d.meta)])
    p = get_provider()
    return {**extract_mc.disclosure(doc, schema), "provider": p.name, "model": p.model, "configured": p.configured,
            "planner_note": "If the AI planner is on, one more request sends a structured summary (counts and flags, no document text)."}


def _inv(sid, iid) -> O.Investigation:
    return O.get(sid, iid)


@router.get("/investigations/{iid}")
def investigation_get(iid: str, x_mw_session: Optional[str] = Header(None)):
    return _inv(sid_of(x_mw_session), iid).public()


@router.post("/investigations/{iid}/advance")
def investigation_advance(iid: str, x_mw_session: Optional[str] = Header(None)):
    inv = _inv(sid_of(x_mw_session), iid)
    step = O.advance(inv)
    return {"step": step, "investigation": inv.public()}


@router.post("/investigations/{iid}/run")
def investigation_run(iid: str, x_mw_session: Optional[str] = Header(None)):
    """Run steps until the agent pauses for confirmation or ends (API and benchmark use)."""
    inv = _inv(sid_of(x_mw_session), iid)
    steps = O.run_until_pause(inv)
    return {"steps": steps, "investigation": inv.public()}


class ConfirmRequest(BaseModel):
    choices: dict[str, str] = Field(default_factory=dict)


@router.post("/investigations/{iid}/confirm")
def investigation_confirm(iid: str, body: ConfirmRequest, x_mw_session: Optional[str] = Header(None)):
    if len(body.choices) > 20:
        raise HTTPException(422, "Too many choices.")
    return O.confirm(_inv(sid_of(x_mw_session), iid), body.choices)


class RepairRequest(BaseModel):
    option: Optional[dict] = None    # {"type": "minimum_correction", "index": 0} | {"type": "set_aside", "claim_id": "s15"} | null


@router.post("/investigations/{iid}/repair")
def investigation_repair(iid: str, body: RepairRequest, x_mw_session: Optional[str] = Header(None)):
    if body.option is not None and len(json.dumps(body.option)) > 300:
        raise HTTPException(422, "Invalid option.")
    return O.confirm_repair(_inv(sid_of(x_mw_session), iid), body.option)


class EditRequest(BaseModel):
    extraction: Extraction


@router.put("/investigations/{iid}/extraction")
def investigation_edit(iid: str, body: EditRequest, x_mw_session: Optional[str] = Header(None)):
    return O.edit_extraction(_inv(sid_of(x_mw_session), iid), body.extraction)


@router.post("/investigations/{iid}/cancel")
def investigation_cancel(iid: str, x_mw_session: Optional[str] = Header(None)):
    return O.cancel(_inv(sid_of(x_mw_session), iid))


class RetryRequest(BaseModel):
    mode: Optional[Literal["ai", "reference", "user"]] = None
    consent: Optional[bool] = None


@router.post("/investigations/{iid}/retry")
def investigation_retry(iid: str, body: RetryRequest, x_mw_session: Optional[str] = Header(None)):
    return O.retry(_inv(sid_of(x_mw_session), iid), body.mode, body.consent)


@router.post("/investigations/{iid}/rerun")
def investigation_rerun(iid: str, x_mw_session: Optional[str] = Header(None)):
    return O.rerun(_inv(sid_of(x_mw_session), iid))


def _report(inv: O.Investigation) -> dict:
    if inv.report is None:
        raise HTTPException(409, "The report is not ready yet.")
    return inv.report


@router.get("/investigations/{iid}/report")
def investigation_report(iid: str, x_mw_session: Optional[str] = Header(None)):
    inv = _inv(sid_of(x_mw_session), iid)
    rep = _report(inv)
    return {**rep, "results": {k: v for k, v in inv.ctx.results.items() if not k.startswith("_")}}


@router.get("/investigations/{iid}/report.md", response_class=PlainTextResponse)
def investigation_report_md(iid: str, x_mw_session: Optional[str] = Header(None)):
    rep = _report(_inv(sid_of(x_mw_session), iid))
    return PlainTextResponse(R.to_markdown(rep), media_type="text/markdown",
                             headers={"Content-Disposition": f'attachment; filename="missingworld-investigation-{rep["investigation_id"]}.md"'})


@router.get("/investigations/{iid}/certificates")
def investigation_certificates(iid: str, x_mw_session: Optional[str] = Header(None)):
    inv = _inv(sid_of(x_mw_session), iid)
    certs = inv.ctx.results.get("_certificates") or []
    return [{"name": c["name"], "certificate": c["certificate"]} for c in certs]


class CompileRequest(BaseModel):
    extraction: Extraction
    document_id: Optional[str] = Field(None, max_length=80)
    choices: dict[str, str] = Field(default_factory=dict)


@router.post("/compiler/compile")
def compiler_compile(body: CompileRequest, x_mw_session: Optional[str] = Header(None)):
    """Preview: compile an extraction (e.g. claims typed by the user) and report material choices."""
    doc = STORE.get_document(sid_of(x_mw_session), body.document_id) if body.document_id else None
    if body.document_id and doc is None:
        raise HTTPException(404, "Document not found.")
    cl = C.clarify(body.extraction, doc, body.choices)
    k = cl["compiled"]
    return {"status": k["status"], "errors": k["errors"], "statements": k["statements"], "assumptions": k["assumptions"],
            "decision": k["decision"], "dimensions": cl["dimensions"], "material": cl["material"], "immaterial": cl["immaterial"],
            "spec": k["spec"].model_dump(mode="json") if k["spec"] else None,
            "base": {"status": cl["base"]["status"], "decisions": {a: b["verdict"] for a, b in cl["base"]["decisions"].items()},
                     "conclusions": {a: b["verdict"] for a, b in cl["base"]["conclusions"].items()}} if cl.get("base") else None,
            "compiler": C.COMPILER_VERSION}
