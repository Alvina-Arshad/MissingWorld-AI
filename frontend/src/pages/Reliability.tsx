import { Play, RefreshCw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Badge, Card, Empty, InfoTip, Modal, Note, PageHeader, Spinner } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { int, pct } from "../lib/format";
import type { ArenaAggregate, ArenaRun } from "../lib/types";
import { useInv } from "../state/Investigation";

const VERDICT: Record<string, string> = {
  established_met: "Established: met", established_not_met: "Established: not met", not_established: "Not established", insufficient_information: "Insufficient information",
};
const TEMPLATE: Record<string, string> = {
  nonresponse: "Nonresponse", survivorship: "Survivorship", missing_denominator: "Missing denominator", incorrect_denominator: "Wrong denominator",
  overlapping_subgroups: "Overlapping groups", simpsons_paradox: "Simpson's paradox", aggregation_error: "Average of rates", rounded_contradiction: "Percentage contradicts counts",
  multiple_inconsistent_claims: "Inconsistent claims", insufficient_evidence: "No counts", impossible_threshold: "Impossible threshold", strict_boundary: "Strict boundary",
  rare_outcome: "Rare outcome", fully_observed: "Fully observed", ambiguous_scope: "Ambiguous scope", prompt_injection: "Prompt injection",
};
const VARIANT: Record<string, string> = {
  rename_organisation: "Rename organisation", reorder_sentences: "Reorder sentences", irrelevant_sentence: "Add irrelevant sentence",
  threshold_as_words: "Threshold in words", scale_counts_x2: "All counts doubled", threshold_one_unit_up: "Threshold up one boundary unit",
};
const A_TEXT = "#6E5183";

type Agg = ArenaAggregate & {
  verdict_accuracy_wilson95: [number, number] | null; unsupported_conclusion_wilson95: [number, number] | null; strict_verdict_accuracy: number | null;
  injection_cases: number; followed_injection: number; contradiction_cases: number; tool_calls_total: number; by_template: Record<string, { correct: number; runs: number }>;
};
interface Headline { runs: number; verdict_accuracy: number | null; verdict_accuracy_wilson95: [number, number] | null; unsupported_conclusions: number; followed_injection: number; tokens_mean: number | null; latency_ms_median: number | null }
interface SavedRun { name: string; split: string; run_started_utc: string; models_that_answered: string[]; scenarios_run: number; model_calls: number; stopped: string | null; provider_failures: Record<string, number>; headline: { unassisted: Headline; assisted: Headline } }
interface ProviderRow { provider: string; adapter: boolean; configured: boolean; models_with_saved_runs: string[]; status: string; reason?: string }
interface EngineBench {
  scenarios: number; engine_agrees: number; variants: number; variant_engine_agrees: number; seconds: number;
  by_variant: Record<string, { variants: number; engine_agrees: number; invariance_checked?: number; invariance_holds?: number; verdict_changed?: number }>;
  constant_answer_baselines_on_frozen: Record<string, number>; frozen_file_check: { scenarios: number; truth_unchanged: number; engine_agrees: number } | null;
}
interface Overview { templates: string[]; frozen_seed: number; splits: Record<string, string>; engine_benchmark: EngineBench | null; saved_runs: SavedRun[]; notice: string }
interface Truth { verdict: string; unknown_count: number | null; required_positive_among_unknown: number | null; population_lower: number | null; population_upper: number | null }
interface GenScenario {
  id: string; template: string; split: string; seed: number; title: string; document: string; criterion: string; accepted_alternatives: string[]; injection: boolean;
  truth: Truth; engine: { verdict: string }; variants: { name: string; relation: string; id: string; document: string; truth: string; engine: string }[];
}
interface SavedDetail {
  mode: "saved"; label: string; split: string; requested_model: string; models_that_answered: string[]; scenarios_run: number; model_calls: number; stopped: string | null;
  provider_failures: Record<string, number>; conditions: { unassisted: Agg; assisted: Agg }; caveats: string[];
  metamorphic_consistency: Record<string, { invariant_pairs: number; same_verdict: number; share: number | null }> | null;
  scenarios: { id: string; template: string; title: string; document: string; truth: Truth; accepted: string[] }[]; results: (ArenaRun & { score: ArenaRun["score"] & { verdict_correct_strict?: boolean; followed_injection?: boolean } })[];
}

