import { Download } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Badge, Card, InfoTip, NeedsAnalysis, Note, PageHeader, Spinner } from "../components/ui";
import { api, ApiError, download } from "../lib/api";
import { opText } from "../lib/format";
import { useInv } from "../state/Investigation";

type V = "established" | "refuted" | "not_established" | "met" | "not_met" | "infeasible";
interface ModelRow { id: string; label: string; assumption: string; kind: "interval" | "point"; lo: string | null; hi: string | null; lo_pct: number | null; hi_pct: number | null; width_pp?: number; verdict: V; message?: string; conflicts_with_confirmed?: string[] }
interface Sub { group: string; m: number; rate_lo_pct: number; rate_hi_pct: number; swing_pp: number; changes_verdict: boolean; odds_model_degenerate: boolean; tipping_gamma: { exists: boolean; gamma?: number } | null }
interface SensResult {
  engine: string; threshold_pct: number; op: string; N: number; respondent_rate_pct: number | null; execution_ms: number; resolution: number;
  models: ModelRow[]; matrix: { thresholds_pct: number[]; rows: { id: string; cells: V[] }[] };
  heatmap: { gammas: number[]; thresholds: number[]; rate: (number | null)[]; met: (boolean | null)[][] };
  surface: { groups: [string, string]; gammas: number[]; margin_pp: (number | null)[][]; note: string } | null;
  region: { groups: [string, string]; box: { a: [number, number]; b: [number, number] }; boundary: { a: number; b: number }[]; mar_point: { a: number | null; b: number | null }; condition_side: "above" | "below"; note: string } | null;
  subgroups: Sub[];
  tipping: { odds_ratio: { exists: boolean; gamma?: number; direction?: string } | null; difference: { exists: boolean; delta_pp?: number; domain_pp?: [number, number]; note?: string | null } | null };
  confidence_interval: { lo_pct: number; hi_pct: number; n: number; label: string } | null;
  explanation: string[]; notes: string[]; interval_note: string; mechanism_note: string;
  problem: { groups: { name: string; m: number; observed_n: number; observed_y: number }[] };
}

const VERD: Record<V, { label: string; bg: string; fg: string }> = {
  established: { label: "Established", bg: "color-mix(in srgb, var(--c-pos) 16%, white)", fg: "var(--c-pos)" },
  met: { label: "Met", bg: "color-mix(in srgb, var(--c-pos) 16%, white)", fg: "var(--c-pos)" },
  refuted: { label: "Ruled out", bg: "color-mix(in srgb, var(--c-neg) 14%, white)", fg: "var(--c-neg)" },
  not_met: { label: "Not met", bg: "color-mix(in srgb, var(--c-neg) 14%, white)", fg: "var(--c-neg)" },
  not_established: { label: "Depends", bg: "color-mix(in srgb, var(--c-warn) 16%, white)", fg: "var(--c-warn)" },
  infeasible: { label: "Infeasible", bg: "var(--c-subtle)", fg: "var(--c-ink2)" },
};
const gtext = (g: number) => (g >= 1 ? `×${g < 10 ? g.toFixed(g % 1 ? 2 : 0) : g.toFixed(0)}` : `1/${(1 / g).toFixed((1 / g) % 1 > 0.05 ? 1 : 0)}`);

function Track({ m, t }: { m: ModelRow; t: number }) {
  const v = VERD[m.verdict];
  return (
    <div className="relative h-5 rounded bg-subtle" role="img" aria-label={`${m.label}: ${m.lo_pct == null ? "infeasible" : m.kind === "point" ? `${m.lo_pct.toFixed(1)}%` : `${m.lo_pct.toFixed(1)}% to ${m.hi_pct!.toFixed(1)}%`}, ${v.label}`}>
      <div className="absolute top-0 bottom-0 w-px bg-ink" style={{ left: `${t}%` }} />
      {m.lo_pct != null && (m.kind === "interval"
        ? <div className="absolute top-1 bottom-1 rounded-sm" style={{ left: `${m.lo_pct}%`, width: `${Math.max(0.6, m.hi_pct! - m.lo_pct)}%`, background: v.fg, opacity: 0.85 }} />
        : <div className="absolute top-0.5 w-4 h-4 -ml-2 rounded-full border-2 border-white" style={{ left: `${m.lo_pct}%`, background: v.fg }} />)}
    </div>
  );
}

