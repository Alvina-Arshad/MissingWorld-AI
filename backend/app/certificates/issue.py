"""Issue proof certificates for engine results.

The certificate restates the canonical problem and the claimed result, and adds proof
objects the standalone verifier (verify_certificate.py) can check without a solver:
witness worlds, Farkas multipliers for conflicts that hold even with fractional counts,
and witnesses that a conflict is inclusion-minimal. Results that only the solver
establishes (minimum-cardinality conflicts, optimality of a repair or of a plan search)
are stated as such and reported by the verifier as not independently checked.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from fractions import Fraction
from typing import Optional

import z3

from ..engines import adversarial as adv
from ..engines import decision as dec
from ..engines import multiclaim as mc
from ..engines.solver import _Z3_LOCK
from . import signing
from . import verify_certificate as V

CANON = "JSON with sorted keys, no insignificant whitespace, UTF-8, the 'integrity' field excluded"
HASH_NOTE = "A hash is an integrity mechanism, not a digital signature: it shows whether the content changed, not who produced it."
COMMON_LIMITS = [
    HASH_NOTE,
    "A feasible witness alone does not establish optimality or unsatisfiability.",
    "The certificate checks the mathematics of the stated model. It does not check that the model's inputs describe the real world.",
]


def _finish(kind: str, problem: dict, result: dict, *, engine: str, summary: str, assumptions: list[str],
            limitations: list[str], source_hashes: Optional[list[str]] = None, solver: Optional[dict] = None) -> dict:
    pid = hashlib.sha256(json.dumps(problem, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    cert = {
        "schema": V.SCHEMA, "kind": kind,
        "created_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "investigation_id": pid[:16], "engine": {"name": engine, "app": "MissingWorld AI"},
        "source_hashes": source_hashes or [], "solver": solver or {"name": "z3", "version": z3.get_version_string()},
        "assumptions": assumptions, "summary": summary, "problem": problem, "result": result,
        "limitations": COMMON_LIMITS + limitations,
        "verification": {"script": "verify_certificate.py", "command": "python verify_certificate.py certificate.json",
                         "exit_codes": {"0": "all claimed results verified", "1": "a check failed", "2": "malformed or unsupported",
                                        "3": "nothing failed; some results only solver-reported"}},
    }
    cert = _json_portable(cert)
    cert["integrity"] = {"algorithm": "sha256", "canonicalization": CANON, "digest": V.digest(cert), "note": HASH_NOTE}
    return signing.sign(cert)


def _json_portable(o):
    """Make the canonical JSON identical in Python and JavaScript.

    JSON.stringify writes 250000.0 as "250000" and 1e-07 as "1e-7", while Python writes "250000.0"
    and "1e-07"; a certificate that passed through a browser would then no longer match its digest.
    Integral floats become ints; other floats keep their value where both languages print the same
    shortest form (1e-6 <= |x| < 1e15), and are otherwise written as exact decimal strings."""
    if isinstance(o, bool) or o is None:
        return o
    if isinstance(o, float):
        if o != o or o in (float("inf"), float("-inf")):
            raise ValueError("non-finite number in certificate")
        if o.is_integer() and abs(o) < 2 ** 53:
            return int(o)
        return o if 1e-6 <= abs(o) < 1e15 else repr(o)
    if isinstance(o, dict):
        return {k: _json_portable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_json_portable(v) for v in o]
    return o


def reseal(cert: dict) -> dict:
    """Recompute the digest (used only to build deliberately altered examples)."""
    c = {k: v for k, v in cert.items() if k != "integrity"}
    c["integrity"] = {**cert["integrity"], "digest": V.digest(c)}   # any signature is kept: it no longer matches, which the verifier reports
    return c


# ---------------------------------------------------------------------------
# Proof objects from the verifier's own linear rows
# ---------------------------------------------------------------------------
def farkas(rows: list[dict]) -> Optional[dict]:
    """Multipliers proving the rows infeasible over the reals, found exactly with Z3 over the
    rationals; None if the rows are feasible over the reals (or the search fails)."""
    with _Z3_LOCK:
        lam = {r["id"]: z3.Real(f"l{i}") for i, r in enumerate(rows)}
        base = []
        for r in rows:
            if r["s"] != "=":
                base.append(lam[r["id"]] >= 0)
        vars_ = sorted({v for r in rows for v in r["a"]})
        for v in vars_:
            base.append(z3.Sum([z3.RealVal(str(r["a"][v])) * lam[r["id"]] for r in rows if v in r["a"]]) == 0)
        C = z3.Sum([z3.RealVal(str(r["c"])) * lam[r["id"]] for r in rows if r["c"] != 0] or [z3.RealVal(0)])
        strict = [lam[r["id"]] for r in rows if r["s"] == "<"]
        for extra in ([C == 1], [C == 0, z3.Sum(strict) == 1] if strict else None):
            if extra is None:
                continue
            s = z3.Solver()
            s.set("timeout", 5000)
            s.add(*base, *extra)
            if s.check() == z3.sat:
                m = s.model()
                out = {}
                for rid, l in lam.items():
                    val = m.eval(l, model_completion=True)
                    q = Fraction(val.numerator_as_long(), val.denominator_as_long())
                    if q != 0:
                        out[rid] = str(q)
                ok, _ = V.check_farkas(rows, out)
                if ok:
                    return out
    return None


def _int_world(spec: dict, rows: list[dict], nonlinear: list[dict]) -> Optional[dict]:
    with _Z3_LOCK:
        Vs = {}
        for g in spec["groups"]:
            Vs[f"n:{g['id']}"], Vs[f"p:{g['id']}"] = z3.Int(f"n_{g['id']}"), z3.Int(f"p_{g['id']}")
        s = z3.Solver()
        s.set("timeout", 5000)
        for r in rows:
            e = z3.Sum([z3.RealVal(str(c)) * Vs[k] for k, c in r["a"].items()] + [z3.RealVal(str(r["c"]))])
            s.add(e <= 0 if r["s"] == "<=" else e < 0 if r["s"] == "<" else e == 0)
        for c in nonlinear:
            def q(g):
                return Vs[f"p:{g}"] if c.get("measure", "positive") == "positive" else Vs[f"n:{g}"] - Vs[f"p:{g}"]
            na, nb = Vs[f"n:{c['group']}"], Vs[f"n:{c['other_group']}"]
            lhs, rhs = q(c["group"]) * nb, q(c["other_group"]) * na
            s.add(na >= 1, nb >= 1, {"<=": lhs <= rhs, ">=": lhs >= rhs, "<": lhs < rhs, ">": lhs > rhs}[c["op"]])
        if s.check() != z3.sat:
            return None
        m = s.model()
        return {g["id"]: {"n": m.eval(Vs[f"n:{g['id']}"], model_completion=True).as_long(),
                          "p": m.eval(Vs[f"p:{g['id']}"], model_completion=True).as_long()} for g in spec["groups"]}


def _infeasibility_proof(spec: dict, claim_ids: list[str], extra=()) -> Optional[dict]:
    rows, nl = V._system(spec, claim_ids, extra)
    return None if nl else farkas(rows)


# ---------------------------------------------------------------------------
def multiclaim_certificate(spec: mc.MCSpec, res: dict, include_sources: bool = False) -> dict:
    sp = spec.model_dump(mode="json")
    if not include_sources:
        for coll in ("claims", "relations"):
            for x in sp.get(coll, []):
                x["source"] = None
    out: dict = {"status": res["status"]}
    ids = [c["id"] for c in sp["claims"]]
    if res["status"] == "sat":
        out["witness"] = res["witness"]["world"]
    elif res["status"] == "unsat":
        cf = res["conflict"]
        conf = {"claims": cf["claims"], "inclusion_minimal": cf.get("inclusion_minimal")}
        conf["farkas"] = _infeasibility_proof(sp, cf["claims"])
        wit = {}
        rows_by = {c["id"]: c for c in sp["claims"]}
        for cid in cf["claims"]:
            rest = [x for x in cf["claims"] if x != cid]
            rows, nl = V._system(sp, rest)
            w = _int_world(sp, rows, nl)
            if w is None:
                wit = None
                break
            wit[cid] = w
        conf["minimality_witnesses"] = wit
        out["conflict"] = conf
        sub = res.get("substantive_conflict")
        if sub:
            out["substantive_conflict"] = {"claims": sub["claims"], "farkas": _infeasibility_proof(sp, sub["claims"])}
        if res.get("minimum_conflict"):
            out["minimum_conflict"] = {k: res["minimum_conflict"].get(k) for k in ("status", "size", "claims")}
        rp = res.get("repair")
        if rp and rp.get("repairs"):
            out["repair"] = {"status": rp["status"], "objective": rp["objective"],
                             "repairs": [{"world": r["world"], "changes": [{"claim_id": c["claim_id"], "removed": c["removed"], "adjustment": c["adjustment"]}
                                                                            for c in r["changes"]]} for r in rp["repairs"]],
                             "note": "Hypothetical repairs, not verified replacements; the original evidence is unchanged."}
        del rows_by
    decs = []
    for d in res.get("decisions", []):
        item = {"id": d["id"], "verdict": d["verdict"],
                "pass_world": (d.get("pass_world") or {}).get("world"), "fail_world": (d.get("fail_world") or {}).get("world")}
        dd = next(x for x in sp["decisions"] if x["id"] == d["id"])
        if d["verdict"] in ("established", "refuted") and res["status"] == "sat":
            item["farkas"] = _infeasibility_proof(sp, ids, V.decision_rows(dd, d["verdict"] == "refuted"))
        decs.append(item)
    out["decisions"] = decs
    sub_ids = (res.get("substantive_conflict") or {}).get("claims")
    conf_ids = (res.get("conflict") or {}).get("claims", [])
    unsat_text = (f"The claims cannot all be true: {', '.join(sub_ids)} conflict even with fractional counts."
                  if sub_ids else f"The claims cannot all be true: {', '.join(conf_ids)} conflict.")
    status_text = {"sat": "The claims are mutually consistent.", "unsat": unsat_text,
                   "unknown": "The solver could not decide.", "timeout": "The solver timed out."}.get(res["status"], res["status"])
    return _finish("multiclaim", sp, out, engine=mc.ENGINE, summary=status_text,
                   assumptions=["Group relations (exclusive, exhaustive, subset, union) are exactly those stated in the problem.",
                                "Rounded percentages follow the rounding model stated for each claim."],
                   limitations=["Minimum-cardinality conflicts and repair optimality are reported by Z3 and not independently checked."],
                   solver={"name": "z3", "version": z3.get_version_string(), "timeout_ms": spec.timeout_ms})


def adversarial_certificate(p: adv.AdvProblem, res: dict, source_hashes: Optional[list[str]] = None) -> dict:
    out = {"verdict": res["verdict"], "counterexample": res.get("counterexample")}
    pair = res.get("pair") or {}
    for side in ("pass", "fail"):
        s = res.get(side) or pair.get(f"{side}_world")
        if s:
            out[side] = {"status": s.get("status", pair.get("status")), "world": s.get("world")}
    if pair:
        out["pair_distance"] = pair.get("distance")
    pd = p.model_dump(mode="json")
    pd["objective"] = p.objective
    return _finish("adversarial", pd, out, engine=adv.ENGINE,
                   summary=f"Verdict: {res['verdict'].replace('_', ' ')}." + (f" Counterexample: {res['counterexample']['flips']} changed outcomes."
                                                                              if (res.get("counterexample") or {}).get("flips") is not None else ""),
                   assumptions=[p.reference_label] if p.reference_label else ["No reference world."],
                   limitations=["Optimality for weighted and subgroup-count objectives is reported by Z3 Optimize and not independently checked."],
                   source_hashes=source_hashes, solver={"name": "z3", "version": z3.get_version_string(), "timeout_ms": p.timeout_ms})


def decision_certificate(p: dec.DProblem, res: dict, source_hashes: Optional[list[str]] = None) -> dict:
    exact = sum(g.m for g in p.groups) <= dec.EXACT_EXPECTED_LIMIT or p.objective != "expected"
    L = dec.Lossf(p)
    ev = dec.Evaluator(p, exact)
    imm = dec._immediate(p, L, exact)
    strategies = []
    for s in res["strategies"]:
        e = dict(s)
        if s["id"] in imm and (exact or p.objective != "expected"):
            e["exact_total"] = str(imm[s["id"]])
        if s["id"] == "collect" and s.get("plan") and (exact or p.objective != "expected"):
            k = tuple(s["plan"][g.name] for g in p.groups)
            e["exact_total"] = str(dec.plan_cost(p, k) + p.delay_cost + ev.residual(L, k))
        strategies.append(e)
    out = {"identification": res["identification"], "strategies": strategies, "recommended": res["recommended"],
           "search": res["search"], "objective": res["objective"]}
    return _finish("decision", p.model_dump(mode="json"), out, engine=dec.ENGINE,
                   summary=f"Lowest {'expected' if p.objective == 'expected' else 'worst-case'} loss: {res['recommended']}.",
                   assumptions=[res["model_note"]], source_hashes=source_hashes,
                   limitations=["Optimality over collection plans is checked by enumeration only for small problems.",
                                "Decision support for the stated costs, not general advice."],
                   solver={"name": "exact enumeration and dynamic programming", "version": dec.ENGINE})
