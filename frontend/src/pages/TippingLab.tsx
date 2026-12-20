import { Download, RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import { CartesianGrid, ComposedChart, Line, ReferenceArea, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ThresholdControl } from "../components/ThresholdControl";
import { Badge, Card, NeedsAnalysis, PageHeader } from "../components/ui";
import { download } from "../lib/api";
import { int, opText, pct } from "../lib/format";
import { useInv } from "../state/Investigation";

function useNarrow(max = 520) {
  const [narrow, setNarrow] = useState(() => typeof window !== "undefined" && window.innerWidth < max);
  useEffect(() => {
    const on = () => setNarrow(window.innerWidth < max);
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, [max]);
  return narrow;
}

export default function TippingLab() {
  const narrow = useNarrow();
  const inv = useInv();
  const { analysis: a, claim, assumptions } = inv;
  const obsRate = a?.verification.observed_value;
  useEffect(() => {
    // start the lab at the respondents' own rate (an explicit, editable assumption — not a finding)
    if (assumptions.assumed_missing_rate == null && obsRate != null) inv.setAssumptions({ assumed_missing_rate: Math.round(obsRate * 200) / 200 });
  }, [assumptions.assumed_missing_rate, obsRate]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!a || !claim) return (<div className="max-w-[1320px] mx-auto"><PageHeader title="Tipping Point Lab" /><NeedsAnalysis /></div>);
  const tp = a.tipping, cx = a.counterexample, b = a.bounds;
  if (!tp.available) return (<div className="max-w-[1320px] mx-auto"><PageHeader title="Tipping Point Lab" /><Card><p className="text-ink2">{tp.reason}</p></Card></div>);
  const t = claim.threshold?.value ?? null;
  const op = claim.threshold?.operator ?? ">=";
  const up = op === ">=" || op === ">";
  const r = assumptions.assumed_missing_rate ?? a.verification.observed_value ?? 0.5;
  const data = tp.curve.map((p) => ({ x: +(p.missing_rate * 100).toFixed(2), y: +(p.population_rate * 100).toFixed(3) }));
  const tipX = tp.tipping_rate != null ? Math.min(100, Math.max(0, tp.tipping_rate * 100)) : null;
  const ms = b.m ?? 0;
  const ws = Object.fromEntries(a.worlds.map((w) => [w.id, w]));
  const details = {
    engine_version: a.engine_version, input_hash: a.input_hash, N: b.N, n: b.n, y: b.y, m: b.m, threshold: cx.threshold_fraction, operator: op,
    tipping_count: tp.tipping_count, tipping_rate: tp.tipping_rate, formula: tp.formula, assumed_missing_rate: tp.assumed_missing_rate,
    assumed_population_rate: tp.assumed_population_rate, assumed_positive_missing: tp.assumed_positive_missing, explanation: cx.explanation,
    minimum_satisfying_world: ws.boundary_satisfy ?? null, closest_failing_world: ws.boundary_fail ?? null, curve: tp.curve,
  };
  const status = tp.assumed_satisfies;

  return (
    <div className="max-w-[1320px] mx-auto">
      <PageHeader title="Tipping Point Lab" subtitle="How positive must the unknown outcomes be for the decision to hold? Every value below is recalculated by the deterministic engine."
        actions={<>
          <button className="btn-secondary" onClick={() => { inv.resetAssumptions(); inv.toast("Assumptions reset"); }}><RotateCcw size={15} />Reset assumptions</button>
          <button className="btn-secondary" onClick={() => download("missingworld_tipping_point.json", JSON.stringify(details, null, 2), "application/json")}><Download size={15} />Download calculation</button>
        </>} />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <Card title="Sensitivity curve" id="tl-curve" subtitle="Population rate as a function of the positive rate among unknown outcomes (continuous relaxation; decisions use exact integers).">
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3 mb-3">
            <ThresholdControl />
            <div className="flex items-center gap-2">
              <label htmlFor="r" className="label">Assumed positive rate among unknown</label>
              <input id="r" type="range" min={0} max={100} step={0.5} value={r * 100} className="w-36 accent-[var(--c-brand)]"
                onChange={(e) => inv.setAssumptions({ assumed_missing_rate: Number(e.target.value) / 100 })} />
              <span className="num font-semibold w-14">{pct(r)}</span>
            </div>
          </div>
          <div className="label mb-1">Population rate ↑</div>
          <div className="h-[340px]" role="img" aria-label={`Sensitivity curve from ${pct(b.lower)} at 0% to ${pct(b.upper)} at 100%. ${tipX != null ? `Tipping point at ${pct(tp.tipping_rate)} of unknown outcomes positive.` : ""}`}>
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={data} margin={{ top: 22, right: 24, bottom: 28, left: 8 }}>
                <CartesianGrid stroke="#E8EEF4" />
                {t != null && tipX != null && tipX > 0 && tipX < 100 && (
                  <>
                    <ReferenceArea x1={up ? tipX : 0} x2={up ? 100 : tipX} fill="#26705F" fillOpacity={0.07} ifOverflow="hidden" label={{ value: narrow ? "met" : "threshold met", position: "insideBottom", fontSize: 11, fill: "#26705F" }} />
                    <ReferenceArea x1={up ? 0 : tipX} x2={up ? tipX : 100} fill="#A33D3D" fillOpacity={0.05} ifOverflow="hidden" label={{ value: narrow ? "not met" : "threshold not met", position: "insideBottom", fontSize: 11, fill: "#A33D3D" }} />
                  </>
                )}
                <XAxis dataKey="x" type="number" domain={[0, 100]} ticks={[0, 20, 40, 60, 80, 100]} tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11, fill: "#64748B" }}
                  label={{ value: "Positive rate among unknown outcomes", position: "insideBottom", offset: -16, fontSize: 12, fill: "#526174" }} />
                <YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11, fill: "#64748B" }} width={44} />
                <Tooltip formatter={(v: number) => [`${v.toFixed(2)}%`, "Population rate"]} labelFormatter={(l) => `Unknown positive rate ${l}%`} />
                <ReferenceArea y1={(b.lower ?? 0) * 100} y2={(b.upper ?? 1) * 100} x1={0} x2={1.2} fill="#244B65" fillOpacity={0.5} ifOverflow="hidden" />
                {t != null && <ReferenceLine y={t * 100} stroke="#925721" strokeDasharray="5 4" label={{ value: `threshold ${pct(t)}`, position: "insideTopLeft", fontSize: 11, fill: "#925721" }} />}
                {tipX != null && tipX >= 0 && tipX <= 100 && <ReferenceLine x={tipX} stroke="#244B65" strokeDasharray="3 3" label={{ value: `tipping ${pct(tp.tipping_rate)}`, position: "top", fontSize: 11, fill: "#244B65" }} />}
                <Line type="linear" dataKey="y" stroke="#244B65" strokeWidth={2.2} dot={false} isAnimationActive={false} />
                <ReferenceDot x={+(r * 100).toFixed(2)} y={+((tp.assumed_population_rate ?? 0) * 100).toFixed(3)} r={6} fill={status ? "#26705F" : "#A33D3D"} stroke="#fff" strokeWidth={2} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          <p className="text-[0.75rem] text-muted">The dark bar on the left axis is the identification interval [{pct(b.lower)}, {pct(b.upper)}]. The dot is your assumed scenario.</p>
        </Card>

        <div className="grid gap-4 content-start">
          <Card title="Results" id="tl-res">
            <dl className="grid grid-cols-2 gap-4">
              <div><dt className="label">Observed (respondents)</dt><dd className="num text-[1.375rem] font-semibold text-brand">{pct(a.verification.observed_value)}</dd></div>
              <div><dt className="label">Hypothetical population</dt><dd className={`num text-[1.375rem] font-semibold ${status ? "text-pos" : "text-neg"}`}>{pct(tp.assumed_population_rate, 2)}</dd><dd className="text-[0.6875rem] text-muted num">{int(tp.assumed_positive_missing)} of {int(ms)} unknown positive</dd></div>
              <div><dt className="label">Exact tipping point</dt><dd className="num text-[1.375rem] font-semibold">{tp.tipping_count != null ? int(tp.tipping_count) : "—"}</dd><dd className="text-[0.6875rem] text-muted num">{up ? "minimum" : "maximum"} positive unknowns · {pct(tp.tipping_rate, 2)}</dd></div>
              <div><dt className="label">Decision under assumption</dt><dd className="mt-1">{status == null ? <Badge>No threshold</Badge> : status ? <Badge tone="pos">Threshold met</Badge> : <Badge tone="neg">Threshold not met</Badge>}</dd>
                <dd className="text-[0.6875rem] text-muted mt-1">Hypothetical — not a finding</dd></div>
            </dl>
          </Card>
          <Card title="Boundary worlds" id="tl-bw">
            <table className="tbl">
              <thead><tr><th>World</th><th className="text-right">Positive unknowns</th><th className="text-right">Population</th><th>Threshold</th></tr></thead>
              <tbody>
                {["boundary_satisfy", "boundary_fail"].map((id) => ws[id] && (
                  <tr key={id}><td>{ws[id].name}</td><td className="text-right num">{int(ws[id].hypothetical_positive)}</td><td className="text-right num">{pct(ws[id].population_rate, 2)}</td>
                    <td>{ws[id].satisfies_threshold ? <Badge tone="pos">met</Badge> : <Badge tone="neg">not met</Badge>}</td></tr>
                ))}
              </tbody>
            </table>
            {!ws.boundary_satisfy && !ws.boundary_fail && <p className="text-ink2 mt-2">{cx.reason ?? "No boundary exists inside the feasible range."}</p>}
          </Card>
          <Card title="Mathematics" id="tl-math">
            <div className="text-[0.8125rem] grid gap-2">
              <p>With <span className="kbd">N = {int(b.N)}</span>, <span className="kbd">y = {int(b.y)}</span> observed positives and <span className="kbd">m = {int(b.m)}</span> unknown outcomes, a world with <i>k</i> positive unknowns has population rate (y + k) / N.</p>
              {t != null && up && <p>Requirement: (y + k) / N {opText[op]} {cx.threshold_fraction} ⇒ k {opText[op]} {cx.threshold_fraction} × {int(b.N)} − {int(b.y)} ⇒ <b>k {op === ">" ? ">" : "≥"} {op === ">" ? (tp.tipping_count ?? 0) - 1 : int(tp.tipping_count)}</b>{op === ">" && <> (i.e. k ≥ {int(tp.tipping_count)})</>}.</p>}
              {t != null && !up && <p>Requirement: (y + k) / N {opText[op]} {cx.threshold_fraction} ⇒ <b>k ≤ {int(tp.tipping_count)}</b>.</p>}
              <p className="text-muted">Integer ceilings and strict inequalities are handled exactly with rational arithmetic. Tipping-point analysis is an established sensitivity method (see Methodology).</p>
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
