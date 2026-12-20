import { useEffect, useMemo, useState } from "react";
import { api, ApiError } from "../lib/api";
import { Badge, Card, Empty, Spinner } from "./ui";

interface LNode { id: string; kind: string; label: string; detail: string; data: Record<string, unknown>; stale: boolean; stale_reason?: string }
interface LEdge { source: string; target: string; relation: string }
interface LGraph { nodes: LNode[]; edges: LEdge[]; current_input_hash: string | null; counts: { nodes: number; edges: number; stale: number }; note: string }
interface Step { id: string; depth: number; via: string }

const COLS: { title: string; kinds: string[] }[] = [
  { title: "Sources", kinds: ["document", "quote", "extraction"] },
  { title: "Data", kinds: ["dataset", "column", "population"] },
  { title: "Claim and assumptions", kinds: ["claim", "assumption", "constraint"] },
  { title: "Calculations", kinds: ["calculation", "verdict"] },
  { title: "Results", kinds: ["counterexample", "recommendation"] },
  { title: "Certificates", kinds: ["certificate"] },
];
const KIND: Record<string, string> = {
  document: "Document", quote: "Quote", extraction: "AI extraction", dataset: "Dataset", column: "Column", population: "Population", claim: "Claim",
  assumption: "Assumption", constraint: "Constraint", calculation: "Calculation", verdict: "Verdict", counterexample: "Counterexample",
  recommendation: "Recommendation", certificate: "Certificate",
};
const REL: Record<string, string> = {
  extracted_from: "extracted from", supported_by: "supported by", depends_on: "depends on", contradicts: "contradicts", derived_from: "derived from",
  assumes: "assumes", invalidated_by: "superseded by", verified_by: "verified by",
};

