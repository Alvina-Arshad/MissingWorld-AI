import { CheckCircle2, Download, Sparkles, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { groupsFor, Mosaic } from "../components/Mosaic";
import { ThresholdControl } from "../components/ThresholdControl";
import { Badge, Card, Check, Legend, NeedsAnalysis, Note, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import { int, opText, pct } from "../lib/format";
import type { GroupBound, World } from "../lib/types";
import { useInv } from "../state/Investigation";

const CHECK_LABEL: Record<string, string> = {
  observed_evidence_preserved: "Observed evidence preserved",
  population_count_preserved: "Population count preserved",
  hypothetical_within_unknown: "Hypothetical outcomes only fill unknown records",
  constraints_satisfied: "Constraint checks passed",
};

export default function RealitySplit() {
  const inv = useInv();
  const { analysis: a, claim, mapping, assumptions } = inv;
  const [params, setParams] = useSearchParams();
  const mode = params.get("mode") === "boundary" ? "boundary" : "extremes";
  const [revealed, setRevealed] = useState(false);
  const [focus, setFocus] = useState<string>("");
  useEffect(() => { const t = setTimeout(() => setRevealed(true), 350); return () => clearTimeout(t); }, [mode]);
  useEffect(() => { if (a) inv.mark("worlds"); }, [a]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!a || !claim) return (<div className="max-w-[1440px] mx-auto"><PageHeader title="Two worlds. One dataset." /><NeedsAnalysis /></div>);
  const byId = Object.fromEntries(a.worlds.map((w) => [w.id, w])) as Record<string, World>;
  const cx = a.counterexample;
  const pair: [World | undefined, World | undefined] = mode === "boundary" ? [byId.boundary_satisfy, byId.boundary_fail] : [byId.upper, byId.lower];
  const opposite = a.worlds.some((w) => w.satisfies_threshold === true) && a.worlds.some((w) => w.satisfies_threshold === false);
  const groups = a.missingness.groups;

  const exportWorld = async (w: World) => {
    try {
      const csv = await api.text(`/api/export/world/${w.id}.csv`, { claim, mapping, assumptions });
      const { download } = await import("../lib/api");
      download(`missingworld_${w.id}_HYPOTHETICAL.csv`, csv, "text/csv");
      inv.toast(`Exported ${w.name} (hypothetical outcomes labelled)`);
    } catch (e) { inv.toast((e as Error).message, "error"); }
  };
  const setBound = (g: string, patch: Partial<GroupBound>) => {
    const cur = assumptions.group_bounds.find((b) => b.group === g) ?? { group: g, min_rate: 0, max_rate: 1, confirmed: false };
    const next = { ...cur, ...patch };
    const rest = assumptions.group_bounds.filter((b) => b.group !== g);
    inv.setAssumptions({ group_bounds: next.min_rate === 0 && next.max_rate === 1 && !next.confirmed ? rest : [...rest, next] });
  };

  return (
    <div className="max-w-[1440px] mx-auto">
      <PageHeader title="Two worlds. One dataset." subtitle="Each world keeps every observed outcome and the full reference population, then fills the unknown outcomes differently. Neither world is a prediction; both are mathematically possible." />

      <div className="card mb-4">
        <div className="grid gap-4 p-4 md:p-5 lg:grid-cols-[minmax(0,1.4fr)_repeat(4,minmax(0,0.6fr))] items-start">
          <div className="min-w-0"><div className="label">Original claim</div><p className="text-[0.8125rem] line-clamp-3">“{claim.text}”</p></div>
          <div><div className="label">Verified observed</div><div className="num text-[1.375rem] font-semibold text-brand">{pct(a.verification.observed_value)}</div><div className="text-[0.6875rem] text-muted num">{a.verification.numerator}/{a.verification.denominator}</div></div>
          <div><div className="label">Coverage</div><div className="num text-[1.375rem] font-semibold text-warn">{pct(a.missingness.coverage)}</div><div className="text-[0.6875rem] text-muted num">{int(a.missingness.observed_valid)} of {int(a.missingness.reference_total)}</div></div>
          <div><div className="label">Unknown outcomes</div><div className="num text-[1.375rem] font-semibold">{int(a.missingness.unknown_total)}</div></div>
          <div><div className="label">Identification bounds</div><div className="num text-[1.125rem] font-semibold whitespace-nowrap">{pct(a.bounds.lower)} – {pct(a.bounds.upper)}</div></div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 md:px-5 py-3 border-t border-line bg-subtle rounded-b-card">
          <ThresholdControl />
          <div className="flex flex-wrap items-center gap-2">
            <div role="radiogroup" aria-label="World pair" className="inline-flex rounded-md border border-line bg-surface p-0.5">
              {(["extremes", "boundary"] as const).map((m) => (
                <button key={m} role="radio" aria-checked={mode === m} onClick={() => { setRevealed(false); setParams(m === "boundary" ? { mode: m } : {}); }}
                  className={`h-8 px-3 rounded text-[0.75rem] font-medium ${mode === m ? "bg-brand text-white" : "text-ink2 hover:bg-subtle"}`}>
                  {m === "extremes" ? "Minimum vs maximum" : "Decision boundary"}
                </button>
              ))}
            </div>
            {groups.length > 0 && (<>
              <label htmlFor="focus" className="sr-only">Highlight subgroup</label>
              <select id="focus" className="select h-8 w-[170px] text-[0.75rem]" value={focus} onChange={(e) => setFocus(e.target.value)}>
                <option value="">All groups</option>{groups.map((g) => <option key={g.group} value={g.group}>{g.group}</option>)}
              </select></>)}
            <button className="btn-primary btn-sm" onClick={() => { setRevealed(false); setTimeout(() => setRevealed(true), 60); }}><Sparkles size={14} />Generate worlds</button>
          </div>
        </div>
      </div>

      {!cx.available && cx.reason && <div className="mb-4"><Note tone="warn">{cx.reason}</Note></div>}
      {cx.available && !opposite && (
        <div className="mb-4"><Note tone="info"><b>Opposite outcomes are not feasible.</b> {cx.status === "guaranteed" ? "Every feasible world satisfies the threshold." : cx.status === "impossible" ? "No feasible world satisfies the threshold." : "The decision is fully determined."} The worlds below are the feasible extremes.</Note></div>
      )}

      <div className="mb-3"><Legend kinds={["obs-pos", "obs-neg", revealed ? "hyp-pos" : "unknown", ...(revealed ? (["hyp-neg"] as const) : [])]} /></div>

      <div className="grid gap-4 lg:grid-cols-2">
        {pair.map((w, i) => w ? (
          <section key={w.id} aria-label={`World ${i === 0 ? "A" : "B"}: ${w.name}`}
            className={`card overflow-hidden border-t-4 ${w.satisfies_threshold === true ? "border-t-pos" : w.satisfies_threshold === false ? "border-t-neg" : "border-t-unk"}`}>
            <div className="px-4 md:px-5 pt-4 flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="label">World {i === 0 ? "A" : "B"}</div>
                <h2 className="h-sec">{w.name}</h2>
                <p className="text-[0.8125rem] text-ink2">{w.description}</p>
              </div>
              {w.satisfies_threshold === null ? <Badge>No threshold</Badge> : w.satisfies_threshold
                ? <Badge tone="pos" icon={<CheckCircle2 size={12} />}>Threshold satisfied</Badge> : <Badge tone="neg" icon={<XCircle size={12} />}>Threshold violated</Badge>}
            </div>
            <div className="px-4 md:px-5 pt-3 flex flex-wrap items-end gap-x-6 gap-y-2">
              <div>
                <div className="label">Population {claim.outcome_label ?? "positive"} rate</div>
                <div className={`num text-[2.25rem] font-semibold leading-none ${w.satisfies_threshold ? "text-pos" : w.satisfies_threshold === false ? "text-neg" : ""}`}>{revealed ? pct(w.population_rate) : "—"}</div>
              </div>
              <div className="text-[0.8125rem] text-ink2 num pb-1">
                {int(w.population_positive)} / {int(w.population_total)} positive<br />
                = {w.population_fraction}{claim.threshold && <> · threshold {opText[claim.threshold.operator]} {pct(claim.threshold.value)}</>}
              </div>
            </div>
            <div className="px-4 md:px-5 py-3">
              <Mosaic groups={revealed ? groupsFor(a, w) : groupsFor(a, null)} focus={focus || null}
                label={`${w.name}: ${a.missingness.observed_positive} observed positive, ${a.missingness.observed_negative} observed negative, ${w.hypothetical_positive} hypothetical positive, ${w.hypothetical_negative} hypothetical negative`} />
              <p className="text-[0.75rem] text-ink2 mt-1 num">Hypothetical: <b>{int(w.hypothetical_positive)}</b> positive · <b>{int(w.hypothetical_negative)}</b> negative of {int(w.hypothetical_positive + w.hypothetical_negative)} unknown</p>
            </div>
            <div className="px-4 md:px-5 pb-4 grid sm:grid-cols-[minmax(0,1fr)_auto] gap-3 items-end">
              <div>
                <div className="label mb-1">Independent verification {w.verified ? <Badge tone="pos">verified</Badge> : <Badge tone="neg">failed</Badge>}</div>
                <ul className="grid gap-1">
                  {Object.entries(w.checks).filter(([k]) => CHECK_LABEL[k]).map(([k, ok]) => <Check key={k} ok={ok}>{CHECK_LABEL[k]}</Check>)}
                  {w.satisfies_threshold !== null && <Check ok>{w.satisfies_threshold ? "Outcome threshold satisfied (exact arithmetic)" : "Outcome threshold violated (exact arithmetic)"}</Check>}
                </ul>
                <details className="mt-2 text-[0.8125rem]">
                  <summary className="cursor-pointer text-brand font-medium">Why is this world feasible?</summary>
                  <ul className="list-disc ml-4 mt-1 text-ink2 grid gap-0.5">
                    <li>All {int(a.missingness.observed_positive)} observed positive and {int(a.missingness.observed_negative)} observed negative outcomes are kept unchanged.</li>
                    <li>Only the {int(a.missingness.unknown_total)} unknown outcomes receive hypothetical values ({int(w.hypothetical_positive)} positive).</li>
                    <li>The population total stays {int(w.population_total)}{w.groups.length ? "; every subgroup keeps its reference total" : ""}.</li>
                    {w.groups.length > 0 && <li>Subgroup allocation solved with {w.solver === "z3" ? "Z3 (integer constraints)" : "closed form"}: {w.groups.map((g) => `${g.group} ${g.hypothetical_positive}/${g.hypothetical_positive + g.hypothetical_negative}`).join(", ")}.</li>}
                    <li>Rate = ({a.missingness.observed_positive} + {w.hypothetical_positive}) / {w.population_total} = {w.population_fraction}.</li>
                  </ul>
                </details>
              </div>
              <button className="btn-secondary btn-sm" onClick={() => exportWorld(w)}><Download size={14} />Export world</button>
            </div>
          </section>
        ) : (
          <div key={i} className="card card-pad text-ink2">{i === 0 ? "No feasible world satisfies the threshold under the current constraints." : "No feasible world violates the threshold under the current constraints."}</div>
        ))}
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] mt-4">
        <Card title="Minimum counterexample" id="rs-cx" subtitle="The smallest change to the unknown outcomes that flips the decision.">
          {cx.available ? (
            <>
              <div className="grid sm:grid-cols-3 gap-4">
                <div><div className="label">{cx.operator === "<=" || cx.operator === "<" ? "Maximum positive unknowns" : "Required positive unknowns"}</div><div className="num text-[1.875rem] font-semibold text-brand">{int(cx.required_positive_missing)}</div><div className="text-[0.75rem] text-muted num">of {int(a.bounds.m)} unknown</div></div>
                <div><div className="label">{cx.operator === "<=" || cx.operator === "<" ? "Maximum rate among unknown" : "Required rate among unknown"}</div><div className="num text-[1.875rem] font-semibold">{pct(cx.required_rate_among_missing)}</div><div className="text-[0.75rem] text-muted">vs {pct(a.verification.observed_value)} among respondents</div></div>
                <div><div className="label">Decision status</div><div className="mt-1"><Badge tone={cx.status === "contingent" ? "warn" : cx.status === "guaranteed" ? "pos" : cx.status === "impossible" ? "neg" : "neutral"}>{cx.status}</Badge></div></div>
              </div>
              <ul className="list-disc ml-4 mt-4 grid gap-1 text-[0.8125rem]">{cx.explanation.map((e) => <li key={e}>{e}</li>)}</ul>
              <dl className="grid sm:grid-cols-2 gap-x-6 gap-y-2 mt-4 text-[0.8125rem]">
                <div><dt className="label">Solver</dt><dd>{cx.solver === "z3" ? "Z3 Optimize (integer), cross-checked by closed form" : "Closed form, exact rational arithmetic"}</dd></div>
                <div><dt className="label">Optimality</dt><dd>{cx.optimality}</dd></div>
                <div><dt className="label">Objective</dt><dd>{cx.objective}</dd></div>
                <div><dt className="label">Feasibility · execution time</dt><dd className="num">{cx.feasibility} · {cx.execution_ms.toFixed(1)} ms</dd></div>
                <div className="sm:col-span-2"><dt className="label">Constraints</dt><dd><ul className="font-mono text-[0.75rem] grid gap-0.5 mt-0.5">{cx.constraints.map((c) => <li key={c}>{c}</li>)}</ul></dd></div>
              </dl>
              <p className="text-[0.75rem] text-muted mt-3">Distance metric: number of unknown outcomes set positive (k). Baseline: all unknown outcomes negative.</p>
            </>
          ) : <p className="text-ink2">{cx.reason}</p>}
        </Card>

        <Card title="Confirmed subgroup constraints" id="rs-cons" subtitle="Worlds respect only constraints you explicitly confirm.">
          {groups.length ? (
            <div className="grid gap-2">
              <div className="grid grid-cols-[minmax(0,1fr)_64px_64px_auto] gap-2 label"><span>Group (unknown)</span><span>Min %</span><span>Max %</span><span>Confirm</span></div>
              {groups.map((g) => {
                const b = assumptions.group_bounds.find((x) => x.group === g.group);
                return (
                  <div key={g.group} className="grid grid-cols-[minmax(0,1fr)_64px_64px_auto] gap-2 items-center">
                    <span className="truncate text-[0.8125rem]">{g.group} <span className="text-muted num">({g.unknown})</span></span>
                    <input aria-label={`${g.group} minimum positive rate among unknown`} className="input h-8 num px-1.5" type="number" min={0} max={100} value={Math.round((b?.min_rate ?? 0) * 100)}
                      onChange={(e) => setBound(g.group, { min_rate: Math.min(Number(e.target.value) / 100, b?.max_rate ?? 1) })} />
                    <input aria-label={`${g.group} maximum positive rate among unknown`} className="input h-8 num px-1.5" type="number" min={0} max={100} value={Math.round((b?.max_rate ?? 1) * 100)}
                      onChange={(e) => setBound(g.group, { max_rate: Math.max(Number(e.target.value) / 100, b?.min_rate ?? 0) })} />
                    <input aria-label={`Confirm ${g.group} constraint`} type="checkbox" className="w-4 h-4" checked={b?.confirmed ?? false} onChange={(e) => setBound(g.group, { confirmed: e.target.checked })} />
                  </div>
                );
              })}
              <button className="btn-ghost btn-sm justify-self-start" onClick={() => inv.setAssumptions({ group_bounds: [] })}>Clear constraints</button>
              <p className="text-[0.75rem] text-muted">Example: if a follow-up study established that at most 60% of Business non-respondents are satisfied, enter 0–60 and confirm.</p>
            </div>
          ) : <p className="text-ink2">Map a group column to add subgroup constraints.</p>}
        </Card>
      </div>
    </div>
  );
}
