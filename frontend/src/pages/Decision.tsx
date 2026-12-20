import { Download } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, InfoTip, NeedsAnalysis, Note, PageHeader, Spinner } from "../components/ui";
import { api, ApiError, download } from "../lib/api";
import { int, opText } from "../lib/format";
import { useInv } from "../state/Investigation";

type Objective = "worst_case" | "expected";
type ActionId = "approve" | "reject" | "collect";
interface Strategy { id: ActionId; label: string; cost: number; residual: number; total: number; worst_case?: number; plan?: Record<string, number>; collection_cost?: number; delay_cost?: number }
interface DGroupOut { name: string; m: number; lo: number; hi: number; cost: number; capacity: number; p: string | null }
interface DecResult {
  engine: string; objective: Objective; search: string; approximate: boolean; plans_evaluated: number; execution_ms: number;
  identification: { T_min: number; T_max: number; N: number; boundary: number; op: string; met_in_all: boolean; met_in_none: boolean; rate_min: number; rate_max: number };
  strategies: Strategy[]; recommended: ActionId; ties: ActionId[]; pareto: { cost: number; residual: number; total: number; plan: Record<string, number> | null }[];
  pareto_points: number; dominance: string; probability_condition_met: number | null; regret_note: string; model_note: string; plan_search_note: string | null;
  frontier?: { budget: number; best_total: number; best_residual: number }[];
  sensitivity?: { loss_scales: string[]; regions: ActionId[][]; cost_switch: { cost_multiplier: string; recommendation: ActionId } | null; note: string };
  problem: { groups: DGroupOut[] };
}

const ACT: Record<ActionId, { label: string; short: string; color: string; soft: string }> = {
  approve: { label: "Approve now", short: "Approve", color: "var(--c-pos)", soft: "color-mix(in srgb, var(--c-pos) 14%, white)" },
  reject: { label: "Reject now", short: "Reject", color: "var(--c-neg)", soft: "color-mix(in srgb, var(--c-neg) 12%, white)" },
  collect: { label: "Collect evidence, then decide", short: "Collect", color: "var(--c-brand)", soft: "var(--c-brand-soft)" },
};
const fmt = (v: number) => (Number.isInteger(v) ? int(v) : v.toLocaleString(undefined, { maximumFractionDigits: 1 }));
const scaleText = (s: string) => (s.includes("/") ? `×${s.replace("1/", "1⁄")}` : `×${s}`);

function NumField({ label, value, onChange, hint, min = 0 }: { label: string; value: number; onChange: (v: number) => void; hint?: string; min?: number }) {
  const id = useId();
  return (
    <div>
      <div className="flex items-center gap-1"><label htmlFor={id} className="label">{label}</label>{hint && <InfoTip label={`About ${label.toLowerCase()}`}>{hint}</InfoTip>}</div>
      <input id={id} className="input num h-8" type="number" min={min} value={value}
        onChange={(e) => { const v = Math.max(min, Math.round(Number(e.target.value))); if (Number.isFinite(v)) onChange(v); }} />
    </div>
  );
}

