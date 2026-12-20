import { Download, RotateCcw } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, InfoTip, NeedsAnalysis, Note, PageHeader, Spinner } from "../components/ui";
import { api, ApiError, download } from "../lib/api";
import { int, opText, pct } from "../lib/format";
import type { OptDecision, OptGroupConfig, OptimizerResult, OptObjective, OptStrategy } from "../lib/types";
import { useInv } from "../state/Investigation";

const OBJECTIVES: { id: OptObjective; label: string; hint: string }[] = [
  { id: "max_width_reduction", label: "Maximise guaranteed reduction", hint: "Spend up to the budget to remove as much worst-case uncertainty as possible." },
  { id: "min_cost_target_width", label: "Reach a target width", hint: "Cheapest plan that guarantees the interval is no wider than a target." },
  { id: "min_cost_decision_reachable", label: "Make a decision possible", hint: "Cheapest plan after which some outcome could settle the decision." },
];
const STRATEGY_LABEL: Record<OptStrategy["strategy"], string> = {
  optimized: "Optimized (exact)", cheapest_first: "Cheapest first", proportional: "Proportional to unknowns", random: "Random",
};
const pp = (x: number | null | undefined, d = 1) => (x == null ? "—" : `${(x * 100).toFixed(d)} pp`);
const hypBg = (c: string) => `repeating-linear-gradient(135deg, ${c} 0 6px, rgba(255,255,255,0.7) 6px 8px)`;

interface Saved { key: string; objective: OptObjective; budget: number | null; target: number | null; side: "met" | "not_met"; cfg: Record<string, OptGroupConfig>; illustrative: boolean; example?: string | null }

/** Number input that keeps its own draft text and commits a valid integer on change, blur or Enter. */
function NumCell({ value, onCommit, min = 0, max, label, placeholder, width = "w-[78px]" }: {
  value: number | null | undefined; onCommit: (v: number | null) => void; min?: number; max?: number; label: string; placeholder?: string; width?: string;
}) {
  const [draft, setDraft] = useState(value == null ? "" : String(value));
  useEffect(() => setDraft(value == null ? "" : String(value)), [value]);
  const parse = (s: string) => {
    if (s.trim() === "") return placeholder !== undefined ? null : undefined;
    const v = Math.round(Number(s));
    if (!Number.isFinite(v) || v < min || (max !== undefined && v > max)) return undefined;
    return v;
  };
  const bad = parse(draft) === undefined;
  return (
    <input aria-label={label} className={`input h-8 num ${width} ${bad ? "border-neg" : ""}`} type="number" inputMode="numeric" min={min} max={max}
      value={draft} placeholder={placeholder} aria-invalid={bad}
      onChange={(e) => { setDraft(e.target.value); const v = parse(e.target.value); if (v !== undefined) onCommit(v); }}
      onBlur={() => setDraft(value == null ? "" : String(value))} />
  );
}

