"""P2 API: multi-claim reality engine (and later P2 engines)."""
from __future__ import annotations

import hashlib
import json
from typing import Optional

from fastapi import APIRouter, Header, HTTPException

from ..data.store import STORE
from ..engines import adversarial as adv
from ..engines import decision as dec
from ..engines import sensitivity as sens
from ..engines import multiclaim as mc
from ..engines import lineage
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
                                                                 "problem_id": lineage.problem_id(problem.model_dump(mode="json")),
                                                                 "counterexample": out.get("counterexample"), "engine": adv.ENGINE})
    return out


@router.post("/decision/solve")
def decision_solve(problem: dec.DProblem, x_mw_session: Optional[str] = Header(None)):
    out = dec.solve(problem)
    STORE.record_event(sid_of(x_mw_session), "decision_run", {"objective": problem.objective, "recommended": out["recommended"],
                                                              "problem_id": lineage.problem_id(problem.model_dump(mode="json")),
                                                              "strategies": out["strategies"], "engine": dec.ENGINE})
    return out


# ---------------------------------------------------------------------------
# Proof certificates
# ---------------------------------------------------------------------------
import io  # noqa: E402
import zipfile  # noqa: E402
from pathlib import Path  # noqa: E402

from fastapi import Body  # noqa: E402
from fastapi.responses import PlainTextResponse, Response  # noqa: E402
from pydantic import BaseModel, Field, ValidationError  # noqa: E402

from ..certificates import issue as cert_issue  # noqa: E402
from ..certificates import verify_certificate as cert_verify  # noqa: E402

VERIFIER_PATH = Path(cert_verify.__file__)
MAX_CERT_BYTES = 600_000


class MCCertRequest(BaseModel):
    spec: mc.MCSpec
    include_sources: bool = False


class AdvCertRequest(BaseModel):
    problem: adv.AdvProblem
    source_hashes: list[str] = Field(default_factory=list, max_length=8)


class DecCertRequest(BaseModel):
    problem: dec.DProblem
    source_hashes: list[str] = Field(default_factory=list, max_length=8)


def _record_cert(sid, cert):
    STORE.record_event(sid, "certificate_issued", {"kind": cert["kind"], "digest": cert["integrity"]["digest"],
                                                   "investigation_id": cert["investigation_id"], "summary": cert["summary"]})


@router.post("/certificates/multiclaim")
def certificate_multiclaim(body: MCCertRequest, x_mw_session: Optional[str] = Header(None)):
    cert = cert_issue.multiclaim_certificate(body.spec, mc.solve(body.spec), include_sources=body.include_sources)
    _record_cert(sid_of(x_mw_session), cert)
    return cert


@router.post("/certificates/adversarial")
def certificate_adversarial(body: AdvCertRequest, x_mw_session: Optional[str] = Header(None)):
    cert = cert_issue.adversarial_certificate(body.problem, adv.solve(body.problem), source_hashes=body.source_hashes)
    _record_cert(sid_of(x_mw_session), cert)
    return cert


@router.post("/certificates/decision")
def certificate_decision(body: DecCertRequest, x_mw_session: Optional[str] = Header(None)):
    res = dec.solve(body.problem, include_frontier=False, include_sensitivity=False)
    cert = cert_issue.decision_certificate(body.problem, res, source_hashes=body.source_hashes)
    _record_cert(sid_of(x_mw_session), cert)
    return cert


def _size_guard(cert) -> None:
    if len(json.dumps(cert)) > MAX_CERT_BYTES:
        raise HTTPException(413, "Certificate too large to verify here (limit 600 kB). Run verify_certificate.py locally.")


@router.post("/certificates/verify")
def certificate_verify(cert: dict = Body(...)):
    _size_guard(cert)
    try:
        return cert_verify.verify(cert)
    except cert_verify.Malformed as e:
        return {"status": "malformed", "exit_code": 2, "error": str(e), "checks": []}


@router.get("/certificates/signing-key")
def certificate_signing_key():
    from ..certificates import signing
    return signing.info()


@router.get("/certificates/verifier.py", response_class=PlainTextResponse)
def certificate_verifier():
    return PlainTextResponse(VERIFIER_PATH.read_text(encoding="utf-8"), media_type="text/x-python")


