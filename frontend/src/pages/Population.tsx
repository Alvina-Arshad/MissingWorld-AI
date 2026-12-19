import { useEffect } from "react";
import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { groupsFor, Mosaic } from "../components/Mosaic";
import { Card, Legend, NeedsAnalysis, Note, PageHeader } from "../components/ui";
import { int, pct } from "../lib/format";
import { useInv } from "../state/Investigation";

export default function Population() {
  const { analysis: a, mark } = useInv();
  useEffect(() => { if (a) mark("unknowns"); }, [a, mark]);
  if (!a) return (<div className="max-w-[1320px] mx-auto"><PageHeader title="Missing Population Explorer" /><NeedsAnalysis /></div>);
  const ms = a.missingness;
  const N = ms.reference_total;
  const parts = N ? [
    { k: "Observed positive", v: ms.observed_positive, c: "var(--c-pos)" },
    { k: "Observed negative", v: ms.observed_negative, c: "var(--c-neg)" },
    { k: "Record present, outcome missing/invalid", v: ms.missing_outcomes_matched + ms.invalid_outcomes + ms.conflicting_duplicates, c: "#B9C4D2" },
    { k: "Never observed (missing record)", v: ms.unobserved_reference ?? 0, c: "var(--c-unk)" },
  ] : [];
  const chart = ms.groups.filter((g) => g.coverage != null).map((g) => ({ group: g.group, coverage: +(g.coverage! * 100).toFixed(1), label: `${pct(g.coverage)} (${g.observed_valid}/${g.reference_count})` }));
  return (
    <div className="max-w-[1320px] mx-auto">
      <PageHeader title="Missing Population Explorer" subtitle="Who is in the evidence, who is not, and how coverage differs across groups. Absent populations can only be counted against a supplied reference." />
      <div className="grid gap-4">
        <Card title="Reference population breakdown" id="p-break">
          {N ? (
            <>
              <dl className="grid grid-cols-2 sm:grid-cols-4 xl:grid-cols-8 gap-4 mb-4">
                {[["Reference N", int(N)], ["Valid observed (n)", int(ms.observed_valid)], ["Observed positive", int(ms.observed_positive)], ["Observed negative", int(ms.observed_negative)],
                  ["Outcome missing (matched)", int(ms.missing_outcomes_matched + ms.invalid_outcomes)], ["Never observed", int(ms.unobserved_reference)], ["Unmatched observations", int(ms.unmatched_observations)], ["Coverage", pct(ms.coverage)]].map(([l, v]) => (
                  <div key={l}><dt className="label">{l}</dt><dd className="num text-[1.125rem] font-semibold">{v}</dd></div>
                ))}
              </dl>
              <div className="flex h-7 w-full rounded overflow-hidden border border-line" role="img" aria-label={parts.map((p) => `${p.k}: ${p.v}`).join("; ")}>
                {parts.filter((p) => p.v > 0).map((p) => <div key={p.k} style={{ width: `${(p.v / N) * 100}%`, background: p.c }} title={`${p.k}: ${p.v}`} />)}
              </div>
              <ul className="flex flex-wrap gap-x-5 gap-y-1 mt-2 text-[0.75rem] text-ink2">
                {parts.map((p) => <li key={p.k} className="inline-flex items-center gap-1.5"><span className="w-3 h-3 rounded-sm inline-block" style={{ background: p.c }} aria-hidden />{p.k} <b className="num text-ink">{int(p.v)}</b> <span className="text-muted num">({pct(p.v / N)})</span></li>)}
              </ul>
            </>
          ) : <Note tone="warn">The target population size is unknown. MissingWorld cannot count completely absent records from the observed data alone — supply a reference dataset or an official population total.</Note>}
        </Card>

        <div className="grid gap-4 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
          <Card title="Population mosaic — what the evidence actually covers" id="p-mosaic" subtitle="Each cell is one person in the reference population.">
            {a.mosaic.available ? (
              <>
                <Legend kinds={["obs-pos", "obs-neg", "unknown"]} counts={{ "obs-pos": ms.observed_positive, "obs-neg": ms.observed_negative, unknown: ms.unknown_total ?? 0 }} />
                <div className="mt-3"><Mosaic groups={groupsFor(a, null)} label={`Population mosaic: ${ms.observed_positive} observed positive, ${ms.observed_negative} observed negative, ${ms.unknown_total} unknown`} /></div>
              </>
            ) : <p className="text-ink2">Requires a known reference population.</p>}
          </Card>
          <Card title={ms.group_column ? `Coverage by ${ms.group_column}` : "Coverage by group"} id="p-groups">
            {chart.length ? (
              <>
                <div className="h-[220px]" role="img" aria-label={chart.map((c) => `${c.group} ${c.label}`).join("; ")}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chart} layout="vertical" margin={{ left: 8, right: 96, top: 4, bottom: 4 }}>
                      <CartesianGrid horizontal={false} stroke="#E8EEF4" />
                      <XAxis type="number" domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11, fill: "#64748B" }} />
                      <YAxis type="category" dataKey="group" width={92} tick={{ fontSize: 12, fill: "#1E293B" }} />
                      <Tooltip formatter={(v: number) => [`${v}%`, "Coverage"]} cursor={{ fill: "#F1F5F9" }} />
                      <Bar dataKey="coverage" fill="#244B65" radius={[0, 3, 3, 0]} barSize={18} isAnimationActive={false}>
                        <LabelList dataKey="label" position="right" style={{ fontSize: 11, fill: "#526174" }} />
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                {ms.coverage_disparity != null && <p className="text-[0.8125rem] mt-2">Coverage gap between best- and worst-covered group: <b className="num">{pct(ms.coverage_disparity)}</b> (percentage points).</p>}
              </>
            ) : <p className="text-ink2">Map a group column present in both the observed and reference datasets to see subgroup coverage.</p>}
          </Card>
        </div>

        {ms.groups.length > 0 && (
          <Card title="Subgroup detail" id="p-table" pad={false}>
            <div className="overflow-x-auto">
              <table className="tbl">
                <thead><tr><th>{ms.group_column}</th><th className="text-right">Reference</th><th className="text-right">Observed</th><th className="text-right">Unknown</th><th className="text-right">Response rate</th><th className="text-right">Observed rate</th><th className="text-right">Population bounds</th></tr></thead>
                <tbody>{ms.groups.map((g) => (
                  <tr key={g.group}><td className="font-medium">{g.group}</td><td className="text-right num">{int(g.reference_count)}</td><td className="text-right num">{int(g.observed_valid)}</td><td className="text-right num">{int(g.unknown)}</td>
                    <td className="text-right num">{pct(g.coverage)}</td><td className="text-right num">{pct(g.observed_rate)}</td><td className="text-right num whitespace-nowrap">{pct(g.lower_bound)} – {pct(g.upper_bound)}</td></tr>
                ))}</tbody>
              </table>
            </div>
            <p className="px-4 py-2 text-[0.6875rem] text-muted border-t border-line">Aggregates only. MissingWorld does not infer attributes that were not supplied and does not display individual-level sensitive data.</p>
          </Card>
        )}

        <Card title="Kinds of missingness" id="p-kinds">
          <dl className="grid md:grid-cols-2 xl:grid-cols-5 gap-4 text-[0.8125rem]">
            <div><dt className="font-semibold">Missing cells</dt><dd className="text-ink2">Blank values in any column (profiled in the Data Workspace).</dd></div>
            <div><dt className="font-semibold">Missing outcomes</dt><dd className="text-ink2">Record present, outcome blank/invalid/conflicting: <b className="num">{int(ms.missing_outcomes_matched + ms.invalid_outcomes + ms.conflicting_duplicates)}</b>.</dd></div>
            <div><dt className="font-semibold">Missing records</dt><dd className="text-ink2">In the reference population, never observed: <b className="num">{int(ms.unobserved_reference)}</b>.</dd></div>
            <div><dt className="font-semibold">Under-represented groups</dt><dd className="text-ink2">{ms.groups.length ? `Lowest coverage: ${[...ms.groups].sort((x, y) => (x.coverage ?? 1) - (y.coverage ?? 1))[0].group} (${pct([...ms.groups].sort((x, y) => (x.coverage ?? 1) - (y.coverage ?? 1))[0].coverage)}).` : "No group column mapped."}</dd></div>
            <div><dt className="font-semibold">Unknown target population</dt><dd className="text-ink2">{N ? `Known: N = ${int(N)} (${ms.reference_source}).` : "N is unknown — absent records cannot be counted."}</dd></div>
          </dl>
        </Card>
      </div>
    </div>
  );
}
