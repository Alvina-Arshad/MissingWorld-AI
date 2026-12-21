"""Evidence Dependency Graph: lineage, impact analysis and staleness over a session's recorded investigation.

Built only from what the server recorded (the replay timeline) plus the current analysis graph. Nothing is
inferred from text. Edges point from a result to what it depends on (source depends on target), so:
  lineage(x)  = everything x was derived from (follow edges forward)
  impact(x)   = everything that depends on x (follow edges backward)

Staleness. Investigation results (analysis, adversarial, decision, sensitivity, optimizer, repair) carry the
analysis input hash they were computed from. A result whose hash differs from the latest analysis is stale:
it describes an earlier version of the claim, mapping, assumptions or data. Certificates inherit staleness
from the result they certify (matched by problem hash). Stale results are shown as superseded, never as current.
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict, deque
from typing import Any, Optional

RELATIONS = ("extracted_from", "supported_by", "depends_on", "contradicts", "derived_from", "assumes", "invalidated_by", "verified_by",
             "calculated_from", "restricted_by", "verified_by", "contradicted_by")
NODE_KINDS = ("document", "quote", "dataset", "column", "population", "claim", "assumption", "constraint", "calculation",
              "counterexample", "verdict", "recommendation", "certificate", "extraction")
INVESTIGATION_KINDS = {"analysis_run", "adversarial_run", "decision_run", "sensitivity_run", "optimizer_run", "evidence_repair"}


def problem_id(problem: dict) -> str:
    """Same canonical hash as the certificate's investigation_id (app/certificates/issue.py)."""
    return hashlib.sha256(json.dumps(problem, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


class Graph:
    def __init__(self) -> None:
        self.nodes: dict[str, dict] = {}
        self.edges: list[dict] = []

    def node(self, id_: str, kind: str, label: str, detail: str = "", **data: Any) -> str:
        if id_ not in self.nodes:
            self.nodes[id_] = {"id": id_, "kind": kind, "label": label, "detail": detail, "data": data, "stale": False}
        return id_

    def edge(self, s: str, t: str, rel: str) -> None:
        if s in self.nodes and t in self.nodes and s != t and not any(e["source"] == s and e["target"] == t and e["relation"] == rel for e in self.edges):
            self.edges.append({"source": s, "target": t, "relation": rel})

    def out(self) -> dict:
        return {"nodes": list(self.nodes.values()), "edges": self.edges}


def _short(h: Optional[str]) -> str:
    return (h or "")[:10]


def build(events: list[dict]) -> dict:
    g = Graph()
    analyses = [e for e in events if e["kind"] == "analysis_run"]
    current = analyses[-1]["payload"].get("input_hash") if analyses else None
    by_hash: dict[str, str] = {}          # input hash -> analysis node id
    by_problem: dict[str, str] = {}       # problem id -> result node id
    docs: dict[str, str] = {}
    last_extraction: Optional[str] = None

    for e in events:
        k, p, seq = e["kind"], e["payload"], e.get("seq", 0)
        if k == "document_added":
            docs[p.get("id")] = g.node(f"doc:{p.get('id')}", "document", p.get("label") or p.get("filename") or "Document",
                                       f"sha256 {_short(p.get('sha256'))}", sha256=p.get("sha256"), seq=seq)
        elif k == "dataset_added":
            g.node(f"ds:{p.get('id')}", "dataset", p.get("label") or p.get("filename") or "Dataset", f"{p.get('role', '')} · sha256 {_short(p.get('sha256'))}",
                   sha256=p.get("sha256"), role=p.get("role"), seq=seq)
        elif k == "ai_extraction":
            last_extraction = g.node(f"ext:{seq}", "extraction", "AI claim extraction", f"{p.get('provider') or ''} {p.get('model') or ''}".strip(),
                                     model=p.get("model"), provider=p.get("provider"), live_ai=p.get("live_ai"), seq=seq)
            for d in docs.values():
                g.edge(last_extraction, d, "extracted_from")
        elif k == "analysis_run":
            h = p.get("input_hash")
            req = p.get("request") or {}
            claim, mapping, ass = req.get("claim") or {}, req.get("mapping") or {}, req.get("assumptions") or {}
            s = p.get("summary") or {}
            a = g.node(f"calc:analysis:{seq}", "calculation", "Verified analysis", f"inputs {_short(h)}", input_hash=h, seq=seq)
            by_hash[h] = a
            c = g.node(f"claim:{claim.get('id') or seq}:{_short(h)}", "claim", "Claim", claim.get("text") or "", scope=claim.get("scope"),
                       provenance=claim.get("provenance"), status=claim.get("status"), input_hash=h, seq=seq)
            ev = claim.get("evidence") or {}
            if ev.get("quote"):
                q = g.node(f"quote:{seq}", "quote", "Source quote", ev["quote"][:300], input_hash=h, seq=seq)
                g.edge(c, q, "supported_by")
                if ev.get("document_id") in docs:
                    g.edge(q, docs[ev["document_id"]], "extracted_from")
            if claim.get("provenance") == "ai_extracted" and last_extraction:
                g.edge(c, last_extraction, "extracted_from")
            g.edge(a, c, "depends_on")
            for d in p.get("datasets") or []:
                dn = f"ds:{d.get('id')}"
                if dn not in g.nodes:
                    g.node(dn, "dataset", d.get("label") or d.get("id"), f"{d.get('role', '')} · sha256 {_short(d.get('sha256'))}", sha256=d.get("sha256"), role=d.get("role"))
                g.edge(a, dn, "derived_from")
                cols = ({"outcome column": (claim.get("outcome") or {}).get("column"), "record key": mapping.get("observed_key"),
                         "group column": claim.get("group_column")} if d.get("role") == "observed" else {"record key": mapping.get("reference_key")})
                for what, col in cols.items():
                    if col:
                        cn = g.node(f"col:{d.get('id')}:{col}", "column", col, what)
                        g.edge(cn, dn, "derived_from")
                        g.edge(a, cn, "derived_from")
            N = (s.get("bounds") or {}).get("N")
            if N is not None:
                pn = g.node(f"pop:{N}:{_short(h)}", "population", "Population", f"N = {N:,}", input_hash=h, seq=seq)
                g.edge(a, pn, "depends_on")
            lo, hi = ass.get("missing_rate_min"), ass.get("missing_rate_max")
            an = g.node(f"assume:{_short(h)}", "assumption", "Assumed rate among unknown outcomes",
                        "no restriction (worst case)" if lo in (None, 0) and hi in (None, 1) else f"between {lo} and {hi}", input_hash=h, seq=seq)
            g.edge(a, an, "assumes")
            th = claim.get("threshold") or {}
            if th:
                tn = g.node(f"thr:{_short(h)}", "constraint", "Decision threshold", f"{th.get('operator')} {th.get('value')}", input_hash=h, seq=seq)
                g.edge(a, tn, "depends_on")
            v = g.node(f"verdict:{seq}", "verdict", "Verdict", s.get("verdict") or "", input_hash=h, seq=seq)
            g.edge(v, a, "derived_from")
            for prev in analyses:
                if prev is e:
                    break
                ph = prev["payload"].get("input_hash")
                if ph != h and ph in by_hash and by_hash[ph] != a:
                    g.edge(by_hash[ph], a, "invalidated_by")
        elif k in ("adversarial_run", "decision_run", "sensitivity_run", "optimizer_run", "evidence_repair"):
            h = p.get("input_hash")
            kind = {"adversarial_run": "counterexample", "decision_run": "recommendation", "sensitivity_run": "calculation",
                    "optimizer_run": "recommendation", "evidence_repair": "recommendation"}[k]
            label = {"adversarial_run": "Adversarial counterexample", "decision_run": "Decision strategy", "sensitivity_run": "Sensitivity analysis",
                     "optimizer_run": "Evidence collection plan", "evidence_repair": "Evidence repair"}[k]
            detail = {"adversarial_run": lambda: f"{p.get('objective')}: {p.get('verdict')}",
                      "decision_run": lambda: f"recommended: {(p.get('recommended') or {}).get('label') if isinstance(p.get('recommended'), dict) else p.get('recommended')}",
                      "sensitivity_run": lambda: ", ".join(f"{m}: {v}" for m, v in (p.get("models") or {}).items())[:200],
                      "optimizer_run": lambda: f"{p.get('status')} · cost {p.get('cost')}",
                      "evidence_repair": lambda: "corrected statement"}[k]()
            n = g.node(f"{k}:{seq}", kind, label, detail, input_hash=h, problem_id=p.get("problem_id"), seq=seq,
                       standalone=h is None)
            if p.get("problem_id"):
                by_problem[p["problem_id"]] = n
            if h and h in by_hash:
                g.edge(n, by_hash[h], "depends_on")
                vid = next((x for x in g.nodes if x.startswith("verdict:") and g.nodes[x]["data"].get("input_hash") == h), None)
                if vid and k == "adversarial_run":
                    g.edge(n, vid, "contradicts" if p.get("counterexample") else "depends_on")
            for d in p.get("datasets") or []:
                if f"ds:{d.get('id')}" in g.nodes:
                    g.edge(n, f"ds:{d.get('id')}", "derived_from")
        elif k == "multiclaim_run":
            pid = (p.get("spec_sha256") or "")[:16]
            n = g.node(f"mc:{seq}", "constraint", "Multi-claim consistency check", f"{p.get('title') or ''}: {p.get('status')}",
                       problem_id=pid, seq=seq, standalone=True)
            by_problem[pid] = n
        elif k == "certificate_issued":
            n = g.node(f"cert:{p.get('digest', '')[:12]}", "certificate", f"{(p.get('kind') or '').title()} certificate",
                       f"digest {_short(p.get('digest'))}", digest=p.get("digest"), problem_id=p.get("investigation_id"), seq=seq)
            tgt = by_problem.get(p.get("investigation_id"))
            if tgt:
                g.edge(tgt, n, "verified_by")

    # staleness: a result is stale if it was computed from inputs other than the latest analysis
    for n in g.nodes.values():
        h = n["data"].get("input_hash")
        if h and current and h != current:
            n["stale"] = True
            n["stale_reason"] = "Computed from an earlier version of the investigation (different claim, mapping, assumptions or data)."
    for e in g.edges:
        if e["relation"] == "verified_by" and g.nodes[e["source"]]["stale"]:
            c = g.nodes[e["target"]]
            c["stale"] = True
            c["stale_reason"] = "Certifies a result that has since been superseded."
    for n in g.nodes.values():
        if n["kind"] == "certificate" and not any(e["target"] == n["id"] and e["relation"] == "verified_by" for e in g.edges):
            n["data"]["unlinked"] = True     # issued for a custom problem, or the run it certifies was not recorded in this session
    out = g.out()
    out["current_input_hash"] = current
    out["counts"] = {"nodes": len(out["nodes"]), "edges": len(out["edges"]), "stale": sum(n["stale"] for n in out["nodes"])}
    return out


def _adj(graph: dict, reverse: bool) -> dict[str, list[tuple[str, str]]]:
    adj: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for e in graph["edges"]:
        if e["relation"] == "invalidated_by":
            continue          # supersession is not a dependency
        s, t = (e["target"], e["source"]) if reverse else (e["source"], e["target"])
        if e["relation"] == "verified_by":       # a certificate depends on the result it certifies
            s, t = t, s
        adj[s].append((t, e["relation"]))
    return adj


def _walk(graph: dict, start: str, reverse: bool) -> list[dict]:
    if start not in {n["id"] for n in graph["nodes"]}:
        raise KeyError(start)
    adj = _adj(graph, reverse)
    seen, q, out = {start}, deque([(start, 0)]), []
    while q:
        x, d = q.popleft()
        for y, rel in adj.get(x, []):
            if y not in seen:
                seen.add(y)
                out.append({"id": y, "depth": d + 1, "via": rel})
                q.append((y, d + 1))
    return out


def lineage(graph: dict, node_id: str) -> list[dict]:
    """Everything node_id was derived from, nearest first."""
    return _walk(graph, node_id, reverse=False)


def impact(graph: dict, node_id: str) -> list[dict]:
    """Everything that depends on node_id (would need re-checking if it changed), nearest first."""
    return _walk(graph, node_id, reverse=True)
