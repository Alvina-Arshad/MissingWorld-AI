import { Download } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Badge, Card, InfoTip, Legend, NeedsAnalysis, Note, PageHeader, Spinner } from "../components/ui";
import { api, ApiError, download } from "../lib/api";
import { int, opText } from "../lib/format";
import { useInv } from "../state/Investigation";

type Objective = "min_changes" | "min_weighted_change" | "min_groups_affected" | "max_deterioration" | "min_threshold_violation" | "max_world_difference";
type RefMode = "observed_rate" | "none" | "custom";
interface GroupRow { name: string; unknown: number; observed_n: number; observed_y: number; x: number; range: [number, number]; reference_x?: number; change?: number }
interface Cond { label: string; value: string; value_pct: number; op: string; threshold: string; holds: boolean }
interface SideRes {
  side: "pass" | "fail"; status: string; message?: string; objective_description?: string; optimal?: boolean;
  world?: Record<string, number>; groups?: GroupRow[]; check?: { feasible: boolean; problems: string[]; conditions: Cond[]; passes: boolean };
  verified?: boolean; passes?: boolean; flips?: number | null; weighted_flips?: number | null; groups_affected?: string[] | null; binding?: string[];
}
interface Problem { N: number; y: number; groups: { name: string; m: number; observed_n: number; observed_y: number; min_rate: string; max_rate: string; weight: number; locked: boolean }[]; conditions: { label: string; op: string; threshold: string }[] }
interface AdvResult {
  engine: string; objective: Objective; verdict: string; execution_ms: number; note: string; problem: Problem;
  reference?: SideRes & { label: string }; pass?: SideRes; fail?: SideRes;
  pair?: { status: string; message?: string; distance?: number; pass_world?: SideRes; fail_world?: SideRes };
  counterexample?: { from: string; to: string; status: string; flips: number | null; groups_affected: string[] | null; label: string };
}

const OBJ: { id: Objective; label: string; hint: string; needsRef: boolean }[] = [
  { id: "min_changes", label: "Fewest flipped outcomes", hint: "Smallest number of unknown outcomes that would have to differ from the reference world to reverse the decision.", needsRef: true },
  { id: "min_weighted_change", label: "Lowest weighted change", hint: "As above, but each subgroup's flips cost its weight (for example, how plausible a change there is).", needsRef: true },
  { id: "min_groups_affected", label: "Fewest subgroups affected", hint: "Reverse the decision by changing as few subgroups as possible, then as few outcomes as possible.", needsRef: true },
  { id: "max_deterioration", label: "Most extreme worlds", hint: "The least and most favourable feasible worlds for the decision. No reference needed.", needsRef: false },
  { id: "min_threshold_violation", label: "Closest to the threshold", hint: "The failing world that misses by the least and the passing world that clears it by the least.", needsRef: false },
  { id: "max_world_difference", label: "Most different worlds", hint: "A passing and a failing world that are as far apart as possible: how much the decision depends on what is unknown.", needsRef: false },
];
const hyp = (c: string) => `repeating-linear-gradient(135deg, ${c} 0 5px, rgba(255,255,255,0.75) 5px 7px)`;

function GroupBar({ g, max }: { g: GroupRow; max: number }) {
  const total = g.observed_n + g.unknown;
  const w = (v: number) => `${(v / Math.max(1, total)) * 100}%`;
  const width = `${Math.max(8, (total / Math.max(1, max)) * 100)}%`;
  const label = `${g.name}: ${g.observed_y} observed positive, ${g.observed_n - g.observed_y} observed negative, ${g.x} hypothetical positive and ${g.unknown - g.x} hypothetical negative among ${g.unknown} unknown`;
  return (
    <div className="mb-2">
      <div className="flex items-baseline justify-between gap-2 text-[0.75rem]">
        <span className="font-medium text-ink truncate">{g.name}</span>
        <span className="num text-ink2 whitespace-nowrap">
          {int(g.x)} of {int(g.unknown)} unknown positive
          {g.change != null && g.change !== 0 && <span className={`ml-1.5 font-semibold ${g.change > 0 ? "text-pos" : "text-neg"}`}>{g.change > 0 ? "+" : ""}{int(g.change)}</span>}
        </span>
      </div>
      <div className="h-4 mt-0.5 rounded-sm overflow-hidden flex bg-subtle" style={{ width }} role="img" aria-label={label}>
        <div style={{ width: w(g.observed_y), background: "var(--c-pos)" }} />
        <div style={{ width: w(g.observed_n - g.observed_y), background: "var(--c-neg)" }} />
        <div style={{ width: w(g.x), background: hyp("var(--c-hpos)") }} />
        <div style={{ width: w(g.unknown - g.x), background: hyp("var(--c-hneg)") }} />
      </div>
    </div>
  );
}