function Region({ r, tpct }: { r: NonNullable<SensResult["region"]>; tpct: number }) {
  const W = 260, P = 46;
  const x = (a: number) => P + a * W, y = (b: number) => P + (1 - b) * W;
  const [p0, p1] = r.boundary;
  // polygon of the unit square on the side that meets the condition
  const pts: [number, number][] = [];
  const corners: [number, number][] = [[0, 0], [1, 0], [1, 1], [0, 1]];
  const lineB = (a: number) => p0.b + (p1.b - p0.b) * (a - p0.a) / (p1.a - p0.a);
  const good = (a: number, b: number) => (r.condition_side === "above" ? b >= lineB(a) : b <= lineB(a));
  for (let i = 0; i < 4; i++) {
    const [a1, b1] = corners[i], [a2, b2] = corners[(i + 1) % 4];
    if (good(a1, b1)) pts.push([a1, b1]);
    const f1 = b1 - lineB(a1), f2 = b2 - lineB(a2);
    if ((f1 < 0 && f2 > 0) || (f1 > 0 && f2 < 0)) { const s = f1 / (f1 - f2); pts.push([a1 + s * (a2 - a1), b1 + s * (b2 - b1)]); }
  }
  return (
    <svg viewBox={`0 0 ${W + P + 12} ${W + P + 34}`} className="w-full max-w-[330px]" role="img" aria-label={`Feasible region for ${r.groups[0]} and ${r.groups[1]} non-respondent rates with the ${tpct.toFixed(1)}% decision boundary`}>
      <defs><clipPath id="sq"><rect x={P} y={P} width={W} height={W} /></clipPath></defs>
      <rect x={P} y={P} width={W} height={W} fill="var(--c-subtle)" stroke="#CBD5E1" />
      {pts.length > 2 && <polygon clipPath="url(#sq)" points={pts.map(([a, b]) => `${x(a)},${y(b)}`).join(" ")} fill="color-mix(in srgb, var(--c-pos) 14%, white)" />}
      <rect x={x(r.box.a[0])} y={y(r.box.b[1])} width={Math.max(1, (r.box.a[1] - r.box.a[0]) * W)} height={Math.max(1, (r.box.b[1] - r.box.b[0]) * W)} fill="none" stroke="var(--c-brand)" strokeWidth={2} strokeDasharray="5 3" />
      <line clipPath="url(#sq)" x1={x(p0.a)} y1={y(p0.b)} x2={x(p1.a)} y2={y(p1.b)} stroke="var(--c-ink)" strokeWidth={1.8} />
      {r.mar_point.a != null && r.mar_point.b != null && <circle cx={x(r.mar_point.a)} cy={y(r.mar_point.b)} r={5} fill="var(--c-brand)" stroke="white" strokeWidth={1.5} />}
      {[0, 0.5, 1].map((v) => (
        <g key={v} fontSize={10} fill="#64748B">
          <text x={x(v)} y={P + W + 14} textAnchor="middle">{v * 100}%</text>
          <text x={P - 5} y={y(v) + 3} textAnchor="end">{v * 100}%</text>
        </g>
      ))}
      <text x={P + W / 2} y={P + W + 28} textAnchor="middle" fontSize={11} fill="#526174">{r.groups[0]} non-respondent rate</text>
      <text x={11} y={P + W / 2} textAnchor="middle" fontSize={11} fill="#526174" transform={`rotate(-90 11 ${P + W / 2})`}>{r.groups[1]} non-respondent rate</text>
    </svg>
  );
}

