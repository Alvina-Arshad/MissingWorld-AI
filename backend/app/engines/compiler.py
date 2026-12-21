"""Typed document-to-constraint compiler (P3).

Input: a validated ``Extraction`` (groups, partitions, numeric statements with quotes) from the
AI extractor, a saved reference extraction, a dataset profile or the user. Output: a
Multi-Claim Reality Engine specification (``MCSpec``) plus the report's conclusions as separate
test claims. The AI never writes constraints, code or solver expressions; this module is the
only place statements become constraints, and it is deterministic.

Encoding. Every extracted group g becomes two engine groups:

    g        all members of g          (n = size, p = members with the positive outcome)
    g__obs   members whose outcome is known (respondents, inspected units), a subset of g

so "92% of respondents" (a rate on g__obs) and "92% of students" (a rate on g) are different
constraints. Subgroups are inside their parent; they are mutually exclusive or exhaustive only
when the document says so or the user confirms it.

Validation. A statement from a document is compiled only if its quote is found verbatim in the
document and its value appears in that quote. Rates must be written as a percentage or a
proportion in [0, 1]; counts must be whole numbers. Anything else is rejected with a reason,
never approximated. Conclusions (what the report infers) are tested against the reported
facts, never added as facts.

Defaults (each recorded as an assumption, each changeable by the user):
    * percentages are rounded to the nearest unit written ("92%" means [91.5%, 92.5%]);
    * subgroups are not assumed exclusive or exhaustive unless stated;
    * statements from a reporting period other than the main one are excluded;
    * a statement keeps the quantity the extractor proposed (respondents vs everyone); when a scope
      question is open (raised by the AI or by the safeguard), the default is the reading limited to
      known outcomes. The denominator safeguard: a rate or count stated for a whole group in which only part of
      the outcomes are known, without wording such as "all" or the group's size in the quote, is
      read conservatively as describing the known outcomes only, and the user is asked if it matters.

Material clarification. For every unresolved choice the compiler re-runs the analysis with the
alternative. Only if the answer changes (consistency status, decision verdict or a conclusion's
verdict) does it ask the user; otherwise it records the default as an assumption.
"""
from __future__ import annotations

import itertools
import re
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from typing import Optional

import z3

from ..ai.extract import ground_quote
from ..ai.extract_mc import Extraction, XStatement
from ..models import Document
from . import multiclaim as mc
from .solver import _Z3_LOCK

COMPILER_VERSION = "mc-compile/1.0"
OBS = "__obs"
MAX_DIMENSIONS = 10
MAX_CONDITIONAL_SCENARIOS = 4

ALT_QUANTITY = {"observed_positive_rate": "population_positive_rate", "population_positive_rate": "observed_positive_rate",
                "observed_positive_count": "population_positive_count", "population_positive_count": "observed_positive_count",
                "observed_count": "population_size", "population_size": "observed_count"}
Q_TEXT = {"population_size": "size of {g}", "observed_count": "known outcomes in {g}",
          "observed_positive_count": "{o} among known outcomes in {g}",
          "observed_positive_rate": "{o} rate among known outcomes in {g}",
          "population_positive_count": "{o} in all of {g}", "population_positive_rate": "{o} rate in all of {g}"}
RATE_Q = ("observed_positive_rate", "population_positive_rate")
_NUM_TOKEN = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.,])\d+(?:\.\d+)?|(?<![\w.])\.\d+")


class CompileError(ValueError):
    pass


# ---------------------------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------------------------
def _numbers(text: str) -> list[Fraction]:
    out = []
    for t in _NUM_TOKEN.findall(text or ""):
        try:
            out.append(Fraction(t.replace(",", "")))
        except (ValueError, ZeroDivisionError):
            pass
    return out


def _num(value: str) -> Optional[Fraction]:
    ns = _numbers(value)
    return ns[0] if len(ns) == 1 else None


def _fmt(x: Fraction) -> str:
    """Thousands separators for a Fraction on every supported Python (format(Fraction, ',') needs 3.13)."""
    return f"{int(x):,}" if x.denominator == 1 else str(x)


_WHOLE = re.compile(r"\b(all|every|entire|whole|total|overall population)\b", re.I)


def _explicitly_whole(quote: str, sizes: list) -> bool:
    """True when the quote itself says the figure covers the whole group (a universal word, or the group size)."""
    return bool(_WHOLE.search(quote)) or any(n in _numbers(quote) for n in sizes)