PACKAGE_README = """# MissingWorld AI proof certificate

Files
- certificate.json: the problem, the claimed result and its proof objects
- verify_certificate.py: standalone verifier (Python 3.9+, standard library only)
- report.md: the verifier's output when this package was made
- requirements.txt: nothing is required; z3-solver is optional (--reproduce)

Verify

    python verify_certificate.py certificate.json
    python verify_certificate.py certificate.json --json

Exit codes: 0 every claimed result verified; 1 a check failed (altered or wrong);
2 not a readable certificate; 3 nothing failed, but some results are only reported by the
engine's solver (for example the optimality of a search) and were not independently checked.

The SHA-256 digest shows whether the content changed. On its own it is an integrity mechanism,
not a signature: anyone can recompute it, so the verifier also re-checks the mathematics.
If the certificate carries an Ed25519 signature, the verifier checks it (RFC 8032, standard
library) and reports whether the signing key is the official MissingWorld key listed in
verify_certificate.py ("Authenticity: official") or another key (authenticity not established).
A feasible witness alone does not establish optimality or unsatisfiability.
The certificate checks the mathematics of the stated model, not whether the model's inputs
describe the real world.
"""


def _report_md(out: dict) -> str:
    au = out.get("authenticity") or {}
    lines = [f"# Verification report ({out['kind']})", "", f"Verifier {out['verifier']}, status **{out['status']}** (exit code {out['exit_code']}).",
             f"Digest: `{out['digest']}`", f"Authenticity: **{au.get('status', 'unsigned')}**. {au.get('detail', '')}", "", "| Check | Level | Detail |", "|---|---|---|"]
    for c in out["checks"]:
        lines.append(f"| {c['check']} | {c['level']} | {c['detail'].replace('|', '/')} |")
    return "\n".join(lines) + "\n"


@router.post("/certificates/package")
def certificate_package(cert: dict = Body(...)):
    _size_guard(cert)
    try:
        out = cert_verify.verify(cert)
    except cert_verify.Malformed as e:
        raise HTTPException(422, str(e)) from None
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("certificate.json", json.dumps(cert, indent=2, ensure_ascii=False))
        z.writestr("verify_certificate.py", VERIFIER_PATH.read_text(encoding="utf-8"))
        z.writestr("README.md", PACKAGE_README)
        z.writestr("requirements.txt", "# No dependencies: standard library only.\n# Optional, for --reproduce:\n# z3-solver\n")
        z.writestr("report.md", _report_md(out))
    name = f"missingworld-certificate-{cert.get('kind', 'x')}-{str(cert.get('integrity', {}).get('digest', ''))[:8]}.zip"
    return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/certificates/examples")
def certificate_examples():
    """A genuine certificate and two deliberately altered copies (synthetic employee example)."""
    spec = mc.preset("employee-contradiction")
    good = cert_issue.multiclaim_certificate(spec, mc.solve(spec))
    edited = json.loads(json.dumps(good))
    edited["result"]["repair"]["objective"] = "60"
    forged = cert_issue.reseal(edited)
    return {"genuine": good,
            "altered_without_resealing": {"note": "Repair cost changed from 110 to 60; digest left as it was.", "certificate": edited},
            "altered_and_resealed": {"note": "Same change, digest recomputed: the arithmetic check catches it.", "certificate": forged}}


class TamperRequest(BaseModel):
    certificate: dict
    reseal: bool = False


