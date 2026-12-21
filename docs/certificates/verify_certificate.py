#!/usr/bin/env python3
"""MissingWorld AI proof-certificate verifier.

    python verify_certificate.py certificate.json [--json] [--trusted-key BASE64_PUBLIC_KEY]

Standard library only. It does not import MissingWorld, Z3 or any solver unless you
pass --reproduce and z3-solver is installed. Every number is checked with exact
rational arithmetic, using this file's own implementation of the model's semantics.

Exit codes
  0  every result the certificate claims was verified at the level reported
  1  a check failed: the certificate was altered or a claimed result is wrong
  2  the file is not a readable certificate of a supported schema
  3  nothing failed, but at least one claimed result could not be checked
     independently (for example the optimality of a solver search); see the report

Verification levels used in the report
  verified_arithmetic          recomputed exactly from the stated inputs
  verified_feasibility         a supplied world was checked against every constraint
  independently_checked_proof  a supplied proof object (Farkas multipliers, or a
                               witness that meets a proven lower bound) was checked
  exhaustively_checked         every possibility was enumerated by this verifier
  reproduced_solver_result     re-solved with Z3 by this verifier (--reproduce)
  not_independently_checked    the result is reported by the engine's solver only
  failed                       the check did not pass

The integrity digest is SHA-256 over the canonical JSON of the certificate without
its "integrity" field. A hash is an integrity mechanism, not a digital signature:
it shows whether the content changed, not who produced it. Anyone can recompute it,
which is why the mathematical checks do not rely on it. A feasible witness alone
does not establish optimality or unsatisfiability.

Authenticity. A certificate may also carry an Ed25519 signature over its digest. This
file verifies it with its own standard-library implementation of RFC 8032 and compares
the signing key with the official MissingWorld key listed below (or a key you pass with
--trusted-key). A valid signature from a listed key shows the certificate was issued by
that deployment and not changed since. An invalid signature fails verification. An
unsigned certificate, or one signed by an unlisted key, is reported as "authenticity not
established"; its mathematics is still checked in full.
"""
from __future__ import annotations

import base64
import hashlib
import itertools
import json
import math
import re
import sys
from fractions import Fraction

SCHEMA = "missingworld.certificate/1"
VERIFIER_VERSION = "1.1.0"
OK_LEVELS = {"verified_arithmetic", "verified_feasibility", "independently_checked_proof",
             "exhaustively_checked", "reproduced_solver_result", "verified_signature"}
# Public keys of official MissingWorld deployments: key id (first 16 hex of SHA-256 of the raw key) -> base64 raw key.
OFFICIAL_KEYS = {"a583bf29c27deb21": "uDqOzqftYBiq5GxFDkVm/MJPFZYqf6B6hgDIwJT8RvA="}
SIGNATURE_CONTEXT = b"missingworld-certificate-v1\n"
ENUM_LIMIT = 300_000


class Malformed(Exception):
    pass


# ---------------------------------------------------------------------------
# Canonical form and digest
# ---------------------------------------------------------------------------
def canonical_bytes(cert: dict) -> bytes:
    body = {k: v for k, v in cert.items() if k != "integrity"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(cert: dict) -> str:
    return hashlib.sha256(canonical_bytes(cert)).hexdigest()


# ---------------------------------------------------------------------------
# Ed25519 signature verification (RFC 8032, section 6 reference algorithm). Only public
# data is processed here, so the lack of constant-time arithmetic does not matter.
# ---------------------------------------------------------------------------
_P = 2 ** 255 - 19
_D = -121665 * pow(121666, _P - 2, _P) % _P
_L = 2 ** 252 + 27742317777372353535851937790883648493
_SQRT_M1 = pow(2, (_P - 1) // 4, _P)


def _padd(a, b):
    A = (a[1] - a[0]) * (b[1] - b[0]) % _P
    B = (a[1] + a[0]) * (b[1] + b[0]) % _P
    C = 2 * a[3] * b[3] * _D % _P
    D = 2 * a[2] * b[2] % _P
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F, G * H, F * G, E * H)


def _pmul(s, pt):
    q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            q = _padd(q, pt)
        pt = _padd(pt, pt)
        s >>= 1
    return q


def _peq(a, b):
    return (a[0] * b[2] - b[0] * a[2]) % _P == 0 and (a[1] * b[2] - b[1] * a[2]) % _P == 0


def _recover_x(y, sign):
    if y >= _P:
        return None
    x2 = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P)
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P:
        x = x * _SQRT_M1 % _P
    if (x * x - x2) % _P:
        return None
    if (x & 1) != sign:
        x = _P - x
    return x


def _decompress(b: bytes):
    if len(b) != 32:
        return None
    y = int.from_bytes(b, "little")
    sign, y = y >> 255, y & ((1 << 255) - 1)
    x = _recover_x(y, sign)
    return None if x is None else (x, y, 1, x * y % _P)


_GY = 4 * pow(5, _P - 2, _P) % _P
_GX = _recover_x(_GY, 0)
_G = (_GX, _GY, 1, _GX * _GY % _P)


def ed25519_verify(public: bytes, msg: bytes, sig: bytes) -> bool:
    if len(public) != 32 or len(sig) != 64:
        return False
    A, R = _decompress(public), _decompress(sig[:32])
    if A is None or R is None:
        return False
    s = int.from_bytes(sig[32:], "little")
    if s >= _L:
        return False
    h = int.from_bytes(hashlib.sha512(sig[:32] + public + msg).digest(), "little") % _L
    return _peq(_pmul(s, _G), _padd(R, _pmul(h, A)))


def key_id(public: bytes) -> str:
    return hashlib.sha256(public).hexdigest()[:16]


