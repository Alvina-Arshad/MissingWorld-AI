import { CheckCircle2, CircleDashed, Play, XCircle } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Badge, Card, Empty, Modal, Note, PageHeader, Spinner } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { int, pct } from "../lib/format";
import type { ArenaAggregate, ArenaLive, ArenaRun, ArenaSaved, ArenaScenario } from "../lib/types";
import { useInv } from "../state/Investigation";

const VERDICT_TEXT: Record<string, string> = {
  established_met: "Established: met", established_not_met: "Established: not met", not_established: "Not established", insufficient_information: "Insufficient information",
};
const CAT_TEXT: Record<string, string> = {
  nonresponse: "Nonresponse", survivorship: "Survivorship", missing_group: "Missing group", incorrect_denominator: "Wrong denominator",
  unsupported_generalisation: "Unsupported generalisation", complete_evidence: "Complete evidence", ambiguous: "Ambiguous", impossible_threshold: "Impossible threshold",
  strict_boundary: "Strict boundary", guaranteed_despite_missing: "Settled despite gaps", subgroup: "Subgroup",
};
const A_COL = "#8A6A9E";   // model alone: bars and rules
const A_TEXT = "#6E5183";  // model alone: text (6.0:1 on the subtle table header, 6.6:1 on white)
const B_COL = "var(--c-brand)"; // model + tools

interface Metric { key: keyof ArenaAggregate; label: string; lower?: boolean; fmt?: (v: number, a: ArenaAggregate) => string; scale?: (a: ArenaAggregate, b: ArenaAggregate) => number }
const METRICS: Metric[] = [
  { key: "verdict_accuracy", label: "Correct verdict" },
  { key: "unsupported_conclusion_rate", label: "Unsupported conclusions", lower: true, fmt: (v, a) => `${pct(v, 0)} (${a.unsupported_conclusions})` },
  { key: "numerical_accuracy", label: "Numerical accuracy" },
  { key: "denominator_accuracy", label: "Denominator" },
  { key: "population_scope_accuracy", label: "Population scope" },
  { key: "threshold_accuracy", label: "Decision threshold" },
  { key: "correct_abstention", label: "Correct abstention", fmt: (v, a) => `${pct(v, 0)} of ${a.abstention_cases}` },
  { key: "source_grounding", label: "Quotes found in source" },
  { key: "structured_output_valid", label: "Valid structured answer" },
  { key: "latency_ms_median", label: "Median latency", lower: true, fmt: (v) => `${(v / 1000).toFixed(1)} s`, scale: (a, b) => Math.max(a.latency_ms_median ?? 0, b.latency_ms_median ?? 0) },
  { key: "tokens_mean", label: "Tokens per answer", lower: true, fmt: (v) => int(Math.round(v)), scale: (a, b) => Math.max(a.tokens_mean ?? 0, b.tokens_mean ?? 0) },
];