def value_in_quote(value: str, quote: str) -> bool:
    """The number as written (ignoring %, thousands separators and spaces) appears in the quote."""
    v = str(value).strip().replace(",", "").replace(" ", "").rstrip("%")
    if "/" in v:
        a, _, b = v.partition("/")
        nums = _numbers(quote)
        try:
            return Fraction(a) in nums and Fraction(b) in nums
        except (ValueError, ZeroDivisionError):
            return False
    try:
        x = Fraction(v)
    except (ValueError, ZeroDivisionError):
        return False
    return x in _numbers(quote)


def obs(g: str) -> str:
    return g + OBS


def describe_quantity(quantity: str, label: str, outcome: str) -> str:
    return Q_TEXT[quantity].format(g=label, o=outcome)


@dataclass
class Dimension:
    key: str
    kind: str                  # rounding | exclusive | exhaustive | scope | period
    question: str
    options: list[dict]        # [{"id", "label"}]
    default: str
    target: Optional[str] = None
    quote: Optional[str] = None
    origin: str = "auto"       # auto | ai
    material: Optional[bool] = None
    effect: Optional[str] = None


def dimensions(ext: Extraction) -> list[Dimension]:
    """Every unresolved modelling choice in the extraction, with its default."""
    dims: list[Dimension] = []
    children = _children(ext)
    statements = [s for s in ext.statements]
    if any(s.quantity in RATE_Q and s.op == "=" and "%" in s.value for s in statements):
        dims.append(Dimension("rounding", "rounding",
                              "Are the percentages in the report rounded, or exact?",
                              [{"id": "nearest", "label": "Rounded to the nearest unit written (92% means 91.5%–92.5%)"},
                               {"id": "exact", "label": "Exact values"}], "nearest"))
    labels = {g.id: g.label for g in ext.groups}
    parts = {p.parent: p for p in ext.partitions}
    for parent, kids in children.items():
        if len(kids) < 2:
            continue
        p = parts.get(parent)
        names = ", ".join(labels[k] for k in kids)
        for flag, q in (("exclusive", f"Can a member of {labels[parent]} belong to more than one of: {names}?"),
                        ("exhaustive", f"Does every member of {labels[parent]} belong to at least one of: {names}?")):
            stated = getattr(p, flag) if p else "unstated"
            if stated == "unstated" or (stated == "stated" and not (p and p.quote)):
                opts = ([{"id": "no", "label": "They may overlap (not assumed exclusive)"}, {"id": "yes", "label": "No overlap: each member is in at most one"}]
                        if flag == "exclusive" else
                        [{"id": "no", "label": "Not necessarily (not assumed exhaustive)"}, {"id": "yes", "label": "Yes: together they cover everyone"}])
                dims.append(Dimension(f"{flag}:{parent}", flag, q, opts, "no", target=parent, quote=p.quote if p else None))
    by_id = {s.id: s for s in statements}
    seen = set()
    for a in ext.ambiguities:
        if a.kind in ("scope", "denominator") and a.target in by_id and by_id[a.target].quantity in ALT_QUANTITY:
            s = by_id[a.target]
            if s.id in seen:
                continue
            seen.add(s.id)
            alt = ALT_QUANTITY[s.quantity]
            lab = labels.get(s.group, s.group)
            # conservative default whoever raised the question: the reading limited to known outcomes
            default = "alternative" if alt.startswith("observed") and s.quantity.startswith("population") else "as_extracted"
            dims.append(Dimension(f"scope:{s.id}", "scope", a.question or f"What does '{s.value}' in this statement refer to?",
                                  [{"id": "as_extracted", "label": describe_quantity(s.quantity, lab, ext.outcome_label)},
                                   {"id": "alternative", "label": describe_quantity(alt, lab, ext.outcome_label)}],
                                  default, target=s.id, quote=a.quote or s.quote, origin="ai"))
    # Deterministic denominator safeguard (does not rely on the AI noticing): a rate or count stated for a
    # whole group, in a group where only part of the outcomes are known, may describe respondents only.
    # The conservative reading (respondents only) is the default; the user can confirm the wider one.
    for s in statements:
        if s.id in seen or s.role != "reported" or s.quantity not in ("population_positive_rate", "population_positive_count"):
            continue
        if s.origin in ("user", "dataset"):      # typed by the user or computed from data: the quantity is deliberate
            continue
        sizes = [_num(x.value) for x in statements if x.group == s.group and x.quantity == "population_size" and x.op == "="]
        known = [_num(x.value) for x in statements if x.group == s.group and x.quantity == "observed_count" and x.op == "="]
        if not known or not sizes or None in sizes + known or min(known) >= max(sizes):
            continue
        if _explicitly_whole(s.quote or "", sizes):
            continue
        seen.add(s.id)
        lab = labels.get(s.group, s.group)
        dims.append(Dimension(f"scope:{s.id}", "scope",
                              f"Only {_fmt(min(known))} of {_fmt(max(sizes))} outcomes in {lab} are known. Does '{s.value}' describe all of {lab}, "
                              f"or only those whose outcome is known?",
                              [{"id": "as_extracted", "label": describe_quantity(s.quantity, lab, ext.outcome_label)},
                               {"id": "alternative", "label": describe_quantity(ALT_QUANTITY[s.quantity], lab, ext.outcome_label)}],
                              "alternative", target=s.id, quote=s.quote, origin="compiler"))
    main, others = _periods(ext)
    for per in others:
        dims.append(Dimension(f"period:{per}", "period",
                              f"Some figures refer to '{per}' while the main period is '{main}'. Can they be combined?",
                              [{"id": "exclude", "label": f"No: leave out the '{per}' figures"},
                               {"id": "include", "label": "Yes: same population, comparable measurement"}], "exclude", target=per))
    return dims[:MAX_DIMENSIONS]