def check_signature(cert: dict, rep: "Report", digest_hex: str, trusted: dict) -> dict:
    sig = (cert.get("integrity") or {}).get("signature")
    if sig is None:
        return {"status": "unsigned", "detail": "No signature: the mathematics is checked, but who issued the certificate is not established."}
    try:
        if sig.get("algorithm") != "ed25519":
            raise ValueError("unsupported signature algorithm")
        pub, val = base64.b64decode(sig["public_key"], validate=True), base64.b64decode(sig["value"], validate=True)
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        rep.add("Ed25519 signature", "failed", f"unreadable signature block: {e}")
        return {"status": "invalid_signature", "detail": "The signature block is malformed."}
    kid = key_id(pub)
    if sig.get("key_id") not in (None, kid):
        rep.add("Ed25519 signature", "failed", "the stated key id does not match the public key")
        return {"status": "invalid_signature", "key_id": kid, "detail": "Key id mismatch."}
    if not ed25519_verify(pub, SIGNATURE_CONTEXT + digest_hex.encode(), val):
        rep.add("Ed25519 signature", "failed", "the signature does not match the certificate content: it was altered after signing")
        return {"status": "invalid_signature", "key_id": kid, "detail": "The signature does not match the content."}
    if trusted.get(kid) == sig["public_key"]:
        rep.add("Ed25519 signature", "verified_signature", f"signed by the official MissingWorld key {kid} (RFC 8032, checked by this file)")
        return {"status": "official", "key_id": kid, "detail": "Issued by an official MissingWorld deployment and unchanged since."}
    return {"status": "signed_unknown_key", "key_id": kid,
            "detail": f"Valid signature, but key {kid} is not a listed MissingWorld key: authenticity not established."}


def Q(s) -> Fraction:
    """Exact rational from an int or a string such as '17/20', '0.85' or '85%'."""
    if isinstance(s, bool):
        raise Malformed(f"not a number: {s!r}")
    if isinstance(s, int):
        return Fraction(s)
    if not isinstance(s, str):
        raise Malformed(f"numbers must be integers or strings, got {s!r}")
    t = s.strip().replace(",", "")
    pct = t.endswith("%")
    t = t.rstrip("%").strip()
    if not re.fullmatch(r"[+-]?(\d+(\.\d+)?|\.\d+|\d+/\d+)", t):
        raise Malformed(f"not a number: {s!r}")
    v = Fraction(t)
    return v / 100 if pct else v


def I(v) -> int:
    if isinstance(v, bool) or not isinstance(v, int):
        raise Malformed(f"expected an integer, got {v!r}")
    return v


class Report:
    def __init__(self):
        self.checks: list[dict] = []

    def add(self, name: str, level: str, detail: str = ""):
        self.checks.append({"check": name, "level": level, "detail": detail})

    def ok(self, cond: bool, name: str, level: str, detail_ok: str = "", detail_bad: str = ""):
        self.add(name, level if cond else "failed", detail_ok if cond else (detail_bad or detail_ok))
        return cond

    @property
    def failed(self):
        return any(c["level"] == "failed" for c in self.checks)

    @property
    def unverified(self):
        return any(c["level"] == "not_independently_checked" for c in self.checks)


# ---------------------------------------------------------------------------
# Linear rows: sum(coef * var) + const  (sense)  0, sense in {"<=", "<", "="}
# ---------------------------------------------------------------------------
def row(rid, coeffs, const, sense):
    return {"id": rid, "a": {k: Fraction(v) for k, v in coeffs.items() if v != 0}, "c": Fraction(const), "s": sense}


def row_holds(r, x: dict) -> bool:
    v = sum(c * x[k] for k, c in r["a"].items()) + r["c"]
    return v <= 0 if r["s"] == "<=" else v < 0 if r["s"] == "<" else v == 0


def check_farkas(rows: list[dict], mult: dict) -> tuple[bool, str]:
    """Rows a.x + c (<=, <, =) 0 are jointly infeasible over the reals if multipliers
    lambda (>= 0 except on equalities) give sum(lambda a) = 0 and either
    sum(lambda c) > 0, or sum(lambda c) = 0 with lambda > 0 on a strict row."""
    by = {r["id"]: r for r in rows}
    lam = {}
    for k, v in mult.items():
        if k not in by:
            return False, f"multiplier for unknown row '{k}'"
        lam[k] = Q(v)
        if by[k]["s"] != "=" and lam[k] < 0:
            return False, f"negative multiplier on inequality row '{k}'"
    tot: dict[str, Fraction] = {}
    C = Fraction(0)
    strict = False
    for k, l in lam.items():
        if l == 0:
            continue
        r = by[k]
        for var, c in r["a"].items():
            tot[var] = tot.get(var, Fraction(0)) + l * c
        C += l * r["c"]
        strict = strict or (r["s"] == "<" and l > 0)
    nz = {k: v for k, v in tot.items() if v != 0}
    if nz:
        return False, f"combination leaves variables {sorted(nz)[:4]}"
    if C > 0:
        return True, f"weighted sum of {len([l for l in lam.values() if l])} constraints gives 0 <= -{C}: impossible"
    if C == 0 and strict:
        return True, "weighted sum gives 0 < 0: impossible"
    return False, f"combination gives 0 <= {-C}, which is not a contradiction"


# ---------------------------------------------------------------------------
# Multi-claim semantics (independent implementation)
# ---------------------------------------------------------------------------
def _resolution(value: str) -> Fraction:
    t = value.strip().replace(",", "")
    pct = t.endswith("%")
    t = t.rstrip("%").strip()
    if "/" in t:
        return Fraction(0)
    dec = len(t.split(".")[1]) if "." in t else 0
    u = Fraction(1, 10**dec)
    return u / 100 if pct else u


def band(c: dict):
    """(lo, lo_strict, hi, hi_strict) for a rate claim; None = unbounded."""
    v = Q(c["value"])
    op, rnd = c.get("op", "="), c.get("rounding", "exact")
    if op == "=":
        if rnd == "exact":
            return v, False, v, False
        h = Q(c["resolution"]) if c.get("resolution") else _resolution(c["value"])
        if rnd == "nearest":
            return max(Fraction(0), v - h / 2), False, min(Fraction(1), v + h / 2), False
        return v, False, min(Fraction(1), v + h), v + h <= 1
    return {">=": (v, False, None, False), ">": (v, True, None, False),
            "<=": (None, False, v, False), "<": (None, False, v, True)}[op]


def _qty(g: str, measure: str) -> dict:
    return {f"p:{g}": 1} if measure == "positive" else {f"n:{g}": 1, f"p:{g}": -1}


def _add(*ds, scale=None):
    out: dict = {}
    for i, d in enumerate(ds):
        s = 1 if scale is None else scale[i]
        for k, v in d.items():
            out[k] = out.get(k, 0) + s * v
    return out


