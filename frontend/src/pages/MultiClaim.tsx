import { Download, Play, Plus, RotateCcw, Trash2 } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Badge, Card, InfoTip, Note, PageHeader, Spinner } from "../components/ui";
import { api, ApiError, download } from "../lib/api";
import { int } from "../lib/format";

// ---- types mirroring backend/app/engines/multiclaim.py ----------------------
type Op = "=" | "<=" | ">=" | "<" | ">";
interface Group { id: string; label: string }
interface Relation { kind: "partition" | "subset" | "union"; whole: string; parts: string[]; exclusive?: boolean; exhaustive?: boolean; intersection?: string | null; source?: { quote?: string | null } | null }
interface Claim {
  id: string; label: string; kind: "size" | "count" | "rate" | "compare"; group: string; other_group?: string | null;
  measure?: "positive" | "negative"; op?: Op; value?: string; rounding?: "exact" | "nearest" | "truncate"; resolution?: string | null;
  hard?: boolean; weight?: string; removable?: boolean; removal_cost?: string; source?: { quote?: string | null; document_id?: string | null } | null;
}
interface Decision { id: string; label: string; group: string; measure?: "positive" | "negative"; op: ">=" | ">" | "<=" | "<"; threshold: string }
interface Spec { title: string; synthetic: boolean; groups: Group[]; relations: Relation[]; claims: Claim[]; decisions: Decision[]; summary?: string }
type World = Record<string, { n: number; p: number }>;
interface Range { min: number | null; max: number | null; max_unbounded?: boolean; min_unbounded?: boolean; status?: string }
interface Explanation { quantity: string; explanation?: string; basis?: string; stated?: string; rate_text?: string; gap_pp_from_stated_value?: string; gap_pp_from_permitted_band?: string; n?: Range; q?: Range; min?: number | null; max?: number | null }
interface RepairChange { claim_id: string; label: string; removed: boolean; adjustment: number; unit: string; original: string; repaired_value?: string; repaired_exact?: string }
interface DecisionResult { id: string; label: string; condition: string; verdict: string; group_may_be_empty: boolean; pass_world: { status: string; world: World | null; verified?: boolean }; fail_world: { status: string; world: World | null; verified?: boolean } }
interface Result {
  status: "sat" | "unsat" | "unknown" | "timeout"; message: string; execution_ms: number; solver_checks: number; spec_sha256: string; engine: string;
  individually_feasible: Record<string, string>; nonlinear: boolean; assumptions_note: string;
  witness?: { world: World; verified: boolean; violations: string[] };
  groups?: Record<string, { n: Range; p: Range }>; decisions?: DecisionResult[]; insufficiently_specified?: string[];
  unsat_core?: string[];
  conflict?: { claims: string[]; inclusion_minimal: boolean; integrality_only: boolean; explanations: Record<string, Explanation>; sources: Record<string, { quote?: string | null } | null> };
  substantive_conflict?: { claims: string[]; inclusion_minimal_over_integers: boolean; note: string } | null;
  minimum_conflict?: { status: string; size?: number; claims?: string[] | null; searched_up_to_size?: number };
  repair?: { status: string; optimal?: boolean; objective?: string; objective_unit?: string; repairs?: { changes: RepairChange[]; world: World; verified: boolean }[]; note?: string; message?: string };
}
interface PresetInfo { id: string; title: string; summary: string; synthetic: boolean }

const KIND_LABEL: Record<Claim["kind"], string> = { size: "Group size", count: "Outcome count", rate: "Outcome rate", compare: "Rate comparison" };
const OPS: Op[] = ["=", "<=", ">=", "<", ">"];
const OPTXT: Record<string, string> = { "=": "=", "<=": "≤", ">=": "≥", "<": "<", ">": ">" };

/** "37/50", "0.74" or "74%" -> number */
function num(s: string | undefined | null): number | null {
  if (s == null) return null;
  const t = String(s).trim();
  if (t.endsWith("%")) return Number(t.slice(0, -1)) / 100;
  if (t.includes("/")) { const [a, b] = t.split("/").map(Number); return b ? a / b : null; }
  const v = Number(t);
  return Number.isFinite(v) ? v : null;
}
const ppText = (s?: string) => { const v = num(s); return v == null ? "—" : `${Number(v.toFixed(2))} pp`; };
const rangeText = (r?: Range) => !r || r.status === "not_computed" ? "not computed" : r.min == null && r.max == null ? "—"
  : r.max == null ? `${int(r.min)} or more` : r.min === r.max ? int(r.min) : `${int(r.min)}–${int(r.max)}`;