def _children(ext: Extraction) -> dict[str, list[str]]:
    ch: dict[str, list[str]] = {}
    for g in ext.groups:
        if g.parent:
            ch.setdefault(g.parent, []).append(g.id)
    return ch


def _periods(ext: Extraction) -> tuple[Optional[str], list[str]]:
    cnt = Counter((s.period or "").strip() for s in ext.statements if (s.period or "").strip())
    if len(cnt) <= 1:
        return (next(iter(cnt)) if cnt else None), []
    main = cnt.most_common(1)[0][0]
    return main, sorted(p for p in cnt if p != main)


# ---------------------------------------------------------------------------------------------
# Compilation
# ---------------------------------------------------------------------------------------------
def _validate_groups(ext: Extraction) -> list[str]:
    errs = []
    ids = [g.id for g in ext.groups]
    if len(set(ids)) != len(ids):
        errs.append("Two groups share the same id.")
    known = set(ids)
    for g in ext.groups:
        if g.parent and g.parent not in known:
            errs.append(f"Group '{g.id}' names an unknown parent '{g.parent}'.")
        if g.parent == g.id:
            errs.append(f"Group '{g.id}' cannot be its own parent.")
    parent = {g.id: g.parent for g in ext.groups}
    for g in ids:   # cycles
        seen, cur = set(), g
        while cur:
            if cur in seen:
                errs.append(f"Group hierarchy has a cycle through '{g}'.")
                break
            seen.add(cur)
            cur = parent.get(cur)
    for p in ext.partitions:
        if p.parent not in known:
            errs.append(f"A partition names an unknown group '{p.parent}'.")
    return errs