def base_rows(spec: dict) -> list[dict]:
    rows = []
    M = spec.get("max_group_size")
    for g in spec["groups"]:
        i = g["id"]
        rows += [row(f"{i}:size>=0", {f"n:{i}": -1}, 0, "<="), row(f"{i}:pos>=0", {f"p:{i}": -1}, 0, "<="),
                 row(f"{i}:pos<=size", {f"p:{i}": 1, f"n:{i}": -1}, 0, "<=")]
        if M is not None:
            rows.append(row(f"{i}:size<=max", {f"n:{i}": 1}, -I(M), "<="))

    def sub(c, par, tag):
        return [row(f"{tag}:{c}⊆{par}:n", {f"n:{c}": 1, f"n:{par}": -1}, 0, "<="),
                row(f"{tag}:{c}⊆{par}:p", {f"p:{c}": 1, f"p:{par}": -1}, 0, "<="),
                row(f"{tag}:{c}⊆{par}:neg", _add(_qty(c, "negative"), _qty(par, "negative"), scale=[1, -1]), 0, "<=")]

    for j, r in enumerate(spec.get("relations", [])):
        tag = f"rel{j}"
        if r["kind"] == "subset":
            rows += sub(r["parts"][0], r["whole"], tag)
        elif r["kind"] == "partition":
            for x in r["parts"]:
                rows += sub(x, r["whole"], tag)
            for key, f in (("n", lambda g: {f"n:{g}": 1}), ("p", lambda g: {f"p:{g}": 1}), ("neg", lambda g: _qty(g, "negative"))):
                expr = _add(*[f(x) for x in r["parts"]], f(r["whole"]), scale=[1] * len(r["parts"]) + [-1])
                ex, eh = r.get("exclusive", False), r.get("exhaustive", False)
                if ex and eh:
                    rows.append(row(f"{tag}:sum:{key}", expr, 0, "="))
                elif ex:
                    rows.append(row(f"{tag}:sum<=:{key}", expr, 0, "<="))
                elif eh:
                    rows.append(row(f"{tag}:sum>=:{key}", {k: -v for k, v in expr.items()}, 0, "<="))
        elif r["kind"] == "union":
            a, b, i, u = r["parts"][0], r["parts"][1], r["intersection"], r["whole"]
            rows += sub(i, a, tag) + sub(i, b, tag) + sub(a, u, tag) + sub(b, u, tag)
            for key in ("n", "p"):
                rows.append(row(f"{tag}:union:{key}", {f"{key}:{u}": 1, f"{key}:{a}": -1, f"{key}:{b}": -1, f"{key}:{i}": 1}, 0, "="))
        else:
            raise Malformed(f"unknown relation kind {r['kind']!r}")
    return rows


def claim_rows(c: dict):
    """Linear rows of a claim, or None for a comparison (not linear)."""
    k, cid = c["kind"], c["id"]
    if k in ("size", "count"):
        v = Q(c["value"])
        if v.denominator != 1 or v < 0:
            raise Malformed(f"claim {cid}: sizes and counts are non-negative whole numbers")
        x = {f"n:{c['group']}": 1} if k == "size" else _qty(c["group"], c.get("measure", "positive"))
        neg = {kk: -vv for kk, vv in x.items()}
        op = c.get("op", "=")
        return {"=": [row(f"{cid}", x, -v, "=")], "<=": [row(cid, x, -v, "<=")], ">=": [row(cid, neg, v, "<=")],
                "<": [row(cid, x, -v, "<")], ">": [row(cid, neg, v, "<")]}[op]
    if k == "rate":
        g = c["group"]
        q = _qty(g, c.get("measure", "positive"))
        lo, ls, hi, hs = band(c)
        out = [row(f"{cid}:size>=1", {f"n:{g}": -1}, 1, "<=")]
        if lo is not None:   # lo*n - q (<= or <) 0
            out.append(row(f"{cid}:lower", _add({f"n:{g}": 1}, q, scale=[lo, -1]), 0, "<" if ls else "<="))
        if hi is not None:   # q - hi*n (<= or <) 0
            out.append(row(f"{cid}:upper", _add(q, {f"n:{g}": 1}, scale=[1, -hi]), 0, "<" if hs else "<="))
        return out
    if k == "compare":
        return None
    raise Malformed(f"unknown claim kind {k!r}")


def compare_holds(c: dict, w: dict) -> bool:
    def q(g):
        return w[f"p:{g}"] if c.get("measure", "positive") == "positive" else w[f"n:{g}"] - w[f"p:{g}"]
    na, nb = w[f"n:{c['group']}"], w[f"n:{c['other_group']}"]
    if na < 1 or nb < 1:
        return False
    a, b = Fraction(q(c["group"]), na), Fraction(q(c["other_group"]), nb)
    return {"<=": a <= b, ">=": a >= b, "<": a < b, ">": a > b}[c["op"]]


def decision_rows(d: dict, holds: bool) -> list[dict]:
    g, t = d["group"], Q(d["threshold"])
    q = _qty(g, d.get("measure", "positive"))
    e = _add(q, {f"n:{g}": 1}, scale=[1, -t])        # q - t n
    op = d["op"]
    # holds:  >=  -> -(q - tn) <= 0 ;  >  -> -(q - tn) < 0 ;  <= -> (q - tn) <= 0 ; < -> (q - tn) < 0
    # fails:  >=  -> (q - tn) < 0  ;  >  -> (q - tn) <= 0 ;  <= -> -(q - tn) < 0 ; < -> -(q - tn) <= 0
    neg = {k: -v for k, v in e.items()}
    table = {(">=", True): (neg, "<="), (">", True): (neg, "<"), ("<=", True): (e, "<="), ("<", True): (e, "<"),
             (">=", False): (e, "<"), (">", False): (e, "<="), ("<=", False): (neg, "<"), ("<", False): (neg, "<=")}
    a, s = table[(op, holds)]
    return [row(f"{d['id']}:size>=1", {f"n:{g}": -1}, 1, "<="), row(f"{d['id']}:{'holds' if holds else 'fails'}", a, 0, s)]