function WorldPanel({ title, tone, res, maxTotal, note }: { title: string; tone: "pos" | "neg" | "neutral"; res?: SideRes; maxTotal: number; note?: string }) {
  if (!res) return null;
  const border = tone === "pos" ? "border-t-pos" : tone === "neg" ? "border-t-neg" : "border-t-brand";
  return (
    <section className={`card card-pad border-t-4 ${border}`} aria-label={title}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="h-sec">{title}</h3>
        <div className="flex gap-1.5">
          {res.status === "sat" && <Badge tone="hyp">Hypothetical</Badge>}
          {res.status === "sat" && (res.verified ? <Badge tone="pos">Re-checked</Badge> : <Badge tone="neg">Check failed</Badge>)}
          {res.status === "sat" && res.optimal && <Badge tone="brand">Optimal</Badge>}
        </div>
      </div>
      {note && <p className="text-[0.75rem] text-ink2 mt-0.5 first-letter:uppercase">{note}</p>}
      {res.status !== "sat" ? <p className="text-[0.8125rem] text-ink2 mt-3">{res.message}</p> : (
        <>
          <div className="mt-3 space-y-1">
            {res.check?.conditions.map((c) => (
              <div key={c.label} className="flex items-center justify-between gap-2 text-[0.8125rem]">
                <span className="truncate">{c.label}</span>
                <span className={`num font-semibold whitespace-nowrap ${c.holds ? "text-pos" : "text-neg"}`}>{c.value_pct.toFixed(2)}% {c.holds ? "✓ holds" : "✗ fails"}</span>
              </div>
            ))}
          </div>
          {res.flips != null && <p className="text-[0.75rem] text-ink2 mt-1 num">{int(res.flips)} outcome{res.flips === 1 ? "" : "s"} differ from the reference{res.groups_affected && res.groups_affected.length > 0 ? ` (in ${res.groups_affected.join(", ")})` : ""}</p>}
          <div className="mt-3">{res.groups?.map((g) => <GroupBar key={g.name} g={g} max={maxTotal} />)}</div>
          {res.binding && res.binding.length > 0 && (
            <div className="mt-2"><div className="label">What limits this world</div>
              <ul className="list-disc pl-4 text-[0.75rem] text-ink2">{res.binding.slice(0, 4).map((b) => <li key={b}>{b}</li>)}</ul></div>
          )}
        </>
      )}
    </section>
  );
}

