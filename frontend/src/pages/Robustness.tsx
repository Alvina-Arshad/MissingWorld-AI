import { RotateCcw } from "lucide-react";
import { BoundsBar } from "../components/BoundsBar";
import { ThresholdControl } from "../components/ThresholdControl";
import { Badge, Card, InfoTip, NeedsAnalysis, Note, PageHeader } from "../components/ui";
import { int, pct } from "../lib/format";
import type { GroupBound } from "../lib/types";
import { useInv } from "../state/Investigation";

const CLS_TONE: Record<string, "pos" | "neg" | "warn" | "neutral"> = {
  "Robustly supported across the specified feasible range": "pos",
  "Robustly contradicted across the specified feasible range": "neg",
  "Sensitive to missing outcomes": "warn",
  "Not evaluable with current information": "neutral",
};

function RateInput({ id, label, value, onChange }: { id: string; label: string; value: number; onChange: (v: number) => void }) {
  return (
    <div>
      <label htmlFor={id} className="label block mb-1">{label}</label>
      <div className="flex items-center gap-2">
        <input id={`${id}-r`} aria-label={`${label} slider`} type="range" min={0} max={100} step={1} value={Math.round(value * 100)} className="flex-1 accent-[var(--c-brand)]" onChange={(e) => onChange(Number(e.target.value) / 100)} />
        <input id={id} className="input h-8 w-[70px] num" type="number" min={0} max={100} value={Math.round(value * 100)} onChange={(e) => onChange(Math.min(1, Math.max(0, Number(e.target.value) / 100)))} />
      </div>
    </div>
  );
}

