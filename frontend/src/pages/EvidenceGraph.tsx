import { Background, Controls, Handle, MarkerType, Position, ReactFlow, ReactFlowProvider, useReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { RotateCcw } from "lucide-react";
import { useMemo, useState } from "react";
import { Badge, Card, NeedsAnalysis, PageHeader } from "../components/ui";
import LineagePanel from "../components/LineagePanel";
import type { GraphNode } from "../lib/types";
import { useInv } from "../state/Investigation";

const X = 232;
const POS: Record<string, [number, number]> = {
  document: [0, 0], observed: [0, 150], reference: [0, 300], filters: [0, 440],
  numerator: [X, 150], denominator: [X, 270],
  observed_stat: [2 * X, 150], missing: [2 * X, 290],
  claim: [3 * X, 0], threshold: [3 * X, 140], bounds: [3 * X, 270],
  counterexample: [4 * X, 320], verdict: [5 * X, 150],
};
const STATUS: Record<string, [string, "pos" | "neg" | "warn" | "unk" | "brand" | "hyp" | "neutral"]> = {
  verified: ["verified", "pos"], contradicted: ["contradicted", "neg"], unknown: ["unknown", "unk"], ai: ["AI-extracted", "brand"],
  confirmed: ["user-confirmed", "pos"], hypothetical: ["hypothetical", "hyp"], neutral: ["input", "neutral"], warning: ["needs attention", "warn"],
};
const REL: Record<string, string> = { extracted_from: "extracted from", calculated_from: "calculated from", restricted_by: "restricted by", depends_on: "depends on", verified_by: "verified by", contradicted_by: "contradicted by" };

function EvNode({ data, selected }: NodeProps<Node<{ n: GraphNode }>>) {
  const n = data.n;
  const [label, tone] = STATUS[n.status] ?? [n.status, "neutral"];
  return (
    <div className={`w-[190px] rounded-md border bg-surface px-3 py-2 shadow-sm ${selected ? "border-brand ring-2 ring-brand-soft" : "border-line"}`}>
      <Handle type="target" position={Position.Left} className="!bg-unk !w-2 !h-2" />
      <div className="flex items-center justify-between gap-1">
        <span className="text-[0.625rem] uppercase tracking-wide text-muted font-semibold">{n.kind}</span>
        <Badge tone={tone}>{label}</Badge>
      </div>
      <div className="text-[0.8125rem] font-semibold text-ink mt-0.5">{n.label}</div>
      <div className="text-[0.6875rem] text-ink2 line-clamp-2 mt-0.5">{n.detail}</div>
      <Handle type="source" position={Position.Right} className="!bg-unk !w-2 !h-2" />
    </div>
  );
}
const nodeTypes = { ev: EvNode };

function Graph() {
  const { analysis: a } = useInv();
  const rf = useReactFlow();
  const [sel, setSel] = useState<string | null>("verdict");
  const [view, setView] = useState<"graph" | "table">("graph");
  const nodes = useMemo(() => {
    if (!a) return [];
    let ai = 0;
    const nodes: Node<{ n: GraphNode }>[] = a.graph.nodes.map((n) => {
      const p = POS[n.id] ?? (n.kind === "assumption" ? [2 * X, 420 + 105 * ai++] : [0, 0]);
      return { id: n.id, type: "ev", position: { x: p[0], y: p[1] }, data: { n } };
    });
    return nodes;
  }, [a]);
  // display evidence flowing towards the conclusion (target -> source); label only edges touching the selected node
  const edges: Edge[] = useMemo(() => (a ? a.graph.edges.map((e, i) => {
    const on = sel !== null && (e.source === sel || e.target === sel);
    const color = e.relation === "contradicted_by" ? "#A33D3D" : e.relation === "verified_by" ? "#26705F" : on ? "#244B65" : "#A8B5C4";
    return {
      id: `e${i}`, source: e.target, target: e.source, label: on ? REL[e.relation] ?? e.relation : undefined, zIndex: on ? 10 : 0,
      labelStyle: { fontSize: 11, fill: "#1E293B", fontWeight: 600 }, labelBgStyle: { fill: "#FFFFFF" }, labelBgPadding: [4, 2] as [number, number], labelBgBorderRadius: 3,
      style: { stroke: color, strokeWidth: on ? 2.2 : 1.3 }, markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14, color },
    };
  }) : []), [a, sel]);
  if (!a) return <NeedsAnalysis />;
  const node = a.graph.nodes.find((n) => n.id === sel);
  const nodeLabel = (id: string) => a.graph.nodes.find((n) => n.id === id)?.label ?? id;
  return (
    <div className="grid gap-4">
      <Card title="Claim-to-evidence dependency graph" id="eg" pad={false} subtitle="Select a node to label its relations. Drag to rearrange; zoom with the controls."
        actions={<>
          <div role="radiogroup" aria-label="View" className="inline-flex rounded-md border border-line p-0.5">
            {(["graph", "table"] as const).map((v) => <button key={v} role="radio" aria-checked={view === v} className={`h-7 px-3 rounded text-[0.75rem] font-medium ${view === v ? "bg-brand text-white" : "text-ink2"}`} onClick={() => setView(v)}>{v === "graph" ? "Graph" : "Table"}</button>)}
          </div>
          {view === "graph" && <button className="btn-secondary btn-sm" onClick={() => { rf.setNodes(nodes); rf.fitView({ padding: 0.12, duration: 300 }); }}><RotateCcw size={13} />Reset layout</button>}
        </>}>
        {view === "graph" ? (
          <div className="h-[560px]" aria-label="Interactive evidence graph. Use the table view for an equivalent text representation.">
            <ReactFlow defaultNodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.06 }} minZoom={0.3} maxZoom={1.6}
              onNodeClick={(_, n) => setSel(n.id)} nodesConnectable={false} proOptions={{ hideAttribution: false }}>
              <Background color="#DCE4ED" gap={20} />
              <Controls showInteractive={false} />
            </ReactFlow>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="tbl">
              <thead><tr><th>Node</th><th>Status</th><th>Relation</th><th>Connected to</th></tr></thead>
              <tbody>{a.graph.edges.map((e, i) => (
                <tr key={i}><td className="font-medium">{nodeLabel(e.source)}</td><td><Badge tone={(STATUS[a.graph.nodes.find((n) => n.id === e.source)?.status ?? ""] ?? ["", "neutral"])[1]}>{(STATUS[a.graph.nodes.find((n) => n.id === e.source)?.status ?? ""] ?? [""])[0]}</Badge></td><td>{REL[e.relation]}</td><td>{nodeLabel(e.target)}</td></tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Card>
      <Card title="Node details" id="eg-d">
        {node ? (
          <div className="grid gap-3 text-[0.8125rem]">
            <div><div className="label">{node.kind}</div><div className="font-semibold text-[0.9375rem]">{node.label}</div></div>
            <Badge tone={(STATUS[node.status] ?? ["", "neutral"])[1]}>{(STATUS[node.status] ?? [node.status])[0]}</Badge>
            <p>{node.detail}</p>
            {Object.entries(node.data).filter(([, v]) => v != null).length > 0 && (
              <dl className="grid gap-1">{Object.entries(node.data).filter(([, v]) => v != null).map(([k, v]) => <div key={k}><dt className="label">{k.replace(/_/g, " ")}</dt><dd className="break-words">{String(v)}</dd></div>)}</dl>
            )}
            <div><div className="label mb-1">Relations</div>
              <ul className="grid gap-1">
                {a.graph.edges.filter((e) => e.source === node.id).map((e, i) => <li key={`o${i}`}>{REL[e.relation]} <button className="text-brand underline" onClick={() => setSel(e.target)}>{nodeLabel(e.target)}</button></li>)}
                {a.graph.edges.filter((e) => e.target === node.id).map((e, i) => <li key={`i${i}`}><button className="text-brand underline" onClick={() => setSel(e.source)}>{nodeLabel(e.source)}</button> {REL[e.relation]} this</li>)}
              </ul>
            </div>
          </div>
        ) : <p className="text-ink2">Select a node.</p>}
      </Card>
    </div>
  );
}

export default function EvidenceGraph() {
  const { analysis } = useInv();
  return (
    <div className="max-w-[1440px] mx-auto">
      <PageHeader title="Evidence Graph" subtitle="How the verdict depends on the claim, the data, the unknowns and the assumptions — built from the live investigation state." />
      {analysis ? <ReactFlowProvider><Graph key={analysis.input_hash} /></ReactFlowProvider> : <NeedsAnalysis />}
      <div className="mt-4"><LineagePanel refreshKey={analysis?.input_hash} /></div>
    </div>
  );
}