def world_vars(spec: dict, world: dict) -> dict:
    x = {}
    for g in spec["groups"]:
        w = world.get(g["id"])
        if not isinstance(w, dict):
            raise Malformed(f"world has no assignment for group {g['id']}")
        x[f"n:{g['id']}"], x[f"p:{g['id']}"] = I(w["n"]), I(w["p"])
    return x


def world_satisfies(spec: dict, world: dict, claim_ids, extra_rows=()) -> list[str]:
    x = world_vars(spec, world)
    bad = [r["id"] for r in base_rows(spec) if not row_holds(r, x)]
    by = {c["id"]: c for c in spec["claims"]}
    for cid in claim_ids:
        c = by[cid]
        rs = claim_rows(c)
        if rs is None:
            if not compare_holds(c, x):
                bad.append(cid)
        else:
            bad += [r["id"] for r in rs if not row_holds(r, x)]
    bad += [r["id"] for r in extra_rows if not row_holds(r, x)]
    return bad


def _system(spec, claim_ids, extra=()):
    by = {c["id"]: c for c in spec["claims"]}
    rows, nonlinear = list(base_rows(spec)), []
    for cid in claim_ids:
        if cid not in by:
            raise Malformed(f"unknown claim id {cid!r}")
        rs = claim_rows(by[cid])
        if rs is None:
            nonlinear.append(by[cid])
        else:
            rows += rs
    return rows + list(extra), nonlinear


def _enumerate_infeasible(spec, claim_ids, extra=()) -> bool | None:
    """True if no integer world satisfies the system, by enumeration; None if too large."""
    M = spec.get("max_group_size")
    if M is None:
        return None
    G = [g["id"] for g in spec["groups"]]
    per = (M + 1) * (M + 2) // 2
    if per ** len(G) > ENUM_LIMIT:
        return None
    pairs = [(n, p) for n in range(M + 1) for p in range(n + 1)]
    rows, nl = _system(spec, claim_ids, extra)
    for combo in itertools.product(pairs, repeat=len(G)):
        x = {}
        for g, (n, p) in zip(G, combo):
            x[f"n:{g}"], x[f"p:{g}"] = n, p
        if all(row_holds(r, x) for r in rows) and all(compare_holds(c, x) for c in nl):
            return False
    return True


def _reproduce_infeasible(spec, claim_ids, extra=()) -> bool | None:
    try:
        import z3  # type: ignore
    except ImportError:
        return None
    rows, nl = _system(spec, claim_ids, extra)
    V = {}
    for g in spec["groups"]:
        V[f"n:{g['id']}"], V[f"p:{g['id']}"] = z3.Int(f"n_{g['id']}"), z3.Int(f"p_{g['id']}")
    s = z3.Solver()
    s.set("timeout", 20000)
    for r in rows:
        e = z3.Sum([z3.RealVal(str(c)) * V[k] for k, c in r["a"].items()] + [z3.RealVal(str(r["c"]))])
        s.add(e <= 0 if r["s"] == "<=" else e < 0 if r["s"] == "<" else e == 0)
    for c in nl:
        def q(g):
            return V[f"p:{g}"] if c.get("measure", "positive") == "positive" else V[f"n:{g}"] - V[f"p:{g}"]
        na, nb = V[f"n:{c['group']}"], V[f"n:{c['other_group']}"]
        lhs, rhs = q(c["group"]) * nb, q(c["other_group"]) * na
        s.add(na >= 1, nb >= 1, {"<=": lhs <= rhs, ">=": lhs >= rhs, "<": lhs < rhs, ">": lhs > rhs}[c["op"]])
    r = s.check()
    return True if r == z3.unsat else False if r == z3.sat else None


def check_infeasible(rep: Report, name: str, spec, claim_ids, extra, farkas, reproduce: bool):
    rows, nl = _system(spec, claim_ids, extra)
    if farkas is not None:
        if nl:
            rep.add(name, "failed", "Farkas certificate supplied for a system with non-linear comparisons")
            return
        ok, msg = check_farkas(rows, farkas)
        rep.ok(ok, name, "independently_checked_proof", msg)
        return
    e = _enumerate_infeasible(spec, claim_ids, extra)
    if e is not None:
        rep.ok(e, name, "exhaustively_checked", "no whole-number world up to the declared maximum group size satisfies them",
               "enumeration found a world that satisfies every constraint")
        return
    if reproduce:
        z = _reproduce_infeasible(spec, claim_ids, extra)
        if z is not None:
            rep.ok(z, name, "reproduced_solver_result", "Z3 (run by this verifier) reports unsatisfiable", "Z3 found a satisfying world")
            return
    rep.add(name, "not_independently_checked", "integer infeasibility reported by the engine's solver; no proof object "
            "(the conflict needs whole-number counts). Run with --reproduce and z3-solver installed to re-solve it.")


def _required_slack(c: dict, x: dict):
    k = c["kind"]
    if k in ("size", "count"):
        v = Q(c["value"])
        xv = x[f"n:{c['group']}"] if k == "size" else sum(cc * x[kk] for kk, cc in _qty(c["group"], c.get("measure", "positive")).items())
        op = c.get("op", "=")
        return {"=": abs(xv - v), "<=": max(0, xv - v), ">=": max(0, v - xv), "<": max(0, xv - v + 1), ">": max(0, v - xv + 1)}[op]
    if k == "rate":
        n = x[f"n:{c['group']}"]
        if n < 1:
            return None
        q = sum(cc * x[kk] for kk, cc in _qty(c["group"], c.get("measure", "positive")).items())
        lo, ls, hi, hs = band(c)
        s = 0
        if lo is not None:
            d = lo * n - q
            s = max(s, (math.floor(d) + 1 if d >= 0 else 0) if ls else max(0, math.ceil(d)))
        if hi is not None:
            d = q - hi * n
            s = max(s, (math.floor(d) + 1 if d >= 0 else 0) if hs else max(0, math.ceil(d)))
        return s
    return 0 if compare_holds(c, x) else None