function verdictBadge(v: string) {
  const map: Record<string, [Parameters<typeof Badge>[0]["tone"], string]> = {
    established: ["pos", "Established"], refuted: ["neg", "Refuted"], not_established: ["warn", "Not established"],
    undefined: ["unk", "Undefined (empty group)"], unknown: ["unk", "Solver unknown"],
  };
  const [t, l] = map[v] ?? ["neutral", v];
  return <Badge tone={t}>{l}</Badge>;
}

function claimText(c: Claim, groups: Group[]) {
  const g = groups.find((x) => x.id === c.group)?.label ?? c.group;
  const m = c.measure === "negative" ? "negative" : "positive";
  if (c.kind === "size") return `${g}: size ${OPTXT[c.op ?? "="]} ${c.value}`;
  if (c.kind === "count") return `${g}: ${m} outcomes ${OPTXT[c.op ?? "="]} ${c.value}`;
  if (c.kind === "rate") return `${g}: ${m} rate ${OPTXT[c.op ?? "="]} ${c.value}${c.rounding && c.rounding !== "exact" ? ` (${c.rounding === "nearest" ? "rounded" : "truncated"})` : ""}`;
  return `${g} ${m} rate ${OPTXT[c.op ?? ">="]} ${groups.find((x) => x.id === c.other_group)?.label ?? c.other_group}`;
}