export default function LineagePanel({ refreshKey }: { refreshKey?: string }) {
  const [g, setG] = useState<LGraph | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  const [trace, setTrace] = useState<{ lineage: Step[]; impact: Step[] } | null>(null);
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("");
  const [showStale, setShowStale] = useState(true);

  useEffect(() => {
    setErr(null);
    api.get<LGraph>("/api/lineage").then(setG).catch((e: ApiError) => setErr(e.message));
  }, [refreshKey]);
  useEffect(() => {
    if (!sel) { setTrace(null); return; }
    api.get<{ lineage: Step[]; impact: Step[] }>(`/api/lineage/${encodeURIComponent(sel)}/trace`).then(setTrace).catch(() => setTrace(null));
  }, [sel, g]);

  const byId = useMemo(() => new Map((g?.nodes ?? []).map((n) => [n.id, n])), [g]);
  const up = useMemo(() => new Set(trace?.lineage.map((x) => x.id)), [trace]);
  const down = useMemo(() => new Set(trace?.impact.map((x) => x.id)), [trace]);
  const visible = (n: LNode) => (showStale || !n.stale) && (!kind || n.kind === kind)
    && (!q || `${n.label} ${n.detail}`.toLowerCase().includes(q.toLowerCase()));

  if (err) return <Card title="Investigation lineage"><Empty title="Could not load the lineage graph">{err}</Empty></Card>;
  if (!g) return <Card title="Investigation lineage"><Spinner label="Loading lineage" /></Card>;
  const node = sel ? byId.get(sel) : undefined;
  const staleDeps = node ? (trace?.impact ?? []).filter((x) => byId.get(x.id)?.stale).length : 0;

  return (
    <Card title="Investigation lineage" id="lineage"
      subtitle="Every step the server recorded in this session: sources, data, assumptions, calculations, results and certificates. Select one to trace what it rests on and what depends on it.">
      {g.nodes.length === 0 ? <Empty title="Nothing recorded yet">Run an analysis, then the adversarial, decision or certificate tools, and their results appear here.</Empty> : (
        <div className="grid gap-4">
          <div className="flex flex-wrap items-end gap-3">
            <label className="grid gap-1 text-sm"><span className="font-medium">Search</span>
              <input className="input w-56" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Label or detail" /></label>
            <label className="grid gap-1 text-sm"><span className="font-medium">Type</span>
              <select className="input w-44" value={kind} onChange={(e) => setKind(e.target.value)}>
                <option value="">All types</option>
                {Object.entries(KIND).filter(([k]) => g.nodes.some((n) => n.kind === k)).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select></label>
            <label className="flex items-center gap-2 text-sm h-9"><input type="checkbox" checked={showStale} onChange={(e) => setShowStale(e.target.checked)} />Show superseded results</label>
            <span className="text-sm text-ink2 ml-auto num">{g.counts.nodes} items · {g.counts.edges} links · {g.counts.stale} superseded</span>
          </div>
          {g.counts.stale > 0 && <p className="text-sm text-warn">{g.counts.stale} recorded result(s) were computed from an earlier version of the investigation. They are shown as superseded, not current.</p>}
          <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-6">
            {COLS.map((c) => {
              const ns = g.nodes.filter((n) => c.kinds.includes(n.kind) && visible(n));
              return (
                <div key={c.title} className="min-w-0">
                  <div className="label mb-1.5">{c.title}</div>
                  <ul className="grid gap-1.5">
                    {ns.length === 0 && <li className="text-xs text-muted">None</li>}
                    {ns.map((n) => {
                      const role = n.id === sel ? "sel" : up.has(n.id) ? "up" : down.has(n.id) ? "down" : null;
                      const ring = role === "sel" ? "border-brand ring-2 ring-brand-soft" : role === "up" ? "border-brand" : role === "down" ? "border-warn" : "border-line";
                      return (
                        <li key={n.id}>
                          <button onClick={() => setSel(n.id === sel ? null : n.id)} aria-pressed={n.id === sel}
                            className={`w-full text-left rounded-md border bg-surface px-2.5 py-1.5 ${ring} ${n.stale ? "opacity-60 border-dashed" : ""}`}>
                            <span className="flex items-center justify-between gap-1">
                              <span className="text-[0.625rem] uppercase tracking-wide text-muted font-semibold">{KIND[n.kind] ?? n.kind}</span>
                              {n.stale ? <Badge tone="warn">superseded</Badge> : role === "up" ? <Badge tone="brand">source</Badge> : role === "down" ? <Badge tone="warn">depends</Badge> : null}
                            </span>
                            <span className="block text-[0.8125rem] font-medium text-ink [overflow-wrap:anywhere]">{n.label}</span>
                            {n.detail && <span className="block text-[0.6875rem] text-ink2 line-clamp-2 [overflow-wrap:anywhere]">{n.detail}</span>}
                          </button>
                        </li>);
                    })}
                  </ul>
                </div>);
            })}
          </div>
          {node && (
            <div className="grid gap-3 rounded-lg border border-line p-3 text-sm md:grid-cols-2" aria-live="polite">
              <div className="md:col-span-2">
                <div className="label">{KIND[node.kind] ?? node.kind}</div>
                <div className="font-semibold">{node.label}</div>
                <p className="text-ink2 [overflow-wrap:anywhere]">{node.detail}</p>
                {node.stale && <p className="text-warn mt-1">{node.stale_reason}</p>}
                {staleDeps > 0 && !node.stale && <p className="text-warn mt-1">{staleDeps} result(s) that depend on this were computed from an earlier version and need re-running.</p>}
              </div>
              <div><div className="label mb-1">Rests on ({trace?.lineage.length ?? 0})</div>
                <ul className="grid gap-0.5">{(trace?.lineage ?? []).map((x) => <li key={x.id}><span className="text-muted">{REL[x.via] ?? x.via}</span>{" "}
                  <button className="text-brand underline" onClick={() => setSel(x.id)}>{byId.get(x.id)?.label ?? x.id}</button></li>)}
                  {trace && trace.lineage.length === 0 && <li className="text-muted">Nothing: this is an original input.</li>}</ul></div>
              <div><div className="label mb-1">Would need re-checking if this changed ({trace?.impact.length ?? 0})</div>
                <ul className="grid gap-0.5">{(trace?.impact ?? []).map((x) => <li key={x.id}>
                  <button className="text-brand underline" onClick={() => setSel(x.id)}>{byId.get(x.id)?.label ?? x.id}</button>
                  {byId.get(x.id)?.stale && <span className="text-warn"> (superseded)</span>}</li>)}
                  {trace && trace.impact.length === 0 && <li className="text-muted">Nothing depends on this.</li>}</ul></div>
            </div>
          )}
          <p className="text-xs text-muted">{g.note}</p>
        </div>
      )}
    </Card>
  );
}