def verify_multiclaim(cert: dict, rep: Report, reproduce: bool):
    spec, res = cert["problem"], cert["result"]
    ids = [c["id"] for c in spec["claims"]]
    st = res["status"]
    if st == "sat":
        bad = world_satisfies(spec, res["witness"], ids)
        rep.ok(not bad, "claims consistent (witness world)", "verified_feasibility",
               "every relation and claim holds exactly in the supplied world", f"violated: {bad[:5]}")
    elif st == "unsat":
        sub = res.get("substantive_conflict")
        if sub and sub.get("farkas") is not None:
            check_infeasible(rep, f"claims {sub['claims']} conflict even with fractional counts", spec, sub["claims"], (), sub["farkas"], reproduce)
        conf = res["conflict"]
        check_infeasible(rep, f"claims {conf['claims']} cannot all hold", spec, conf["claims"], (), conf.get("farkas"), reproduce)
        for cid, w in (conf.get("minimality_witnesses") or {}).items():
            rest = [x for x in conf["claims"] if x != cid]
            bad = world_satisfies(spec, w, rest)
            rep.ok(not bad, f"conflict is inclusion-minimal: without {cid} the rest hold", "verified_feasibility",
                   "witness world satisfies the remaining claims", f"violated: {bad[:5]}")
        if conf.get("inclusion_minimal") and not conf.get("minimality_witnesses"):
            rep.add("conflict is inclusion-minimal", "not_independently_checked", "reported by the engine")
        mc = res.get("minimum_conflict")
        if mc and mc.get("status") in ("minimum", "optimal"):
            rep.add(f"no conflicting set smaller than {mc.get('size')} claims", "not_independently_checked",
                    "minimum-cardinality search reported by the engine's solver")
        rp = res.get("repair")
        if rp and rp.get("repairs"):
            for j, r in enumerate(rp["repairs"]):
                x = world_vars(spec, r["world"])
                changed = {ch["claim_id"]: ch for ch in r["changes"]}
                kept = [c for c in ids if c not in changed]
                bad = world_satisfies(spec, r["world"], kept)
                by = {c["id"]: c for c in spec["claims"]}
                cost = Fraction(0)
                for cid, ch in changed.items():
                    c = by[cid]
                    if c.get("hard"):
                        bad.append(f"{cid} is hard but was changed")
                    if ch["removed"]:
                        if not c.get("removable"):
                            bad.append(f"{cid} removed but not removable")
                        cost += Q(c.get("removal_cost", "1000000"))
                    else:
                        s = _required_slack(c, x)
                        if s is None or s > I(ch["adjustment"]):
                            bad.append(f"{cid} needs adjustment {s}, certificate gives {ch['adjustment']}")
                        cost += Q(c.get("weight", "1")) * I(ch["adjustment"])
                rep.ok(not bad, f"repair {j + 1} restores consistency", "verified_feasibility",
                       "repaired world satisfies all kept claims; each changed claim is within its stated adjustment", f"{bad[:5]}")
                rep.ok(cost == Q(rp["objective"]), f"repair {j + 1} cost = {rp['objective']}", "verified_arithmetic",
                       "weighted adjustments add up to the stated objective", f"recomputed cost {cost}")
            if rp.get("status") == "optimal":
                rep.add("repair cost is the minimum", "not_independently_checked", "optimality reported by Z3 Optimize")
    else:
        rep.add(f"status {st}", "not_independently_checked", "the solver did not reach a definite answer; nothing is claimed")
    for d in res.get("decisions", []):
        dd = next(x for x in spec["decisions"] if x["id"] == d["id"])
        v = d["verdict"]
        for side, key in ((True, "pass_world"), (False, "fail_world")):
            if d.get(key):
                bad = world_satisfies(spec, d[key], ids, decision_rows(dd, side))
                rep.ok(not bad, f"decision {d['id']}: a consistent world where it {'holds' if side else 'fails'}",
                       "verified_feasibility", "supplied world checked", f"violated: {bad[:5]}")
        if v in ("established", "refuted"):
            side = v == "refuted"        # established: no world fails; refuted: no world holds
            check_infeasible(rep, f"decision {d['id']} {v}: no consistent world where it {'holds' if side else 'fails'}",
                             spec, ids, decision_rows(dd, side), d.get("farkas"), reproduce)


# ---------------------------------------------------------------------------
# Adversarial evidence
# ---------------------------------------------------------------------------
def _adv_groups(p):
    out = []
    for g in p["groups"]:
        lo_r, hi_r = Q(g.get("min_rate", "0")), Q(g.get("max_rate", "1"))
        m = I(g["m"])
        e = {"name": g["name"], "m": m, "on": I(g.get("observed_n", 0)), "oy": I(g.get("observed_y", 0)),
             "lo": math.ceil(lo_r * m), "hi": math.floor(hi_r * m), "locked": bool(g.get("locked"))}
        if e["locked"] and p.get("reference") is not None:      # a locked group keeps its reference value
            e["lo"] = e["hi"] = I(p["reference"][g["name"]])
        out.append(e)
    return out


def _cond_parts(p, gs, c):
    """value = (base + sum_{g in G} x_g) / den"""
    if c.get("groups") is None:
        return [g["name"] for g in gs], Fraction(I(p["y"])), I(p["N"])
    sel = [g for g in gs if g["name"] in c["groups"]]
    return [g["name"] for g in sel], Fraction(sum(g["oy"] for g in sel)), sum(g["on"] + g["m"] for g in sel)


def _holds(v, op, t):
    return {">=": v >= t, ">": v > t, "<=": v <= t, "<": v < t}[op]


def _adv_world(p, gs, x, rep, name):
    bad = []
    for g in gs:
        v = x.get(g["name"])
        if not isinstance(v, int) or not g["lo"] <= v <= g["hi"]:
            bad.append(f"{g['name']}={v} outside {g['lo']}..{g['hi']}")
        if g["locked"] and p.get("reference") is not None and v != p["reference"][g["name"]]:
            bad.append(f"{g['name']} is locked")
    rng = p.get("unknown_positive_range")
    if rng and not rng[0] <= sum(x.values()) <= rng[1]:
        bad.append("total unknown positives outside the stated range")
    vals = []
    for c in p["conditions"]:
        G, base, den = _cond_parts(p, gs, c)
        v = (base + sum(x[g] for g in G)) / den
        vals.append(_holds(v, c["op"], Q(c["threshold"])))
    rep.ok(not bad, f"{name} is consistent with the evidence", "verified_feasibility", "every group within its confirmed range", f"{bad[:4]}")
    return all(vals)