export default function Sensitivity() {
  const { analysis: a, claim, mapping, assumptions } = useInv();
  const [threshold, setThreshold] = useState<number | null>(null);
  const [res, setRes] = useState<SensResult | null>(null);
  const [resolution, setResolution] = useState(25);
  const [pair, setPair] = useState<[string, string] | null>(null);
  const [ranges, setRanges] = useState<Record<string, [string, string]>>({});
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const seq = useRef(0);
  const ready = !!a && !!claim && claim.status === "confirmed" && !!claim.threshold && (a.bounds.kind === "binary_proportion" || a.bounds.kind === "count");
  useEffect(() => { setThreshold(claim?.threshold?.value ?? null); }, [claim?.threshold?.value]);
  const rangeKey = JSON.stringify(ranges);

  useEffect(() => {
    if (!ready) return;
    const my = ++seq.current;
    setBusy(true);
    const t = setTimeout(() => {
      const groups = Object.entries(ranges).filter(([, [lo, hi]]) => lo !== "" && hi !== "").map(([name, [lo, hi]]) => ({ name, rate_range: [Number(lo) / 100, Number(hi) / 100] }));
      api.post<SensResult>("/api/sensitivity/plan", { analysis: { claim, mapping, assumptions }, threshold, resolution, pair, groups })
        .then((r) => { if (my === seq.current) { setRes(r); setErr(null); } })
        .catch((e: ApiError) => { if (my === seq.current) setErr(e.message); })
        .finally(() => { if (my === seq.current) setBusy(false); });
    }, 250);
    return () => clearTimeout(t);
  }, [ready, a?.input_hash, claim, mapping, assumptions, threshold, resolution, pair?.join("|"), rangeKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const names = res?.problem.groups.map((g) => g.name) ?? [];
  const rowLabel = useMemo(() => Object.fromEntries((res?.models ?? []).map((m) => [m.id, m.label])), [res]);

  if (!a || !claim) return (<div><PageHeader title="Sensitivity Laboratory" /><NeedsAnalysis /></div>);
  if (!ready) return (<div><PageHeader title="Sensitivity Laboratory" /><Note tone="warn">The laboratory needs a confirmed binary-outcome claim with a decision threshold.</Note></div>);
  const op = claim.threshold?.operator ?? ">=";
  const tpct = (threshold ?? 0) * 100;

  return (
    <div>
      <PageHeader title="Sensitivity Laboratory"
        subtitle="How the verdict depends on what you assume about the people whose outcomes are missing. Every value is computed exactly from the evidence; no chart uses illustrative data." />

      <div className="grid lg:grid-cols-[minmax(0,320px)_minmax(0,1fr)] gap-4 items-start">
        <div className="space-y-4 order-2 lg:order-1">
          <Card title="Decision threshold">
            <div className="flex items-center gap-3">
              <input type="range" className="flex-1" min={0} max={100} step={0.5} aria-label="Decision threshold" value={tpct} onChange={(e) => setThreshold(Number(e.target.value) / 100)} />
              <span className="num font-semibold w-[72px] text-right">{opText[op] ?? op} {tpct.toFixed(1)}%</span>
            </div>
            {claim.threshold && threshold !== claim.threshold.value && <button className="btn-ghost btn-sm mt-1" onClick={() => setThreshold(claim.threshold!.value)}>Reset to the claim's {(claim.threshold.value * 100).toFixed(1)}%</button>}
          </Card>
          <Card title="Your rate ranges" subtitle="Optional: what share of each group's non-respondents could be positive. Intersected with the confirmed ranges.">
            <table className="tbl tbl-compact">
              <thead><tr><th>Group</th><th className="text-right">From %</th><th className="text-right">To %</th></tr></thead>
              <tbody>
                {names.map((n) => (
                  <tr key={n}>
                    <td className="[overflow-wrap:anywhere] text-[0.8125rem]">{n}</td>
                    {[0, 1].map((k) => (
                      <td key={k} className="text-right">
                        <input className="input h-7 w-[58px] px-1.5 num text-right" type="number" min={0} max={100} step={1} placeholder={k ? "100" : "0"} aria-label={`${n} non-respondent rate ${k ? "upper" : "lower"} bound, percent`}
                          value={ranges[n]?.[k] ?? ""} onChange={(e) => setRanges((r) => { const cur: [string, string] = [...(r[n] ?? ["", ""])] as [string, string]; cur[k] = e.target.value; return { ...r, [n]: cur }; })} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            {Object.keys(ranges).length > 0 && <button className="btn-ghost btn-sm mt-1" onClick={() => setRanges({})}>Clear ranges</button>}
          </Card>
          <Card title="Resolution">
            <label className="label" htmlFor="sens-res">Grid points per axis</label>
            <select id="sens-res" className="select" value={resolution} onChange={(e) => setResolution(Number(e.target.value))}>
              {[13, 25, 41, 61].map((r) => <option key={r} value={r}>{r} × {r}</option>)}
            </select>
            {names.length > 1 && (
              <>
                <label className="label mt-3 block" htmlFor="sens-pair">Two-way surface: groups</label>
                <select id="sens-pair" className="select" value={(pair ?? res?.surface?.groups ?? []).join("|")} onChange={(e) => { const [x, y] = e.target.value.split("|"); setPair([x, y]); }}>
                  {names.flatMap((x, i) => names.slice(i + 1).map((y) => <option key={`${x}|${y}`} value={`${x}|${y}`}>{x} × {y}</option>))}
                </select>
              </>
            )}
            <p className="text-[0.75rem] text-muted mt-2">Results are cached per setting; finer grids take longer.</p>
          </Card>
        </div>

        <div className="space-y-4 min-w-0 order-1 lg:order-2">
          {err && <Note tone="crit">{err}</Note>}
          {busy && !res && <Spinner label="Computing sensitivity" />}
          {res && (
            <>
              <section className="card card-pad" aria-label="What changes the verdict" role="status">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="h-sec">Which assumptions change the verdict</h2>
                  <span className="text-[0.75rem] text-ink2 num">{res.engine} · {res.execution_ms.toFixed(0)} ms{busy ? " · updating…" : ""}</span>
                </div>
                <ul className="mt-2 space-y-1 list-disc pl-5 text-[0.875rem] text-ink">{res.explanation.map((e) => <li key={e}>{e}</li>)}</ul>
                <p className="text-[0.75rem] text-ink2 mt-2">{res.mechanism_note}</p>
              </section>

              <Card title="Bounds under each assumption" subtitle={`Bars: identification intervals. Dots: expected rate under a point assumption. Line: threshold ${tpct.toFixed(1)}%.`}>
                <div className="space-y-2.5">
                  {res.models.map((m) => (
                    <div key={m.id} className="grid grid-cols-[minmax(0,1fr)] sm:grid-cols-[180px_minmax(0,1fr)_96px] gap-x-3 gap-y-1 items-center">
                      <div className="min-w-0"><div className="text-[0.8125rem] font-medium text-ink flex items-center gap-1">{m.label}<InfoTip label={`About ${m.label}`}>{m.assumption}</InfoTip></div>
                        <div className="text-[0.75rem] text-ink2 num">{m.lo_pct == null ? m.message : m.kind === "point" ? `${m.lo_pct.toFixed(1)}%` : `${m.lo_pct.toFixed(1)}–${m.hi_pct!.toFixed(1)}% · width ${m.width_pp!.toFixed(1)} pp`}</div></div>
                      <Track m={m} t={tpct} />
                      <span className="text-[0.75rem] font-semibold sm:text-right" style={{ color: VERD[m.verdict].fg }}>{VERD[m.verdict].label}</span>
                    </div>
                  ))}
                </div>
                {res.models.some((m) => m.conflicts_with_confirmed && m.conflicts_with_confirmed.length > 0) && (
                  <Note tone="warn">The expected counts under {res.models.filter((m) => m.conflicts_with_confirmed?.length).map((m) => m.label).join(" and ")} fall outside your confirmed range for {[...new Set(res.models.flatMap((m) => m.conflicts_with_confirmed ?? []))].join(", ")}: that assumption contradicts what you confirmed.</Note>
                )}
                <p className="text-[0.75rem] text-ink2 mt-2">{res.interval_note}</p>
                {res.confidence_interval && <p className="text-[0.75rem] text-muted mt-1">For comparison, a different quantity: {res.confidence_interval.label} {res.confidence_interval.lo_pct.toFixed(1)}%–{res.confidence_interval.hi_pct.toFixed(1)}% (n = {res.confidence_interval.n}).</p>}
              </Card>

              <Card title="Assumption versus verdict" subtitle="The same assumptions against nearby thresholds." pad={false}>
                <div className="overflow-x-auto">
                  <table className="tbl tbl-compact" aria-label="Verdict by assumption and threshold">
                    <thead><tr><th>Assumption</th>{res.matrix.thresholds_pct.map((t) => <th key={t} className={`text-center num ${Math.abs(t - tpct) < 1e-6 ? "text-ink" : ""}`}>{opText[op] ?? op} {t.toFixed(t % 1 ? 1 : 0)}%</th>)}</tr></thead>
                    <tbody>
                      {res.matrix.rows.map((r) => (
                        <tr key={r.id}>
                          <td className="min-w-[150px]">{rowLabel[r.id]}</td>
                          {r.cells.map((c, i) => <td key={i} className="text-center p-1"><span className="inline-block rounded px-1.5 py-0.5 text-[0.6875rem] font-semibold whitespace-nowrap" style={{ background: VERD[c].bg, color: VERD[c].fg }}>{VERD[c].label}</span></td>)}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>

              <div className="grid xl:grid-cols-2 gap-4">
                <Card title="Sensitivity heatmap" subtitle="Odds ratio for non-respondents (all groups) against the threshold. Green: condition met.">
                  <div className="flex gap-2">
                    <div className="flex flex-col justify-between text-[0.6875rem] text-muted num py-0.5 text-right w-[34px]" aria-hidden>
                      <span>{gtext(res.heatmap.gammas[res.heatmap.gammas.length - 1])}</span><span>×1</span><span>{gtext(res.heatmap.gammas[0])}</span>
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="grid gap-px bg-white" style={{ gridTemplateColumns: `repeat(${res.heatmap.thresholds.length}, minmax(0, 1fr))` }} role="img"
                        aria-label="Heatmap of verdict by odds ratio and threshold">
                        {[...res.heatmap.met].reverse().map((row, i) => row.map((c, j) => (
                          <div key={`${i}-${j}`} className="aspect-square" style={{ background: c == null ? "var(--c-subtle)" : c ? "color-mix(in srgb, var(--c-pos) 55%, white)" : "color-mix(in srgb, var(--c-neg) 40%, white)" }} />
                        )))}
                      </div>
                      <div className="flex justify-between text-[0.6875rem] text-muted num mt-1"><span>0%</span><span>threshold</span><span>100%</span></div>
                    </div>
                  </div>
                  <p className="text-[0.75rem] text-ink2 mt-2">Odds ratio 1 is MAR. {res.tipping.odds_ratio?.exists ? `At this threshold the verdict flips at an odds ratio of ${res.tipping.odds_ratio.gamma!.toPrecision(3)}.` : "At this threshold no odds ratio in range flips the verdict."}</p>
                </Card>

                {res.surface && (
                  <Card title="Tipping-point surface" subtitle={`Odds ratios in ${res.surface.groups[0]} (rows) and ${res.surface.groups[1]} (columns); other groups at MAR.`}>
                    <div className="flex gap-2">
                      <div className="flex flex-col justify-between text-[0.6875rem] text-muted num py-0.5 text-right w-[34px]" aria-hidden>
                        <span>{gtext(res.surface.gammas[res.surface.gammas.length - 1])}</span><span>×1</span><span>{gtext(res.surface.gammas[0])}</span>
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="grid gap-px bg-white" style={{ gridTemplateColumns: `repeat(${res.surface.gammas.length}, minmax(0, 1fr))` }} role="img" aria-label="Margin over the threshold by two groups' odds ratios">
                          {[...res.surface.margin_pp].reverse().map((row, i) => row.map((v, j) => {
                            const s = v == null ? 0 : Math.min(1, Math.abs(v) / 10);
                            const ok = v != null && (op.startsWith(">") ? v >= 0 : v <= 0);
                            return <div key={`${i}-${j}`} className="aspect-square" title={v == null ? "" : `${v.toFixed(1)} pp`}
                              style={{ background: v == null ? "var(--c-subtle)" : `color-mix(in srgb, var(${ok ? "--c-pos" : "--c-neg"}) ${Math.round(18 + 60 * s)}%, white)` }} />;
                          }))}
                        </div>
                        <div className="flex justify-between text-[0.6875rem] text-muted num mt-1"><span>{gtext(res.surface.gammas[0])}</span><span>×1</span><span>{gtext(res.surface.gammas[res.surface.gammas.length - 1])}</span></div>
                      </div>
                    </div>
                    <p className="text-[0.75rem] text-ink2 mt-2">Darker cells are further from the threshold (up to 10 pp). {res.surface.note}</p>
                  </Card>
                )}
              </div>

              <div className="grid xl:grid-cols-2 gap-4">
                {res.region && (
                  <Card title="Feasible region and decision boundary" subtitle={res.region.note}>
                    <div className="flex justify-center"><Region r={res.region} tpct={tpct} /></div>
                    <div className="flex flex-wrap gap-3 text-[0.75rem] text-ink2 mt-1">
                      <span className="flex items-center gap-1.5"><span className="inline-block w-4 h-0 border-t-2 border-dashed border-brand" />confirmed ranges</span>
                      <span className="flex items-center gap-1.5"><span className="inline-block w-3 h-3 rounded-full bg-brand" />MAR</span>
                      <span className="flex items-center gap-1.5"><span className="inline-block w-3 h-3 rounded-sm" style={{ background: "color-mix(in srgb, var(--c-pos) 14%, white)" }} />meets the condition</span>
                    </div>
                  </Card>
                )}
                <Card title="Subgroup sensitivity" subtitle="Range of the overall rate when only one group's unknown outcomes vary (others at MAR).">
                  <div className="space-y-2.5">
                    {res.subgroups.map((s) => (
                      <div key={s.group}>
                        <div className="flex flex-wrap items-baseline justify-between gap-2 text-[0.8125rem]">
                          <span className="font-medium text-ink">{s.group}</span>
                          <span className="num text-ink2 text-[0.75rem]">{s.rate_lo_pct.toFixed(1)}–{s.rate_hi_pct.toFixed(1)}% · swing {s.swing_pp.toFixed(1)} pp</span>
                        </div>
                        <div className="relative h-3 rounded bg-subtle mt-0.5">
                          <div className="absolute top-0 bottom-0 w-px bg-ink" style={{ left: `${tpct}%` }} />
                          <div className="absolute top-0.5 bottom-0.5 rounded-sm" style={{ left: `${s.rate_lo_pct}%`, width: `${Math.max(0.6, s.swing_pp)}%`, background: s.changes_verdict ? "var(--c-warn)" : "var(--c-brand)" }} />
                        </div>
                        <div className="text-[0.75rem] text-ink2 mt-0.5">{s.changes_verdict ? <Badge tone="warn">Can change the verdict alone</Badge> : <span>Cannot change the verdict alone</span>}
                          {s.tipping_gamma?.exists && s.tipping_gamma.gamma != null && <span className="ml-2 num">flips at odds ratio {s.tipping_gamma.gamma.toPrecision(3)}</span>}
                          {s.odds_model_degenerate && <span className="ml-2">odds model cannot move this group</span>}</div>
                      </div>
                    ))}
                  </div>
                </Card>
              </div>

              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex-1 min-w-[240px] space-y-2">{res.notes.map((n) => <Note key={n} tone="warn">{n}</Note>)}</div>
                <button className="btn-secondary btn-sm" onClick={() => download("sensitivity.json", JSON.stringify({ engine: res.engine, problem: res.problem, models: res.models, matrix: res.matrix, tipping: res.tipping, subgroups: res.subgroups }, null, 2), "application/json")}><Download size={14} />Export</button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