def compile_extraction(ext: Extraction, doc: Optional[Document] = None, choices: Optional[dict[str, str]] = None,
                       timeout_ms: int = 3000) -> dict:
    """Compile an extraction under the given choices (defaults for the rest)."""
    choices = dict(choices or {})
    dims = dimensions(ext)
    cur = {d.key: choices.get(d.key, d.default) for d in dims}
    for d in dims:
        if cur[d.key] not in {o["id"] for o in d.options}:
            cur[d.key] = d.default
    errors = _validate_groups(ext)
    labels = {g.id: g.label for g in ext.groups}
    outcome = ext.outcome_label or "positive"
    out = {"compiler": COMPILER_VERSION, "choices": cur, "errors": errors, "statements": [], "assumptions": [],
           "spec": None, "conclusions": [], "decision": None, "unresolved_notes": [], "document_id": doc.id if doc else None}
    if errors:
        out["status"] = "invalid"
        return out
    main_period, _ = _periods(ext)
    children = _children(ext)
    parts = {p.parent: p for p in ext.partitions}
    groups: list[mc.MCGroup] = []
    for g in ext.groups:
        groups += [mc.MCGroup(id=g.id, label=g.label), mc.MCGroup(id=obs(g.id), label=f"{g.label} (known outcomes)")]
    relations: list[mc.MCRelation] = [mc.MCRelation(kind="subset", whole=g.id, parts=[obs(g.id)]) for g in ext.groups]
    for parent, kids in children.items():
        if len(kids) == 1:
            relations += [mc.MCRelation(kind="subset", whole=parent, parts=[kids[0]]),
                          mc.MCRelation(kind="subset", whole=obs(parent), parts=[obs(kids[0])])]
            continue
        p = parts.get(parent)
        flags = {}
        for flag in ("exclusive", "exhaustive"):
            key = f"{flag}:{parent}"
            if key in cur:
                flags[flag] = cur[key] == "yes"
                who = "user" if key in choices else "default"
                txt = (f"{labels[parent]}: subgroups {'are' if flags[flag] else 'are not assumed to be'} {flag}"
                       + (" (confirmed by the user)." if who == "user" else " (not stated in the document)."))
                out["assumptions"].append({"key": key, "text": txt, "origin": who})
            else:
                flags[flag] = (getattr(p, flag) == "stated") if p else False
                if p and getattr(p, flag) == "stated":
                    out["assumptions"].append({"key": f"{flag}:{parent}", "origin": "document",
                                               "text": f"{labels[parent]}: subgroups are {flag}, as the document states.", "quote": p.quote})
        src = mc.SourceRef(document_id=out["document_id"], quote=(p.quote if p else None))
        relations += [mc.MCRelation(kind="partition", whole=parent, parts=kids, source=src, **flags),
                      mc.MCRelation(kind="partition", whole=obs(parent), parts=[obs(k) for k in kids], **flags)]
    if "rounding" in cur:
        who = "user" if "rounding" in choices else "default"
        out["assumptions"].append({"key": "rounding", "origin": who,
                                   "text": ("Percentages are treated as rounded to the nearest unit written."
                                            if cur["rounding"] == "nearest" else "Percentages are treated as exact.")})
    claims: list[mc.MCClaim] = []
    conclusions: list[mc.MCClaim] = []
    seen_ids = set()
    for s in ext.statements:
        rec = _compile_statement(s, ext, doc, cur, choices, labels, outcome, main_period, seen_ids)
        out["statements"].append(rec)
        if rec.get("_claim") is not None:
            (conclusions if s.role == "conclusion" else claims).append(rec.pop("_claim"))
        rec.pop("_claim", None)
    for d in dims:
        if d.kind in ("scope", "period") and d.key in choices:
            out["assumptions"].append({"key": d.key, "origin": "user",
                                       "text": next(o["label"] for o in d.options if o["id"] == cur[d.key]) + " (confirmed by the user)."})
        elif d.kind == "period":
            out["assumptions"].append({"key": d.key, "origin": "default", "text": f"Figures for '{d.target}' are left out: the main period is '{main_period}'."})
        elif d.kind == "scope" and d.default == "alternative" and cur.get(d.key) == "alternative":
            out["assumptions"].append({"key": d.key, "origin": "default", "quote": d.quote,
                                       "text": "Read conservatively as describing only the outcomes that are known, because only part of the "
                                               "group's outcomes are known and the statement does not say it covers everyone."})
    for a in ext.ambiguities:
        if a.kind == "other" or (a.kind in ("scope", "denominator") and f"scope:{a.target}" not in cur):
            out["unresolved_notes"].append({"kind": a.kind, "question": a.question, "quote": a.quote})
    decisions = []
    if ext.decision is not None:
        d = ext.decision
        err = None
        if d.group not in labels:
            err = f"The decision refers to an unknown group '{d.group}'."
        else:
            try:
                t = mc.parse_rational(d.threshold)
                if not 0 <= t <= 1:
                    err = "The decision threshold must be a rate between 0% and 100%."
            except mc.MultiClaimError as e:
                err = str(e)
        grounded = None
        if err is None and doc is not None and d.quote:
            ref = ground_quote(doc, d.quote)
            grounded = bool(ref.grounded)
            if not grounded:
                err = "The decision's quote was not found in the document."
            elif not value_in_quote(d.threshold, d.quote):
                err = f"The threshold '{d.threshold}' does not appear in its quote."
        if err:
            out["errors"].append(err)
            out["decision"] = {"status": "rejected", "reason": err}
        else:
            md = mc.MCDecision(id="target", label=d.label or "Decision threshold", group=d.group, op=d.op, threshold=d.threshold)
            decisions.append(md)
            out["decision"] = {"status": "compiled", "group": d.group, "op": d.op, "threshold": d.threshold, "quote": d.quote,
                               "grounded": grounded, "text": f"{outcome} rate in all of {labels[d.group]} {d.op} {d.threshold}"}
    try:
        spec = mc.MCSpec(title=ext.title[:160], synthetic=bool(doc.synthetic) if doc else False, groups=groups, relations=relations,
                         claims=claims, decisions=decisions, timeout_ms=timeout_ms)
        mc.MCSpec(**{**spec.model_dump(), "claims": [c.model_dump() for c in claims + conclusions]})   # validate conclusions too
    except (ValueError, mc.MultiClaimError) as e:
        out["errors"].append(f"Constraint model rejected: {str(e)[:300]}")
        out["status"] = "invalid"
        return out
    out["spec"] = spec
    out["conclusions"] = conclusions
    out["status"] = "compiled" if claims else "insufficient_evidence"
    out["counts"] = {"statements": len(ext.statements), "claims": len(claims), "conclusions": len(conclusions),
                     "rejected": sum(1 for r in out["statements"] if r["status"] == "rejected"),
                     "excluded": sum(1 for r in out["statements"] if r["status"] == "excluded"),
                     "groups": len(ext.groups), "relations": len(relations)}
    return out


