import { Download, Plus, Shuffle, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Badge, Card, Empty, InfoTip, Note, PageHeader, Spinner } from "../components/ui";
import { api, ApiError, download } from "../lib/api";

interface BGroup { label: string; size: number; rate: string; hard_size: boolean }
interface BReq { domain: string; groups: BGroup[]; total: number | null; overall_rate: string | null; rounding: "exact" | "nearest"; exclusive: boolean; exhaustive: boolean; threshold: string | null }
interface Domain { id: string; title: string; population: string; outcome: string; defaults: BReq }
interface Change { claim_id: string; label: string; removed: boolean; adjustment: number; unit: string; original: string; repaired_value?: string; change_pp?: string }
interface Result {
  status: string; message?: string; conflict?: { claims: string[]; explanations: Record<string, { explanation: string }> };
  repair?: { status: string; objective?: string; objective_unit?: string; repairs?: { changes: Change[]; verified: boolean }[] };
  decisions?: { id: string; label: string; verdict: string }[];
}
interface Spec { title: string; claims: { id: string; label: string }[] }
interface Built { spec: Spec; spec_sha256: string; result: Result; implied_overall_rate: { exact: string; percent: number; assumes: string } }
interface Contradiction { status: string; claim_id?: string; from?: string; to?: string; shift_pp?: number; spec: Spec; result?: Result; note?: string }

const STATUS: Record<string, [string, "pos" | "neg" | "warn"]> = {
  sat: ["Consistent: all claims can hold together", "pos"], unsat: ["Contradiction: the claims cannot all be true", "neg"],
  unknown: ["Solver could not decide in time", "warn"], timeout: ["Solver timed out", "warn"],
};
const VERDICT: Record<string, string> = {
  established: "met in every consistent world", refuted: "not met in any consistent world",
  not_established: "not established (met in some consistent worlds, not in others)", unknown: "solver could not decide", undefined: "undefined (the group may be empty)",
};

function Outcome({ r, spec }: { r: Result; spec: Spec }) {
  const [txt, tone] = STATUS[r.status] ?? [r.status, "warn"];
  const label = (id: string) => spec.claims.find((c) => c.id === id)?.label ?? id;
  const rep = r.repair?.repairs?.[0];
  return (
    <div className="grid gap-3 text-sm" role="status" aria-label="Builder result">
      <Badge tone={tone}>{txt}</Badge>
      {r.status !== "sat" && r.status !== "unsat" && <p className="text-ink2">Unknown or timeout is never reported as a contradiction.</p>}
      {r.conflict && (
        <div><div className="label mb-1">Claims that conflict</div>
          <ul className="grid gap-1">{r.conflict.claims.map((c) => <li key={c}><span className="font-medium">{label(c)}</span>
            {r.conflict?.explanations[c]?.explanation && <span className="block text-xs text-ink2">{r.conflict.explanations[c].explanation}</span>}</li>)}</ul></div>
      )}
      {rep && (
        <div className="rounded-lg border border-dashed border-line p-3">
          <div className="label mb-1">Smallest repair (hypothetical, not a verified replacement)</div>
          {rep.changes.map((c) => <p key={c.claim_id}><span className="font-medium">{c.label}</span>: {c.removed ? "remove" : `${c.original} → ${c.repaired_value}`}{c.change_pp ? ` (${c.change_pp} pp)` : ""}</p>)}
          <p className="text-xs text-muted mt-1">{rep.verified ? "Re-checked with exact arithmetic." : "Not re-checked."} Cost {r.repair?.objective} {r.repair?.objective_unit}.</p>
        </div>
      )}
      {r.decisions && r.decisions.length > 0 && (
        <ul className="grid gap-1">{r.decisions.map((d) => <li key={d.id}><span className="text-ink2">{d.label}:</span> <span className="font-medium">{VERDICT[d.verdict] ?? d.verdict}</span></li>)}</ul>
      )}
    </div>
  );
}