/** One row of the uncertainty corridor: an interval on a 0–100% track with labels that never collide. */
function CorridorRow({ label, lo, hi, kind, note, threshold }: { label: ReactNode; lo: number; hi: number; kind: "now" | "neg" | "pos"; note: string; threshold: number | null }) {
  const style = kind === "now"
    ? { background: "var(--c-brand-soft)", borderColor: "var(--c-brand)" }
    : { background: hypBg(kind === "pos" ? "var(--c-hpos)" : "var(--c-hneg)"), borderColor: kind === "pos" ? "var(--c-pos)" : "var(--c-neg)" };
  const narrow = hi - lo < 0.3;
  const mid = Math.min(86, Math.max(14, ((lo + hi) / 2) * 100));
  return (
    <div className="mb-3">
      <div className="flex items-baseline justify-between gap-2 text-[0.75rem]">
        <span className="font-medium text-ink">{label}</span>
        <span className="num text-ink2 whitespace-nowrap">{note}</span>
      </div>
      <div className="relative h-6 mt-1 rounded bg-subtle">
        <div className="absolute inset-y-0 rounded border-[1.5px]" style={{ left: `${lo * 100}%`, width: `max(3px, ${(hi - lo) * 100}%)`, ...style }} />
        {threshold != null && <div className="absolute -top-1 -bottom-1 border-l-2 border-dashed border-warn" style={{ left: `${threshold * 100}%` }} aria-hidden />}
      </div>
      <div className="relative h-4 text-[0.6875rem] num text-ink2">
        {narrow
          ? <span className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${mid}%` }}>{pct(lo)} – {pct(hi)}</span>
          : <>
            <span className="absolute whitespace-nowrap" style={{ left: `${lo * 100}%` }}>{pct(lo)}</span>
            <span className="absolute whitespace-nowrap" style={{ right: `${100 - hi * 100}%` }}>{pct(hi)}</span>
          </>}
      </div>
    </div>
  );
}

function Corridor({ r, threshold, op }: { r: OptimizerResult; threshold: number | null; op?: string }) {
  const b = r.bounds;
  const feasible = r.status === "optimal";
  const desc = `Identification interval now ${pct(b.lower_now)} to ${pct(b.upper_now)}. After the plan the interval is at most ${pp(b.width_after)} wide: `
    + `${pct(b.if_all_negative[0])} to ${pct(b.if_all_negative[1])} if every collected outcome is negative, ${pct(b.if_all_positive[0])} to ${pct(b.if_all_positive[1])} if every one is positive.`;
  return (
    <div role="img" aria-label={desc}>
      <div className="relative">
        {threshold != null && (
          <div className="relative h-5 text-[0.6875rem] font-semibold text-warn" aria-hidden>
            <span className="absolute whitespace-nowrap" style={threshold > 0.6 ? { right: `${100 - threshold * 100}%` } : { left: `${threshold * 100}%` }}>
              {threshold > 0.6 ? <>threshold {opText[op ?? ">="]} {pct(threshold)} ┐</> : <>┌ threshold {opText[op ?? ">="]} {pct(threshold)}</>}
            </span>
          </div>
        )}
        <CorridorRow kind="now" label={r.groups.some((g) => g.L > 0 || g.U < g.unknown) ? "Now — worst case within the stated rate ranges" : "Now — worst case, no assumption"}
          lo={b.lower_now} hi={b.upper_now} note={`width ${pp(b.width_now)}`} threshold={threshold} />
        {feasible && <>
          <CorridorRow kind="neg" label="After the plan · if every collected outcome is negative" lo={b.if_all_negative[0]} hi={b.if_all_negative[1]} note={`≤ ${pp(b.width_after)}`} threshold={threshold} />
          <CorridorRow kind="pos" label="After the plan · if every collected outcome is positive" lo={b.if_all_positive[0]} hi={b.if_all_positive[1]} note={`≤ ${pp(b.width_after)}`} threshold={threshold} />
        </>}
      </div>
      <div className="flex justify-between text-[0.625rem] text-muted num mt-1" aria-hidden><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div>
    </div>
  );
}

function DecisionLines({ d, collected }: { d: OptDecision; collected: number }) {
  const cr = d.count_rules;
  const ge = d.rule.direction === "ge";
  const metRule = cr ? (ge ? cr.met_if_positives_at_least : cr.met_if_positives_at_most) : null;
  const notRule = cr ? (ge ? cr.not_met_if_positives_at_most : cr.not_met_if_positives_at_least) : null;
  const row = (ok: boolean, title: string, rule: ReactNode) => (
    <li className="flex gap-3 items-start py-2 border-b border-line last:border-0">
      <span className="mt-0.5">{ok ? <Badge tone="pos">possible</Badge> : <Badge tone="neg">impossible</Badge>}</span>
      <div className="min-w-0"><div className="text-[0.8125rem] font-medium">{title}</div><div className="text-[0.75rem] text-ink2">{rule}</div></div>
    </li>
  );
  return (
    <ul>
      {row(d.met_reachable, "Threshold met can become established", d.met_reachable
        ? (metRule != null ? <>only if {ge ? "at least" : "at most"} <b className="num">{int(metRule)}</b> of the {int(collected)} collected outcomes are positive</> : "for some outcome of the collected observations")
        : <>no outcome of these {int(collected)} observations settles it as met</>)}
      {row(d.not_met_reachable, "Threshold not met can become established", d.not_met_reachable
        ? (notRule != null ? <>only if {ge ? "at most" : "at least"} <b className="num">{int(notRule)}</b> of the {int(collected)} collected outcomes are positive</> : "for some outcome of the collected observations")
        : <>no outcome of these {int(collected)} observations settles it as not met</>)}
    </ul>
  );
}

export default function Optimizer() {
  const inv = useInv();
  const { analysis: a, claim, mapping, assumptions } = inv;
  const key = `${claim?.id ?? ""}|${mapping.observed_dataset_id ?? ""}|${mapping.reference_dataset_id ?? ""}|${claim?.group_column ?? ""}`;
  const saved = useMemo<Saved | null>(() => { try { const s = JSON.parse(localStorage.getItem("mw.optimizer") ?? "null") as Saved | null; return s && s.key === key ? s : null; } catch { return null; } }, [key]);
  const [objective, setObjective] = useState<OptObjective>(saved?.objective ?? "max_width_reduction");
  const [budget, setBudget] = useState<number | null>(saved?.budget ?? null);
  const [target, setTarget] = useState<number | null>(saved?.target ?? null);
  const [side, setSide] = useState<"met" | "not_met">(saved?.side ?? "met");
  const [cfg, setCfg] = useState<Record<string, OptGroupConfig>>(saved?.cfg ?? {});
  const [illustrative, setIllustrative] = useState(saved?.illustrative ?? false);
  const [example, setExample] = useState<string | null>(saved?.example ?? null);
  const [res, setRes] = useState<OptimizerResult | null>(null);
  const [curve, setCurve] = useState<OptimizerResult["budget_curve"]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const seq = useRef(0);
  const curveKey = useRef("");

  const firstKey = useRef(key);
  useEffect(() => {
    if (firstKey.current === key) return;
    firstKey.current = key;
    setCfg({}); setBudget(null); setTarget(null); setObjective("max_width_reduction"); setIllustrative(false); setExample(null); setRes(null); setCurve([]); curveKey.current = "";
  }, [key]);
  const m = a?.bounds.m ?? null;
  const widthNow = a?.bounds.width ?? null;
  useEffect(() => { if (budget == null && m != null) setBudget(Math.max(1, Math.round(m / 4))); }, [m, budget]);
  useEffect(() => { if (target == null && widthNow != null) setTarget(Math.round(widthNow * 500) / 1000); }, [widthNow, target]);
  useEffect(() => { localStorage.setItem("mw.optimizer", JSON.stringify({ key, objective, budget, target, side, cfg, illustrative, example } satisfies Saved)); },
    [key, objective, budget, target, side, cfg, illustrative, example]);

  const resFull = res ? res.groups.reduce((s, g) => s + g.cost * g.capacity, 0) : null;
  useEffect(() => { if (resFull != null && budget != null && budget > resFull) setBudget(resFull); }, [resFull, budget]);
  const ready = !!a && !!claim && claim.status === "confirmed" && budget != null && (a.bounds.kind === "binary_proportion" || a.bounds.kind === "count");
  useEffect(() => {
    if (!ready || !claim) return;
    const groups = Object.values(cfg);
    const ck = JSON.stringify([a!.input_hash, groups, objective === "max_width_reduction"]);
    const wantCurve = objective === "max_width_reduction" && ck !== curveKey.current;
    const my = ++seq.current;
    setBusy(true);
    const t = setTimeout(() => {
      api.post<OptimizerResult>("/api/optimizer/plan", {
        analysis: { claim, mapping, assumptions }, groups, budget, objective, target_width: objective === "min_cost_target_width" ? target : null,
        decision_side: side, illustrative, use_confirmed_group_bounds: true, budget_curve: wantCurve,
      }).then((r) => {
        if (my !== seq.current) return;
        setRes(r); setErr(null);
        if (wantCurve) { setCurve(r.budget_curve); curveKey.current = ck; }
        if (objective !== "max_width_reduction") { setCurve([]); curveKey.current = ""; }
      }).catch((e: ApiError) => { if (my === seq.current) { setErr(e.message); setRes(null); } })
        .finally(() => { if (my === seq.current) setBusy(false); });
    }, 250);
    return () => clearTimeout(t);
  }, [ready, a?.input_hash, claim, mapping, assumptions, cfg, budget, objective, target, side, illustrative]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!a || !claim) return (<div className="max-w-[1320px] mx-auto"><PageHeader title="Evidence Collection Optimizer" /><NeedsAnalysis /></div>);
  if (a.bounds.kind !== "binary_proportion" && a.bounds.kind !== "count") {
    return (<div className="max-w-[1320px] mx-auto"><PageHeader title="Evidence Collection Optimizer" /><Card><p className="text-ink2">The optimizer supports binary outcome claims (proportions, counts and threshold comparisons). This claim is a {claim.claim_type} claim.</p></Card></div>);
  }

  const thr = claim.threshold;
  const targetRecords = target != null && res ? Math.floor(target * res.population.N + 1e-9) : null;
  const fullCost = res ? res.groups.reduce((s, g) => s + g.cost * g.capacity, 0) : (m ?? 0);
  const weighted = res ? res.groups.some((g) => g.weight !== 1) : false;
  const opt = res?.optimal ?? null;
  const totalRec = res ? res.groups.reduce((s, g) => s + g.recommended, 0) : 0;
  const setG = (name: string, patch: Partial<OptGroupConfig>) =>
    setCfg((c) => {
      const g = res?.groups.find((x) => x.name === name);
      const base: OptGroupConfig = c[name] ?? { group: name, cost: g?.cost ?? 1, capacity: null, minimum: g?.minimum ?? 0, weight: g?.weight ?? 1, min_rate: null, max_rate: null };
      return { ...c, [name]: { ...base, ...patch } };
    });
  const confirmed = Object.fromEntries(assumptions.group_bounds.filter((b) => b.confirmed).map((b) => [b.group, b]));
  const reset = () => { setCfg({}); setExample(null); setObjective("max_width_reduction"); setIllustrative(false); setBudget(m != null ? Math.max(1, Math.round(m / 4)) : null); setTarget(widthNow != null ? Math.round(widthNow * 500) / 1000 : null); inv.toast("Optimizer reset"); };
  /** Illustrative constraints for exploring the optimizer: unequal costs, one required minimum and one assumed rate range. */
  const loadExample = () => {
    if (!res) return;
    const costs = [2, 3, 1, 4, 2, 3];
    const next: Record<string, OptGroupConfig> = {};
    res.groups.forEach((g, i) => { next[g.name] = { group: g.name, cost: costs[i % costs.length], capacity: null, minimum: 0, weight: 1, min_rate: null, max_rate: null }; });
    const byCost = [...res.groups].sort((x, y) => next[x.name].cost - next[y.name].cost || x.name.localeCompare(y.name));
    const cheap = byCost[0], dear = byCost[byCost.length - 1];
    next[cheap.name] = { ...next[cheap.name], min_rate: 0.5 };
    if (dear.name !== cheap.name) next[dear.name] = { ...next[dear.name], minimum: Math.round(dear.unknown * 0.1) };
    setCfg(next); setObjective("max_width_reduction");
    setExample(`Example constraints (illustrative, not part of the data): costs per follow-up of ${res.groups.map((g) => `${g.name} ${next[g.name].cost}`).join(", ")}; `
      + (dear.name !== cheap.name ? `at least ${next[dear.name].minimum} follow-ups required in ${dear.name}; ` : "")
      + `and an assumed 50–100% positive rate among ${cheap.name}'s unknown outcomes.`);
  };
  const exportPlan = () => res && download("missingworld_evidence_plan.json", JSON.stringify({
    generated_at: new Date().toISOString(), engine_version: a.engine_version, input_hash: a.input_hash, claim: claim.text,
    request: { objective, budget, target_width_share: objective === "min_cost_target_width" ? target : null, decision_side: side, groups: Object.values(cfg) },
    result: res, disclaimer: "Collecting these observations does not guarantee any particular outcome; it guarantees only the stated maximum remaining width.",
  }, null, 2), "application/json");

  const strategies = res ? [...res.strategies].sort((x, y) => ["optimized", "cheapest_first", "proportional", "random"].indexOf(x.strategy) - ["optimized", "cheapest_first", "proportional", "random"].indexOf(y.strategy)) : [];
  const maxVal = Math.max(1, ...strategies.map((s) => Math.max(s.value, s.value_range?.[1] ?? 0)));
  const curveData = curve.filter((p) => p.feasible).map((p) => ({ budget: p.budget, opt: +((p.width_after ?? 0) * 100).toFixed(3), cheap: +((p.cheapest_first_width ?? 0) * 100).toFixed(3), prop: +((p.proportional_width ?? 0) * 100).toFixed(3) }));

  return (
    <div className="max-w-[1320px] mx-auto">
      <PageHeader title="Evidence Collection Optimizer"
        subtitle="Which missing outcomes should be collected next? Exact integer optimization of the guaranteed (worst-case) reduction in uncertainty. No assumption is made about what the collected outcomes will show."
        actions={<>
          <button className="btn-secondary" onClick={reset}><RotateCcw size={15} />Reset</button>
          <button className="btn-secondary" onClick={exportPlan} disabled={!res}><Download size={15} />Download plan</button>
        </>} />

      <section className="card overflow-hidden mb-4 border-t-[3px] border-t-brand" aria-labelledby="opt-hero">
        <h2 id="opt-hero" className="sr-only">Plan and uncertainty</h2>
        <div className="grid lg:grid-cols-[380px_minmax(0,1fr)]">
          <div className="bg-subtle border-b lg:border-b-0 lg:border-r border-line p-4 md:p-5 grid gap-4 content-start">
            <fieldset>
              <legend className="label mb-1.5">Objective</legend>
              <div className="grid gap-1.5" role="radiogroup">
                {OBJECTIVES.map((o) => (
                  <label key={o.id} className={`flex gap-2.5 items-start rounded-md border px-3 py-2 cursor-pointer bg-surface ${objective === o.id ? "border-brand ring-1 ring-brand" : "border-line hover:border-[#C9D9E8]"}`}>
                    <input type="radio" name="objective" className="mt-1 accent-[var(--c-brand)]" checked={objective === o.id} onChange={() => setObjective(o.id)} />
                    <span className="min-w-0"><span className="block text-[0.8125rem] font-medium text-ink">{o.label}</span><span className="block text-[0.75rem] text-ink2">{o.hint}</span></span>
                  </label>
                ))}
              </div>
            </fieldset>
            <div>
              <div className="flex items-baseline justify-between">
                <label htmlFor="opt-budget" className="label">Budget (cost units){objective === "min_cost_decision_reachable" && <span className="text-ink2"> · affordability check</span>}</label>
                <span className="num text-[1.25rem] font-semibold text-ink">{int(budget)}</span>
              </div>
              <input id="opt-budget" type="range" min={0} max={Math.max(1, fullCost)} step={1} value={Math.min(budget ?? 0, Math.max(1, fullCost))} className="w-full accent-[var(--c-brand)]"
                onChange={(e) => setBudget(Number(e.target.value))} aria-valuetext={`${budget} cost units`} />
              <div className="flex justify-between text-[0.6875rem] text-ink2 num"><span>0</span><span>collect everything: {int(fullCost)}</span></div>
            </div>
            {objective === "min_cost_target_width" && target != null && widthNow != null && (
              <div>
                <div className="flex items-baseline justify-between">
                  <label htmlFor="opt-target" className="label">Target maximum width</label>
                  <span className="num text-[1.0625rem] font-semibold">{pp(target)}</span>
                </div>
                <input id="opt-target" type="range" min={0} max={Math.round(widthNow * 1000)} step={1} value={Math.round(target * 1000)} className="w-full accent-[var(--c-brand)]"
                  onChange={(e) => setTarget(Number(e.target.value) / 1000)} aria-valuetext={pp(target)} />
                <div className="flex justify-between text-[0.6875rem] text-ink2 num"><span>0 pp</span><span>now {pp(widthNow)}</span></div>
              </div>
            )}
            {objective === "min_cost_decision_reachable" && (
              <fieldset>
                <legend className="label mb-1">Decision outcome to make possible</legend>
                {!thr && <p className="text-[0.75rem] text-neg">This claim has no decision threshold.</p>}
                <div className="flex gap-2">
                  {(["met", "not_met"] as const).map((s) => (
                    <label key={s} className={`btn-sm btn ${side === s ? "bg-brand text-white border-brand" : "bg-surface border-line text-ink"} cursor-pointer`}>
                      <input type="radio" name="side" className="sr-only" checked={side === s} onChange={() => setSide(s)} />{s === "met" ? "Threshold met" : "Threshold not met"}
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
            <dl className="grid grid-cols-2 gap-3 pt-3 border-t border-line">
              <div><dt className="label">Recommended observations</dt><dd className="num text-[1.25rem] font-semibold text-brand">{res ? int(totalRec) : "—"}</dd><dd className="text-[0.6875rem] text-ink2 num">cost {opt ? int(opt.cost) : "—"}{opt && opt.within_budget === false && <span className="text-neg"> · over budget</span>}</dd></div>
              <div><dt className="label">Guaranteed width</dt><dd className="num text-[1.25rem] font-semibold">{res ? pp(res.bounds.width_after) : "—"}</dd><dd className="text-[0.6875rem] text-ink2 num">now {res ? pp(res.bounds.width_now) : "—"}</dd></div>
            </dl>
          </div>

          <div className="p-4 md:p-5 min-w-0">
            <div className="flex flex-wrap items-start justify-between gap-2 mb-2">
              <div>
                <h3 className="h-sec">Uncertainty corridor</h3>
                <p className="text-[0.8125rem] text-ink2">Where the population rate can lie now, and where the remaining interval can land after the plan.</p>
              </div>
              <div className="flex items-center gap-2">
                {busy && <Spinner label="Optimizing…" />}
                {opt?.verified && <Badge tone="pos">Plan independently verified</Badge>}
              </div>
            </div>
            {err && <Note tone="crit">{err}</Note>}
            {res && res.status !== "optimal" && <Note tone="warn"><b>No feasible plan.</b> {res.reason}</Note>}
            {res && <Corridor r={res} threshold={thr?.value ?? null} op={thr?.operator} />}
            {!res && !err && <div className="py-10 flex justify-center"><Spinner label="Optimizing…" /></div>}
            {res && (
              <div className="mt-3 grid sm:grid-cols-3 gap-3 text-[0.8125rem]">
                <div className="rounded-md border border-line px-3 py-2"><div className="label">Guaranteed reduction</div><div className="num font-semibold text-pos text-[1.0625rem]">−{pp(res.bounds.width_now - res.bounds.width_after)}</div><div className="text-[0.6875rem] text-ink2 num">{int(res.bounds.width_now_records - res.bounds.width_after_records)} of {int(res.bounds.width_now_records)} records of uncertainty</div></div>
                <div className="rounded-md border border-line px-3 py-2"><div className="label">Remaining uncertainty</div><div className="num font-semibold text-[1.0625rem]">≤ {pp(res.bounds.width_after)}</div><div className="text-[0.6875rem] text-ink2">whatever the outcomes</div></div>
                <div className="rounded-md border border-line px-3 py-2"><div className="label">Decision after the plan</div>
                  <div className="font-semibold text-[0.9375rem]">{res.decision ? (res.decision.already_established ? `Already ${res.decision.already_established === "met" ? "met" : "not met"}` : res.decision.always_resolved ? "Always settled" : res.decision.met_reachable && res.decision.not_met_reachable ? "Either can be settled" : res.decision.met_reachable ? "Only “met” can be settled" : res.decision.not_met_reachable ? "Only “not met” can be settled" : "Stays open") : "No threshold"}</div>
                  <div className="text-[0.6875rem] text-ink2">possible, not promised</div></div>
              </div>
            )}
            <p className="text-[0.75rem] text-muted mt-3">Striped bars are hypothetical: they show the two extreme outcomes of the collected observations. Every other outcome lands between them. Collecting observations never guarantees a favourable result.</p>
          </div>
        </div>
      </section>

      {res && (
        <div className="grid gap-4">
          <Card title="Recommended plan by group" id="opt-plan"
            subtitle={<>Groups from {res.population.groups_source}. Edit costs, capacities, required minimums, priorities and rate ranges; the plan is re-optimized exactly.</>}
            actions={<button className="btn-secondary btn-sm" onClick={loadExample}>Try example constraints</button>}>
            {example && <div className="mb-3"><Note tone="warn">{example} The plan, comparison and curve below reflect these example values. Use Reset to return to equal costs.</Note></div>}
            <table className="tbl">
              <thead><tr>
                <th>Group</th><th className="text-right">Unknown</th><th>Cost each</th><th>Capacity</th><th>Minimum</th>
                <th>Priority <InfoTip label="About priority">Weight of each record of uncertainty removed in this group. 1 = equal priority. 0 = this group's uncertainty does not count toward the objective.</InfoTip></th>
                <th>Rate range % <InfoTip label="About rate ranges">Optional confirmed range for the positive rate among this group's unknown outcomes. Leave blank for no assumption. Confirmed group bounds from Decision Robustness are used by default.</InfoTip></th>
                <th className="text-right">Recommended</th><th className="text-right">Remaining width</th>
              </tr></thead>
              <tbody>
                {res.groups.map((g) => {
                  const c = cfg[g.name];
                  const cb = confirmed[g.name];
                  return (
                    <tr key={g.name}>
                      <td className="font-medium whitespace-nowrap">{g.name}</td>
                      <td className="text-right num">{int(g.unknown)}</td>
                      <td><NumCell label={`Cost per observation, ${g.name}`} value={g.cost} min={1} onCommit={(v) => setG(g.name, { cost: v ?? 1 })} /></td>
                      <td><NumCell label={`Capacity, ${g.name}`} value={c?.capacity ?? null} min={0} max={g.unknown} placeholder={String(g.unknown)} onCommit={(v) => setG(g.name, { capacity: v })} /></td>
                      <td><NumCell label={`Required minimum, ${g.name}`} value={g.minimum} min={0} max={g.unknown} onCommit={(v) => setG(g.name, { minimum: v ?? 0 })} /></td>
                      <td><NumCell label={`Priority weight, ${g.name}`} value={g.weight} min={0} max={100} width="w-[64px]" onCommit={(v) => setG(g.name, { weight: v ?? 1 })} /></td>
                      <td>
                        <div className="flex items-center gap-1">
                          <NumCell label={`Minimum positive rate among unknown, ${g.name}`} value={c?.min_rate != null ? Math.round(c.min_rate * 100) : null} min={0} max={100} width="w-[62px]"
                            placeholder={cb ? String(Math.round(cb.min_rate * 100)) : "0"} onCommit={(v) => setG(g.name, { min_rate: v == null ? null : v / 100 })} />
                          <span className="text-muted" aria-hidden>–</span>
                          <NumCell label={`Maximum positive rate among unknown, ${g.name}`} value={c?.max_rate != null ? Math.round(c.max_rate * 100) : null} min={0} max={100} width="w-[62px]"
                            placeholder={cb ? String(Math.round(cb.max_rate * 100)) : "100"} onCommit={(v) => setG(g.name, { max_rate: v == null ? null : v / 100 })} />
                          {cb && c?.min_rate == null && c?.max_rate == null && <Badge tone="pos">confirmed</Badge>}
                        </div>
                      </td>
                      <td className="text-right">
                        <div className="num font-semibold text-brand">{int(g.recommended)}</div>
                        <div className="h-1.5 rounded bg-subtle mt-1 w-full min-w-[60px]" aria-hidden><div className="h-full rounded bg-brand" style={{ width: `${g.unknown ? (g.recommended / g.unknown) * 100 : 0}%` }} /></div>
                      </td>
                      <td className="text-right num">{int(g.remaining_width_records)} <span className="text-muted">/ {int(g.width_records)}</span></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {res.groups.some((g) => g.slack > 0) && (
              <div className="mt-3"><Note>With a rate range, the first observations in a group buy no guaranteed reduction (they only confirm what the range already allows).
                Simple rules such as cheapest-first can then waste budget, which is why plans are found by exact integer optimization.</Note></div>
            )}
          </Card>

          <div className="grid gap-4 xl:grid-cols-2">
            <Card title="Strategy comparison" id="opt-strat" subtitle={objective === "max_width_reduction"
              ? `${weighted ? "Priority-weighted guaranteed reduction" : "Guaranteed reduction in records of uncertainty"} for the same budget and constraints.`
              : "The comparison rules spend the whole budget; the optimized plan is the cheapest plan that achieves your objective."}>
              <ul className="grid gap-3">
                {strategies.map((s) => {
                  const w = (s.value / maxVal) * 100;
                  return (
                    <li key={s.strategy}>
                      <div className="flex flex-wrap items-baseline justify-between gap-x-3 text-[0.8125rem]">
                        <span className={`font-medium ${s.strategy === "optimized" ? "text-brand" : "text-ink"}`}>{STRATEGY_LABEL[s.strategy]}
                          {objective === "min_cost_target_width" && s.width_after_records != null && targetRecords != null && <span className="ml-2">{s.width_after_records <= targetRecords ? <Badge tone="pos">meets target</Badge> : <Badge tone="neg">misses target</Badge>}</span>}
                          {objective === "min_cost_decision_reachable" && s.decision && <span className="ml-2">{(side === "met" ? s.decision.met_reachable : s.decision.not_met_reachable) ? <Badge tone="pos">can settle “{side === "met" ? "met" : "not met"}”</Badge> : <Badge tone="neg">cannot settle it</Badge>}</span>}
                        </span>
                        <span className="num text-ink2">{s.strategy === "random" ? `mean ${s.value.toFixed(1)} (range ${s.value_range?.[0]}–${s.value_range?.[1]}, ${s.replications} draws)` : int(s.value)} · cost {s.strategy === "random" ? s.cost.toFixed(0) : int(s.cost)}
                          {s.meets_minimums === false && <span className="text-neg"> · misses minimums</span>}</span>
                      </div>
                      <div className="relative h-3 rounded bg-subtle mt-1">
                        <div className={`absolute inset-y-0 left-0 rounded ${s.strategy === "optimized" ? "bg-brand" : "bg-[#9FB4C7]"}`} style={{ width: `${w}%` }} />
                        {s.value_range && <div className="absolute top-1/2 h-[2px] bg-ink2" style={{ left: `${(s.value_range[0] / maxVal) * 100}%`, width: `${((s.value_range[1] - s.value_range[0]) / maxVal) * 100}%` }} aria-hidden />}
                      </div>
                    </li>
                  );
                })}
              </ul>
              <p className="text-[0.75rem] text-muted mt-3">Random draws use a fixed seed ({strategies.find((s) => s.strategy === "random")?.seed}) so the comparison is reproducible. Without priorities or rate ranges every observation removes exactly one record of uncertainty, so several strategies can tie with the optimum; they diverge when costs, priorities, minimums or ranges differ.</p>
            </Card>

            <Card title="Could the decision become established?" id="opt-dec"
              subtitle={thr ? <>Decision: population rate {opText[thr.operator]} {pct(thr.value)}. Exact reachability over every possible outcome of the recommended plan.</> : "Set a decision threshold in the Claim Investigator to analyse decisions."}>
              {res.decision ? (
                <>
                  <div className="flex flex-wrap gap-2 mb-2 text-[0.8125rem]"><span className="label">Now:</span>
                    {res.decision.already_established ? <Badge tone={res.decision.already_established === "met" ? "pos" : "neg"}>already {res.decision.already_established === "met" ? "met" : "not met"}</Badge> : <Badge tone="warn">not established</Badge>}
                  </div>
                  <DecisionLines d={res.decision} collected={totalRec} />
                  {res.decision.always_resolved && <div className="mt-2"><Note>Every possible outcome of this plan settles the decision one way or the other.</Note></div>}
                  <div className="mt-3 flex flex-wrap gap-2">
                    {!res.decision.met_reachable && <button className="btn-secondary btn-sm whitespace-normal h-auto min-h-8 py-1.5 text-left" onClick={() => { setObjective("min_cost_decision_reachable"); setSide("met"); }}>Find the cheapest plan that could establish “met”</button>}
                    {!res.decision.not_met_reachable && <button className="btn-secondary btn-sm whitespace-normal h-auto min-h-8 py-1.5 text-left" onClick={() => { setObjective("min_cost_decision_reachable"); setSide("not_met"); }}>Find the cheapest plan that could establish “not met”</button>}
                  </div>
                  <p className="text-[0.75rem] text-muted mt-3">“Possible” means at least one outcome of the collected observations would settle the decision. It says nothing about how likely that outcome is.</p>
                </>
              ) : <p className="text-ink2">No decision threshold on this claim.</p>}
            </Card>
          </div>

          <div className="grid gap-4 xl:grid-cols-2">
            <Card title="Budget curve" id="opt-curve" subtitle="Guaranteed remaining width at each budget (exact optimum at every point).">
              {objective !== "max_width_reduction" ? <p className="text-ink2">The budget curve is computed for the “Maximise guaranteed reduction” objective.</p> : curveData.length === 0 ? <Spinner /> : (
                <>
                  <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[0.75rem] text-ink2 mb-2" aria-label="Legend">
                    <li className="inline-flex items-center gap-1.5"><span className="w-4 h-[3px] bg-brand rounded" aria-hidden />Optimized</li>
                    <li className="inline-flex items-center gap-1.5"><span className="w-4 border-t-2 border-dashed border-warn" aria-hidden />Cheapest first</li>
                    <li className="inline-flex items-center gap-1.5"><span className="w-4 border-t-2 border-dotted border-ink2" aria-hidden />Proportional</li>
                    <li className="inline-flex items-center gap-1.5"><span className="w-[2px] h-3 bg-[#4B3F72]" aria-hidden />Your budget</li>
                  </ul>
                  <div className="h-[260px]" role="img" aria-label={`Remaining worst-case width falls from ${pp(res.bounds.width_now)} at budget 0 as the budget grows; at your budget of ${budget} it is ${pp(res.bounds.width_after)}.`}>
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={curveData} margin={{ top: 8, right: 16, bottom: 22, left: 0 }}>
                        <CartesianGrid stroke="#E8EEF4" />
                        <XAxis dataKey="budget" type="number" domain={[0, "dataMax"]} tick={{ fontSize: 11, fill: "#64748B" }} tickCount={5}
                          label={{ value: "Budget (cost units)", position: "insideBottom", offset: -12, fontSize: 11, fill: "#526174" }} />
                        <YAxis domain={[0, "auto"]} tickFormatter={(v) => `${v}`} tick={{ fontSize: 11, fill: "#64748B" }} width={40}
                          label={{ value: "width (pp)", angle: -90, position: "insideLeft", offset: 12, fontSize: 11, fill: "#526174" }} />
                        <Tooltip formatter={(v: number, n: string) => [`${v.toFixed(1)} pp`, n === "opt" ? "Optimized" : n === "cheap" ? "Cheapest first" : "Proportional"]} labelFormatter={(l) => `Budget ${l}`} />
                        <ReferenceLine x={budget ?? 0} stroke="#4B3F72" strokeWidth={1.5} />
                        <Line type="linear" dataKey="prop" stroke="#526174" strokeDasharray="2 3" strokeWidth={1.6} dot={false} isAnimationActive={false} />
                        <Line type="linear" dataKey="cheap" stroke="#925721" strokeDasharray="6 4" strokeWidth={1.6} dot={false} isAnimationActive={false} />
                        <Line type="linear" dataKey="opt" stroke="#244B65" strokeWidth={2.4} dot={false} isAnimationActive={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                  {curveData.every((d) => d.opt === d.cheap && d.opt === d.prop) ? <p className="text-[0.75rem] text-muted">The three lines coincide here: with equal costs, equal priorities and no rate ranges every observation removes exactly one record of uncertainty. They separate under example constraints.</p>
                    : (() => {
                        // a strategy line drawn under the optimized line looks like missing data: say where it coincides
                        const from = (k: "cheap" | "prop") => { const i = curveData.findIndex((_, j) => curveData.slice(j).every((e) => e[k] === e.opt)); return i > 0 ? curveData[i].budget : null; };
                        const c = from("cheap"), q = from("prop");
                        return (c != null || q != null) && <p className="text-[0.75rem] text-muted">
                          {c != null && <>Cheapest first matches the optimum from budget {c.toLocaleString()} on, so its line is hidden under the optimized line there. </>}
                          {q != null && <>Proportional matches the optimum from budget {q.toLocaleString()} on.</>}</p>;
                      })()}
                  {weighted && <p className="text-[0.75rem] text-muted">With unequal priorities the optimized plan maximises the priority-weighted reduction, so its unweighted width can be above a strategy that ignores priorities.</p>}
                </>
              )}
            </Card>

            <Card title="Marginal value of the next observation" id="opt-marg" subtitle="Guaranteed reduction bought by one more observation in each group, after the recommended plan.">
              <table className="tbl">
                <thead><tr><th>Group</th><th className="text-right">Collected</th><th className="text-right">Next value</th><th className="text-right">Cost</th><th className="text-right">Value / cost</th><th className="text-right">Before any gain</th></tr></thead>
                <tbody>
                  {res.marginal.map((mv) => (
                    <tr key={mv.group}>
                      <td className="font-medium">{mv.group}</td>
                      <td className="text-right num">{int(mv.collected)} / {int(mv.capacity)}</td>
                      <td className="text-right num">{mv.next_observation_cost == null ? "—" : int(mv.next_observation_value)}</td>
                      <td className="text-right num">{mv.next_observation_cost == null ? "at capacity" : int(mv.next_observation_cost)}</td>
                      <td className="text-right num">{mv.value_per_cost == null ? "—" : mv.value_per_cost.toFixed(2)}</td>
                      <td className="text-right num">{int(mv.observations_before_any_guaranteed_gain)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="text-[0.75rem] text-muted mt-2">“Before any gain” counts observations that would buy no guaranteed reduction because a rate range already limits that group.</p>
            </Card>
          </div>

          <div className="grid gap-4 xl:grid-cols-2">
            <Card title="Illustrative probability model" id="opt-ill" subtitle="Optional. Off by default because it rests on an assumption the evidence cannot check."
              actions={<label className="inline-flex items-center gap-2 text-[0.8125rem] cursor-pointer"><input type="checkbox" className="accent-[var(--c-brand)]" checked={illustrative} onChange={(e) => setIllustrative(e.target.checked)} />Show</label>}>
              {!illustrative && <p className="text-ink2 text-[0.8125rem]">Turn on to see how likely each decision outcome would be <i>if</i> the unknown outcomes in each group resembled that group's respondents. Everything else on this page needs no such assumption.</p>}
              {illustrative && !res.illustrative && <p className="text-ink2 text-[0.8125rem]">Not available for this configuration: it is offered only when a decision threshold exists and no rate ranges are set, because only then does the decision depend on the number of positives collected alone.</p>}
              {illustrative && res.illustrative && (
                <div className="grid gap-3">
                  <Note tone="warn"><b>Assumption, not evidence.</b> {res.illustrative.model} {res.illustrative.warning}</Note>
                  <div className="flex h-6 rounded overflow-hidden border border-line" role="img"
                    aria-label={`Under the illustrative model: met ${pct(res.illustrative.p_established_met)}, still undetermined ${pct(res.illustrative.p_still_undetermined)}, not met ${pct(res.illustrative.p_established_not_met)}.`}>
                    <div style={{ width: `${res.illustrative.p_established_met * 100}%`, background: hypBg("var(--c-hpos)") }} />
                    <div style={{ width: `${res.illustrative.p_still_undetermined * 100}%` }} className="bg-subtle" />
                    <div style={{ width: `${res.illustrative.p_established_not_met * 100}%`, background: hypBg("var(--c-hneg)") }} />
                  </div>
                  <dl className="grid grid-cols-3 gap-2 text-[0.8125rem]">
                    <div><dt className="label">Settled as met</dt><dd className="num font-semibold">{pct(res.illustrative.p_established_met)}</dd></div>
                    <div><dt className="label">Still open</dt><dd className="num font-semibold">{pct(res.illustrative.p_still_undetermined)}</dd></div>
                    <div><dt className="label">Settled as not met</dt><dd className="num font-semibold">{pct(res.illustrative.p_established_not_met)}</dd></div>
                  </dl>
                </div>
              )}
            </Card>

            <Card title="Method" id="opt-method">
              <div className="text-[0.8125rem] grid gap-2">
                <p>Group <i>g</i> has <span className="kbd">m<sub>g</sub></span> unknown outcomes and a confirmed range of <span className="kbd">[L<sub>g</sub>, U<sub>g</sub>]</span> positives among them (default 0 to m<sub>g</sub>: no assumption).</p>
                <p>After collecting <i>n<sub>g</sub></i> of them, <b>whatever they show</b>, the group's remaining width is at most <span className="kbd">min(m<sub>g</sub> − n<sub>g</sub>, U<sub>g</sub> − L<sub>g</sub>)</span>. Some outcome attains it, so the guarantee is tight.</p>
                <p>The plan maximises the priority-weighted guaranteed reduction subject to the budget, capacities and minimums (or minimises cost for the other objectives). Solved exactly with Z3 integer optimization, then checked with plain integer arithmetic. Ties go to the cheaper plan, then to the plan that covers groups most evenly, then to a fixed group order, so the same inputs always give the same plan (Investigation Replay re-computes it).</p>
                <p className="text-muted">Benchmark: 900 of 900 random problems matched exhaustive enumeration ({res.optimal?.execution_ms != null ? `this plan: ${res.optimal.execution_ms} ms` : "see BENCHMARK_REPORT.md"}). Population: N = {int(res.population.N)}, observed positives y = {int(res.population.y)}, unknown m = {int(res.population.m)}.</p>
              </div>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