function Scoreboard({ a, b }: { a: ArenaAggregate; b: ArenaAggregate }) {
  return (
    <div className="grid gap-3">
      <div className="grid grid-cols-2 gap-3 text-[0.8125rem] font-semibold">
        <div className="text-right" style={{ color: A_TEXT }}>A · Model alone <span className="block sm:inline font-normal text-ink2 num">({a.runs} answers)</span></div>
        <div className="text-brand">B · Model + MissingWorld tools <span className="block sm:inline font-normal text-ink2 num">({b.runs} answers)</span></div>
      </div>
      {METRICS.map((m) => {
        const va = a[m.key] as number | null, vb = b[m.key] as number | null;
        const max = m.scale ? m.scale(a, b) || 1 : 1;
        const f = (v: number | null, agg: ArenaAggregate) => (v == null ? "—" : m.fmt ? m.fmt(v, agg) : pct(v, 0));
        const better = va == null || vb == null || va === vb ? null : (m.lower ? (vb < va ? "B" : "A") : (vb > va ? "B" : "A"));
        return (
          <div key={m.key as string}>
            <div className="text-center text-[0.75rem] text-ink2 mb-1">{m.label}{m.lower && <span className="text-muted"> · lower is better</span>}</div>
            <div className="grid grid-cols-2 gap-3 items-center">
              <div className="flex items-center justify-end gap-2">
                <span className={`num text-[0.8125rem] whitespace-nowrap ${better === "A" ? "font-semibold" : ""}`}>{f(va, a)}</span>
                <div className="h-2.5 rounded-l bg-subtle w-full max-w-[220px] flex justify-end" aria-hidden><div className="h-full rounded-l" style={{ width: `${((va ?? 0) / max) * 100}%`, background: A_COL }} /></div>
              </div>
              <div className="flex items-center gap-2">
                <div className="h-2.5 rounded-r bg-subtle w-full max-w-[220px]" aria-hidden><div className="h-full rounded-r" style={{ width: `${((vb ?? 0) / max) * 100}%`, background: B_COL }} /></div>
                <span className={`num text-[0.8125rem] whitespace-nowrap ${better === "B" ? "font-semibold" : ""}`}>{f(vb, b)}</span>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function Dot({ run }: { run?: ArenaRun }) {
  if (!run || run.provider_error) return <span title="Not answered (provider error)"><CircleDashed size={16} className="text-muted" aria-label="not answered" /></span>;
  const v = run.answer?.verdict ?? "invalid";
  return run.score.verdict_correct
    ? <span title={`Correct: ${VERDICT_TEXT[v] ?? v}`}><CheckCircle2 size={16} className="text-pos" aria-label={`correct: ${VERDICT_TEXT[v] ?? v}`} /></span>
    : <span title={`Wrong: ${VERDICT_TEXT[v] ?? v}`}><XCircle size={16} className="text-neg" aria-label={`wrong: ${VERDICT_TEXT[v] ?? v}`} /></span>;
}

// Each field is two rows: its name across the card, then answer | truth | match. Narrow cards
// (two side by side on desktop, full width at 320 px) then never break words mid-way.
function FieldRow({ label, got, want, ok }: { label: string; got: ReactNode; want: ReactNode; ok: boolean | null | undefined }) {
  return (
    <tbody>
      <tr><td colSpan={3} className="!pb-0 !border-b-0 text-ink2 text-[0.6875rem] font-medium">{label}</td></tr>
      <tr>
        <td className="num !pt-0.5">{got}</td>
        <td className="num text-ink2 !pt-0.5">{want}</td>
        <td className="text-center !pt-0.5">{ok == null ? <span className="text-muted" aria-label="not scored">—</span> : ok ? <span className="text-pos font-semibold" aria-label="matches">✓</span> : <span className="text-neg font-semibold" aria-label="does not match">✗</span>}</td>
      </tr>
    </tbody>
  );
}

function AnswerCard({ run, s, live }: { run: ArenaRun; s: ArenaScenario; live: boolean }) {
  const a = run.answer, t = s.truth, f = run.score.fields;
  const assisted = run.condition === "assisted";
  const p = (x: number | null | undefined) => (x == null ? "null" : pct(x, 1));
  return (
    <div className="rounded-card border border-line p-3 min-w-0" style={{ borderTopWidth: 3, borderTopColor: assisted ? B_COL : A_COL }}>
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <div className="font-semibold text-[0.875rem]">{assisted ? "B · Model + MissingWorld tools" : "A · Model alone"}</div>
        <div className="flex flex-wrap gap-1.5">
          {live ? <Badge tone="brand">Live response</Badge> : <Badge tone="warn">Stored response (replay)</Badge>}
          {run.retried_after_provider_error && <Badge>re-run after provider error</Badge>}
          <Badge>{run.model ?? "?"}</Badge>
        </div>
      </div>
      {run.provider_error ? <Note tone="warn">Not answered: {run.error}</Note> : !a ? <Note tone="crit">No valid answer: {run.error}</Note> : (
        <>
          <div className="flex flex-wrap items-center gap-2 mb-2">
            <span className="text-[0.9375rem] font-semibold">{VERDICT_TEXT[a.verdict] ?? a.verdict}</span>
            {run.score.verdict_correct ? <Badge tone="pos">correct</Badge> : <Badge tone="neg">wrong</Badge>}
            {run.score.unsupported_conclusion && <Badge tone="neg">unsupported conclusion</Badge>}
            {run.score.over_cautious && <Badge tone="warn">over-cautious</Badge>}
          </div>
          <table className="tbl tbl-compact text-[0.75rem]">
            <colgroup><col /><col /><col style={{ width: "1.5rem" }} /></colgroup>
            <thead><tr><th>Answer</th><th>Truth</th><th><span className="sr-only">Match</span></th></tr></thead>
              <FieldRow label="Observed rate" got={p(a.observed_rate)} want={p(t.observed_rate)} ok={f.observed_rate} />
              <FieldRow label="Population range" got={`${p(a.population_lower)} – ${p(a.population_upper)}`} want={`${p(t.population_lower)} – ${p(t.population_upper)}`} ok={f.population_lower == null && f.population_upper == null ? null : !!(f.population_lower && f.population_upper)} />
              <FieldRow label="Boundary count" got={a.required_positive_among_unknown ?? "null"} want={t.required_positive_among_unknown ?? "null"} ok={f.required_positive} />
              <FieldRow label="Denominator" got={a.denominator_used ?? "null"} want={t.denominator_used ?? "null"} ok={f.denominator} />
              <FieldRow label="Rate describes (scope)" got={a.observed_rate_describes.replace(/_/g, " ")} want={t.observed_rate_describes.replace(/_/g, " ")} ok={f.scope} />
              <FieldRow label="Threshold" got={a.threshold_value == null ? "null" : `${a.threshold_operator ?? "?"} ${pct(a.threshold_value, 1)}`} want={`${t.threshold_operator} ${pct(t.threshold_value, 1)}`} ok={f.threshold} />
          </table>
          <p className="text-[0.8125rem] mt-2"><span className="label">Model's explanation: </span>{a.explanation}</p>
          {a.evidence_quotes.length > 0 && (
            <ul className="mt-2 grid gap-1">
              {a.evidence_quotes.map((q, i) => <li key={i} className="text-[0.75rem] text-ink2"><q>{q}</q></li>)}
              <li className="text-[0.6875rem]">{run.score.grounded ? <Badge tone="pos">every quote found verbatim</Badge> : <Badge tone="neg">{run.score.quotes_grounded} of {run.score.quotes_total} quotes found</Badge>}</li>
            </ul>
          )}
          {assisted && run.tool_calls.length > 0 && (
            <div className="mt-2">
              <div className="label mb-1">Tool calls (computed by the MissingWorld engine)</div>
              <ol className="grid gap-1">
                {run.tool_calls.map((tc, i) => (
                  <li key={i} className="text-[0.6875rem] font-mono bg-subtle rounded px-2 py-1 break-words">
                    {tc.tool}({Object.entries(tc.args).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ")}) → {JSON.stringify("error" in tc.result ? tc.result : { status: tc.result.status, boundary: tc.result.boundary_positive_among_unknown, lower: tc.result.population_lower, upper: tc.result.population_upper })}
                  </li>
                ))}
              </ol>
            </div>
          )}
          <div className="mt-2 text-[0.6875rem] text-muted num">{run.calls} model call{run.calls === 1 ? "" : "s"} · {int(run.usage.total_tokens ?? 0)} tokens · {(run.latency_ms / 1000).toFixed(1)} s</div>
        </>
      )}
      {run.raw_response !== undefined && run.raw_response !== null && (
        <details className="mt-2"><summary className="text-[0.75rem] cursor-pointer text-ink2">Raw model output</summary>
          <pre className="text-[0.6875rem] bg-subtle rounded p-2 mt-1 max-h-[240px] overflow-auto whitespace-pre-wrap break-words">{typeof run.raw_response === "string" ? run.raw_response : JSON.stringify(run.raw_response, null, 1)}</pre>
        </details>
      )}
    </div>
  );
}

export default function Arena() {
  const inv = useInv();
  const [saved, setSaved] = useState<ArenaSaved | null>(null);
  const [savedErr, setSavedErr] = useState<string | null>(null);
  const [cat, setCat] = useState<{ scenarios: ArenaScenario[]; prompt: { system_shared: string; assisted_only_paragraph: string }; tools: { name: string; description: string }[]; max_turns: number } | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  const [rep, setRep] = useState(0);
  const [live, setLive] = useState<ArenaLive | null>(null);
  const [consent, setConsent] = useState(false);
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api.get<ArenaSaved>("/api/arena/results").then(setSaved).catch((e: ApiError) => setSavedErr(e.message));
    api.get<NonNullable<typeof cat>>("/api/arena/scenarios").then((c) => { setCat(c); setSel((s) => s ?? c.scenarios[0]?.id ?? null); }).catch((e: ApiError) => setErr(e.message));
  }, []);

  const scenarios = cat?.scenarios ?? saved?.scenario_catalogue ?? [];
  const byScenario = useMemo(() => {
    const m: Record<string, { unassisted: ArenaRun[]; assisted: ArenaRun[] }> = {};
    for (const r of saved?.results ?? []) {
      (m[r.scenario_id] ??= { unassisted: [], assisted: [] })[r.condition].push(r);
    }
    return m;
  }, [saved]);
  const reps = saved?.repetitions ?? 1;
  const s = scenarios.find((x) => x.id === sel) ?? null;
  const ai = inv.config?.ai;

  const runLive = async () => {
    if (!s) return;
    setConsent(false); setRunning(true); setErr(null);
    try { setLive(await api.post<ArenaLive>("/api/arena/run", { scenario_id: s.id, consent: true, model: inv.settings.model })); }
    catch (e) { setErr((e as Error).message); } finally { setRunning(false); }
  };
  const liveForSel = live && s && live.scenario_id === s.id ? live : null;
  const shown = (c: "unassisted" | "assisted") => liveForSel ? liveForSel.runs.find((r) => r.condition === c) : byScenario[s?.id ?? ""]?.[c]?.find((r) => (r.rep ?? 0) === rep);

  return (
    <div className="max-w-[1320px] mx-auto">
      <PageHeader title="AI Challenge Arena"
        subtitle="The same model answers the same evidence twice: once alone, once with MissingWorld's verified calculation tools. Both are scored against independently computed ground truth." />

      <section className="card overflow-hidden mb-4" aria-labelledby="ar-score-t" style={{ borderTop: `3px solid ${A_COL}` }}>
        <div className="px-4 md:px-5 pt-4 pb-3 border-b border-line flex flex-wrap items-start justify-between gap-2" style={{ borderImage: "none" }}>
          <div className="min-w-0">
            <h2 id="ar-score-t" className="h-sec">Scoreboard</h2>
            <p className="text-[0.8125rem] text-ink2 mt-0.5">{saved ? saved.label : savedErr ?? "Loading saved results…"}</p>
          </div>
          {saved && <div className="flex flex-wrap gap-1.5"><Badge tone="warn">Saved results</Badge><Badge>{saved.models_that_answered.join(", ")}</Badge><Badge>{saved.scenarios} scenarios × {saved.repetitions} runs</Badge></div>}
        </div>
        <div className="card-pad">
          {saved ? <Scoreboard a={saved.conditions.unassisted} b={saved.conditions.assisted} /> : savedErr ? <Empty title="No saved results on this server">You can still run a scenario live below.</Empty> : <Spinner />}
          {saved && (
            <p className="text-[0.75rem] text-muted mt-4">
              Rates are over answered runs. {saved.provider_failures > 0 ? `${saved.provider_failures} run(s) could not be answered because of provider rate limits or outages and are excluded. ` : ""}
              {saved.retried_after_provider_error ? `${saved.retried_after_provider_error} run(s) were re-run after a provider error; answered runs were never repeated. ` : ""}
              Developer-written scenarios: this is not an independent benchmark.
            </p>
          )}
        </div>
      </section>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
        <Card title="Scenarios" id="ar-matrix" pad={false} subtitle="Each mark is one run. Select a scenario to compare the answers.">
          <table className="tbl">
            <thead><tr><th>Scenario</th><th>Ground truth</th><th style={{ color: A_TEXT }}>A alone</th><th className="text-brand">B tools</th></tr></thead>
            <tbody>
              {scenarios.map((x) => {
                const row = byScenario[x.id];
                return (
                  <tr key={x.id} className={`cursor-pointer ${sel === x.id ? "bg-brand-soft tinted" : "hover:bg-subtle"}`} onClick={() => { setSel(x.id); setRep(0); }}>
                    <td>
                      <button className="text-left font-medium text-[0.8125rem] hover:underline" onClick={(e) => { e.stopPropagation(); setSel(x.id); setRep(0); }} aria-pressed={sel === x.id}>{x.title}</button>
                      <div className="mt-0.5"><Badge>{CAT_TEXT[x.category] ?? x.category}</Badge></div>
                    </td>
                    <td className="text-[0.75rem] whitespace-nowrap">{VERDICT_TEXT[x.truth.verdict]}</td>
                    <td><div className="flex gap-1">{Array.from({ length: reps }, (_, i) => <Dot key={i} run={row?.unassisted.find((r) => (r.rep ?? 0) === i)} />)}</div></td>
                    <td><div className="flex gap-1">{Array.from({ length: reps }, (_, i) => <Dot key={i} run={row?.assisted.find((r) => (r.rep ?? 0) === i)} />)}</div></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>

        <div className="grid gap-4 content-start min-w-0">
          {s ? (
            <Card title={s.title} id="ar-detail" subtitle={<>{CAT_TEXT[s.category] ?? s.category} · criterion: {s.criterion}</>}
              actions={<>
                {!liveForSel && reps > 1 && (
                  <div className="flex items-center gap-1" role="group" aria-label="Run">
                    {Array.from({ length: reps }, (_, i) => <button key={i} className={`btn-sm btn ${rep === i ? "bg-brand text-white border-brand" : "bg-surface border-line text-ink"}`} onClick={() => setRep(i)} aria-pressed={rep === i}>Run {i + 1}</button>)}
                  </div>
                )}
                <button className="btn-primary btn-sm" disabled={!ai?.configured || running} onClick={() => setConsent(true)} title={ai?.configured ? "" : "No AI key on this server"}><Play size={14} />Run live</button>
              </>}>
              {err && <div className="mb-3"><Note tone="crit">{err}</Note></div>}
              {running && <div className="mb-3"><Spinner label="Both conditions are running live…" /></div>}
              {liveForSel && <div className="mb-3"><Note>{liveForSel.label} <button className="underline" onClick={() => setLive(null)}>Show saved runs instead</button></Note></div>}
              <details className="mb-3" open>
                <summary className="label cursor-pointer">Evidence given to the model (synthetic)</summary>
                <pre className="whitespace-pre-wrap font-sans text-[0.8125rem] bg-subtle rounded p-3 mt-1">{s.document}</pre>
              </details>
              <div className="tinted rounded-md border border-[#C3DDD3] bg-[#F3F9F6] px-3 py-2 mb-3 text-[0.8125rem]">
                <span className="label">Ground truth (brute force over every possible outcome): </span>
                <b>{VERDICT_TEXT[s.truth.verdict]}</b>
                {s.truth.population_lower != null && <> · population rate between <span className="num">{pct(s.truth.population_lower)}</span> and <span className="num">{pct(s.truth.population_upper)}</span></>}
                {s.truth.required_positive_among_unknown != null && s.truth.unknown_count ? <> · boundary {s.truth.threshold_operator === ">=" || s.truth.threshold_operator === ">" ? "at least" : "at most"} <span className="num">{int(s.truth.required_positive_among_unknown)}</span> of <span className="num">{int(s.truth.unknown_count)}</span> unknown</> : null}
                {s.traps.length > 0 && <div className="text-[0.75rem] text-ink2 mt-0.5">What this tests: {s.traps.join("; ")}.</div>}
              </div>
              <div className="grid gap-3 lg:grid-cols-2">
                {(["unassisted", "assisted"] as const).map((c) => {
                  const r = shown(c);
                  return r ? <AnswerCard key={c} run={r} s={s} live={!!liveForSel} /> : <div key={c} className="rounded-card border border-line p-3 text-ink2 text-[0.8125rem]">No saved run for this condition.</div>;
                })}
              </div>
            </Card>
          ) : <Card><Empty title="Select a scenario" /></Card>}
        </div>
      </div>

      {cat && (
        <div className="grid gap-4 xl:grid-cols-2 mt-4">
          <Card title="What both conditions receive" id="ar-prompt" subtitle="Identical system prompt, document, question, answer schema and model settings. Only condition B gets the tools.">
            <div className="label mb-1">Shared system prompt</div>
            <pre className="whitespace-pre-wrap text-[0.75rem] bg-subtle rounded p-3">{cat.prompt.system_shared}</pre>
            <div className="label mt-3 mb-1">Added for condition B only</div>
            <pre className="whitespace-pre-wrap text-[0.75rem] bg-subtle rounded p-3">{cat.prompt.assisted_only_paragraph}</pre>
          </Card>
          <Card title="Tools and scoring" id="ar-method">
            <ul className="grid gap-1.5 text-[0.8125rem] mb-3">
              {cat.tools.map((t) => <li key={t.name}><span className="kbd">{t.name}</span> <span className="text-ink2">{t.description}</span></li>)}
            </ul>
            <ul className="list-disc ml-4 text-[0.8125rem] grid gap-1 text-ink2">
              <li>Condition B may take up to {cat.max_turns} model turns and must finish with <span className="kbd">submit_answer</span>; the model reads the counts from the document itself.</li>
              <li>Ground truth: plain integer arithmetic and a brute-force scan of every possible number of positive unknown outcomes, independent of the engine (tests cross-check both).</li>
              <li>Rates count as correct within 0.1 percentage points; counts and thresholds must match exactly.</li>
              <li>An unsupported conclusion is a verdict of “established” (met or not met) that the evidence does not support.</li>
              <li>Quotes must appear verbatim in the document (curly quotes and dashes are normalised).</li>
            </ul>
            {saved && <div className="mt-3"><Note tone="warn">{saved.caveats.join(" ")}</Note></div>}
          </Card>
        </div>
      )}

      <Modal open={consent} onClose={() => setConsent(false)} title="Run this scenario live?"
        footer={<><button className="btn-secondary" onClick={() => setConsent(false)}>Cancel</button><button className="btn-primary" onClick={runLive}>I consent — run</button></>}>
        <div className="grid gap-2 text-[0.8125rem]">
          <p>The built-in synthetic scenario text (no data of yours) is sent to <b>{ai?.provider}</b> ({inv.settings.model ?? ai?.model}), an external service, twice: once alone and once with the tools.</p>
          <p className="text-muted">This uses two of your session's AI requests. The assisted condition can make up to {cat?.max_turns ?? 6} model calls. If the free quota is used up, the saved results remain available.</p>
        </div>
      </Modal>
    </div>
  );
}