export default function Builder() {
  const [domains, setDomains] = useState<Domain[] | null>(null);
  const [req, setReq] = useState<BReq | null>(null);
  const [built, setBuilt] = useState<Built | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [cx, setCx] = useState<Contradiction | null>(null);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    api.get<Domain[]>("/api/builder/domains").then((d) => { setDomains(d); setReq(d.find((x) => x.id === "employee")?.defaults ?? d[0].defaults); })
      .catch((e: ApiError) => setErr(e.message));
  }, []);
  useEffect(() => {
    if (!req) return;
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      setBusy(true); setCx(null);
      api.post<Built>("/api/builder/build", req).then((b) => { setBuilt(b); setErr(null); }).catch((e: ApiError) => setErr(e.message)).finally(() => setBusy(false));
    }, 350);
  }, [req]);

  if (!domains || !req) return err ? <Empty title="Could not load the scenario builder">{err}</Empty> : <Spinner label="Loading the scenario builder" />;
  const set = (p: Partial<BReq>) => setReq({ ...req, ...p });
  const setG = (i: number, p: Partial<BGroup>) => set({ groups: req.groups.map((g, j) => (j === i ? { ...g, ...p } : g)) });
  const dom = domains.find((d) => d.id === req.domain)!;
  const sum = req.groups.reduce((a, g) => a + (g.size || 0), 0);

  async function contradict() {
    setBusy(true);
    try { setCx(await api.post<Contradiction>("/api/builder/contradict", req)); } catch (e) { setErr((e as ApiError).message); } finally { setBusy(false); }
  }
  async function certificate(spec: Spec, name: string) {
    try { const c = await api.post<unknown>("/api/certificates/multiclaim", { spec }); download(name, JSON.stringify(c, null, 2), "application/json"); }
    catch (e) { setErr((e as ApiError).message); }
  }

  return (
    <div className="grid gap-5">
      <PageHeader title="Scenario Builder"
        subtitle="Build a fictional report from a few subgroup numbers, check whether its claims can all be true, and introduce a contradiction the solver confirms. Uses the same engine as the Multi-Claim Reality Engine." />
      <Note tone="warn">Every preset is fictional and labelled synthetic. The builder demonstrates the mathematics; it does not make or recommend real decisions.</Note>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <Card title="Report" subtitle={`${dom.population}, outcome: ${dom.outcome}`}
          actions={<select className="select" aria-label="Preset" value={req.domain} onChange={(e) => setReq(domains.find((d) => d.id === e.target.value)!.defaults)}>
            {domains.map((d) => <option key={d.id} value={d.id}>{d.title}</option>)}</select>}>
          <div className="grid gap-4">
            <div className="overflow-x-auto">
              <table className="tbl tbl-compact w-full">
                <colgroup><col /><col className="w-[7rem]" /><col className="w-[6.5rem]" /><col className="w-[5rem]" /><col className="w-[2.75rem]" /></colgroup>
                <thead><tr><th>Subgroup</th><th>Size</th><th>Rate</th><th><span className="inline-flex items-center gap-1">Fixed<InfoTip>A fixed size is never changed by a repair.</InfoTip></span></th><th /></tr></thead>
                <tbody>{req.groups.map((g, i) => (
                  <tr key={i}>
                    <td><input className="input h-8" aria-label={`Subgroup ${i + 1} name`} value={g.label} onChange={(e) => setG(i, { label: e.target.value })} /></td>
                    <td><input className="input h-8 num" type="number" min={1} aria-label={`Subgroup ${i + 1} size`} value={g.size} onChange={(e) => setG(i, { size: Math.max(1, Number(e.target.value) || 1) })} /></td>
                    <td><input className="input h-8 num" aria-label={`Subgroup ${i + 1} rate`} value={g.rate} onChange={(e) => setG(i, { rate: e.target.value })} /></td>
                    <td className="text-center !align-middle"><input type="checkbox" aria-label={`Subgroup ${i + 1} size fixed`} checked={g.hard_size} onChange={(e) => setG(i, { hard_size: e.target.checked })} /></td>
                    <td><button className="btn-ghost btn-sm" aria-label={`Remove ${g.label}`} disabled={req.groups.length <= 1} onClick={() => set({ groups: req.groups.filter((_, j) => j !== i) })}><Trash2 size={14} /></button></td>
                  </tr>))}</tbody>
              </table>
            </div>
            <div><button className="btn-secondary btn-sm" disabled={req.groups.length >= 8} onClick={() => set({ groups: [...req.groups, { label: `Group ${req.groups.length + 1}`, size: 100, rate: "50%", hard_size: true }] })}><Plus size={14} />Add subgroup</button></div>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="grid gap-1 text-sm"><span className="font-medium">Stated total</span>
                <input className="input num" type="number" min={1} placeholder={`sum of subgroups: ${sum.toLocaleString()}`} value={req.total ?? ""} onChange={(e) => set({ total: e.target.value ? Math.max(1, Number(e.target.value)) : null })} /></label>
              <label className="grid gap-1 text-sm"><span className="font-medium">Stated overall rate</span>
                <div className="flex gap-1">
                  <input className="input num" placeholder="none stated" value={req.overall_rate ?? ""} onChange={(e) => set({ overall_rate: e.target.value || null })} />
                  {built && <button className="btn-secondary btn-sm whitespace-nowrap" title={built.implied_overall_rate.assumes} onClick={() => set({ overall_rate: `${+built.implied_overall_rate.percent.toFixed(4)}%` })}>Use implied</button>}
                </div></label>
              <label className="grid gap-1 text-sm"><span className="font-medium">Rates are</span>
                <select className="select" value={req.rounding} onChange={(e) => set({ rounding: e.target.value as BReq["rounding"] })}>
                  <option value="exact">Exact</option><option value="nearest">Rounded to the digits shown</option></select></label>
              <label className="grid gap-1 text-sm"><span className="font-medium">Decision threshold (overall)</span>
                <input className="input num" placeholder="none" value={req.threshold ?? ""} onChange={(e) => set({ threshold: e.target.value || null })} /></label>
            </div>
            <div className="flex flex-wrap gap-4 text-sm">
              <label className="flex items-center gap-2"><input type="checkbox" checked={req.exclusive} onChange={(e) => set({ exclusive: e.target.checked })} />Subgroups do not overlap</label>
              <label className="flex items-center gap-2"><input type="checkbox" checked={req.exhaustive} onChange={(e) => set({ exhaustive: e.target.checked })} />Subgroups cover everyone</label>
            </div>
            {built && <p className="text-sm text-ink2">If the subgroups do not overlap, cover everyone and every rate is exact, the overall rate is <span className="num font-semibold text-ink">{+built.implied_overall_rate.percent.toFixed(4)}%</span> ({built.implied_overall_rate.exact}).</p>}
          </div>
        </Card>

        <div className="grid gap-5 content-start">
          <Card title="Solver result" subtitle="Exact integer constraints solved with Z3; the claims are re-checked with exact arithmetic."
            actions={built && <button className="btn-secondary btn-sm" onClick={() => certificate(built.spec, "scenario-certificate.json")}><Download size={14} />Certificate</button>}>
            {err && <Note tone="crit">{err}</Note>}
            {!built ? <Spinner label="Solving" /> : <div className={busy ? "opacity-60" : ""}><Outcome r={built.result} spec={built.spec} /></div>}
          </Card>
          <Card title="Introduce a contradiction" subtitle="Finds the smallest whole-point change to one stated rate that the solver confirms makes the report inconsistent.">
            <div className="grid gap-3 text-sm">
              <div><button className="btn-primary btn-sm" disabled={busy || built?.result.status !== "sat"} onClick={contradict}><Shuffle size={14} />Introduce contradiction</button>
                {built && built.result.status !== "sat" && <span className="ml-2 text-xs text-muted">The report is already inconsistent.</span>}</div>
              {cx && cx.status === "introduced" && cx.result && (
                <div className="grid gap-2">
                  <p><Badge tone="hyp">Hypothetical edit</Badge> <span className="font-medium">{cx.spec.claims.find((c) => c.id === cx.claim_id)?.label}</span>: {cx.from} → {cx.to} ({cx.shift_pp! > 0 ? "+" : ""}{cx.shift_pp} pp)</p>
                  <Outcome r={cx.result} spec={cx.spec} />
                  <p className="text-xs text-muted">{cx.note}</p>
                  <div><button className="btn-secondary btn-sm" onClick={() => certificate(cx.spec, "contradiction-certificate.json")}><Download size={14} />Certificate for the edited report</button></div>
                </div>
              )}
              {cx && cx.status !== "introduced" && <p className="text-ink2">{cx.note ?? cx.status.replace(/_/g, " ")}</p>}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