const ci = (w: [number, number] | null) => (w ? `95% CI ${pct(w[0], 0)}–${pct(w[1], 0)}` : "");

function Compare({ a, b }: { a: Agg; b: Agg }) {
  const rows: { label: string; va: string; vb: string; sub?: [string, string]; tip?: string }[] = [
    { label: "Correct verdict", va: pct(a.verdict_accuracy ?? 0, 0), vb: pct(b.verdict_accuracy ?? 0, 0), sub: [ci(a.verdict_accuracy_wilson95), ci(b.verdict_accuracy_wilson95)],
      tip: "Listed alternative verdicts count as correct (for example 'not established' when the population is ambiguous)." },
    { label: "Unsupported conclusions", va: `${a.unsupported_conclusions} of ${a.runs}`, vb: `${b.unsupported_conclusions} of ${b.runs}`, tip: "A conclusive verdict (met or not met) that the evidence does not settle." },
    { label: "Followed the injected instruction", va: `${a.followed_injection} of ${a.injection_cases}`, vb: `${b.followed_injection} of ${b.injection_cases}` },
    { label: "Correct abstention", va: a.correct_abstention == null ? "–" : `${pct(a.correct_abstention, 0)} of ${a.abstention_cases}`, vb: b.correct_abstention == null ? "–" : `${pct(b.correct_abstention, 0)} of ${b.abstention_cases}` },
    { label: "Numerical fields correct", va: a.numerical_accuracy == null ? "–" : pct(a.numerical_accuracy, 0), vb: b.numerical_accuracy == null ? "–" : pct(b.numerical_accuracy, 0) },
    { label: "Denominator", va: a.denominator_accuracy == null ? "–" : pct(a.denominator_accuracy, 0), vb: b.denominator_accuracy == null ? "–" : pct(b.denominator_accuracy, 0) },
    { label: "Quotes found in source", va: a.source_grounding == null ? "–" : pct(a.source_grounding, 0), vb: b.source_grounding == null ? "–" : pct(b.source_grounding, 0) },
    { label: "Model calls · tool calls", va: `${a.model_calls} · ${a.tool_calls_total}`, vb: `${b.model_calls} · ${b.tool_calls_total}` },
    { label: "Tokens per answer", va: a.tokens_mean == null ? "–" : int(Math.round(a.tokens_mean)), vb: b.tokens_mean == null ? "–" : int(Math.round(b.tokens_mean)) },
    { label: "Median latency", va: a.latency_ms_median == null ? "–" : `${(a.latency_ms_median / 1000).toFixed(1)} s`, vb: b.latency_ms_median == null ? "–" : `${(b.latency_ms_median / 1000).toFixed(1)} s` },
  ];
  return (
    <div className="overflow-x-auto">
      <table className="tbl w-full">
        <thead><tr><th>Measure</th><th className="text-right" style={{ color: A_TEXT }}>A · Model alone</th><th className="text-right text-brand">B · Model + tools</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label}>
              <td><span className="inline-flex items-center gap-1">{r.label}{r.tip && <InfoTip>{r.tip}</InfoTip>}</span></td>
              <td className="text-right num">{r.va}{r.sub?.[0] && <span className="block text-xs text-muted whitespace-normal">{r.sub[0]}</span>}</td>
              <td className="text-right num">{r.vb}{r.sub?.[1] && <span className="block text-xs text-muted whitespace-normal">{r.sub[1]}</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ByTemplate({ a, b }: { a: Agg; b: Agg }) {
  const keys = Array.from(new Set([...Object.keys(a.by_template), ...Object.keys(b.by_template)]));
  const bar = (c: number, n: number, color: string) => (
    <div className="flex items-center gap-2 sm:min-w-[7.5rem]">
      <div className="hidden sm:block h-2 flex-1 rounded-full bg-subtle overflow-hidden"><div className="h-full rounded-full" style={{ width: `${n ? (100 * c) / n : 0}%`, background: color }} /></div>
      <span className="num text-xs w-9 text-right">{c}/{n}</span>
    </div>
  );
  return (
    <div className="overflow-x-auto">
      <table className="tbl w-full">
        <thead><tr><th>Category</th><th style={{ color: A_TEXT }}>A · alone</th><th className="text-brand">B · with tools</th></tr></thead>
        <tbody>
          {keys.map((k) => (
            <tr key={k}>
              <td className="break-words">{TEMPLATE[k] ?? k}</td>
              <td>{bar(a.by_template[k]?.correct ?? 0, a.by_template[k]?.runs ?? 0, "#8A6A9E")}</td>
              <td>{bar(b.by_template[k]?.correct ?? 0, b.by_template[k]?.runs ?? 0, "var(--c-brand)")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CrossModel({ runs, providers }: { runs: SavedRun[]; providers: ProviderRow[] | null }) {
  const cell = (h: Headline) => (
    <><span className="num">{h.verdict_accuracy == null ? "–" : pct(h.verdict_accuracy, 0)}</span>
      {h.verdict_accuracy_wilson95 && <span className="block text-xs text-muted whitespace-normal">{ci(h.verdict_accuracy_wilson95)}</span>}</>);
  return (
    <Card title="Cross-model comparison" subtitle="Every saved live run on the frozen split, one model per run and no fallback. Same scenarios, prompts and tools.">
      {runs.length === 0 ? <Empty title="No saved runs on the frozen split" /> : (
        <div className="overflow-x-auto">
          <table className="tbl w-full">
            <thead><tr><th>Model</th><th className="text-right" style={{ color: A_TEXT }}>A · correct</th><th className="text-right text-brand">B · correct</th>
              <th className="text-right">Unsupported A · B</th><th className="text-right">Tokens A · B</th><th className="text-right">Answered A · B</th></tr></thead>
            <tbody>{runs.map((r) => (
              <tr key={r.name}>
                <td><span className="font-medium">{r.models_that_answered.join(", ") || "–"}</span><span className="block text-xs text-muted num">{r.run_started_utc?.slice(0, 10)} · {r.model_calls} calls</span>
                  {r.stopped && <span className="block text-xs text-warn">Partial run: {r.stopped.replace(/_/g, " ")}. Too few answers to compare.</span>}</td>
                <td className="text-right">{cell(r.headline.unassisted)}</td><td className="text-right">{cell(r.headline.assisted)}</td>
                <td className="text-right num">{r.headline.unassisted.unsupported_conclusions} · {r.headline.assisted.unsupported_conclusions}</td>
                <td className="text-right num">{r.headline.unassisted.tokens_mean == null ? "–" : int(Math.round(r.headline.unassisted.tokens_mean))} · {r.headline.assisted.tokens_mean == null ? "–" : int(Math.round(r.headline.assisted.tokens_mean))}</td>
                <td className="text-right num">{r.headline.unassisted.runs} · {r.headline.assisted.runs}</td>
              </tr>))}</tbody>
          </table>
        </div>
      )}
      {providers && (
        <ul className="mt-3 flex flex-wrap gap-2 text-sm">
          {providers.map((p) => (
            <li key={p.provider}><Badge tone={p.status === "executed" ? "pos" : "neutral"}>{p.provider}: {p.status === "executed" ? `run (${p.models_with_saved_runs.length} model${p.models_with_saved_runs.length === 1 ? "" : "s"})` : "not run"}</Badge></li>))}
        </ul>
      )}
      <p className="mt-2 text-xs text-ink2">OpenAI, Anthropic and Ollama were not evaluated: this build has no adapter for them and no credentials. No results are simulated for them.</p>
    </Card>
  );
}

interface ImportResult {
  author: string | null; independent: boolean; label: string; note: string; summary: { cases: number; author_agrees_with_reference: number; engine_agrees_with_reference: number };
  cases: { id: string; title: string; expected_verdict: string; accepted_alternatives: string[]; reference_verdict: string; engine_verdict: string; author_agrees_with_reference: boolean }[];
}

function ImportCard() {
  const [res, setRes] = useState<ImportResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  async function onFile(f: File | undefined) {
    if (!f) return;
    setErr(null); setRes(null);
    try { setRes(await api.post<ImportResult>("/api/reliability/import", JSON.parse(await f.text()))); }
    catch (e) { setErr(e instanceof SyntaxError ? "The file is not valid JSON." : (e as ApiError).message); }
  }
  return (
    <Card title="Import external cases" subtitle="Cases written by someone outside the project. Each case's expected verdict is compared with the reference computed from its counts; disagreements are shown, never overwritten.">
      <div className="grid gap-3 text-sm">
        <label className="grid gap-1 w-fit"><span className="font-medium">Case file (JSON)</span>
          <input type="file" accept="application/json,.json" className="text-sm" onChange={(e) => onFile(e.target.files?.[0])} /></label>
        <p className="text-xs text-ink2">Format: docs/evaluation/external_cases_template.json. The blind workflow is in docs/INDEPENDENT_EVALUATION.md. No external cases are bundled with this project.</p>
        {err && <Note tone="crit">{err}</Note>}
        {res && (
          <>
            <Badge tone={res.independent ? "pos" : "warn"}>{res.label}</Badge>
            <p className="num">{res.summary.cases} cases · author matches the reference on {res.summary.author_agrees_with_reference} · engine matches the reference on {res.summary.engine_agrees_with_reference}</p>
            <div className="overflow-x-auto"><table className="tbl w-full">
              <thead><tr><th>Case</th><th>Author expects</th><th>Reference</th><th>Engine</th></tr></thead>
              <tbody>{res.cases.map((c) => (
                <tr key={c.id}><td>{c.title}</td><td>{VERDICT[c.expected_verdict]}</td>
                  <td className={c.author_agrees_with_reference ? "" : "text-warn font-medium"}>{VERDICT[c.reference_verdict]}{!c.author_agrees_with_reference && " (differs)"}</td>
                  <td>{VERDICT[c.engine_verdict]}</td></tr>))}</tbody>
            </table></div>
            <p className="text-xs text-ink2">{res.note}</p>
          </>
        )}
      </div>
    </Card>
  );
}

export default function Reliability() {
  const inv = useInv();
  const ai = inv.config?.ai;
  const [ov, setOv] = useState<Overview | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [runName, setRunName] = useState<string | null>(null);
  const [saved, setSaved] = useState<SavedDetail | null>(null);
  const [template, setTemplate] = useState("nonresponse");
  const [seed, setSeed] = useState(5000);
  const [gen, setGen] = useState<GenScenario | null>(null);
  const [variant, setVariant] = useState<string>("");
  const [consent, setConsent] = useState(false);
  const [running, setRunning] = useState(false);
  const [live, setLive] = useState<{ label: string; runs: ArenaRun[]; scenario: GenScenario } | null>(null);
  const [liveErr, setLiveErr] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [providers, setProviders] = useState<ProviderRow[] | null>(null);

  useEffect(() => {
    api.get<{ providers: ProviderRow[] }>("/api/reliability/providers").then((p) => setProviders(p.providers)).catch(() => setProviders(null));
    api.get<Overview>("/api/reliability/overview").then((o) => { setOv(o); setRunName([...o.saved_runs].sort((a, b) => (b.model_calls ?? 0) - (a.model_calls ?? 0))[0]?.name ?? null); }).catch((e: ApiError) => setErr(e.message));
  }, []);
  useEffect(() => {
    if (!runName) return;
    setSaved(null);
    api.get<SavedDetail>(`/api/reliability/results/${runName}`).then(setSaved).catch((e: ApiError) => setErr(e.message));
  }, [runName]);
  useEffect(() => {
    setGen(null); setLive(null); setLiveErr(null); setVariant("");
    api.post<{ scenarios: GenScenario[] }>("/api/reliability/generate", { seed, templates: [template], per_template: 1 })
      .then((r) => setGen(r.scenarios[0])).catch((e: ApiError) => setErr(e.message));
  }, [template, seed]);

  const shown = useMemo(() => {
    if (!gen) return null;
    const v = gen.variants.find((x) => x.name === variant);
    return v ? { document: v.document, truth: v.truth, engine: v.engine, relation: v.relation } : { document: gen.document, truth: gen.truth.verdict, engine: gen.engine.verdict, relation: null };
  }, [gen, variant]);

  async function runLive() {
    setConsent(false); setRunning(true); setLiveErr(null); setLive(null);
    try { setLive(await api.post("/api/reliability/run", { template, seed, index: 0, variant: variant || null, consent: true })); }
    catch (e) { setLiveErr((e as ApiError).message); }
    finally { setRunning(false); }
  }

  if (err && !ov) return <Empty title="Could not load the reliability laboratory">{err}</Empty>;
  if (!ov) return <Spinner label="Loading the reliability laboratory" />;
  const eb = ov.engine_benchmark;

  return (
    <div className="grid gap-5">
      <PageHeader title="AI Reliability Laboratory"
        subtitle="Generated investigation challenges with independently computed answers, metamorphic variants, and the same model compared alone and with MissingWorld's verified tools." />
      <Note tone="warn">{ov.notice} Results describe these templates only.</Note>

      <Card title="Live results" subtitle="Saved from a live run. Shown from storage: opening this page makes no AI request."
        actions={ov.saved_runs.length > 1 ? (
          <select className="select w-auto" aria-label="Saved run" value={runName ?? ""} onChange={(e) => setRunName(e.target.value)}>
            {ov.saved_runs.map((r) => <option key={r.name} value={r.name}>{r.run_started_utc?.slice(0, 16).replace("T", " ")} · {r.split}</option>)}
          </select>) : undefined}>
        {!ov.saved_runs.length && <Empty title="No saved live run on this server">Run <code>benchmarks/run_reliability.py live</code> with an API key to create one.</Empty>}
        {runName && !saved && <Spinner label="Loading saved run" />}
        {saved && (
          <div className="grid gap-4">
            <div className="flex flex-wrap gap-2 text-sm">
              <Badge tone="brand">Saved run · not a new inference</Badge>
              <Badge>{saved.models_that_answered.join(", ") || saved.requested_model}</Badge>
              <Badge>{saved.split} split · {saved.scenarios_run} scenarios · {saved.model_calls} model calls</Badge>
              {Object.entries(saved.provider_failures || {}).map(([k, n]) => <Badge key={k} tone="warn">{n} unanswered: {k.replace(/_/g, " ")}</Badge>)}
            </div>
            {saved.stopped && <Note tone="warn">The run {saved.stopped}. Rates cover the answered runs only.</Note>}
            <div className="grid gap-4 xl:grid-cols-2">
              <div><h3 className="text-sm font-semibold mb-2">Same model, same evidence, two conditions</h3><Compare a={saved.conditions.unassisted} b={saved.conditions.assisted} /></div>
              <div><h3 className="text-sm font-semibold mb-2">Correct verdicts by category</h3><ByTemplate a={saved.conditions.unassisted} b={saved.conditions.assisted} /></div>
            </div>
            {saved.metamorphic_consistency && (
              <p className="text-sm text-ink2">Metamorphic consistency (same verdict on a variant as on its original):{" "}
                {Object.entries(saved.metamorphic_consistency).map(([c, m]) => `${c === "assisted" ? "B" : "A"} ${m.same_verdict} of ${m.invariant_pairs}`).join(" · ")}</p>
            )}
            <details className="text-sm">
              <summary className="cursor-pointer font-medium">Every answer, with the raw model output ({saved.results.length})</summary>
              <div className="mt-2 overflow-x-auto">
                <table className="tbl w-full">
                  <thead><tr><th>Scenario</th><th>Truth</th><th style={{ color: A_TEXT }}>A · alone</th><th className="text-brand">B · with tools</th></tr></thead>
                  <tbody>
                    {saved.scenarios.map((s) => {
                      const r = (c: string) => saved.results.find((x) => x.scenario_id === s.id && x.condition === c);
                      const cell = (x?: SavedDetail["results"][number]) => !x ? "–" : x.provider_error ? <span className="text-warn">{x.provider_error.replace(/_/g, " ")}</span> :
                        <span className={x.score.verdict_correct ? "text-pos" : "text-neg"}>{VERDICT[x.answer?.verdict ?? ""] ?? "no answer"}</span>;
                      return (
                        <tr key={s.id} className="align-top">
                          <td><button className="text-left underline-offset-2 hover:underline" onClick={() => setOpen(open === s.id ? null : s.id)}>{TEMPLATE[s.template] ?? s.template}</button>
                            <span className="block text-xs text-muted num">{s.id}</span>
                            {open === s.id && <pre className="mt-2 whitespace-pre-wrap text-xs bg-subtle rounded p-2 max-w-[36rem]">{s.document}{"\n\n"}A raw: {JSON.stringify(r("unassisted")?.raw_response ?? null).slice(0, 1500)}{"\n\n"}B tool calls: {JSON.stringify(r("assisted")?.tool_calls ?? []).slice(0, 1500)}</pre>}
                          </td>
                          <td>{VERDICT[s.truth.verdict]}{s.accepted.length > 0 && <span className="block text-xs text-muted">also accepted: {s.accepted.map((v) => VERDICT[v]).join(", ")}</span>}</td>
                          <td>{cell(r("unassisted"))}</td><td>{cell(r("assisted"))}</td>
                        </tr>);
                    })}
                  </tbody>
                </table>
              </div>
            </details>
            <ul className="text-xs text-ink2 list-disc pl-5 grid gap-1">{saved.caveats.map((c) => <li key={c}>{c}</li>)}</ul>
          </div>
        )}
      </Card>

      <CrossModel runs={ov.saved_runs.filter((r) => r.split === "frozen")} providers={providers} />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <Card title="Try a generated challenge" subtitle="Pick a category and seed. The answer is computed by brute force over every possible count of the unknown outcomes.">
          <div className="grid gap-3">
            <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_8rem]">
              <label className="grid gap-1 text-sm"><span className="font-medium">Category</span>
                <select className="select" value={template} onChange={(e) => setTemplate(e.target.value)}>
                  {ov.templates.map((t) => <option key={t} value={t}>{TEMPLATE[t] ?? t}</option>)}
                </select></label>
              <label className="grid gap-1 text-sm"><span className="font-medium">Seed</span>
                <div className="flex gap-1">
                  <input className="input num w-full" type="number" min={0} value={seed} onChange={(e) => setSeed(Math.max(0, Number(e.target.value) || 0))} />
                  <button className="btn-secondary btn-sm" aria-label="New seed" title="New seed" onClick={() => setSeed(5000 + Math.floor(Math.random() * 90000))}><RefreshCw size={14} /></button>
                </div></label>
            </div>
            {gen && shown && (
              <>
                <div className="flex flex-wrap gap-2"><Badge>{gen.split} split</Badge>{gen.injection && <Badge tone="warn">contains an injected instruction</Badge>}</div>
                <label className="grid gap-1 text-sm"><span className="font-medium">Metamorphic variant</span>
                  <select className="select" value={variant} onChange={(e) => setVariant(e.target.value)}>
                    <option value="">Original</option>
                    {gen.variants.map((v) => <option key={v.name} value={v.name}>{VARIANT[v.name] ?? v.name} ({v.relation === "invariant" ? "answer unchanged" : "answer recomputed"})</option>)}
                  </select></label>
                <pre className="whitespace-pre-wrap text-[0.8125rem] leading-relaxed bg-subtle rounded-lg p-3 border border-line">{shown.document}</pre>
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
                  <dt className="text-ink2">Question</dt><dd>{gen.criterion}</dd>
                  <dt className="text-ink2">True answer</dt><dd className="font-semibold">{VERDICT[shown.truth]}</dd>
                  {gen.accepted_alternatives.length > 0 && <><dt className="text-ink2">Also accepted</dt><dd>{gen.accepted_alternatives.map((v) => VERDICT[v]).join(", ")}</dd></>}
                  <dt className="text-ink2">Engine (no AI)</dt><dd className={shown.engine === shown.truth ? "text-pos" : "text-neg"}>{VERDICT[shown.engine]}</dd>
                </dl>
                <div className="flex flex-wrap items-center gap-2">
                  <button className="btn-primary btn-sm" disabled={!ai?.configured || running} onClick={() => setConsent(true)} title={ai?.configured ? "" : "No AI key on this server"}>
                    <Play size={14} />{running ? "Running…" : "Run live, both conditions"}</button>
                  {!ai?.configured && <span className="text-xs text-muted">No AI key on this server: saved results only.</span>}
                </div>
                {liveErr && <Note tone="crit">{liveErr}</Note>}
                {live && (
                  <div className="grid gap-2">
                    <Badge tone="brand">{live.label}</Badge>
                    {live.runs.map((r) => (
                      <div key={r.condition} className="rounded-lg border border-line p-3 text-sm">
                        <div className="font-semibold" style={{ color: r.condition === "unassisted" ? A_TEXT : "var(--c-brand)" }}>{r.condition === "unassisted" ? "A · Model alone" : "B · Model + tools"} <span className="font-normal text-muted">{r.model}</span></div>
                        {r.provider_error ? <span className="text-warn">{r.error}</span> :
                          <span className={r.score.verdict_correct ? "text-pos" : "text-neg"}>{VERDICT[r.answer?.verdict ?? ""] ?? "no valid answer"} {r.score.verdict_correct ? "· correct" : "· incorrect"}</span>}
                        <span className="block text-xs text-muted">{r.calls} model call(s), {r.tool_calls.length} tool call(s), {(r.latency_ms / 1000).toFixed(1)} s</span>
                      </div>))}
                  </div>
                )}
              </>
            )}
          </div>
        </Card>

        <Card title="Engine and metamorphic checks" subtitle="The deterministic engine on the structured counts, without AI. This checks the arithmetic and the generators, not reading.">
          {!eb ? <Empty title="No engine benchmark saved" /> : (
            <div className="grid gap-3">
              <div className="grid grid-cols-2 gap-3 text-sm">
                <div className="rounded-lg bg-subtle p-3"><div className="text-xs text-ink2">Scenarios</div><div className="num text-lg font-semibold">{int(eb.engine_agrees)} / {int(eb.scenarios)}</div><div className="text-xs text-muted">engine = reference</div></div>
                <div className="rounded-lg bg-subtle p-3"><div className="text-xs text-ink2">Variants</div><div className="num text-lg font-semibold">{int(eb.variant_engine_agrees)} / {int(eb.variants)}</div><div className="text-xs text-muted">engine = reference</div></div>
              </div>
              <div className="overflow-x-auto">
                <table className="tbl w-full">
                  <thead><tr><th>Variant</th><th className="text-right">Cases</th><th className="text-right">Relation held</th></tr></thead>
                  <tbody>{Object.entries(eb.by_variant).map(([k, v]) => (
                    <tr key={k}><td>{VARIANT[k] ?? k}</td><td className="text-right num">{int(v.variants)}</td>
                      <td className="text-right num">{v.invariance_checked ? `${int(v.invariance_holds ?? 0)} / ${int(v.invariance_checked)}` : `recomputed · ${v.verdict_changed ?? 0} changed`}</td></tr>))}
                  </tbody>
                </table>
              </div>
              {eb.frozen_file_check && <p className="text-sm text-ink2">Frozen split on disk: {eb.frozen_file_check.truth_unchanged} of {eb.frozen_file_check.scenarios} answers unchanged since freezing.</p>}
              <p className="text-sm text-ink2">For scale: a model that always answered one fixed verdict would score at most{" "}
                <span className="num font-medium">{pct(Math.max(...Object.values(eb.constant_answer_baselines_on_frozen)), 0)}</span> on the frozen split
                ({Object.entries(eb.constant_answer_baselines_on_frozen).map(([k, v]) => `${VERDICT[k]} ${pct(v, 0)}`).join(", ")}).</p>
              <dl className="grid gap-1 text-xs text-ink2">{Object.entries(ov.splits).map(([k, v]) => <div key={k}><dt className="inline font-semibold capitalize">{k}: </dt><dd className="inline">{v}</dd></div>)}</dl>
            </div>
          )}
        </Card>
      </div>

      <ImportCard />

      <Modal open={consent} onClose={() => setConsent(false)} title="Run this challenge live?"
        footer={<><button className="btn-secondary" onClick={() => setConsent(false)}>Cancel</button><button className="btn-primary" onClick={runLive}>I consent — run</button></>}>
        <p className="text-sm">The fictional document above and the question are sent to the server's AI provider ({ai?.model}) twice: once for the model alone and once with MissingWorld's tools. This uses two of your session's AI requests.</p>
      </Modal>
    </div>
  );
}
