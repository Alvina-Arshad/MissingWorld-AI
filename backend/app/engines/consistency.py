"""Cross-engine consistency checks for an investigation.

Different engines answer overlapping questions with different methods (Z3 over a claim
model, closed-form bounds, Z3 Optimize over unknown outcomes, dynamic programming over
collection plans, a standalone certificate verifier). Where their answers overlap they must
agree exactly. Any disagreement stops the investigation from giving a definitive verdict.

Each check returns {"id", "title", "status": pass | fail | skipped, "detail"}.
"""
from __future__ import annotations

from fractions import Fraction
from typing import Optional

from . import multiclaim as mc

MC_TO_CORE = {"established": "guaranteed", "refuted": "impossible", "not_established": "contingent"}
MC_TO_ADV = {"established": "always_passes", "refuted": "always_fails", "not_established": "contested"}
CORE_TO_SENS = {"guaranteed": {"met", "established"}, "impossible": {"not_met", "refuted"}, "contingent": {"not_established"}}


def _c(cid: str, title: str, status: str, detail: str) -> dict:
    return {"id": cid, "title": title, "status": status, "detail": detail}


def _holds(pos: int, N: int, op: str, t: Fraction) -> bool:
    v = Fraction(pos, N)
    return {">=": v >= t, ">": v > t, "<=": v <= t, "<": v < t}[op]