def _compile_statement(s: XStatement, ext: Extraction, doc, cur, choices, labels, outcome, main_period, seen_ids) -> dict:
    rec = {"id": s.id, "group": s.group, "quantity": s.quantity, "op": s.op, "value": s.value, "role": s.role, "period": s.period,
           "quote": s.quote, "origin": s.origin, "status": "rejected", "reason": None, "grounded": None, "char_start": None,
           "char_end": None, "kind": {"ai": "reported claim (AI-extracted)", "reference": "reported claim (saved reference extraction)",
                                      "user": "user-entered claim", "dataset": "observed fact (computed from the dataset)"}.get(s.origin, s.origin)}
    if s.id in seen_ids:
        rec["reason"] = "Duplicate statement id."
        return rec
    seen_ids.add(s.id)
    if s.group not in labels:
        rec["reason"] = f"Unknown group '{s.group}'."
        return rec
    if s.origin in ("ai", "reference"):
        if not s.quote:
            rec["reason"] = "No source quote: a document statement must be quoted."
            return rec
        if doc is not None:
            ref = ground_quote(doc, s.quote)
            rec.update(grounded=bool(ref.grounded), char_start=ref.char_start, char_end=ref.char_end)
            if not ref.grounded:
                rec["reason"] = "The quote was not found in the document."
                return rec
        if not value_in_quote(s.value, s.quote):
            rec["reason"] = f"The value '{s.value}' does not appear in its quote."
            return rec
    per = (s.period or "").strip()
    if per and main_period and per != main_period and cur.get(f"period:{per}", "exclude") == "exclude":
        rec.update(status="excluded", reason=f"Reporting period '{per}' differs from the main period '{main_period}'.")
        return rec
    quantity = s.quantity
    if cur.get(f"scope:{s.id}") == "alternative":
        quantity = ALT_QUANTITY[s.quantity]
        rec["interpreted_as"] = quantity
    v = s.value.strip()
    try:
        if quantity in RATE_Q:
            if "%" not in v and "/" not in v and mc.parse_rational(v) > 1:
                raise mc.MultiClaimError(f"'{v}' is not a rate: write it as a percentage or a proportion.")
            x = mc.parse_rational(v)
            if not 0 <= x <= 1:
                raise mc.MultiClaimError("A rate must lie between 0% and 100%.")
        else:
            x = mc.parse_rational(v, allow_percent=False)
            if x.denominator != 1 or x < 0:
                raise mc.MultiClaimError("Sizes and counts must be non-negative whole numbers.")
    except mc.MultiClaimError as e:
        rec["reason"] = str(e)
        return rec
    target = obs(s.group) if quantity.startswith("observed") else s.group
    kind = "size" if quantity in ("population_size", "observed_count") else "count" if quantity.endswith("count") else "rate"
    rounding = "exact"
    if kind == "rate" and s.op == "=" and "/" not in v and cur.get("rounding", "nearest") == "nearest":
        rounding = "nearest"
    label = describe_quantity(quantity, labels[s.group], outcome)
    claim = mc.MCClaim(id=s.id, label=f"{label}: {s.op} {v}"[:200], kind=kind, group=target, op=s.op, value=v, rounding=rounding,
                       hard=s.origin == "dataset",
                       source=mc.SourceRef(document_id=getattr(doc, "id", None), quote=s.quote,
                                           location=(f"characters {rec['char_start']}–{rec['char_end']}" if rec["char_start"] is not None else None)))
    try:
        if kind == "rate":
            band = mc.rate_band(claim)
            rec["constraint"] = f"{label}: {band.describe()}"
        else:
            rec["constraint"] = f"{label} {s.op} {int(x):,}"
    except mc.MultiClaimError as e:
        rec["reason"] = str(e)
        return rec
    rec.update(status="conclusion" if s.role == "conclusion" else "compiled", reason=None, engine_group=target, engine_kind=kind,
               rounding=rounding, _claim=claim)
    return rec