export default function Robustness() {
  const inv = useInv();
  const { analysis: a, claim, assumptions: A } = inv;
  if (!a || !claim) return (<div className="max-w-[1320px] mx-auto"><PageHeader title="Decision Robustness" /><NeedsAnalysis /></div>);
  const rb = a.robustness;
  const tone = CLS_TONE[rb.classification] ?? "neutral";
  const groups = a.missingness.groups;
  const setG = (g: string, patch: Partial<GroupBound>) => {
    const cur = A.group_bounds.find((b) => b.group === g) ?? { group: g, min_rate: 0, max_rate: 1, confirmed: false };
    const next = { ...cur, ...patch };
    if (next.min_rate > next.max_rate) return;
    inv.setAssumptions({ group_bounds: [...A.group_bounds.filter((b) => b.group !== g), next] });
  };
  const up = claim.threshold?.operator === ">=" || claim.threshold?.operator === ">";
  return (
    <div className="max-w-[1320px] mx-auto">
      <PageHeader title="Decision Robustness" subtitle="Does the conclusion hold across an explicit range of possibilities for the unknown outcomes? Robustness always refers to the stated range — never to the truth."
        actions={<button className="btn-secondary" onClick={() => inv.resetAssumptions()}><RotateCcw size={15} />Reset to no assumptions</button>} />
      <div className="grid gap-4 xl:grid-cols-[360px_minmax(0,1fr)]">
        <div className="grid gap-4 content-start">
          <Card title="Assumption configuration" id="rb-cfg">
            <div className="grid gap-4">
              <ThresholdControl />
              <RateInput id="rmin" label="Minimum positive rate among unknown (%)" value={A.missing_rate_min} onChange={(v) => inv.setAssumptions({ missing_rate_min: Math.min(v, A.missing_rate_max) })} />
              <RateInput id="rmax" label="Maximum positive rate among unknown (%)" value={A.missing_rate_max} onChange={(v) => inv.setAssumptions({ missing_rate_max: Math.max(v, A.missing_rate_min) })} />
              <div className="text-[0.75rem] text-muted">0–100% means no assumption (worst-case bounds). Narrow the range only with evidence, e.g. a follow-up sample.</div>
            </div>
          </Card>
          {groups.length > 0 && (
            <Card title="Group-specific bounds" id="rb-groups" subtitle="Override the global range per group.">
              <div className="grid gap-2">
                <div className="grid grid-cols-[minmax(0,1fr)_60px_60px] gap-2 label"><span>Group</span><span>Min %</span><span>Max %</span></div>
                {groups.map((g) => {
                  const b = A.group_bounds.find((x) => x.group === g.group);
                  return (
                    <div key={g.group} className="grid grid-cols-[minmax(0,1fr)_60px_60px] gap-2 items-center">
                      <span className="truncate text-[0.8125rem]">{g.group} <span className="text-muted num">({g.unknown})</span></span>
                      <input aria-label={`${g.group} minimum rate`} className="input h-8 num px-1.5" type="number" min={0} max={100} value={Math.round((b?.min_rate ?? A.missing_rate_min) * 100)} onChange={(e) => setG(g.group, { min_rate: Number(e.target.value) / 100, max_rate: b?.max_rate ?? A.missing_rate_max })} />
                      <input aria-label={`${g.group} maximum rate`} className="input h-8 num px-1.5" type="number" min={0} max={100} value={Math.round((b?.max_rate ?? A.missing_rate_max) * 100)} onChange={(e) => setG(g.group, { max_rate: Number(e.target.value) / 100, min_rate: b?.min_rate ?? A.missing_rate_min })} />
                    </div>
                  );
                })}
                {A.group_bounds.length > 0 && <button className="btn-ghost btn-sm justify-self-start" onClick={() => inv.setAssumptions({ group_bounds: [] })}>Clear group bounds</button>}
              </div>
            </Card>
          )}
        </div>

        <div className="grid gap-4 content-start min-w-0">
          <div role="status" className={`card px-4 py-3 border-l-4 ${tone === "pos" ? "border-l-pos" : tone === "neg" ? "border-l-neg" : tone === "warn" ? "border-l-warn" : "border-l-unk"}`}>
            <div className="label">Robustness classification</div>
            <div className="text-[1.125rem] font-semibold">{rb.classification}</div>
            {rb.infeasibility_reason && <p className="text-neg text-[0.8125rem] mt-1">{rb.infeasibility_reason}</p>}
            {rb.notes.map((n) => <p key={n} className="text-[0.8125rem] text-ink2 mt-1">{n}</p>)}
          </div>
          {rb.range_lower != null && rb.range_upper != null && a.bounds.lower != null && a.bounds.upper != null && (
            <Card title="Population rate under the specified range" id="rb-range" subtitle={`${pct(rb.range_lower)} – ${pct(rb.range_upper)} (light: no-assumption bounds; dark: specified range)`}>
              <BoundsBar lower={a.bounds.lower} upper={a.bounds.upper} restricted={[rb.range_lower, rb.range_upper]} threshold={claim.threshold?.value} observed={a.verification.observed_value} />
              {a.tipping.tipping_rate != null && claim.threshold && (
                <p className="text-[0.8125rem] mt-2">Threshold analysis: the conclusion is robustly {up ? "supported" : "satisfied"} only if the <b>{up ? "minimum" : "maximum"}</b> assumed positive rate among unknown outcomes is {up ? "at least" : "at most"} <b className="num">{pct(a.tipping.tipping_rate, 2)}</b> ({int(a.tipping.tipping_count)} of {int(a.bounds.m)}).</p>
              )}
            </Card>
          )}
          <Card title="Scenarios" id="rb-scen" pad={false} subtitle={undefined}>
            <div className="overflow-x-auto">
              <table className="tbl">
                <thead><tr><th>Scenario</th><th>Mechanism</th><th className="text-right">Population rate</th><th>Decision</th></tr></thead>
                <tbody>{rb.scenarios.map((s) => (
                  <tr key={s.name}>
                    <td className="min-w-[240px]"><div className="font-medium">{s.name}</div><div className="text-[0.75rem] text-ink2">{s.description}</div></td>
                    <td>{s.illustrative ? <Badge tone="hyp">{s.mechanism} · illustrative</Badge> : <Badge>{s.mechanism === "unrestricted" ? "no assumption" : "your range"}</Badge>}</td>
                    <td className="text-right num whitespace-nowrap">{s.population_rate != null ? pct(s.population_rate) : `${pct(s.population_lower)} – ${pct(s.population_upper)}`}</td>
                    <td>{s.satisfies == null ? <Badge tone="warn">{s.population_rate == null && claim.threshold ? "undetermined" : "—"}</Badge> : s.satisfies ? <Badge tone="pos">met</Badge> : <Badge tone="neg">not met</Badge>}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
            <div className="px-4 py-3 border-t border-line">
              <Note>MCAR, MAR and MNAR rows are <b>illustrative assumptions</b> about why outcomes are missing — not verified facts about the data-generating process. No probabilities are assigned to worlds. <InfoTip label="About missingness mechanisms">MCAR: missingness unrelated to anything. MAR: missingness depends only on observed variables (here, the group). MNAR: missingness depends on the unobserved outcome itself; the δ-adjustment is a standard pattern-mixture sensitivity device.</InfoTip></Note>
            </div>
          </Card>
          <Card title="Alternative feasible outcomes" id="rb-worlds" pad={false}>
            <table className="tbl">
              <thead><tr><th>World</th><th className="text-right">Positive unknowns</th><th className="text-right">Population rate</th><th>Threshold</th></tr></thead>
              <tbody>{a.worlds.map((w) => <tr key={w.id}><td>{w.name}</td><td className="text-right num">{int(w.hypothetical_positive)}</td><td className="text-right num">{pct(w.population_rate, 2)}</td><td>{w.satisfies_threshold == null ? "—" : w.satisfies_threshold ? <Badge tone="pos">met</Badge> : <Badge tone="neg">not met</Badge>}</td></tr>)}</tbody>
            </table>
            <p className="px-4 py-2 text-[0.6875rem] text-muted">Worlds here use only confirmed constraints (see Reality Split).</p>
          </Card>
          <Card title="Exact assumptions used" id="rb-used">
            <ul className="list-disc ml-4 text-[0.8125rem] grid gap-1">{rb.assumptions_used.map((x) => <li key={x}>{x}</li>)}</ul>
            <p className="text-[0.75rem] text-muted mt-2">Solver: {rb.solver === "z3" ? "group boxes with exact integer rounding (Z3-verified worlds)" : "closed form"}.</p>
          </Card>
        </div>
      </div>
    </div>
  );
}