@router.post("/certificates/tamper")
def certificate_tamper(body: TamperRequest):
    """Demonstration only: change one claimed number in a copy of the certificate."""
    _size_guard(body.certificate)
    c = json.loads(json.dumps(body.certificate))
    r, k, what = c.get("result") or {}, c.get("kind"), None
    try:
        if k == "multiclaim" and (r.get("repair") or {}).get("objective") is not None:
            old = r["repair"]["objective"]
            r["repair"]["objective"] = str(cert_verify.Q(old) / 2)
            what = f"repair cost {old} → {r['repair']['objective']}"
        elif k == "multiclaim" and r.get("witness"):
            g = sorted(r["witness"])[0]
            r["witness"][g]["n"] += 1000
            what = f"witness size of group '{g}' increased by 1,000"
        elif k == "multiclaim" and r.get("decisions"):
            d = r["decisions"][0]
            d["verdict"] = "refuted" if d["verdict"] != "refuted" else "established"
            what = f"decision '{d['id']}' verdict changed to {d['verdict']}"
        elif k == "adversarial" and (r.get("counterexample") or {}).get("flips"):
            old = r["counterexample"]["flips"]
            r["counterexample"]["flips"] = max(0, old - 1)
            what = f"counterexample size {old} → {r['counterexample']['flips']}"
        elif k == "adversarial":
            r["verdict"] = "always_passes" if r.get("verdict") != "always_passes" else "always_fails"
            what = f"verdict changed to {r['verdict']}"
        elif k == "decision":
            others = [s["id"] for s in r.get("strategies", []) if s["id"] != r.get("recommended")]
            old = r.get("recommended")
            r["recommended"] = others[0] if others else old
            what = f"recommendation {old} → {r['recommended']}"
    except (KeyError, TypeError, ValueError, cert_verify.Malformed):
        what = None
    if what is None:
        raise HTTPException(422, "No claimed number in this certificate can be altered for the demonstration.")
    c["summary"] = str(c.get("summary", "")) + " [ALTERED FOR DEMONSTRATION]"
    if body.reseal:
        c = cert_issue.reseal(c)
    return {"certificate": c, "change": what, "resealed": body.reseal}


@router.post("/sensitivity/solve")
def sensitivity_solve(problem: sens.SProblem, x_mw_session: Optional[str] = Header(None)):
    out = sens.solve(problem)
    STORE.record_event(sid_of(x_mw_session), "sensitivity_run", {"models": {m["id"]: m["verdict"] for m in out["models"]}, "engine": sens.ENGINE})
    return out


# ---- Interactive Scenario Builder -------------------------------------------------
from ..engines import scenario_builder as sb  # noqa: E402


@router.get("/builder/domains")
def builder_domains():
    return [{"id": k, "title": v["title"], "population": v["population"], "outcome": v["outcome"], "synthetic": True,
             "defaults": sb.defaults(k).model_dump(mode="json")} for k, v in sb.DOMAINS.items()]


def _builder_req(body: dict) -> sb.BuildRequest:
    try:
        return sb.BuildRequest(**body)
    except ValidationError as e:
        raise mc.MultiClaimError("; ".join(err["msg"].replace("Value error, ", "") for err in e.errors()[:3])) from None


@router.post("/builder/build")
def builder_build(body: dict, x_mw_session: Optional[str] = Header(None)):
    req = _builder_req(body)
    spec = sb.build(req)
    groups = req.groups or sb.defaults(req.domain).groups
    implied = sb.weighted_rate(groups)
    res = mc.solve(spec)
    STORE.record_event(sid_of(x_mw_session), "multiclaim_run", {
        "spec_sha256": spec_hash(spec), "title": spec.title, "status": res["status"], "claims": len(spec.claims),
        "conflict": (res.get("conflict") or {}).get("claims"), "decisions": {d["id"]: d["verdict"] for d in res.get("decisions", [])},
        "engine": mc.ENGINE, "source": "scenario_builder"})
    return {"spec": spec.model_dump(mode="json"), "spec_sha256": spec_hash(spec), "result": res,
            "implied_overall_rate": {"exact": f"{implied.numerator}/{implied.denominator}", "percent": float(implied * 100),
                                     "assumes": "groups are exclusive and exhaustive and every stated rate is exact"},
            "synthetic": True}


@router.post("/builder/contradict")
def builder_contradict(body: dict, x_mw_session: Optional[str] = Header(None)):
    claim_id = body.pop("claim_id", None) if isinstance(body, dict) else None
    spec = sb.build(_builder_req(body))
    out = sb.introduce_contradiction(spec, claim_id)
    if out.get("status") == "introduced":
        s2 = mc.MCSpec(**out["spec"])
        out["result"] = mc.solve(s2)
        out["spec_sha256"] = spec_hash(s2)
    return out