# ---------------------------------------------------------------------------------------------
# Light evaluation: consistency, decision verdict and conclusion tests
# ---------------------------------------------------------------------------------------------
def evaluate(spec: mc.MCSpec, conclusions: list[mc.MCClaim]) -> dict:
    """Is the reported model consistent; what do the decision and each conclusion come to?

    A conclusion is *supported* if every consistent world satisfies it, *contradicted* if none
    does, and *not established* if some do and some do not. Each side's witness world is
    re-checked in plain Python."""
    t0 = time.perf_counter()
    with _Z3_LOCK:
        full = mc.MCSpec(**{**spec.model_dump(), "claims": [c.model_dump() for c in list(spec.claims) + list(conclusions)]})
        ctx = mc._Ctx(full)
        ids = [c.id for c in spec.claims]
        st, _ = ctx.check_subset(ids)
        res = {"status": st, "decisions": {}, "conclusions": {}}
        if st != "sat":
            for c in conclusions:
                res["conclusions"][c.id] = {"verdict": "not_assessable" if st == "unsat" else "unknown",
                                            "reason": "The reported figures are inconsistent, so no world satisfies them." if st == "unsat"
                                            else "The solver could not decide within the time limit."}
            res["execution_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            res["solver_checks"] = ctx.checks
            return res
        for d in spec.decisions:
            r = mc._decide(ctx, d, ids)
            res["decisions"][d.id] = {"verdict": r["verdict"], "condition": r["condition"],
                                      "pass_world": r["pass_world"], "fail_world": r["fail_world"]}
        for c in conclusions:
            cons = mc._claim_cons(ctx.e, c)
            sh, m1 = ctx.check_subset(ids, cons)
            neg = ([ctx.e.n[c.group] >= 1] if c.kind == "rate" else []) + [z3.Not(z3.And(*cons))]
            sf, m2 = ctx.check_subset(ids, neg)
            w1 = mc._world(ctx.e, m1) if m1 is not None else None
            w2 = mc._world(ctx.e, m2) if m2 is not None else None
            v1 = w1 is not None and not mc.check_world(spec, w1) and mc.claim_holds(c, w1)
            v2 = w2 is not None and not mc.check_world(spec, w2) and not mc.claim_holds(c, w2)
            if "unknown" in (sh, sf):
                verdict = "unknown"
            elif sh == "sat" and sf == "sat":
                verdict = "not_established"
            elif sh == "sat":
                verdict = "supported"
            elif sf == "sat":
                verdict = "contradicted"
            else:
                verdict = "undefined"
            res["conclusions"][c.id] = {"verdict": verdict, "holds_world": w1, "fails_world": w2,
                                        "holds_verified": v1 if w1 is not None else None, "fails_verified": v2 if w2 is not None else None,
                                        "claim": c.label}
        res["solver_checks"] = ctx.checks
    res["execution_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return res


def signature(ev: dict) -> tuple:
    return (ev["status"], tuple(sorted((k, v["verdict"]) for k, v in ev["decisions"].items())),
            tuple(sorted((k, v["verdict"]) for k, v in ev["conclusions"].items())))


def _sig_text(sig: tuple) -> str:
    st = {"sat": "consistent", "unsat": "inconsistent", "unknown": "undecided", "timeout": "undecided"}.get(sig[0], sig[0])
    parts = [f"figures {st}"]
    parts += [f"decision {v.replace('_', ' ')}" for _, v in sig[1]]
    parts += [f"conclusion {k}: {v.replace('_', ' ')}" for k, v in sig[2]]
    return "; ".join(parts)


def clarify(ext: Extraction, doc: Optional[Document] = None, choices: Optional[dict[str, str]] = None) -> dict:
    """Compile under the current choices and decide which unresolved choices are material.

    Each unresolved dimension is flipped on its own (others at their current value). It is
    material if the consistency status, decision verdict or a conclusion verdict changes."""
    choices = dict(choices or {})
    t0 = time.perf_counter()
    base = compile_extraction(ext, doc, choices)
    dims = dimensions(ext)
    out = {"compiled": base, "dimensions": [], "material": [], "immaterial": [], "evaluations": 0}
    if base["status"] != "compiled":
        out["dimensions"] = [asdict(d) for d in dims]
        out["base"] = None
        return out
    ev0 = evaluate(base["spec"], base["conclusions"])
    out["evaluations"] += 1
    out["base"] = ev0
    sig0 = signature(ev0)
    for d in dims:
        d.material = None
        if d.key in choices:
            dd = asdict(d)
            dd.update(current=base["choices"][d.key], resolved_by="user")
            out["dimensions"].append(dd)
            continue
        current = base["choices"][d.key]
        changes = []
        for o in d.options:
            if o["id"] == current:
                continue
            alt = compile_extraction(ext, doc, {**base["choices"], d.key: o["id"]})
            if alt["status"] != "compiled":
                changes.append(f"'{o['label']}' leaves too little to analyse")
                continue
            ev = evaluate(alt["spec"], alt["conclusions"])
            out["evaluations"] += 1
            sig = signature(ev)
            if sig != sig0 or ev["status"] not in ("sat", "unsat"):
                changes.append(f"with '{o['label']}': {_sig_text(sig)} (instead of {_sig_text(sig0)})")
        d.material = bool(changes)
        d.effect = changes[0] if changes else "The answer is the same under every option."
        dd = asdict(d)
        dd.update(current=current, resolved_by=None)
        out["dimensions"].append(dd)
        (out["material"] if d.material else out["immaterial"]).append(d.key)
    out["execution_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return out


def conditional_scenarios(material: list[dict]) -> list[dict[str, str]]:
    """All combinations of the material choices' options (bounded), for a conditional investigation."""
    if not material:
        return [{}]
    combos = list(itertools.product(*[[(d["key"], o["id"]) for o in d["options"]] for d in material]))
    if len(combos) > MAX_CONDITIONAL_SCENARIOS:
        raise CompileError(f"{len(combos)} combinations of unanswered questions; answer some of them first "
                           f"(at most {MAX_CONDITIONAL_SCENARIOS} conditional scenarios).")
    return [dict(c) for c in combos]


# ---------------------------------------------------------------------------------------------
# Population model for the single-population engines, and the hypothetical repaired model
# ---------------------------------------------------------------------------------------------
@dataclass
class PopGroup:
    id: str
    label: str
    N: int
    n_obs: int
    y_obs: int

    @property
    def m(self) -> int:
        return self.N - self.n_obs


@dataclass
class PopulationModel:
    status: str                      # determined | undetermined | not_applicable
    population: Optional[str] = None
    label: Optional[str] = None
    N: Optional[int] = None
    n_obs: Optional[int] = None
    y: Optional[int] = None
    groups: list[PopGroup] = field(default_factory=list)
    reason: Optional[str] = None
    op: Optional[str] = None
    threshold: Optional[str] = None

    @property
    def m(self) -> int:
        return (self.N or 0) - (self.n_obs or 0)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["m"] = self.m if self.status == "determined" else None
        for g, gg in zip(d["groups"], self.groups):
            g["m"] = gg.m
        return d


def _fixed(r: dict) -> Optional[int]:
    return r["min"] if r.get("min") is not None and r.get("min") == r.get("max") else None


def population_model(ext: Extraction, spec: mc.MCSpec, mc_result: dict) -> PopulationModel:
    """Exact counts for the decision population, read from the multi-claim ranges.

    The single-population engines (bounds, adversarial, sensitivity, decision, collection) need
    exact sizes, known-outcome counts and observed positives. They are used only when the
    consistent model fixes them; otherwise the reason is reported."""
    if mc_result.get("status") != "sat":
        return PopulationModel("not_applicable", reason="The constraint model is not consistent.")
    if not spec.decisions:
        return PopulationModel("not_applicable", reason="The report states no decision threshold.")
    d = spec.decisions[0]
    P = d.group
    labels = {g.id: g.label for g in ext.groups}
    R = mc_result["groups"]

    def counts(g: str) -> tuple[Optional[int], Optional[int], Optional[int]]:
        return _fixed(R[g]["n"]), _fixed(R[obs(g)]["n"]), _fixed(R[obs(g)]["p"])

    N, n_o, y_o = counts(P)
    base = PopulationModel("undetermined", population=P, label=labels[P], op=d.op, threshold=d.threshold)
    missing = [w for w, v in (("population size", N), ("number of known outcomes", n_o), ("observed positives", y_o)) if v is None]
    if missing:
        base.reason = (f"The figures do not fix the {', '.join(missing)} for {labels[P]}"
                       f" (ranges: size {R[P]['n'].get('min')}–{R[P]['n'].get('max')}, known outcomes {R[obs(P)]['n'].get('min')}–{R[obs(P)]['n'].get('max')},"
                       f" observed positives {R[obs(P)]['p'].get('min')}–{R[obs(P)]['p'].get('max')}).")
        return base
    groups = [PopGroup(P, labels[P], N, n_o, y_o)]
    kids = _children(ext).get(P, [])
    part = next((r for r in spec.relations if r.kind == "partition" and r.whole == P), None)
    if kids and part is not None and part.exclusive and part.exhaustive:
        sub = []
        for k in kids:
            kn, ko, ky = counts(k)
            if None in (kn, ko, ky):
                sub = []
                break
            sub.append(PopGroup(k, labels[k], kn, ko, ky))
        if sub and sum(g.N for g in sub) == N and sum(g.n_obs for g in sub) == n_o and sum(g.y_obs for g in sub) == y_o:
            groups = sub
    return PopulationModel("determined", population=P, label=labels[P], N=N, n_obs=n_o, y=y_o, groups=groups, op=d.op, threshold=d.threshold)


def repaired_spec(spec: mc.MCSpec, mc_result: dict, option: dict) -> tuple[mc.MCSpec, list[str]]:
    """A separately labelled, hypothetical corrected model. Never used unless the user confirms.

    option = {"type": "minimum_correction", "index": i} applies the engine's i-th verified repair;
    option = {"type": "set_aside", "claim_id": c} removes one claim from the conflict."""
    claims = [c.model_copy() for c in spec.claims]
    changes = []
    if option.get("type") == "set_aside":
        cid = option.get("claim_id")
        conflict = set((mc_result.get("conflict") or {}).get("claims") or [])
        if cid not in conflict:
            raise CompileError("Only a claim in the conflicting set can be set aside.")
        claims = [c for c in claims if c.id != cid]
        changes.append(f"Set aside claim {cid}.")
    elif option.get("type") == "minimum_correction":
        reps = (mc_result.get("repair") or {}).get("repairs") or []
        i = int(option.get("index", 0))
        if not 0 <= i < len(reps) or not reps[i].get("verified"):
            raise CompileError("No verified minimum correction with that index.")
        by = {c.id: c for c in claims}
        for ch in reps[i]["changes"]:
            c = by.get(ch["claim_id"])
            if c is None:
                continue
            if ch.get("removed"):
                claims = [x for x in claims if x.id != c.id]
                changes.append(f"Removed claim {c.id}.")
                continue
            newv = ch.get("repaired_exact") or ch.get("repaired_value")
            if newv is None:
                continue
            nv = str(newv)
            if c.kind == "rate" and "/" not in nv and "%" not in nv:
                nv = str(Fraction(nv))
            by[c.id] = c.model_copy(update={"value": nv, "rounding": "exact", "op": c.op})
            changes.append(f"Claim {c.id}: {c.value} → {nv} (exact).")
        claims = [by.get(c.id, c) for c in claims]
    else:
        raise CompileError("Unknown repair option.")
    new = mc.MCSpec(**{**spec.model_dump(), "title": (spec.title + " — HYPOTHETICAL corrected model")[:160],
                       "claims": [c.model_dump() for c in claims]})
    return new, changes