def verify_adversarial(cert, rep: Report, reproduce: bool):
    p, res = cert["problem"], cert["result"]
    gs = _adv_groups(p)
    N, y = I(p["N"]), I(p["y"])
    rep.ok(y + sum(g["m"] for g in gs) <= N and all(g["oy"] <= g["on"] for g in gs) and all(g["lo"] <= g["hi"] for g in gs),
           "problem is internally consistent", "verified_arithmetic", "counts and ranges fit inside the population")
    worlds = {}
    for side in ("pass", "fail"):
        s = res.get(side)
        if s and s.get("status") == "sat":
            x = {k: I(v) for k, v in s["world"].items()}
            passes = _adv_world(p, gs, x, rep, f"{side} world")
            rep.ok(passes == (side == "pass"), f"{side} world {'passes' if side == 'pass' else 'fails'} the decision", "verified_arithmetic",
                   "condition values recomputed exactly")
            worlds[side] = x
    rng = p.get("unknown_positive_range")

    def extreme(c, want_max):
        """max or min of sum_{g in G} x_g over the box and the total range (unit coefficients: integral)."""
        G, _, _ = _cond_parts(p, gs, c)
        inG = [g for g in gs if g["name"] in G]
        out = [g for g in gs if g["name"] not in G]
        if want_max:
            v = sum(g["hi"] for g in inG)
            if rng:
                v = min(v, rng[1] - sum(g["lo"] for g in out))
        else:
            v = sum(g["lo"] for g in inG)
            if rng:
                v = max(v, rng[0] - sum(g["hi"] for g in out))
        return v

    v = res.get("verdict")
    if v == "contested":
        rep.ok("pass" in worlds and "fail" in worlds, "decision is contested", "verified_feasibility",
               "a verified passing world and a verified failing world both exist", "missing a verified world for one side")
    elif v in ("always_passes", "always_fails"):
        if v == "always_passes":
            # no world fails: every condition holds even at its least favourable extreme
            ok = True
            for c in p["conditions"]:
                G, base, den = _cond_parts(p, gs, c)
                worst = extreme(c, want_max=c["op"] in ("<=", "<"))
                ok = ok and _holds((base + worst) / den, c["op"], Q(c["threshold"]))
            rep.ok(ok, "no feasible world fails", "verified_arithmetic", "each condition holds at its least favourable extreme",
                   "some condition fails at its extreme")
        else:
            ok = any(not _holds((_cond_parts(p, gs, c)[1] + extreme(c, want_max=c["op"] in (">=", ">"))) / _cond_parts(p, gs, c)[2], c["op"], Q(c["threshold"]))
                     for c in p["conditions"])
            if ok:
                rep.add("no feasible world passes", "verified_arithmetic", "some condition fails even at its most favourable extreme")
            else:
                rep.add("no feasible world passes", "not_independently_checked", "joint infeasibility of several conditions reported by the solver")
    cx = res.get("counterexample")
    if cx and cx.get("status") == "sat" and p.get("objective") == "min_changes" and p.get("reference"):
        ref = {k: I(v) for k, v in p["reference"].items()}
        x = worlds.get(cx["to"])
        if x is None:
            rep.add("minimum counterexample", "failed", "the counterexample world is missing")
        else:
            flips = sum(abs(x[g["name"]] - ref[g["name"]]) for g in gs)
            rep.ok(flips == I(cx["flips"]), f"counterexample changes {cx['flips']} outcomes", "verified_arithmetic",
                   "recounted from the reference and counterexample worlds", f"recounted {flips}")
            # Lower bound: changing one outcome moves any condition's numerator by at most 1.
            need = []
            for c in p["conditions"]:
                G, base, den = _cond_parts(p, gs, c)
                t, op = Q(c["threshold"]), c["op"]
                cur = sum(ref[g] for g in G)
                if cx["to"] == "fail":
                    if op in (">=", ">"):       # fail: base + s < t*den  (>=)  or <= t*den (>)
                        lim = (math.ceil(t * den) - 1 if op == ">=" else math.floor(t * den)) - base
                        need.append(max(0, cur - lim))
                    else:
                        lim = (math.floor(t * den) + 1 if op == "<=" else math.ceil(t * den)) - base
                        need.append(max(0, lim - cur))
                else:
                    if op in (">=", ">"):
                        lim = (math.ceil(t * den) if op == ">=" else math.floor(t * den) + 1) - base
                        need.append(max(0, lim - cur))
                    else:
                        lim = (math.floor(t * den) if op == "<=" else math.ceil(t * den) - 1) - base
                        need.append(max(0, cur - lim))
            lb = min(need) if cx["to"] == "fail" else max(need)
            lb = int(lb)
            if flips == lb:
                rep.add(f"{flips} is the minimum number of changes", "independently_checked_proof",
                        f"each change moves a condition's count by at most one and the nearest boundary is {lb} away; the witness attains it")
            else:
                rep.add(f"{flips} is the minimum number of changes", "not_independently_checked",
                        f"the simple bound gives at least {lb}; optimality beyond that is reported by Z3 Optimize")
    elif cx and cx.get("status") == "sat":
        x = worlds.get(cx["to"])
        if p.get("reference") and cx.get("flips") is not None:
            if x is None:
                rep.add("counterexample world", "failed", "the counterexample world is missing")
            else:
                ref = {k: I(v) for k, v in p["reference"].items()}
                flips = sum(abs(x[g["name"]] - ref[g["name"]]) for g in gs)
                rep.ok(flips == I(cx["flips"]), f"counterexample changes {cx['flips']} outcomes", "verified_arithmetic",
                       "recounted from the reference and counterexample worlds", f"recounted {flips}")
                if cx.get("groups_affected") is not None:
                    aff = sorted(g["name"] for g in gs if x[g["name"]] != ref[g["name"]])
                    rep.ok(aff == sorted(cx["groups_affected"]), "subgroups affected", "verified_arithmetic",
                           f"{', '.join(aff) or 'none'}", f"recounted {aff}")
        rep.add(f"counterexample is optimal for '{p.get('objective')}'", "not_independently_checked", "optimality reported by Z3 Optimize")