export default function Decision() {
  const { analysis: a, claim, mapping, assumptions } = useInv();
  const [objective, setObjective] = useState<Objective>("worst_case");
  const [fa, setFa] = useState(5000);
  const [fr, setFr] = useState(2000);
  const [pa, setPa] = useState(0);
  const [pr, setPr] = useState(0);
  const [delay, setDelay] = useState(250);
  const [budget, setBudget] = useState<number | null>(null);
  const [cost, setCost] = useState<Record<string, number>>({});
  const [cap, setCap] = useState<Record<string, number>>({});
  const [prob, setProb] = useState<Record<string, string>>({});
  const [res, setRes] = useState<DecResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const seq = useRef(0);
  const ready = !!a && !!claim && claim.status === "confirmed" && !!claim.threshold && (a.bounds.kind === "binary_proportion" || a.bounds.kind === "count");
  const groupNames = res?.problem.groups.map((g) => g.name) ?? [];
  const probMissing = objective === "expected" && groupNames.some((n) => !prob[n]);

  useEffect(() => {
    if (!ready) return;
    if (probMissing && res) return;
    const my = ++seq.current;
    setBusy(true);
    const t = setTimeout(() => {
      const names = new Set([...Object.keys(cost), ...Object.keys(cap), ...Object.keys(prob), ...groupNames]);
      api.post<DecResult>("/api/decision/plan", {
        analysis: { claim, mapping, assumptions }, objective: probMissing ? "worst_case" : objective,
        fixed_false_approve: fa, per_outcome_false_approve: pa, fixed_false_reject: fr, per_outcome_false_reject: pr,
        delay_cost: delay, budget,
        groups: [...names].map((n) => ({ name: n, cost: cost[n] ?? null, capacity: cap[n] ?? null, p: objective === "expected" ? prob[n] ?? null : null })),
      }).then((r) => { if (my === seq.current) { setRes(r); setErr(null); } })
        .catch((e: ApiError) => { if (my === seq.current) { setErr(e.message); } })
        .finally(() => { if (my === seq.current) setBusy(false); });
    }, 300);
    return () => clearTimeout(t);
  }, [ready, a?.input_hash, claim, mapping, assumptions, objective, fa, fr, pa, pr, delay, budget, JSON.stringify(cost), JSON.stringify(cap), JSON.stringify(prob)]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!a || !claim) return (<div><PageHeader title="Decision Strategy Optimizer" /><NeedsAnalysis /></div>);
  if (!ready) return (<div><PageHeader title="Decision Strategy Optimizer" /><Note tone="warn">The decision optimizer needs a confirmed binary-outcome claim with a decision threshold (for example "at least 80% satisfied").</Note></div>);

  const fullCost = res ? res.problem.groups.reduce((s, g) => s + g.cost * g.capacity, 0) : 0;
  const best = res?.strategies.find((s) => s.id === res.recommended);
  const imm = res ? Math.min(...res.strategies.filter((s) => s.id !== "collect").map((s) => s.total)) : 0;
  const collect = res?.strategies.find((s) => s.id === "collect");
  const lossWord = res?.objective === "expected" ? "expected loss" : "worst-case loss";
  const id = res?.identification;
  const op = claim.threshold?.operator ?? ">=";

  return (
    <div>
      <PageHeader title="Decision Strategy Optimizer"
        subtitle="Compares approving now, rejecting now, and collecting evidence first. Collection is judged by its cost plus the loss still possible after seeing the evidence, never by its cost alone." />

      <div className="grid lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)] gap-4 items-start">
        <div className="space-y-4 order-2 lg:order-1">
          <Card title="How to judge strategies">
            <fieldset>
              <legend className="sr-only">Objective</legend>
              {([["worst_case", "Worst case (robust)", "The largest loss in any world consistent with the evidence and confirmed ranges, including the worst results the collected evidence could show. Uses no probabilities."],
                 ["expected", "Expected loss", "Average loss under a probability you enter for each group's unknown outcomes. An assumption, not a finding."]] as const).map(([v, l, h]) => (
                <label key={v} className={`flex gap-2 rounded-md border px-2.5 py-2 mb-1.5 cursor-pointer ${objective === v ? "border-brand bg-brand-soft" : "border-line hover:bg-subtle"}`}>
                  <input type="radio" name="dobjective" className="mt-0.5" checked={objective === v} onChange={() => setObjective(v)} />
                  <span><span className="block text-[0.8125rem] font-medium text-ink">{l}</span><span className="block text-[0.75rem] text-ink2">{h}</span></span>
                </label>
              ))}
            </fieldset>
            <p className="text-[0.75rem] text-muted mt-1">Minimax regret gives the same ranking here <InfoTip>{res?.regret_note ?? "In every feasible world one immediate action is correct and costs nothing, so the best possible loss in hindsight is 0 and regret equals loss."}</InfoTip></p>
          </Card>

          <Card title="Cost of a wrong decision" subtitle="In any unit you choose (money, hours, harm points). Correct decisions cost 0.">
            <div className="grid grid-cols-2 gap-3">
              <NumField label="Wrong approval" value={fa} onChange={setFa} hint="Loss if you approve but the condition is actually not met." />
              <NumField label="Wrong rejection" value={fr} onChange={setFr} hint="Loss if you reject but the condition is actually met." />
              <NumField label="+ per outcome short" value={pa} onChange={setPa} hint="Extra loss per outcome by which the true count misses the threshold, for a wrong approval." />
              <NumField label="+ per outcome over" value={pr} onChange={setPr} hint="Extra loss per outcome by which the true count clears the threshold, for a wrong rejection." />
              <NumField label="Delay cost" value={delay} onChange={setDelay} hint="Charged once if you collect evidence before deciding." />
            </div>
          </Card>

          <Card title="Evidence collection">
            <div className="flex items-center justify-between gap-2">
              <span className="label">Budget</span>
              <label className="flex items-center gap-1.5 text-[0.75rem] text-ink2"><input type="checkbox" checked={budget === null} onChange={(e) => setBudget(e.target.checked ? null : Math.round(fullCost / 2))} />No limit</label>
            </div>
            {budget !== null && (
              <div className="flex items-center gap-3">
                <input type="range" className="flex-1" min={0} max={Math.max(1, fullCost)} step={Math.max(1, Math.round(fullCost / 200))} value={budget} aria-label="Collection budget" onChange={(e) => setBudget(Number(e.target.value))} />
                <span className="num font-semibold w-[64px] text-right">{int(budget)}</span>
              </div>
            )}
            {res && (
              <div className="overflow-x-auto mt-3">
                <table className="tbl tbl-compact">
                  <thead><tr><th>Group</th><th className="text-right hidden sm:table-cell">Unknown</th><th className="text-right">Cost each</th><th className="text-right">Max <span className="font-normal text-muted">(of unknown)</span></th>{objective === "expected" && <th className="text-right">P(positive)</th>}</tr></thead>
                  <tbody>
                    {res.problem.groups.map((g) => (
                      <tr key={g.name}>
                        <td className="max-w-[110px] text-[0.8125rem] [overflow-wrap:anywhere] [word-break:normal]">{g.name}</td>
                        <td className="text-right num hidden sm:table-cell">{int(g.m)}</td>
                        <td className="text-right"><input className="input h-7 w-[52px] px-1.5 num text-right [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none" type="number" min={0} aria-label={`Collection cost per outcome in ${g.name}`} value={cost[g.name] ?? g.cost}
                          onChange={(e) => { const v = Math.max(0, Math.round(Number(e.target.value))); if (Number.isFinite(v)) setCost((c) => ({ ...c, [g.name]: v })); }} /></td>
                        <td className="text-right"><input className="input h-7 w-[58px] px-1.5 num text-right [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none" type="number" min={0} max={g.m} aria-label={`Maximum collectable in ${g.name}`} value={cap[g.name] ?? g.capacity}
                          onChange={(e) => { const v = Math.max(0, Math.min(g.m, Math.round(Number(e.target.value)))); if (Number.isFinite(v)) setCap((c) => ({ ...c, [g.name]: v })); }} /></td>
                        {objective === "expected" && <td className="text-right"><input className="input h-7 w-[56px] num text-right" type="text" inputMode="decimal" placeholder="0.5" aria-label={`Probability positive in ${g.name}`} value={prob[g.name] ?? ""}
                          onChange={(e) => { const v = e.target.value.trim(); setProb((p) => ({ ...p, [g.name]: v })); }} /></td>}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {probMissing && <Note tone="warn">Enter a probability for every group to compute expected loss. Until then the worst case is shown.</Note>}
          </Card>
        </div>

        <div className="space-y-4 min-w-0 order-1 lg:order-2">
          {err && <Note tone="crit">{err}</Note>}
          {busy && !res && <Spinner label="Evaluating strategies" />}
          {res && best && id && (
            <>
              <section className="card card-pad border-t-4" style={{ borderTopColor: ACT[res.recommended].color }} role="status" aria-label="Recommended strategy">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="label">Lowest {lossWord} under these settings</div>
                  <span className="text-[0.75rem] text-ink2 num">{res.engine} · {res.plans_evaluated.toLocaleString()} plans · {res.execution_ms.toFixed(0)} ms{busy ? " · updating…" : ""}</span>
                </div>
                <h2 className="text-[1.375rem] font-semibold text-ink mt-0.5">{ACT[res.recommended].label}</h2>
                <p className="text-[0.875rem] text-ink mt-1">
                  {res.recommended === "collect" && best.plan
                    ? <>Collect {Object.entries(best.plan).filter(([, v]) => v > 0).map(([k, v]) => `${int(v)} in ${k}`).join(", ")}, then decide. Total {lossWord} {fmt(best.total)} ({fmt(best.collection_cost ?? 0)} collection + {fmt(best.delay_cost ?? 0)} delay + {fmt(best.residual)} still at risk), against {fmt(imm)} for the best immediate decision.</>
                    : <>{lossWord[0].toUpperCase() + lossWord.slice(1)} {fmt(best.total)}.{collect ? <> The best collection plan would total {fmt(collect.total)} ({fmt(collect.cost)} spent + {fmt(collect.residual)} still at risk).</> : null}</>}
                </p>
                <div className="flex flex-wrap gap-1.5 mt-2">
                  {res.ties.length > 1 && <Badge tone="warn">Tied with {res.ties.filter((t) => t !== res.recommended).map((t) => ACT[t].short.toLowerCase()).join(", ")}</Badge>}
                  {res.approximate ? <Badge tone="warn">Candidate plan search</Badge> : <Badge tone="brand">Exhaustive plan search</Badge>}
                  <Badge tone="neutral">Conditional on your costs</Badge>
                </div>
                <p className="text-[0.75rem] text-ink2 mt-2">Decision support for the costs and assumptions entered, not general business advice. Collecting evidence does not guarantee a favourable result.</p>
              </section>

              <Card title="Strategy comparison" subtitle={`Totals are ${lossWord}: spending plus what is still at risk.`} pad={false}>
                <div className="overflow-x-auto">
                  <table className="tbl tbl-compact sm:text-[0.875rem]">
                    <thead><tr><th>Strategy</th><th className="text-right">Spent<span className="hidden sm:inline"> (collection + delay)</span></th><th className="text-right">Still at risk</th><th className="text-right">Total</th></tr></thead>
                    <tbody>
                      {res.strategies.map((s) => (
                        <tr key={s.id} className={s.id === res.recommended ? "bg-subtle" : ""}>
                          <td><span className="inline-block w-2.5 h-2.5 rounded-sm mr-2 align-middle" style={{ background: ACT[s.id].color }} />{s.label}
                            {s.plan && <div className="text-[0.75rem] text-ink2">{Object.entries(s.plan).filter(([, v]) => v > 0).map(([k, v]) => `${k} ${int(v)}`).join(" · ")}</div>}</td>
                          <td className="text-right num whitespace-nowrap">{fmt(s.cost)}{s.id === "collect" && <div className="text-[0.75rem] text-muted">{fmt(s.collection_cost ?? 0)} + {fmt(s.delay_cost ?? 0)}</div>}</td>
                          <td className="text-right num">{fmt(s.residual)}</td>
                          <td className={`text-right num font-semibold ${s.id === res.recommended ? "text-ink" : "text-ink2"}`}>{fmt(s.total)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>

              <div className="grid xl:grid-cols-2 gap-4">
                <Card title="Loss against budget" subtitle={`Best total ${lossWord} if collection may spend up to each budget.`}>
                  {res.frontier && res.frontier.length > 1 ? (
                    <div className="h-[220px]">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={res.frontier} margin={{ top: 8, right: 12, bottom: 22, left: 4 }}>
                          <CartesianGrid stroke="#E8EEF4" />
                          <XAxis dataKey="budget" type="number" domain={[0, "dataMax"]} tick={{ fontSize: 11, fill: "#64748B" }} tickCount={4}
                            tickFormatter={(v) => int(v)} label={{ value: "Collection budget", position: "insideBottom", offset: -12, fontSize: 11, fill: "#526174" }} />
                          <YAxis domain={[0, "auto"]} tick={{ fontSize: 11, fill: "#64748B" }} width={52} tickFormatter={(v) => (v >= 10000 ? `${Math.round(v / 1000)}k` : `${v}`)} />
                          <Tooltip formatter={(v: number, n: string) => [fmt(v), n === "best_total" ? "Best total" : "Still at risk"]} labelFormatter={(l) => `Budget ${int(Number(l))}`} />
                          <ReferenceLine y={imm} stroke="#925721" strokeDasharray="5 4" label={{ value: "best immediate", position: "insideTopRight", fontSize: 10, fill: "#925721" }} />
                          {budget !== null && <ReferenceLine x={budget} stroke="#4B3F72" />}
                          <Line type="stepAfter" dataKey="best_residual" stroke="#94A3B8" strokeDasharray="3 3" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                          <Line type="stepAfter" dataKey="best_total" stroke="#244B65" strokeWidth={2.4} dot={false} isAnimationActive={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  ) : <p className="text-[0.8125rem] text-ink2">No collection plan is possible with these limits.</p>}
                  <p className="text-[0.75rem] text-muted mt-1">Solid: total including spending. Dotted: loss still at risk after collecting. {res.pareto_points <= 2 && res.objective === "worst_case" ? "In the worst case, partial collection here cannot rule out an unfavourable world, so only collecting enough to settle the question lowers the risk." : ""}</p>
                </Card>

                {res.sensitivity && (
                  <Card title="Decision regions" subtitle="Recommendation if the two error costs were scaled. Rows: wrong-approval cost. Columns: wrong-rejection cost.">
                    <div className="overflow-x-auto">
                      <table className="text-[0.75rem] num mx-auto" aria-label="Recommendation by scaled error costs">
                        <thead><tr><th className="p-1"><span className="sr-only">Wrong-approval scale</span></th>{res.sensitivity.loss_scales.map((s) => <th key={s} className="p-1 font-medium text-ink2">{scaleText(s)}</th>)}</tr></thead>
                        <tbody>
                          {res.sensitivity.regions.map((row, i) => (
                            <tr key={i}>
                              <th className="p-1 text-right font-medium text-ink2">{scaleText(res.sensitivity!.loss_scales[i])}</th>
                              {row.map((c, j) => (
                                <td key={j} className="p-0.5">
                                  <div className={`w-[52px] h-7 rounded flex items-center justify-center font-medium ${i === 2 && j === 2 ? "ring-2 ring-ink" : ""}`} style={{ background: ACT[c].soft, color: ACT[c].color }} title={`${ACT[c].label} (approval ${scaleText(res.sensitivity!.loss_scales[i])}, rejection ${scaleText(res.sensitivity!.loss_scales[j])})`}>{ACT[c].short}</div>
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <p className="text-[0.75rem] text-ink2 mt-2">Outlined: your current costs. {res.sensitivity.cost_switch ? <>If collection cost {scaleText(res.sensitivity.cost_switch.cost_multiplier)} as much, the recommendation becomes <b>{ACT[res.sensitivity.cost_switch.recommendation].short.toLowerCase()}</b>.</> : "Scaling collection costs between ×1⁄8 and ×8 does not change the recommendation."}</p>
                  </Card>
                )}
              </div>

              <Card title="What the evidence allows">
                <p className="text-[0.8125rem] text-ink">
                  The true count lies between <b className="num">{int(id.T_min)}</b> and <b className="num">{int(id.T_max)}</b> of {int(id.N)} ({(id.rate_min * 100).toFixed(1)}%–{(id.rate_max * 100).toFixed(1)}%).
                  The condition {opText[op] ?? op} {((claim.threshold?.value ?? 0) * 100).toFixed(1)}% needs {op.startsWith(">") ? "at least" : "at most"} <b className="num">{int(id.boundary)}</b>.{" "}
                  {id.met_in_all ? "It holds in every feasible world." : id.met_in_none ? "It fails in every feasible world." : "It holds in some feasible worlds and fails in others."}
                </p>
                <p className="text-[0.75rem] text-ink2 mt-1 first-letter:uppercase">{res.dominance}.</p>
                {res.probability_condition_met != null && <p className="text-[0.75rem] text-ink2 mt-1">Under your probability model, the condition holds with probability {(res.probability_condition_met * 100).toFixed(1)}%.</p>}
              </Card>

              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="space-y-2 flex-1 min-w-[240px]">
                  <Note>{res.model_note}</Note>
                  {res.plan_search_note && <Note tone="warn">{res.plan_search_note}</Note>}
                </div>
                <button className="btn-secondary btn-sm" onClick={() => download("decision-strategy.json", JSON.stringify({ engine: res.engine, problem: res.problem, strategies: res.strategies, recommended: res.recommended, identification: res.identification, objective: res.objective, search: res.search }, null, 2), "application/json")}><Download size={14} />Export</button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
