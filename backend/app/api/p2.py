"""P2 API: multi-claim reality engine (and later P2 engines)."""
from __future__ import annotations

import hashlib
import json
from typing import Optional

from fastapi import APIRouter, Header, HTTPException

from ..data.store import STORE
from ..engines import adversarial as adv
from ..engines import decision as dec
from ..engines import multiclaim as mc
from ..session import sid_of

router = APIRouter(prefix="/api")


def spec_hash(spec: mc.MCSpec) -> str:
    return hashlib.sha256(json.dumps(spec.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@router.get("/multiclaim/presets")
def multiclaim_presets():
    return [{"id": k, "title": v["title"], "summary": v["summary"], "synthetic": v["synthetic"]} for k, v in mc.PRESETS.items()]


@router.get("/multiclaim/presets/{pid}")
def multiclaim_preset(pid: str):
    s = mc.preset(pid)
    if s is None:
        raise HTTPException(404, "Unknown preset")
    return {**s.model_dump(mode="json"), "summary": mc.PRESETS[pid]["summary"]}


@router.post("/multiclaim/solve")
def multiclaim_solve(spec: mc.MCSpec, x_mw_session: Optional[str] = Header(None)):
    res = mc.solve(spec)
    h = spec_hash(spec)
    res["spec_sha256"] = h
    STORE.record_event(sid_of(x_mw_session), "multiclaim_run", {
        "spec_sha256": h, "title": spec.title, "status": res["status"], "claims": len(spec.claims),
        "conflict": (res.get("conflict") or {}).get("claims"), "repair_objective": (res.get("repair") or {}).get("objective"),
        "decisions": {d["id"]: d["verdict"] for d in res.get("decisions", [])}, "engine": mc.ENGINE})
    return res


@router.post("/adversarial/solve")
def adversarial_solve(problem: adv.AdvProblem, x_mw_session: Optional[str] = Header(None)):
    out = adv.solve(problem)
    STORE.record_event(sid_of(x_mw_session), "adversarial_run", {"objective": problem.objective, "verdict": out["verdict"],
                                                                 "counterexample": out.get("counterexample"), "engine": adv.ENGINE})
    return out


@router.post("/decision/solve")
def decision_solve(problem: dec.DProblem, x_mw_session: Optional[str] = Header(None)):
    out = dec.solve(problem)
    STORE.record_event(sid_of(x_mw_session), "decision_run", {"objective": problem.objective, "recommended": out["recommended"],
                                                              "strategies": out["strategies"], "engine": dec.ENGINE})
    return out