# ---------------------------------------------------------------------------
# Decision strategy
# ---------------------------------------------------------------------------
class _Loss:
    def __init__(self, p):
        t, N = Q(p["threshold"]), I(p["N"])
        ok = {">=": lambda T: Fraction(T, N) >= t, ">": lambda T: Fraction(T, N) > t,
              "<=": lambda T: Fraction(T, N) <= t, "<": lambda T: Fraction(T, N) < t}[p["op"]]
        self.ok = [ok(T) for T in range(N + 1)]
        self.p = p
        self.yes = [T for T in range(N + 1) if self.ok[T]]
        self.no = [T for T in range(N + 1) if not self.ok[T]]

    def _d(self, T, pool):
        if not pool:
            return 0
        # nearest element of a sorted list
        import bisect
        i = bisect.bisect_left(pool, T)
        c = [abs(pool[j] - T) for j in (i - 1, i) if 0 <= j < len(pool)]
        return min(c)

    def approve(self, T):
        p = self.p
        return 0 if self.ok[T] else I(p["fixed_false_approve"]) + I(p["per_outcome_false_approve"]) * self._d(T, self.yes)

    def reject(self, T):
        p = self.p
        return 0 if not self.ok[T] else I(p["fixed_false_reject"]) + I(p["per_outcome_false_reject"]) * self._d(T, self.no)


def _dgroups(p):
    out = []
    for g in p["groups"]:
        m = I(g["m"])
        hi = m if g.get("hi") is None else I(g["hi"])
        cap = m if g.get("capacity") is None else min(I(g["capacity"]), m)
        out.append({"name": g["name"], "m": m, "lo": I(g.get("lo", 0)), "hi": hi, "cost": I(g.get("cost", 1)), "cap": cap, "p": g.get("p")})
    return out


def _worst_plan(p, gs, L, k):
    """Exact worst case after observing plan k: dynamic programme over groups that keeps,
    for every reachable sum of lowest totals, the largest reachable sum of highest totals."""
    best = {0: 0}
    for g, kg in zip(gs, k):
        opts = []
        for s in range(kg + 1):
            lo, hi = max(g["lo"], s), min(g["hi"], s + g["m"] - kg)
            if lo <= hi:
                opts.append((lo, hi))
        nxt = {}
        for a, b in best.items():
            for lo, hi in opts:
                if nxt.get(a + lo, -1) < b + hi:
                    nxt[a + lo] = b + hi
        best = nxt
    y = I(p["y"])
    v = 0
    for a, b in best.items():
        Ts = range(y + a, y + b + 1)
        v = max(v, min(max(L.approve(T) for T in Ts), max(L.reject(T) for T in Ts)))
    return v


def _expected_plan(p, gs, L, k):
    acc = {}
    y = I(p["y"])
    for x in itertools.product(*[range(g["m"] + 1) for g in gs]):
        px = Fraction(1)
        for g, xg in zip(gs, x):
            q = Q(g["p"])
            px *= math.comb(g["m"], xg) * q**xg * (1 - q)**(g["m"] - xg)
        if not px:
            continue
        T = y + sum(x)
        for s in itertools.product(*[range(max(0, kg - (g["m"] - xg)), min(kg, xg) + 1) for g, kg, xg in zip(gs, k, x)]):
            ps = px
            for g, kg, xg, sg in zip(gs, k, x, s):
                ps *= Fraction(math.comb(xg, sg) * math.comb(g["m"] - xg, kg - sg), math.comb(g["m"], kg))
            a = acc.setdefault(s, [Fraction(0), Fraction(0)])
            a[0] += ps * L.approve(T)
            a[1] += ps * L.reject(T)
    return sum((min(a, r) for a, r in acc.values()), Fraction(0))


def verify_decision(cert, rep: Report, reproduce: bool):
    p, res = cert["problem"], cert["result"]
    gs = _dgroups(p)
    N, y = I(p["N"]), I(p["y"])
    obj = p.get("objective", "worst_case")
    rep.ok(y + sum(g["m"] for g in gs) <= N and all(0 <= g["lo"] <= g["hi"] <= g["m"] for g in gs),
           "problem is internally consistent", "verified_arithmetic", "counts and ranges fit inside the population")
    L = _Loss(p)
    lo, hi = y + sum(g["lo"] for g in gs), y + sum(g["hi"] for g in gs)
    idn = res["identification"]
    rep.ok((I(idn["T_min"]), I(idn["T_max"])) == (lo, hi), f"true count lies in [{lo}, {hi}]", "verified_arithmetic",
           "recomputed from observed counts and confirmed ranges", f"certificate says [{idn['T_min']}, {idn['T_max']}]")
    total_unknown = sum(g["m"] for g in gs)
    small_exp = obj != "expected" or math.prod(g["m"] + 1 for g in gs) <= 5000
    strat = {s["id"]: s for s in res["strategies"]}
    if obj == "expected":
        if small_exp:
            zero = tuple(0 for _ in gs)
            ea = er = Fraction(0)
            for x in itertools.product(*[range(g["m"] + 1) for g in gs]):
                px = Fraction(1)
                for g, xg in zip(gs, x):
                    q = Q(g["p"])
                    px *= math.comb(g["m"], xg) * q**xg * (1 - q)**(g["m"] - xg)
                ea += px * L.approve(y + sum(x))
                er += px * L.reject(y + sum(x))
            imm = {"approve": ea, "reject": er}
        else:
            imm = None
    else:
        Ts = range(lo, hi + 1)
        imm = {"approve": max(L.approve(T) for T in Ts), "reject": max(L.reject(T) for T in Ts)}
    if imm is None:
        rep.add("immediate expected losses", "not_independently_checked", "too many outcome combinations to enumerate here")
    else:
        for a in ("approve", "reject"):
            got = Q(strat[a]["exact_total"]) if "exact_total" in strat[a] else Fraction(strat[a]["total"]).limit_denominator(10**12)
            close = got == imm[a] or (obj == "expected" and abs(float(got) - float(imm[a])) <= 1e-9 * max(1, abs(float(imm[a]))))
            rep.ok(close, f"{a} now: {obj.replace('_', '-')} loss {strat[a].get('exact_total', strat[a]['total'])}", "verified_arithmetic",
                   "recomputed over every feasible true count", f"recomputed {imm[a]}")
    c = strat.get("collect")
    if c and c.get("plan"):
        k = tuple(I(c["plan"][g["name"]]) for g in gs)
        bad = [g["name"] for g, kg in zip(gs, k) if not 0 <= kg <= g["cap"]]
        spent = sum(g["cost"] * kg for g, kg in zip(gs, k))
        if p.get("budget") is not None and spent > I(p["budget"]):
            bad.append("budget exceeded")
        rep.ok(not bad, "collection plan respects capacities and budget", "verified_arithmetic", f"collection cost {spent}", f"{bad}")
        if obj == "expected" and not small_exp:
            rep.add("collect-then-decide loss", "not_independently_checked", "too many outcome combinations to enumerate here")
        else:
            v = _expected_plan(p, gs, L, k) if obj == "expected" else _worst_plan(p, gs, L, k)
            tot = spent + I(p.get("delay_cost", 0)) + v
            got = Q(c["exact_total"]) if "exact_total" in c else Fraction(c["total"]).limit_denominator(10**12)
            close = got == tot or (obj == "expected" and abs(float(got) - float(tot)) <= 1e-9 * max(1, abs(float(tot))))
            rep.ok(close, f"collect-then-decide total {c.get('exact_total', c['total'])}", "verified_arithmetic",
                   "collection + delay + loss still possible after the worst (or expected) observations, recomputed", f"recomputed {tot}")
    # optimality of the recommendation over every plan
    plans = math.prod(g["cap"] + 1 for g in gs)
    if plans <= 2000 and (obj != "expected" or small_exp) and total_unknown <= 60 and imm is not None:
        best = None
        for k in itertools.product(*[range(g["cap"] + 1) for g in gs]):
            if not any(k):
                continue
            spent = sum(g["cost"] * kg for g, kg in zip(gs, k))
            if p.get("budget") is not None and spent > I(p["budget"]):
                continue
            v = _expected_plan(p, gs, L, k) if obj == "expected" else _worst_plan(p, gs, L, k)
            t = spent + I(p.get("delay_cost", 0)) + v
            best = t if best is None or t < best else best
        opts = dict(imm)
        if best is not None:
            opts["collect"] = best
        order = {"approve": 0, "reject": 1, "collect": 2}
        rec = min(opts, key=lambda a: (opts[a], order[a]))
        rep.ok(rec == res["recommended"], f"'{res['recommended']}' has the lowest {obj.replace('_', '-')} loss", "exhaustively_checked",
               f"all {plans - 1} collection plans enumerated", f"enumeration recommends '{rec}'")
    else:
        rep.add(f"'{res['recommended']}' has the lowest loss over all plans", "not_independently_checked",
                f"{plans:,} possible plans: too many to enumerate here ({res.get('search')} search by the engine)")