export default function Adversarial() {
  const inv = useInv();
  const { analysis: a, claim, mapping, assumptions } = inv;
  const [objective, setObjective] = useState<Objective>("min_changes");
  const [refMode, setRefMode] = useState<RefMode>("observed_rate");
  const [custom, setCustom] = useState<Record<string, number>>({});
  const [weights, setWeights] = useState<Record<string, number>>({});
  const [locked, setLocked] = useState<string[]>([]);
  const [threshold, setThreshold] = useState<number | null>(null);
  const [res, setRes] = useState<AdvResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const seq = useRef(0);
  const needsRef = OBJ.find((o) => o.id === objective)!.needsRef;
  useEffect(() => { if (needsRef && refMode === "none") setRefMode("observed_rate"); }, [needsRef, refMode]);
  useEffect(() => { setThreshold(claim?.threshold?.value ?? null); }, [claim?.threshold?.value]);
  const ready = !!a && !!claim && claim.status === "confirmed" && (a.bounds.kind === "binary_proportion" || a.bounds.kind === "count");

  // Custom values only matter in custom mode; otherwise the server's reference is echoed into them for editing.
  const customKey = refMode === "custom" ? JSON.stringify(custom) : "";
  useEffect(() => {
    if (!ready) return;
    const my = ++seq.current;
    setBusy(true);
    const t = setTimeout(() => {
      api.post<AdvResult>("/api/adversarial/plan", {
        analysis: { claim, mapping, assumptions }, objective, reference: refMode, custom_reference: refMode === "custom" ? custom : null,
        weights, locked: refMode === "none" ? [] : locked, threshold,
      }).then((r) => {
        if (my !== seq.current) return;
        setRes(r); setErr(null);
        if (refMode !== "custom" && r.reference?.world) setCustom(r.reference.world);
      }).catch((e: ApiError) => { if (my === seq.current) { setErr(e.message); setRes(null); } })
        .finally(() => { if (my === seq.current) setBusy(false); });
    }, 250);
    return () => clearTimeout(t);
  }, [ready, a?.input_hash, claim, mapping, assumptions, objective, refMode, customKey, weights, locked, threshold]); // eslint-disable-line react-hooks/exhaustive-deps

  const maxTotal = useMemo(() => Math.max(1, ...(res?.problem.groups ?? []).map((g) => g.m + g.observed_n)), [res]);

  if (!a || !claim) return (<div><PageHeader title="Adversarial Evidence Engine" /><NeedsAnalysis /></div>);
  if (!ready) return (<div><PageHeader title="Adversarial Evidence Engine" /><Note tone="warn">The adversarial engine works with confirmed binary-outcome claims (proportions, counts and threshold comparisons).</Note></div>);

  const op = claim.threshold?.operator ?? ">=";
  const cx = res?.counterexample;
  const passTitle = refMode !== "none" && needsRef && res?.reference?.passes ? "Reference world (passes)" : "Closest passing world";
  const sentence = (() => {
    if (!res) return null;
    if (res.verdict === "always_passes") return "Every feasible world passes: no assignment of the unknown outcomes reverses the decision under the confirmed assumptions.";
    if (res.verdict === "always_fails") return "Every feasible world fails: no assignment of the unknown outcomes makes the decision pass.";
    if (cx && cx.status === "sat") return `Changing ${int(cx.flips)} unknown outcome${cx.flips === 1 ? "" : "s"}${cx.groups_affected?.length ? ` in ${cx.groups_affected.join(", ")}` : ""} relative to the reference world is the smallest change that makes the decision ${cx.to === "fail" ? "fail" : "pass"}. Nothing observed is altered.`;
    if (res.pair?.status === "sat") return `A passing and a failing world can differ in ${int(res.pair.distance)} unknown outcomes while both agree with every observation.`;
    if (res.verdict === "contested") return "Both passing and failing worlds are consistent with the evidence.";
    return null;
  })();

  return (
    <div>
      <PageHeader title="Adversarial Evidence Engine"
        subtitle="Searches every assignment of the unknown outcomes that agrees with the evidence for the worlds that most challenge the decision. Solved exactly with Z3 Optimize; each world is re-checked with integer arithmetic." />

      <div className="grid lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)] gap-4 items-start">
        <div className="space-y-4">
          <Card title="Objective">
            <fieldset>
              <legend className="sr-only">Objective</legend>
              {[true, false].map((ref) => (
                <div key={String(ref)} className="mb-2">
                  <div className="label mb-1">{ref ? "Relative to a reference world" : "No reference needed"}</div>
                  {OBJ.filter((o) => o.needsRef === ref).map((o) => (
                    <label key={o.id} className={`flex gap-2 rounded-md border px-2.5 py-2 mb-1.5 cursor-pointer ${objective === o.id ? "border-brand bg-brand-soft" : "border-line hover:bg-subtle"}`}>
                      <input type="radio" name="objective" className="mt-0.5" checked={objective === o.id} onChange={() => setObjective(o.id)} />
                      <span><span className="block text-[0.8125rem] font-medium text-ink">{o.label}</span><span className="block text-[0.75rem] text-ink2">{o.hint}</span></span>
                    </label>
                  ))}
                </div>
              ))}
            </fieldset>
          </Card>
          <Card title="Reference world" subtitle="Changes are only measured against a world you choose.">
            <select className="select" aria-label="Reference world" value={refMode} onChange={(e) => setRefMode(e.target.value as RefMode)}>
              <option value="observed_rate">Unknowns follow each group's observed rate (assumption)</option>
              <option value="custom">Custom values per group</option>
              {!needsRef && <option value="none">No reference world</option>}
            </select>
            {res?.problem && refMode !== "none" && (
              <table className="tbl tbl-compact mt-3">
                <thead><tr><th>Group</th><th className="text-right">Unknown</th><th className="text-right">Ref. positive</th><th className="text-right">Weight</th><th className="text-center">Lock</th></tr></thead>
                <tbody>
                  {res.problem.groups.map((g) => (
                    <tr key={g.name}>
                      <td className="truncate" title={g.name}>{g.name}</td>
                      <td className="text-right num">{int(g.m)}</td>
                      <td className="text-right">{refMode === "custom"
                        ? <input className="input h-7 w-[64px] num text-right" type="number" min={0} max={g.m} aria-label={`Reference positives in ${g.name}`} value={custom[g.name] ?? 0}
                          onChange={(e) => { const v = Math.max(0, Math.min(g.m, Math.round(Number(e.target.value)))); if (Number.isFinite(v)) setCustom((c) => ({ ...c, [g.name]: v })); }} />
                        : <span className="num">{int(res.reference?.world?.[g.name])}</span>}</td>
                      <td className="text-right"><input className="input h-7 w-[52px] num text-right" type="number" min={0} aria-label={`Weight for ${g.name}`} value={weights[g.name] ?? 1}
                        onChange={(e) => { const v = Math.max(0, Math.round(Number(e.target.value))); if (Number.isFinite(v)) setWeights((w) => ({ ...w, [g.name]: v })); }} /></td>
                      <td className="text-center"><input type="checkbox" aria-label={`Lock ${g.name}`} checked={locked.includes(g.name)} onChange={(e) => setLocked((l) => e.target.checked ? [...l, g.name] : l.filter((x) => x !== g.name))} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {res?.reference?.label && <p className="text-[0.75rem] text-ink2 mt-2">{res.reference.label}</p>}
          </Card>
          <Card title="Decision threshold">
            <div className="flex items-center gap-3">
              <input type="range" className="flex-1" min={0} max={100} step={0.5} aria-label="Decision threshold" value={(threshold ?? 0.5) * 100}
                onChange={(e) => setThreshold(Number(e.target.value) / 100)} />
              <span className="num font-semibold w-[72px] text-right">{opText[op] ?? op} {((threshold ?? 0) * 100).toFixed(1)}%</span>
            </div>
            {claim.threshold && threshold !== claim.threshold.value && <button className="btn-ghost btn-sm mt-1" onClick={() => setThreshold(claim.threshold!.value)}>Reset to the claim's {(claim.threshold.value * 100).toFixed(1)}%</button>}
          </Card>
        </div>

        <div className="space-y-4 min-w-0">
          {err && <Note tone="crit">{err}</Note>}
          {busy && !res && <Spinner label="Searching worlds" />}
          {res && (
            <>
              <section className="card card-pad" role="status" aria-label="Adversarial result">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="h-sec">{res.verdict === "contested" ? "The decision can be reversed by unknown outcomes alone" : res.verdict === "always_passes" ? "No feasible world fails" : res.verdict === "always_fails" ? "No feasible world passes" : "Solver could not decide"}</h2>
                  <span className="text-[0.75rem] text-ink2 num">{res.engine} · {res.execution_ms.toFixed(0)} ms{busy ? " · updating…" : ""}</span>
                </div>
                {sentence && <p className="text-[0.875rem] text-ink mt-1">{sentence}</p>}
                {cx && <div className="mt-2"><Badge tone={cx.status === "sat" ? "brand" : "neutral"}>{cx.status === "sat" ? "Minimum counterexample (proven optimal)" : "No counterexample exists"}</Badge></div>}
              </section>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Legend kinds={["obs-pos", "obs-neg", "hyp-pos", "hyp-neg"]} />
                <button className="btn-secondary btn-sm" onClick={() => download(`adversarial-worlds-${res.objective}.json`, JSON.stringify({ problem: res.problem, reference: res.reference?.world, pass: res.pass?.world ?? res.pair?.pass_world?.world, fail: res.fail?.world ?? res.pair?.fail_world?.world, verdict: res.verdict, engine: res.engine }, null, 2), "application/json")}><Download size={14} />Export worlds</button>
              </div>
              <div className="grid md:grid-cols-2 gap-4">
                {res.pair ? (
                  res.pair.status === "sat" ? <>
                    <WorldPanel title="Passing world" tone="pos" res={res.pair.pass_world} maxTotal={maxTotal} note={`${int(res.pair.distance)} unknown outcomes differ between the two worlds.`} />
                    <WorldPanel title="Failing world" tone="neg" res={res.pair.fail_world} maxTotal={maxTotal} />
                  </> : <Note>{res.pair.message}</Note>
                ) : <>
                  {needsRef && res.reference?.passes
                    ? <WorldPanel title={passTitle} tone="pos" res={{ ...(res.reference as SideRes), status: "sat", optimal: false }} maxTotal={maxTotal} note="The reference you chose. The failing world is measured from here." />
                    : <WorldPanel title="Closest passing world" tone="pos" res={res.pass} maxTotal={maxTotal} note={res.pass?.objective_description} />}
                  {needsRef && res.reference && !res.reference.passes
                    ? <WorldPanel title="Reference world (fails)" tone="neg" res={{ ...(res.reference as SideRes), status: "sat", optimal: false }} maxTotal={maxTotal} note="The reference you chose. The passing world is measured from here." />
                    : <WorldPanel title="Closest failing world" tone="neg" res={res.fail} maxTotal={maxTotal} note={res.fail?.objective_description} />}
                </>}
              </div>
              <Note>{res.note} <InfoTip>Each world assigns positive or negative to every unknown outcome within the confirmed ranges. Hatched segments are hypothetical; solid segments are observed and never change.</InfoTip></Note>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