function WorldTable({ world, groups, caption }: { world: World; groups: Group[]; caption: string }) {
  return (
    <table className="tbl tbl-compact">
      <caption className="sr-only">{caption}</caption>
      <thead><tr><th>Group</th><th className="text-right">Size</th><th className="text-right">Positive</th><th className="text-right">Rate</th></tr></thead>
      <tbody>
        {groups.map((g) => {
          const w = world[g.id];
          return (
            <tr key={g.id}>
              <td>{g.label}</td><td className="text-right num">{int(w.n)}</td><td className="text-right num">{int(w.p)}</td>
              <td className="text-right num">{w.n ? `${((w.p / w.n) * 100).toFixed(1)}%` : "—"}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="block"><span className="label block mb-1">{label}</span>{children}</label>;
}

export default function MultiClaim() {
  const [presets, setPresets] = useState<PresetInfo[]>([]);
  const [presetId, setPresetId] = useState("employee-contradiction");
  const [spec, setSpec] = useState<Spec | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [stale, setStale] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);

  useEffect(() => { api.get<PresetInfo[]>("/api/multiclaim/presets").then(setPresets).catch((e: ApiError) => setErr(e.message)); }, []);
  function load(pid: string) {
    setResult(null); setErr(null); setEditing(null);
    api.get<Spec>(`/api/multiclaim/presets/${pid}`).then((s) => { setSpec(s); setStale(false); run(s); }).catch((e: ApiError) => setErr(e.message));
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => load(presetId), [presetId]);

  async function run(s: Spec | null = spec) {
    if (!s) return;
    setBusy(true); setErr(null);
    try {
      const { summary: _omit, ...body } = s;
      void _omit;
      setResult(await api.post<Result>("/api/multiclaim/solve", body));
      setStale(false);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "The solver request failed.");
    } finally { setBusy(false); }
  }

  const edit = (f: (s: Spec) => Spec) => { setSpec((s) => (s ? f(structuredClone(s)) : s)); setStale(true); };
  const groups = spec?.groups ?? [];
  const glabel = (id: string) => groups.find((g) => g.id === id)?.label ?? id;
  const claimById = useMemo(() => Object.fromEntries((spec?.claims ?? []).map((c) => [c.id, c])), [spec]);

  // The headline claim of a conflict: the aggregate one, i.e. the rate claim about the largest
  // group whose value the other claims pin down (ties: the larger gap).
  const headline = useMemo(() => {
    const ex = result?.conflict?.explanations;
    if (!ex) return null;
    const shown = result?.substantive_conflict?.claims ?? result?.conflict?.claims ?? [];
    let best: string | null = null, size = -1, gap = -1;
    for (const id of shown) {
      if (!ex[id]?.rate_text) continue;
      const n = ex[id]?.n?.min ?? 0, g = num(ex[id]?.gap_pp_from_stated_value) ?? -1;
      if (n > size || (n === size && g > gap)) { size = n; gap = g; best = id; }
    }
    return best ?? shown[0] ?? null;
  }, [result]);

  const newId = (prefix: string, taken: string[]) => { let i = taken.length + 1; while (taken.includes(`${prefix}${i}`)) i++; return `${prefix}${i}`; };

  return (
    <div>
      <PageHeader title="Multi-Claim Reality Engine"
        subtitle="Checks whether several related claims can all be true of one population. Claims become exact integer constraints solved with Z3; every world it returns is re-checked with exact arithmetic." />

      <div className="card card-pad mb-4 flex flex-wrap items-end gap-3">
        <Field label="Example report">
          <select className="select w-full sm:w-[360px]" value={presetId} onChange={(e) => setPresetId(e.target.value)} aria-label="Example report">
            {presets.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
          </select>
        </Field>
        {spec?.synthetic && <Badge tone="warn">Synthetic example</Badge>}
        <div className="flex-1" />
        <button className="btn-secondary" onClick={() => load(presetId)}>
          <RotateCcw size={15} />Reset example
        </button>
        <button className="btn-primary" onClick={() => run()} disabled={busy || !spec}><Play size={15} />{busy ? "Solving…" : "Check consistency"}</button>
      </div>
      {presets.find((p) => p.id === presetId)?.summary && <p className="text-[0.8125rem] text-ink2 -mt-2 mb-4">{presets.find((p) => p.id === presetId)?.summary}</p>}
      {err && <div className="mb-4"><Note tone="crit">{err}</Note></div>}

      <div className="grid xl:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] gap-4 items-start">
        {/* ------------------------------- editor ------------------------------- */}
        <div className="space-y-4 order-2 xl:order-1">
          {spec && <>
            <Card title="Claims" subtitle="Each claim becomes one constraint. Hard claims are never changed by a repair."
              actions={<button className="btn-secondary btn-sm" onClick={() => { const id = newId("c", spec.claims.map((c) => c.id)); edit((s) => ({ ...s, claims: [...s.claims, { id, label: "New claim", kind: "rate", group: s.groups[0].id, op: "=", value: "50%", rounding: "exact", weight: "1" }] })); setEditing(id); }}><Plus size={14} />Add claim</button>}>
              <div className="space-y-2">
                {spec.claims.map((c, i) => editing !== c.id ? (
                  <div key={c.id} className="rounded-md border border-line px-2.5 py-2 flex items-start gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5"><span className="text-[0.8125rem] font-medium text-ink">{c.label}</span>{c.hard && <Badge>Hard</Badge>}{c.rounding && c.rounding !== "exact" && <Badge tone="brand">Rounding model</Badge>}</div>
                      <div className="text-[0.75rem] text-ink2 num">{claimText(c, groups)}</div>
                      {c.source?.quote && <div className="text-[0.75rem] text-muted italic truncate" title={c.source.quote}>“{c.source.quote}”</div>}
                    </div>
                    <button className="btn-ghost btn-sm" onClick={() => setEditing(c.id)} aria-label={`Edit claim ${c.label}`}>Edit</button>
                  </div>
                ) : (
                  <div key={c.id} className="rounded-md border border-brand p-2.5">
                    <div className="flex items-center gap-2">
                      <input className="input h-8 flex-1 min-w-0" aria-label={`Claim ${i + 1} label`} value={c.label} onChange={(e) => edit((s) => { s.claims[i].label = e.target.value; return s; })} />
                      <label className="flex items-center gap-1 text-[0.75rem] text-ink2 whitespace-nowrap"><input type="checkbox" checked={!!c.hard} onChange={(e) => edit((s) => { s.claims[i].hard = e.target.checked; return s; })} />Hard</label>
                      <button className="btn-ghost btn-sm" aria-label={`Remove claim ${c.label}`} onClick={() => edit((s) => ({ ...s, claims: s.claims.filter((_, j) => j !== i) }))}><Trash2 size={14} /></button>
                    </div>
                    <div className="mt-2 grid grid-cols-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)_minmax(0,0.9fr)] gap-2">
                      <select className="select h-8 text-[0.75rem]" aria-label="Claim type" value={c.kind} onChange={(e) => edit((s) => { const k = e.target.value as Claim["kind"]; s.claims[i] = { ...s.claims[i], kind: k, rounding: "exact", op: k === "compare" ? ">=" : "=", other_group: k === "compare" ? s.groups.find((g) => g.id !== c.group)?.id : null }; return s; })}>
                        {Object.entries(KIND_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                      </select>
                      <select className="select h-8 text-[0.75rem]" aria-label="Group" value={c.group} onChange={(e) => edit((s) => { s.claims[i].group = e.target.value; return s; })}>
                        {groups.map((g) => <option key={g.id} value={g.id}>{g.label}</option>)}
                      </select>
                      {c.kind !== "size" ? (
                        <select className="select h-8 text-[0.75rem]" aria-label="Outcome" value={c.measure ?? "positive"} onChange={(e) => edit((s) => { s.claims[i].measure = e.target.value as "positive" | "negative"; return s; })}>
                          <option value="positive">Positive</option><option value="negative">Negative</option>
                        </select>) : <span className="hidden sm:block" />}
                    </div>
                    <div className="mt-2 grid grid-cols-[72px_minmax(0,1fr)] sm:grid-cols-[72px_minmax(0,180px)] gap-2">
                      <select className="select h-8 text-[0.8125rem]" aria-label="Comparison" value={c.op ?? "="} onChange={(e) => edit((s) => { s.claims[i].op = e.target.value as Op; if (e.target.value !== "=") s.claims[i].rounding = "exact"; return s; })}>
                        {OPS.filter((o) => c.kind !== "compare" || o !== "=").map((o) => <option key={o} value={o}>{OPTXT[o]}</option>)}
                      </select>
                      {c.kind === "compare"
                        ? <select className="select h-8 text-[0.75rem]" aria-label="Compared group" value={c.other_group ?? ""} onChange={(e) => edit((s) => { s.claims[i].other_group = e.target.value; return s; })}>
                          {groups.filter((g) => g.id !== c.group).map((g) => <option key={g.id} value={g.id}>{g.label}</option>)}
                        </select>
                        : <input className="input h-8 num text-[0.75rem]" aria-label="Value" value={c.value ?? ""} onChange={(e) => edit((s) => { s.claims[i].value = e.target.value; return s; })} />}
                    </div>
                    {c.kind === "rate" && (c.op ?? "=") === "=" && (
                      <div className="mt-2 flex flex-wrap items-center gap-2 text-[0.75rem] text-ink2">
                        <span>Reported as</span>
                        <select className="select h-7 w-auto text-[0.75rem]" aria-label="Rounding model" value={c.rounding ?? "exact"} onChange={(e) => edit((s) => { s.claims[i].rounding = e.target.value as Claim["rounding"]; return s; })}>
                          <option value="exact">an exact value</option><option value="nearest">rounded to nearest</option><option value="truncate">truncated</option>
                        </select>
                        {c.rounding && c.rounding !== "exact" && <>
                          <span>unit</span>
                          <input className="input h-7 w-[70px] num text-[0.75rem]" aria-label="Rounding unit" placeholder="from digits" value={c.resolution ?? ""} onChange={(e) => edit((s) => { s.claims[i].resolution = e.target.value || null; return s; })} />
                        </>}
                      </div>
                    )}
                    <div className="mt-2 flex justify-end"><button className="btn-secondary btn-sm" onClick={() => setEditing(null)}>Done</button></div>
                  </div>
                ))}
              </div>
            </Card>

            <Card title="Groups and relations" subtitle="Groups are only exclusive or exhaustive when a relation says so. Overlaps need an explicit intersection group.">
              <div className="flex flex-wrap gap-1.5 mb-3">
                {groups.map((g) => <span key={g.id} className="inline-flex items-center gap-1 rounded border border-line bg-subtle px-2 py-0.5 text-[0.75rem]"><span className="font-medium">{g.label}</span><span className="text-muted font-mono">{g.id}</span></span>)}
              </div>
              {spec.relations.length === 0 && <p className="text-[0.8125rem] text-ink2">No relations: every group is treated as unrelated.</p>}
              <ul className="space-y-2">
                {spec.relations.map((r, i) => (
                  <li key={i} className="rounded-md border border-line p-2.5 text-[0.8125rem]">
                    {r.kind === "partition" && <>
                      <span className="font-medium">{glabel(r.whole)}</span> is split into {r.parts.map(glabel).join(", ")}
                      <div className="mt-1.5 flex flex-wrap gap-3 text-[0.75rem] text-ink2">
                        <label className="flex items-center gap-1"><input type="checkbox" checked={!!r.exclusive} onChange={(e) => edit((s) => { s.relations[i].exclusive = e.target.checked; return s; })} />No overlap (exclusive)</label>
                        <label className="flex items-center gap-1"><input type="checkbox" checked={!!r.exhaustive} onChange={(e) => edit((s) => { s.relations[i].exhaustive = e.target.checked; return s; })} />Covers everyone (exhaustive)</label>
                      </div>
                    </>}
                    {r.kind === "subset" && <><span className="font-medium">{glabel(r.parts[0])}</span> is part of {glabel(r.whole)}</>}
                    {r.kind === "union" && <><span className="font-medium">{glabel(r.whole)}</span> = {glabel(r.parts[0])} ∪ {glabel(r.parts[1])}, overlap modelled as {glabel(r.intersection ?? "")}</>}
                  </li>
                ))}
              </ul>
            </Card>

            <Card title="Decisions" subtitle="Thresholds checked against every world consistent with the claims.">
              {spec.decisions.length === 0 ? <p className="text-[0.8125rem] text-ink2">No decision threshold in this example.</p> : (
                <div className="space-y-2">
                  {spec.decisions.map((d, i) => (
                    <div key={d.id} className="grid grid-cols-[minmax(0,1fr)_72px_90px] sm:grid-cols-[minmax(0,1fr)_auto_72px_90px] gap-2 items-center">
                      <span className="text-[0.8125rem] col-span-3 sm:col-span-1" title={d.label}>{d.label}</span>
                      <span className="text-[0.75rem] text-ink2 truncate">{glabel(d.group)}</span>
                      <select className="select h-8 text-[0.8125rem]" aria-label="Decision comparison" value={d.op} onChange={(e) => edit((s) => { s.decisions[i].op = e.target.value as Decision["op"]; return s; })}>
                        {([">=", ">", "<=", "<"] as const).map((o) => <option key={o} value={o}>{OPTXT[o]}</option>)}
                      </select>
                      <input className="input h-8 num text-[0.75rem]" aria-label="Decision threshold" value={d.threshold} onChange={(e) => edit((s) => { s.decisions[i].threshold = e.target.value; return s; })} />
                    </div>
                  ))}
                </div>)}
            </Card>
          </>}
          {!spec && !err && <Spinner label="Loading example" />}
        </div>

        {/* ------------------------------- results ------------------------------ */}
        <div className="space-y-4 order-1 xl:order-2">
          {busy && !result && <Spinner label="Solving" />}
          {stale && result && <Note tone="warn">The claims changed since this result was computed. Run the check again before relying on it.</Note>}
          {result && <Results r={result} spec={spec!} headline={headline} claimById={claimById} groups={groups} />}
        </div>
      </div>
    </div>
  );
}

function Results({ r, spec, headline, claimById, groups }: { r: Result; spec: Spec; headline: string | null; claimById: Record<string, Claim>; groups: Group[] }) {
  const label = (id: string) => claimById[id]?.label ?? id;
  const shown = r.substantive_conflict?.claims ?? r.conflict?.claims ?? [];
  const ex = headline ? r.conflict?.explanations[headline] : undefined;
  const statusUi = r.status === "unsat"
    ? { tone: "border-neg bg-critbg", title: "Contradiction: these claims cannot all be true", text: r.message }
    : r.status === "sat" ? { tone: "border-pos bg-[#E7F2EE]", title: "Consistent: all claims can hold together", text: r.message }
      : { tone: "border-line bg-subtle", title: r.status === "timeout" ? "Solver time limit reached" : "Solver could not decide", text: r.message };
  return (
    <>
      <section className={`card card-pad border-l-4 ${statusUi.tone}`} role="status" aria-label="Consistency verdict">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="h-sec">{statusUi.title}</h2>
          <span className="text-[0.75rem] text-ink2 num">{r.solver_checks} solver checks · {r.execution_ms.toFixed(0)} ms</span>
        </div>
        <p className="text-[0.8125rem] text-ink2 mt-1">{statusUi.text}</p>
      </section>

      {r.status === "unsat" && r.conflict && (
        <Card title="Why they conflict" subtitle={r.substantive_conflict ? "These claims conflict even if counts could be fractional." : "This conflict exists only because people are counted in whole numbers."}>
          {ex && headline && (
            <div className="rounded-md border border-line bg-subtle p-3 mb-3 tinted">
              <div className="label">If {ex.basis === "all other claims" ? "every other claim" : "the other conflicting claims"} is true</div>
              <div className="mt-1 grid grid-cols-3 gap-2">
                <div><div className="label">Implied</div><div className="text-[1.25rem] font-semibold num text-ink">{ex.rate_text ?? rangeText({ min: ex.min ?? null, max: ex.max ?? null })}</div></div>
                <div><div className="label">Reported</div><div className="text-[1.25rem] font-semibold num text-neg">{claimById[headline]?.value}</div></div>
                <div><div className="label">Discrepancy</div><div className="text-[1.25rem] font-semibold num text-ink">{ex.gap_pp_from_stated_value ? ppText(ex.gap_pp_from_stated_value) : "—"}</div></div>
              </div>
              <p className="text-[0.8125rem] text-ink2 mt-2">{ex.explanation}</p>
            </div>
          )}
          <ol className="space-y-2">
            {shown.map((id) => (
              <li key={id} className="text-[0.8125rem]">
                <div className="flex flex-wrap items-center gap-2"><span className="font-medium">{label(id)}</span>{claimById[id]?.hard && <Badge>Hard</Badge>}<span className="text-ink2">{claimById[id] && claimText(claimById[id], groups)}</span></div>
                {r.conflict!.explanations[id]?.explanation && id !== headline && <p className="text-[0.75rem] text-ink2 mt-0.5">{r.conflict!.explanations[id].explanation}</p>}
                {r.conflict!.sources[id]?.quote && <p className="text-[0.75rem] text-muted italic mt-0.5">Source: “{r.conflict!.sources[id]!.quote}”</p>}
              </li>
            ))}
          </ol>
          <dl className="mt-3 grid sm:grid-cols-2 gap-2 text-[0.75rem]">
            <div className="rounded border border-line p-2">
              <dt className="font-medium text-ink">Inclusion-minimal conflict <InfoTip>Removing any one of these claims makes the rest consistent (whole-number arithmetic). There can be other minimal conflicts.</InfoTip></dt>
              <dd className="text-ink2 mt-0.5">{r.conflict.claims.map(label).join(" · ")}{!r.conflict.inclusion_minimal && " (minimality not established)"}</dd>
            </div>
            <div className="rounded border border-line p-2">
              <dt className="font-medium text-ink">Minimum-size conflict <InfoTip>The fewest claims that conflict, found by checking every smaller subset (within a search budget).</InfoTip></dt>
              <dd className="text-ink2 mt-0.5">{r.minimum_conflict?.status === "minimum" ? `${r.minimum_conflict.size} claims${r.minimum_conflict.claims ? ": " + r.minimum_conflict.claims.map(label).join(" · ") : ""}` : r.minimum_conflict?.status === "budget_exhausted" ? `Not established (searched sizes up to ${r.minimum_conflict.searched_up_to_size})` : "Not established"}</dd>
            </div>
          </dl>
        </Card>
      )}

      {r.status === "unsat" && r.repair && (
        <Card title="Smallest corrections" subtitle={r.repair.status === "optimal" ? `Minimum total adjustment: ${r.repair.objective} people or outcomes (weighted). Equally small alternatives are listed.` : r.repair.message ?? r.repair.status}
          actions={<Badge tone="hyp">Hypothetical</Badge>}>
          {r.repair.repairs && (
            <ol className="space-y-2">
              {r.repair.repairs.map((rp, i) => (
                <li key={i} className="tinted rounded-md border border-[#DCD3EE] bg-[#F4F1FA] p-2.5 text-[0.8125rem]">
                  <div className="flex items-center justify-between gap-2"><span className="label">Option {i + 1}</span>{rp.verified ? <Badge tone="pos">Re-checked</Badge> : <Badge tone="neg">Check failed</Badge>}</div>
                  <ul className="mt-1 space-y-0.5">
                    {rp.changes.map((c) => (
                      <li key={c.claim_id}>
                        {c.removed ? <>Drop “{c.label}”</> : <>Change “{c.label}” to <span className="font-semibold num">{c.repaired_value}</span>{c.repaired_exact && <span className="text-ink2 num"> ({c.repaired_exact})</span>} <span className="text-ink2">· {int(c.adjustment)} {c.unit}</span></>}
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ol>
          )}
          {r.repair.note && <p className="text-[0.75rem] text-ink2 mt-2">{r.repair.note}</p>}
        </Card>
      )}

      {r.status === "sat" && (
        <>
          {r.decisions && r.decisions.length > 0 && (
            <Card title="Decisions across every consistent world">
              <ul className="space-y-3">
                {r.decisions.map((d) => (
                  <li key={d.id}>
                    <div className="flex flex-wrap items-center gap-2"><span className="font-medium text-[0.8125rem]">{d.label}</span>{verdictBadge(d.verdict)}</div>
                    <p className="text-[0.75rem] text-ink2 mt-0.5">{d.condition}{d.group_may_be_empty ? " · the group could be empty in some worlds, where the rate is undefined" : ""}</p>
                    {d.verdict === "not_established" && d.pass_world.world && d.fail_world.world && (
                      <div className="mt-2 grid sm:grid-cols-2 gap-2">
                        <div><div className="label mb-1 flex items-center gap-1.5">A world where it holds <Badge tone="hyp">Hypothetical</Badge></div><WorldTable world={d.pass_world.world} groups={groups} caption="World where the decision holds" /></div>
                        <div><div className="label mb-1 flex items-center gap-1.5">A world where it fails <Badge tone="hyp">Hypothetical</Badge></div><WorldTable world={d.fail_world.world} groups={groups} caption="World where the decision fails" /></div>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </Card>
          )}
          {r.groups && (
            <Card title="What the claims pin down" subtitle="Exact range of each group's size and positive count over all consistent whole-number worlds.">
              <table className="tbl tbl-compact">
                <thead><tr><th>Group</th><th className="text-right">Size</th><th className="text-right">Positive outcomes</th></tr></thead>
                <tbody>
                  {groups.map((g) => (
                    <tr key={g.id}><td>{g.label}</td><td className="text-right num">{rangeText(r.groups![g.id].n)}</td><td className="text-right num">{rangeText(r.groups![g.id].p)}</td></tr>
                  ))}
                </tbody>
              </table>
              {r.insufficiently_specified && r.insufficiently_specified.length > 0 && (
                <div className="mt-3"><Note tone="warn">Insufficiently specified: the claims put no upper limit on the size of {r.insufficiently_specified.map((id) => groups.find((g) => g.id === id)?.label ?? id).join(", ")}. Add group sizes to narrow the answer.</Note></div>
              )}
            </Card>
          )}
          {r.witness && (
            <Card title="One consistent world" actions={<><Badge tone="hyp">Hypothetical</Badge>{r.witness.verified ? <Badge tone="pos">Re-checked</Badge> : <Badge tone="neg">Check failed</Badge>}</>}>
              <WorldTable world={r.witness.world} groups={groups} caption="A world in which every claim holds" />
            </Card>
          )}
        </>
      )}

      <Card title="Solver record">
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[0.75rem]">
          <dt className="text-muted">Engine</dt><dd className="font-mono">{r.engine}</dd>
          <dt className="text-muted">Input hash</dt><dd className="font-mono break-all">sha256:{r.spec_sha256}</dd>
          <dt className="text-muted">Each claim alone</dt><dd>{Object.values(r.individually_feasible).every((v) => v === "sat") ? "every claim is possible on its own" : Object.entries(r.individually_feasible).filter(([, v]) => v !== "sat").map(([k]) => `${label(k)} is impossible on its own`).join("; ")}</dd>
          <dt className="text-muted">Assumptions</dt><dd>{r.assumptions_note}</dd>
        </dl>
        <button className="btn-secondary btn-sm mt-3" onClick={() => download(`multiclaim-${r.spec_sha256.slice(0, 8)}.json`, JSON.stringify({ spec: { ...spec, summary: undefined }, result: r }, null, 2), "application/json")}>
          <Download size={14} />Download spec and result (JSON)
        </button>
      </Card>
    </>
  );
}
