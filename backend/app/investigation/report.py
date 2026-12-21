"""Investigation report: built only from tool results, with every number traced.

Each finding names the tool results it rests on. ``validate_numbers`` checks that every number
written in a finding occurs in those results (or in the reported statements it cites). A finding
that fails the check makes the investigation "partial" rather than "completed".
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from fractions import Fraction
from typing import Any, Optional

from ..certificates import verify_certificate as V
from ..engines import compiler as C
from ..engines import multiclaim as mc

_NUM = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.,])\d+(?:\.\d+)?")


def fint(n: Optional[int]) -> str:
    # int() first: format(Fraction, ",") is only supported from Python 3.13 (production runs 3.12)
    return "—" if n is None else f"{int(n):,}"


def fpct(x: Optional[float], d: int = 1) -> str:
    if x is None:
        return "—"
    s = f"{x:.{d}f}".rstrip("0").rstrip(".")
    return f"{s}%"


def _flatten(obj: Any, out: set) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        out.add(float(obj))
        if 0 <= obj <= 1:
            out.add(float(obj) * 100)
        return
    if isinstance(obj, str):
        t = obj.strip().replace(",", "")
        m = re.fullmatch(r"(\d+)/(\d+)", t)
        try:
            if m and int(m.group(2)) != 0:
                v = Fraction(int(m.group(1)), int(m.group(2)))
                out.update({float(v), float(v) * 100, int(m.group(1)), int(m.group(2))})
            elif re.fullmatch(r"\d+(\.\d+)?%?", t):
                v = float(t.rstrip("%"))
                out.add(v)
                if not t.endswith("%") and v <= 1:
                    out.add(v * 100)
        except (ValueError, ZeroDivisionError):
            pass
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            _flatten(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _flatten(v, out)


def validate_numbers(findings: list[dict], sources: dict[str, Any]) -> dict:
    rows = []
    for f in findings:
        allowed: set = set()
        for r in f["refs"]:
            _flatten(sources.get(r), allowed)
        bad = []
        text = re.sub(r"“[^”]*”", "", f["text"])     # verbatim quotes are checked by grounding, not here
        for tok in _NUM.findall(text):
            v = float(tok.replace(",", ""))
            dec = len(tok.split(".")[1]) if "." in tok else 0
            tol = 0.5 * 10 ** (-dec) + 1e-9
            if not any(abs(v - a) <= tol for a in allowed):
                bad.append(tok)
        rows.append({"finding": f["id"], "numbers": len(_NUM.findall(text)), "untraced": bad})
    return {"status": "pass" if all(not r["untraced"] for r in rows) else "fail", "findings": rows,
            "method": "Every number in each finding must occur (to the precision shown) in the tool results that finding cites."}


def build(inv) -> dict:
    ctx = inv.ctx
    R = ctx.results
    e = ctx.extraction
    k = ctx.clarify["compiled"] if ctx.clarify else None
    labels = {g.id: g.label for g in e.groups} if e else {}
    findings: list[dict] = []
    stmts = {s.id: s for s in (e.statements if e else [])}
    sources: dict[str, Any] = {n: v for n, v in R.items() if not n.startswith("_")}
    sources["statements"] = [s.model_dump() for s in (e.statements if e else [])]

    def add(fid, text, refs, kind="derived"):
        findings.append({"id": fid, "text": text, "refs": refs, "kind": kind})

    def sq(sid):
        s = stmts.get(sid)
        return f"“{s.quote}”" if s and s.quote else sid

    failed_checks = [c for c in inv.checks if c["status"] == "fail"]
    mco = ctx.mc_original or {}
    # --- contradiction -------------------------------------------------------------------
    if mco.get("status") == "unsat":
        cf = R.get("identify_conflicting_constraints") or {}
        ids = cf.get("claims", [])
        add("contradiction", f"The reported figures cannot all be true together: {len(ids)} statements conflict ({', '.join(ids)}). "
                             "This is proved relative to the stated constraint model.", ["identify_conflicting_constraints"])
        rp = R.get("compute_minimum_repair") or {}
        if rp.get("options"):
            o = rp["options"][0]
            ch = "; ".join(f"{c['claim_id']} from {stmts[c['claim_id']].value if c['claim_id'] in stmts else '?'} to {c.get('repaired_value') or 'removed'}"
                           for c in o["changes"])
            add("minimum_correction", f"Smallest hypothetical correction: {ch} ({rp['objective']} outcomes adjusted). Hypothetical, not a finding of fact.",
                ["compute_minimum_repair", "statements"])
    elif mco.get("status") == "sat":
        add("consistent", "The reported figures are consistent: at least one integer world satisfies all of them (witness verified without the solver)."
            if (R.get("solve_multi_claim_consistency") or {}).get("witness_verified") else "The reported figures are consistent.",
            ["solve_multi_claim_consistency"])
    hyp = ctx.repaired is not None
    tag = " (hypothetical corrected model)" if hyp else ""
    den = R.get("inspect_denominator") or {}
    for fl in den.get("flags", []):
        add(f"scope_{fl['statement']}", f"{sq(fl['statement'])} generalises from members with a known outcome to everyone.", ["inspect_denominator"], "reported")
    tc = R.get("test_report_conclusions") or {}
    for cid, v in (tc.get("hypothetical") or tc.get("original") or {}).items():
        word = {"supported": "follows from the figures", "contradicted": "is contradicted by the figures",
                "not_established": "is possible but not established by the figures", "not_assessable": "cannot be assessed: the figures are inconsistent",
                "unknown": "could not be decided"}.get(v["verdict"], v["verdict"])
        add(f"conclusion_{cid}", f"Conclusion {cid} {word}{tag if tc.get('hypothetical') else ''}.", ["test_report_conclusions"])
    b = R.get("calculate_identification_bounds")
    if b and b.get("lower_pct") is not None:
        add("bounds", f"With no assumption about unknown outcomes, the true rate lies between {fpct(b['lower_pct'])} and {fpct(b['upper_pct'])} "
                      f"({fint(b['positives_min'])}–{fint(b['positives_max'])} of {fint(b['N'])}){tag}.", ["calculate_identification_bounds"])
    w = R.get("generate_feasible_world")
    if w:
        word = {"established": "met in every consistent world", "refuted": "missed in every consistent world",
                "not_established": "not established: some consistent worlds meet it and some do not"}.get(w["verdict"], w["verdict"])
        extra = ""
        if w.get("pass", {}).get("rate_pct") is not None and w.get("fail", {}).get("rate_pct") is not None:
            extra = f" A verified world at {fpct(w['pass']['rate_pct'])} passes; one at {fpct(w['fail']['rate_pct'])} fails."
        add("decision_verdict", f"The decision threshold ({w['condition']}) is {word}{tag}.{extra}", ["generate_feasible_world"])
    tp = R.get("calculate_tipping_point")
    if tp and tp.get("required_unknown_positives") is not None and tp["status"] == "contingent":
        add("tipping", f"The threshold is met only if at least {fint(tp['required_unknown_positives'])} of the {fint(tp['unknown'])} unknown outcomes "
                       f"are positive ({fpct(tp['tipping_rate_pct'])}){tag}.", ["calculate_tipping_point"])
    a = R.get("generate_adversarial_counterexample")
    if a and (a.get("counterexample") or {}).get("flips") is not None:
        ce = a["counterexample"]
        add("adversarial", f"Against the labelled reference world (non-respondents like respondents), changing {fint(ce['flips'])} of "
                           f"{fint(a['unknown_total'])} unknown outcomes flips the decision from {ce['from']} to {ce['to']}{tag}.",
            ["generate_adversarial_counterexample"])
    s = R.get("evaluate_sensitivity")
    if s:
        met = [m["id"] for m in s["models"] if m["verdict"] == "met"]
        add("sensitivity", f"Under {s['met_count']} of {s['model_count']} named missing-data assumptions the threshold is met; "
                           "without assumptions it is " + next((m["verdict"].replace("_", " ") for m in s["models"] if m["id"] == "worst_case"), "—") + ".",
            ["evaluate_sensitivity"])
    col = R.get("optimize_evidence_collection")
    if col and (col.get("met") or {}).get("plan"):
        p = col["met"]
        add("collection", f"Cheapest collection that could establish the threshold: {', '.join(f'{fint(n)} in {g}' for g, n in p['plan'].items() if n)} "
                          f"(cost {fint(p['cost'])}), if those outcomes turn out positive.", ["optimize_evidence_collection"])
    d = R.get("compare_decision_strategies")
    if d:
        st = {x["id"]: x for x in d["strategies"]}
        best = st[d["recommended"]]
        add("decision_strategy", f"Lowest worst-case loss: {best['label'].lower()} ({fint(int(best['total']))}), against approve now "
                                 f"{fint(int(st['approve']['total']))} and reject now {fint(int(st['reject']['total']))}"
                                 + (" (plan search over a documented candidate set)" if d.get("approximate") else "") + ".",
            ["compare_decision_strategies"])
    if failed_checks:
        add("engine_disagreement", f"{len(failed_checks)} cross-engine check(s) failed, so no definitive verdict is given.", [])
    # --- verdict ------------------------------------------------------------------------
    verdict = _verdict(inv, failed_checks, w)
    validation = validate_numbers(findings, sources)
    unresolved = [dd for dd in (ctx.clarify or {}).get("dimensions", []) if dd.get("material") and dd["key"] not in ctx.choices]
    certs = R.get("_certificates") or []
    vc = R.get("verify_certificate") or {}
    rep = {
        "title": f"Investigation report: {e.title if e else ctx.doc.label}",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "investigation_id": inv.id, "revision": inv.revision, "state": inv.state,
        "document": {"label": ctx.doc.label, "sha256": ctx.doc.sha256, "synthetic": ctx.doc.synthetic, "characters": ctx.doc.char_count},
        "extraction": ctx.extraction_meta, "verdict": verdict, "findings": findings, "summary_validation": validation,
        "statements": k["statements"] if k else [], "assumptions": k["assumptions"] if k else [],
        "conditional_on": [{"key": dd["key"], "question": dd["question"], "default": dd["current"], "if_otherwise": dd.get("effect")} for dd in unresolved],
        "unresolved_notes": k["unresolved_notes"] if k else [],
        "hypothetical_correction": {"option": ctx.repair_option, "changes": ctx.repair_changes} if ctx.repair_option else None,
        "checks": inv.checks,
        "certificates": [{"name": c["name"], "kind": c["certificate"]["kind"], "digest": c["certificate"]["integrity"]["digest"]} for c in certs],
        "certificate_verification": vc.get("results"), "verifier": V.VERIFIER_VERSION,
        "tools": [{"n": st.get("n"), "name": st.get("name"), "status": st.get("status"), "ms": st.get("ms"), "reason": st.get("reason"),
                   "output_sha256": st.get("output_sha256")} for st in inv.steps],
        "plan": inv.plan, "ai_calls": inv.ai_calls,
        "limitations": [
            "Mathematical results are exact relative to the stated constraint model; they do not verify that the report's figures describe reality.",
            "Extraction (AI or saved reference) decides which statements enter the model; rejected and excluded statements are listed.",
            "A hypothetical corrected model is a what-if, never a finding of fact.",
            "Decision losses are those stated in the report; no probabilities are used unless stated.",
        ],
        "engines": {"compiler": C.COMPILER_VERSION, "multiclaim": mc.ENGINE, "certificate_schema": V.SCHEMA},
    }
    rep["report_sha256"] = seal(rep)
    ctx.results["_summary_validation"] = validation
    return rep


def seal(rep: dict) -> str:
    return hashlib.sha256(json.dumps({x: rep[x] for x in rep if x not in ("generated_at", "report_sha256")}, sort_keys=True, default=str).encode()).hexdigest()


def _verdict(inv, failed_checks, w) -> dict:
    ctx = inv.ctx
    if inv.state == "insufficient_evidence":
        return {"code": "insufficient_evidence", "text": "Insufficient evidence: no statement could be compiled into a constraint."}
    if failed_checks:
        return {"code": "inconclusive", "text": "Inconclusive: two engines disagree. No definitive verdict is given."}
    st = (ctx.mc_original or {}).get("status")
    if st in ("timeout", "unknown"):
        return {"code": "undecided", "text": "Undecided: the solver did not finish. This is not evidence of a contradiction."}
    parts = []
    code = "consistent"
    if st == "unsat":
        code = "contradiction"
        parts.append("The report's figures contradict each other.")
    if w:
        dv = w["verdict"]
        code = code if code == "contradiction" and not ctx.repaired else ("contradiction_" if code == "contradiction" else "") + dv
        parts.append({"established": "The decision threshold is met in every consistent world",
                      "refuted": "The decision threshold is missed in every consistent world",
                      "not_established": "The decision threshold is not established"}.get(dv, dv)
                     + (" (under a hypothetical correction)." if ctx.repaired else "."))
    elif st == "sat":
        parts.append("The report's figures are consistent.")
    return {"code": code, "text": " ".join(parts) or "No verdict."}


def to_markdown(rep: dict) -> str:
    L = [f"# {rep['title']}", "", f"Investigation `{rep['investigation_id']}` · revision {rep['revision']} · state **{rep['state']}** · {rep['generated_at']}", ""]
    if rep["document"].get("synthetic"):
        L += ["> Synthetic demonstration document.", ""]
    L += [f"**Verdict:** {rep['verdict']['text']}", "", "## Findings", ""]
    for f in rep["findings"]:
        L.append(f"- {f['text']}  _(from: {', '.join(f['refs']) or 'checks'})_")
    L += ["", f"Number tracing: **{rep['summary_validation']['status']}**. {rep['summary_validation']['method']}", ""]
    if rep["conditional_on"]:
        L += ["## Conditional on unanswered questions", ""]
        for c in rep["conditional_on"]:
            L.append(f"- {c['question']} Default used: {c['default']}. {c['if_otherwise']}")
        L.append("")
    if rep["hypothetical_correction"]:
        L += ["## Hypothetical correction (not a finding of fact)", ""] + [f"- {c}" for c in rep["hypothetical_correction"]["changes"] or ["None applied."]] + [""]
    L += ["## Statements", "", "| id | status | constraint / reason | quote |", "|---|---|---|---|"]
    for s in rep["statements"]:
        L.append(f"| {s['id']} | {s['status']} | {(s.get('constraint') or s.get('reason') or '').replace('|', '/')} | {(s.get('quote') or '—').replace('|', '/')} |")
    L += ["", "## Assumptions", ""] + [f"- ({a['origin']}) {a['text']}" for a in rep["assumptions"]] + [""]
    L += ["## Cross-engine checks", "", "| check | status | detail |", "|---|---|---|"]
    for c in rep["checks"]:
        L.append(f"| {c['title']} | {c['status']} | {c['detail'].replace('|', '/')} |")
    L += ["", "## Certificates", ""]
    for c in rep["certificates"]:
        L.append(f"- {c['name']} ({c['kind']}): `{c['digest']}`")
    for r in rep.get("certificate_verification") or []:
        L.append(f"  - verifier: {r['name']} → {r['status']} (exit {r['exit_code']})")
    L += ["", "## Steps", "", "| # | step | status | ms |", "|---|---|---|---|"]
    for t in rep["tools"]:
        L.append(f"| {t['n']} | {t['name']} | {t['status']} | {t['ms']} |")
    L += ["", "## Extraction and AI use", "", f"- Extraction: {rep['extraction'].get('extractor')} ({rep['extraction'].get('source')})"]
    for c in rep["ai_calls"]:
        L.append(f"- {c['purpose']}: {c.get('provider')} {c.get('model')}, {c.get('latency_ms')} ms, tokens {json.dumps(c.get('usage'))}")
    L += ["", "## Limitations", ""] + [f"- {x}" for x in rep["limitations"]] + ["", f"Report SHA-256: `{rep['report_sha256']}`", ""]
    return "\n".join(L)