# ---------------------------------------------------------------------------
VERIFIERS = {"multiclaim": verify_multiclaim, "adversarial": verify_adversarial, "decision": verify_decision}


def verify(cert: dict, reproduce: bool = False, trusted_keys: dict | None = None) -> dict:
    rep = Report()
    if not isinstance(cert, dict) or cert.get("schema") != SCHEMA:
        raise Malformed(f"not a {SCHEMA} certificate")
    for key in ("kind", "problem", "result", "integrity"):
        if key not in cert:
            raise Malformed(f"missing field '{key}'")
    integ = cert["integrity"]
    if integ.get("algorithm") != "sha256":
        raise Malformed("unsupported digest algorithm")
    d = digest(cert)
    rep.ok(d == integ.get("digest"), "integrity digest (SHA-256 of canonical JSON)", "verified_arithmetic",
           "content unchanged since the digest was computed (integrity, not a signature)",
           "content does not match the digest: the certificate was altered")
    auth = check_signature(cert, rep, d, {**OFFICIAL_KEYS, **(trusted_keys or {})})
    fn = VERIFIERS.get(cert["kind"])
    if fn is None:
        raise Malformed(f"unsupported certificate kind {cert['kind']!r}")
    try:
        fn(cert, rep, reproduce)
    except (KeyError, TypeError, ValueError, ZeroDivisionError, StopIteration) as e:
        rep.add("certificate structure", "failed", f"could not evaluate: {type(e).__name__}: {e}")
    status = "failed" if rep.failed else "unverified_parts" if rep.unverified else "verified"
    return {"verifier": VERIFIER_VERSION, "schema": SCHEMA, "kind": cert["kind"], "status": status,
            "exit_code": 1 if rep.failed else 3 if rep.unverified else 0, "digest": d, "authenticity": auth, "checks": rep.checks}


def main(argv: list[str]) -> int:
    argv = list(argv)
    trusted = {}
    while "--trusted-key" in argv:
        i = argv.index("--trusted-key")
        if i + 1 >= len(argv):
            print("error: --trusted-key needs a base64 public key", file=sys.stderr)
            return 2
        try:
            trusted[key_id(base64.b64decode(argv[i + 1], validate=True))] = argv[i + 1]
        except ValueError:
            print("error: --trusted-key is not valid base64", file=sys.stderr)
            return 2
        del argv[i:i + 2]
    args = [a for a in argv[1:] if not a.startswith("--")]
    as_json, reproduce = "--json" in argv, "--reproduce" in argv
    if len(args) != 1:
        print(__doc__.split("\n\n")[1].strip(), file=sys.stderr)
        return 2
    try:
        with open(args[0], encoding="utf-8") as f:
            cert = json.load(f)
        out = verify(cert, reproduce=reproduce, trusted_keys=trusted)
    except (OSError, json.JSONDecodeError, Malformed) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if as_json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        mark = {"failed": "FAIL", "not_independently_checked": "----"}
        print(f"MissingWorld certificate ({out['kind']}), verifier {VERIFIER_VERSION}")
        print(f"  Authenticity: {out['authenticity']['status']}: {out['authenticity']['detail']}")
        for c in out["checks"]:
            print(f"  [{mark.get(c['level'], ' OK ')}] {c['check']}\n         {c['level']}: {c['detail']}")
        print({"verified": "RESULT: every claimed result verified.",
               "unverified_parts": "RESULT: nothing failed; some results are reported by the solver and not independently checked.",
               "failed": "RESULT: verification FAILED."}[out["status"]])
    return out["exit_code"]


if __name__ == "__main__":
    sys.exit(main(sys.argv))