def run_checks(ctx) -> list[dict]:
    R = ctx.results
    out: list[dict] = []
    mco = ctx.mc_original or {}

    # 1. single-claim arithmetic vs multi-claim consistency
    sv = R.get("verify_statistical_claim")
    if sv is None or not mco:
        out.append(_c("statistical_vs_multiclaim", "Single-claim checks agree with the multi-claim engine", "skipped", "Not both available."))
    else:
        bad = sv["inconsistent"]
        if bad and mco.get("status") == "sat":
            out.append(_c("statistical_vs_multiclaim", "Single-claim checks agree with the multi-claim engine", "fail",
                          f"Claims {', '.join(bad)} fail on their own, yet the multi-claim engine found every claim consistent."))
        else:
            out.append(_c("statistical_vs_multiclaim", "Single-claim checks agree with the multi-claim engine", "pass",
                          f"{len(sv['checks'])} single-claim checks; {len(bad)} inconsistent; multi-claim status {mco.get('status')}."))

    pop = ctx.pop
    det = pop is not None and pop.status == "determined"
    t = mc.parse_rational(pop.threshold) if det else None

    # 2. identification bounds vs multi-claim ranges and worlds
    b, w = R.get("calculate_identification_bounds"), R.get("generate_feasible_world")
    if b is not None and (b.get("positives_min") is None or b.get("positives_max") is None):
        out.append(_c("bounds_vs_worlds", "Bounds agree with the claim model and its worlds", "skipped",
                      "The claim model does not bound the number of positives, so there is no finite range to compare."))
        b = None
    if b is None:
        if not out or out[-1]["id"] != "bounds_vs_worlds":
            out.append(_c("bounds_vs_worlds", "Bounds agree with the claim model and its worlds", "skipped", "Bounds not computed."))
    else:
        probs = []
        mr = b["multiclaim_range"]
        if b.get("method", "").startswith("closed") and (mr["min"], mr["max"]) != (b["positives_min"], b["positives_max"]):
            probs.append(f"closed-form positives {b['positives_min']}–{b['positives_max']} but claim model {mr['min']}–{mr['max']}")
        for side in ("pass", "fail"):
            s = (w or {}).get(side) or {}
            if s.get("positives") is not None and b["positives_min"] is not None and b["positives_max"] is not None \
                    and not b["positives_min"] <= s["positives"] <= b["positives_max"]:
                probs.append(f"{side} world has {s['positives']} positives, outside the bounds")
        out.append(_c("bounds_vs_worlds", "Bounds agree with the claim model and its worlds", "fail" if probs else "pass",
                      "; ".join(probs) or f"Positives {b['positives_min']:,}–{b['positives_max']:,} in both engines; worlds inside the bounds."))

    # 3. adversarial engine vs constraint model
    a = R.get("generate_adversarial_counterexample")
    if a is None or w is None:
        out.append(_c("adversarial_vs_constraints", "Adversarial worlds agree with the constraint model", "skipped", "Not both available."))
    else:
        probs = []
        if MC_TO_ADV.get(w["verdict"]) != a["verdict"]:
            probs.append(f"claim model says {w['verdict']}, adversarial engine says {a['verdict']}")
        if b is not None:
            for side in ("pass", "fail"):
                s = a.get(side) or {}
                if s.get("world"):
                    tot = pop.y + sum(s["world"].values())
                    if not b["positives_min"] <= tot <= b["positives_max"]:
                        probs.append(f"adversarial {side} world total {tot} outside the bounds")
                    if _holds(tot, pop.N, pop.op, t) is not (side == "pass"):
                        probs.append(f"adversarial {side} world is on the wrong side of the threshold")
        out.append(_c("adversarial_vs_constraints", "Adversarial worlds agree with the constraint model", "fail" if probs else "pass",
                      "; ".join(probs) or f"Both engines: {w['verdict'].replace('_', ' ')}; adversarial worlds inside the bounds and on the stated side."))

    # 4. tipping point vs threshold (exact arithmetic) and vs the decision engine's boundary
    tp = R.get("calculate_tipping_point")
    if tp is None:
        out.append(_c("tipping_vs_threshold", "Tipping point agrees with the threshold", "skipped", "Tipping point not computed."))
    else:
        probs = []
        k = tp["required_unknown_positives"]
        if k is not None and pop.op in (">=", ">"):
            if not _holds(pop.y + k, pop.N, pop.op, t):
                probs.append(f"{k} unknown positives do not meet the threshold")
            if k > 0 and _holds(pop.y + k - 1, pop.N, pop.op, t):
                probs.append(f"{k - 1} unknown positives already meet the threshold, so {k} is not the minimum")
        d = R.get("compare_decision_strategies")
        if d is not None and k is not None and pop.op in (">=", ">") and tp["status"] == "contingent":
            boundary = d["identification"]["boundary"]
            if boundary != pop.y + k:
                probs.append(f"decision engine boundary {boundary} ≠ {pop.y + k}")
        out.append(_c("tipping_vs_threshold", "Tipping point agrees with the threshold", "fail" if probs else "pass",
                      "; ".join(probs) or (f"{k:,} of {tp['unknown']:,} unknown outcomes needed; one fewer fails (exact arithmetic)." if k is not None
                                           else "No number of unknown positives meets the threshold.")))

    # 5. sensitivity worst case vs core decision status
    s = R.get("evaluate_sensitivity")
    if s is None or tp is None:
        out.append(_c("sensitivity_vs_assumptions", "Sensitivity analysis agrees with the assumption-free result", "skipped", "Not both available."))
    else:
        wc = next((m for m in s["models"] if m["id"] == "worst_case"), None)
        exp = CORE_TO_SENS.get(tp["status"])
        if tp["status"] == "no_missing":     # every outcome known: the threshold is simply met or missed
            exp = {"met", "established"} if _holds(pop.y, pop.N, pop.op, t) else {"not_met", "refuted"}
        ok = wc is not None and exp is not None and wc["verdict"] in exp
        out.append(_c("sensitivity_vs_assumptions", "Sensitivity analysis agrees with the assumption-free result", "pass" if ok else "fail",
                      f"No-assumption model: {wc['verdict'] if wc else 'missing'}; tipping-point engine: {tp['status']}."))

    # 6. collection plans vs budget and stated costs
    col = R.get("optimize_evidence_collection")
    d = R.get("compare_decision_strategies")
    if col is None and d is None:
        out.append(_c("collection_vs_budget", "Collection plans respect costs and budget", "skipped", "No collection plan."))
    else:
        probs = []
        costs = {g.label: c for g, c in ((g, _cost(ctx, g.id)) for g in (pop.groups if det else []))}
        for side in ("met", "not_met"):
            p = (col or {}).get(side) or {}
            if p.get("plan"):
                re = sum(costs[g] * n for g, n in p["plan"].items())
                if re != p["cost"]:
                    probs.append(f"{side} plan cost {p['cost']} ≠ recomputed {re}")
        if d is not None:
            cs = next((x for x in d["strategies"] if x["id"] == "collect"), None)
            if cs and cs.get("plan"):
                re = sum(costs[g] * n for g, n in cs["plan"].items())
                if re != cs.get("collection_cost"):
                    probs.append(f"decision plan cost {cs.get('collection_cost')} ≠ recomputed {re}")
                bud = (ctx.results.get("_dec_problem").budget if ctx.results.get("_dec_problem") else None)
                if bud is not None and re > bud:
                    probs.append(f"decision plan cost {re} exceeds the budget {bud}")
        out.append(_c("collection_vs_budget", "Collection plans respect costs and budget", "fail" if probs else "pass",
                      "; ".join(probs) or "Plan costs recomputed from the stated per-outcome costs match."))

    # 7. decision engine outcome space vs bounds
    if d is None or b is None:
        out.append(_c("decisions_vs_outcome_space", "Decision engine uses the same outcome space", "skipped", "Not both available."))
    else:
        idf = d["identification"]
        probs = []
        if (idf["T_min"], idf["T_max"]) != (b["positives_min"], b["positives_max"]):
            probs.append(f"decision engine totals {idf['T_min']}–{idf['T_max']} ≠ bounds {b['positives_min']}–{b['positives_max']}")
        if tp is not None:
            exp = {"guaranteed": (True, False), "impossible": (False, True), "contingent": (False, False)}.get(tp["status"])
            if exp and (idf["met_in_all"], idf["met_in_none"]) != exp:
                probs.append("decision engine and tipping-point engine disagree on whether the threshold is settled")
        out.append(_c("decisions_vs_outcome_space", "Decision engine uses the same outcome space", "fail" if probs else "pass",
                      "; ".join(probs) or f"Same feasible totals ({idf['T_min']:,}–{idf['T_max']:,})."))

    # 8. certificates vs in-app results
    vc = R.get("verify_certificate")
    certs = R.get("_certificates") or []
    if vc is None:
        out.append(_c("conclusions_vs_certificate", "Certificates verify and match the results shown", "skipped", "No certificate."))
    else:
        probs = [f"{r['name']}: verifier status {r['status']}" for r in vc["results"] if r["exit_code"] not in (0, 3)]
        for c in certs:
            cert = c["certificate"]
            if c["name"] == "reported-model" and cert["result"]["status"] != mco.get("status"):
                probs.append("reported-model certificate status differs from the result shown")
            if c["name"] == "hypothetical-corrected-model" and w is not None:
                cd = (cert["result"].get("decisions") or [{}])[0]
                if cd.get("verdict") and cd["verdict"] != w["verdict"]:
                    probs.append("corrected-model certificate verdict differs from the result shown")
            if c["name"] == "decision" and d is not None and cert["result"]["recommended"] != d["recommended"]:
                probs.append("decision certificate recommends a different strategy")
            if c["name"] == "adversarial" and a is not None and cert["result"]["verdict"] != a["verdict"]:
                probs.append("adversarial certificate verdict differs")
        out.append(_c("conclusions_vs_certificate", "Certificates verify and match the results shown", "fail" if probs else "pass",
                      "; ".join(probs) or f"{len(vc['results'])} certificates verified by the standalone verifier; results match."))
    return out


def _cost(ctx, gid: str) -> Optional[int]:
    from ..investigation.tools import money
    for c in ctx.extraction.costs:
        if c.group == gid:
            return money(c.cost_per_outcome)
    return None
