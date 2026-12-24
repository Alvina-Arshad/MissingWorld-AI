import { AlertTriangle, Bot, CheckCircle2, ChevronRight, CircleDashed, Download, FileCheck2, FileText, Loader2, Pause, Play, RotateCcw, ShieldCheck, Square, Upload, XCircle } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AuthBadge, Badge, Card, InfoTip, Modal, Note, PageHeader, Stat } from "../components/ui";
import { api, API_BASE, ApiError, download } from "../lib/api";
import { useInv } from "../state/Investigation";

/* ------------------------------------------------------------------------------------------ */
/* Types (subset of the API)                                                                   */
/* ------------------------------------------------------------------------------------------ */
interface Preset { id: string; title: string; summary: string; behaviour: string; limitations: string; document_id: string; dataset_id: string | null }
interface Step { n: number; kind: string; name: string; status?: string; reason?: string; ms?: number; state_after?: string; tool?: string; title?: string; engine?: string; result?: any; output_sha256?: string; warning?: string }
interface Dim { key: string; kind: string; question: string; options: { id: string; label: string }[]; default: string; current: string; material: boolean | null; effect?: string; quote?: string; resolved_by?: string | null }
interface StatementRow { id: string; group: string; quantity: string; op: string; value: string; role: string; status: string; reason?: string | null; quote?: string | null; constraint?: string; origin: string; grounded?: boolean | null; kind: string; interpreted_as?: string }
interface Compiled { status: string; counts?: any; errors: string[]; assumptions: { key: string; text: string; origin: string }[]; statements: StatementRow[]; decision: any; unresolved_notes: any[]; dimensions: Dim[]; material: string[]; immaterial: string[]; base: any; spec_sha256?: string }
interface Inv {
  id: string; state: string; terminal: boolean; recoverable: boolean; waiting: any; mode: string; preset_id: string | null; revision: number; steps: Step[]; pending: string[];
  plan: any; checks: { id: string; title: string; status: string; detail: string }[]; error: any; ai_calls: any[]; extraction: any; extraction_meta: any; compiled: Compiled | null;
  choices: Record<string, string>; repair_option: any; repair_changes: string[]; report_ready: boolean; max_steps: number;
}
interface DocT { id: string; label: string; builtin?: boolean; char_count: number }

const STAGE_LABEL: Record<string, string> = {
  ingest: "Inspect document", extract: "Extract claims", relationships: "Identify populations and denominators", ambiguities: "Compile constraints and find material questions",
  plan: "Plan the analysis", checks: "Cross-engine consistency checks", report: "Write the traced report",
  constraints_confirmed: "You confirmed the constraint model", correction_confirmed: "You chose a hypothetical correction", correction_declined: "You declined a correction",
  invalidated: "Results discarded after a change",
};
const TOOL_LABEL: Record<string, string> = {
  verify_statistical_claim: "Verify single claims", solve_multi_claim_consistency: "Check consistency of all figures", identify_conflicting_constraints: "Identify the conflict",
  compute_minimum_repair: "Find the minimum correction", test_report_conclusions: "Test the report's conclusions", calculate_identification_bounds: "Identification bounds",
  generate_feasible_world: "Pass and fail worlds", generate_adversarial_counterexample: "Adversarial counterexample", calculate_tipping_point: "Tipping point",
  evaluate_sensitivity: "Sensitivity analysis", optimize_evidence_collection: "Evidence collection plan", compare_decision_strategies: "Decision strategies",
  calculate_worst_case_loss: "Worst-case loss", calculate_minimax_regret: "Minimax regret", identify_decision_conditions: "Decision conditions",
  verify_world_assignment: "Re-check every world", inspect_denominator: "Denominators", statements: "Reported statements",
  solve_multi_claim_consistency_: "", build_dependency_graph: "Dependency graph", generate_certificate: "Proof certificates", verify_certificate: "Verify certificates",
};
const label = (n: string) => STAGE_LABEL[n] ?? TOOL_LABEL[n] ?? n.replace(/_/g, " ");
const STATE_TEXT: Record<string, string> = {
  initialized: "Ready", ingested: "Document inspected", claims_extracted: "Claims extracted", relationships_identified: "Populations identified", constraints_proposed: "Constraints proposed",
  awaiting_confirmation: "Waiting for your confirmation", compiled: "Constraints confirmed", plan_created: "Plan created", executing_tools: "Running tools",
  awaiting_repair_confirmation: "Contradiction found: choose how to continue", contradictions_analyzed: "Contradiction analysed", worlds_generated: "Worlds generated",
  decision_analyzed: "Decision analysed", evidence_recommended: "Evidence recommended", independently_checked: "Independently checked", certificate_generated: "Certificates generated",
  completed: "Completed", partial: "Completed with issues", unsupported: "Unsupported", insufficient_evidence: "Insufficient evidence", invalid_input: "Invalid input",
  solver_timeout: "Solver timed out", solver_unknown: "Solver undecided", quota_exhausted: "AI quota used up", provider_failure: "AI provider failed", cancelled: "Cancelled", internal_error: "Stopped by an internal error",
};
/** The seven phases a judge sees; each server state belongs to one. */
const PHASES = ["Evidence", "Claims", "Confirm", "Analysis", "Contradictions & uncertainty", "Decision", "Verify & export"];
const PHASE_OF: Record<string, number> = {
  initialized: 0, ingested: 0, claims_extracted: 1, relationships_identified: 1, ambiguities_identified: 1, constraints_proposed: 1,
  awaiting_confirmation: 2, compiled: 2, plan_created: 3, executing_tools: 3, awaiting_repair_confirmation: 4, contradictions_analyzed: 4,
  worlds_generated: 4, decision_analyzed: 5, evidence_recommended: 5, independently_checked: 6, certificate_generated: 6, completed: 6,
};
function PhaseStrip({ inv }: { inv: Inv }) {
  const seen = [inv.state, ...inv.steps.map((s) => s.state_after ?? "")].map((x) => PHASE_OF[x] ?? -1);
  const reached = Math.max(0, ...seen);
  const done = inv.state === "completed";
  const stopped = inv.terminal && !done;
  return (
    <ol className="mt-3 flex flex-wrap gap-x-1 gap-y-1.5 text-[0.75rem]" aria-label="Investigation progress" data-testid="phase-strip">
      {PHASES.map((p, i) => {
        const st = done || i < reached ? "done" : i === reached ? (stopped ? "stopped" : "current") : "todo";
        const cls = st === "done" ? "bg-[#E7F2EE] text-pos border-[#C3DDD3]" : st === "current" ? "bg-brand-soft text-brand border-[#C9D9E8] font-semibold"
          : st === "stopped" ? "bg-critbg text-neg border-[#F1CACA]" : "bg-surface text-muted border-line";
        return (
          <li key={p} className="flex items-center gap-1" aria-current={st === "current" ? "step" : undefined}>
            <span className={`inline-flex items-center gap-1 h-6 px-2 rounded-full border ${cls}`}>
              <span className="num">{i + 1}</span><span>{p}</span>
              <span className="sr-only">{st === "done" ? "(done)" : st === "current" ? "(in progress)" : st === "stopped" ? "(stopped here)" : "(not started)"}</span>
            </span>
            {i < PHASES.length - 1 && <ChevronRight size={12} className="text-muted" aria-hidden />}
          </li>);
      })}
    </ol>
  );
}

const QTY: Record<string, string> = {
  population_size: "size", observed_count: "known outcomes", observed_positive_count: "positives among known", observed_positive_rate: "rate among known",
  population_positive_count: "positives among all", population_positive_rate: "rate among all",
};
const fmtPct = (x?: number | null) => (x == null ? "—" : `${(Math.round(x * 10) / 10).toLocaleString()}%`);
const fmtInt = (x?: number | null) => (x == null ? "—" : Math.round(x).toLocaleString());

/* ------------------------------------------------------------------------------------------ */
export default function Investigate() {
  const app = useInv();
  const [params, setParams] = useSearchParams();
  const [presets, setPresets] = useState<Preset[]>([]);
  const [docs, setDocs] = useState<DocT[]>([]);
  const [inv, setInv] = useState<Inv | null>(null);
  const [report, setReport] = useState<any>(null);
  const [running, setRunning] = useState(false);
  const [paused, setPaused] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [expired, setExpired] = useState<{ title: string; preset: string | null } | null>(null);
  const [restoring, setRestoring] = useState(!!app.autoInv && !params.get("preset"));
  const runRef = useRef(false);
  const pauseRef = useRef(false);
  const titleRef = useRef<string>(app.autoInv?.title ?? "");
  const { setAutoInv } = app;

  // Leaving the page stops the step loop after its current request; coming back restores and resumes it.
  useEffect(() => () => { pauseRef.current = true; }, []);
  useEffect(() => {
    if (inv) setAutoInv({ id: inv.id, title: titleRef.current || "Investigation", state: inv.state, terminal: inv.terminal });
  }, [inv?.id, inv?.state, inv?.terminal]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    api.get<Preset[]>("/api/investigations/presets").then(setPresets).catch(() => setPresets([]));
    api.get<DocT[]>("/api/documents").then((d) => setDocs(d.filter((x) => !x.builtin))).catch(() => setDocs([]));
  }, []);

  const loadReport = useCallback(async (id: string) => {
    try { setReport(await api.get(`/api/investigations/${id}/report`)); } catch { /* not ready */ }
  }, []);

  const loop = useCallback(async (start: Inv) => {
    if (runRef.current) return;
    runRef.current = true; setRunning(true); setErr(null);
    let cur = start;
    try {
      while (!cur.terminal && !String(cur.state).startsWith("awaiting") && cur.pending.length > 0 && !pauseRef.current) {
        try {
          const r = await api.post<{ step: Step; investigation: Inv }>(`/api/investigations/${cur.id}/advance`);
          cur = r.investigation;
        } catch (e) {
          // A step started before you left this page may still be finishing on the server: wait for it, then carry on.
          if (!(e instanceof ApiError && /already running a step/i.test(e.message))) throw e;
          await new Promise((res) => setTimeout(res, 800));
          cur = await api.get<Inv>(`/api/investigations/${cur.id}`);
        }
        setInv(cur);
      }
      if (cur.report_ready) await loadReport(cur.id);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    } finally { runRef.current = false; setRunning(false); }
  }, [loadReport]);

  const start = useCallback(async (body: Record<string, unknown>, title: string) => {
    setBusy("start"); setErr(null); setReport(null); setExpired(null); pauseRef.current = false; setPaused(false);
    try {
      const i = await api.post<Inv>("/api/investigations", body);
      titleRef.current = title;
      setInv(i); loop(i);
    } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(null); }
  }, [loop]);

  useEffect(() => {   // deep link: /investigate?preset=halvern (an explicit request to start that case)
    const p = params.get("preset");
    const pr = presets.find((x) => x.id === p);
    if (p && pr && !busy) { setParams({}, { replace: true }); start({ preset_id: p, mode: "reference" }, pr.title); }
  }, [params, presets]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {   // restore the investigation you had open (survives navigation and page refresh)
    const ref = app.autoInv;
    if (!ref || params.get("preset")) { setRestoring(false); return; }
    let live = true;
    api.get<Inv>(`/api/investigations/${ref.id}`).then((i) => {
      if (!live) return;
      titleRef.current = ref.title; setInv(i);
      if (i.report_ready) loadReport(i.id);
      if (!i.terminal && !String(i.state).startsWith("awaiting") && i.pending.length > 0) { pauseRef.current = false; loop(i); }
    }).catch((e) => {
      if (!live) return;
      if (e instanceof ApiError && e.status === 404) { setAutoInv(null); setExpired({ title: ref.title, preset: null }); }
      else setErr(e instanceof ApiError ? e.message : String(e));
    }).finally(() => live && setRestoring(false));
    return () => { live = false; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const act = async (path: string, body?: unknown, label = path) => {
    if (!inv) return;
    setBusy(label); setErr(null);
    try {
      const i = await api.post<Inv>(`/api/investigations/${inv.id}/${path}`, body);
      setInv(i); setReport(null);
      if (!i.terminal && !String(i.state).startsWith("awaiting")) { pauseRef.current = false; setPaused(false); loop(i); }
      else if (i.report_ready) loadReport(i.id);
    } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(null); }
  };

  const togglePause = () => {
    if (!inv) return;
    if (running) { pauseRef.current = true; setPaused(true); }
    else { pauseRef.current = false; setPaused(false); loop(inv); }
  };

  return (
    <div className="max-w-[1320px] mx-auto">
      <PageHeader title="Autonomous Investigation"
        subtitle="Give the agent a report. It extracts every numeric claim, compiles them into exact constraints, runs the mathematical engines, checks the engines against each other and issues verifiable certificates. It stops to ask you only when an answer depends on it."
        actions={inv ? <button className="btn-secondary" onClick={() => { pauseRef.current = true; setInv(null); setReport(null); setAutoInv(null); titleRef.current = ""; }}><RotateCcw size={15} />New investigation</button> : undefined} />
      {err && <div className="mb-4"><Note tone="crit">{err}</Note></div>}
      {expired && <div className="mb-4" data-testid="inv-expired"><Note tone="warn">
        Your previous investigation, <b>{expired.title}</b>, is no longer on the server. Investigations are kept for two hours and are cleared when the server restarts. Start it again below; nothing else was lost.</Note></div>}
      {restoring ? <div className="card p-6 flex items-center gap-2 text-ink2 text-[0.875rem]" role="status"><Loader2 size={16} className="animate-spin" />Restoring your investigation…</div>
        : !inv ? <StartPanel presets={presets} docs={docs} busy={busy === "start"} onStart={start} onUploaded={(d) => setDocs((x) => [...x, d])} toast={app.toast} />
        : <RunView inv={inv} report={report} running={running} paused={paused} busy={busy} onPause={togglePause} act={act} />}
    </div>
  );
}

/* ------------------------------------------------------------------------------------------ */
function StartPanel({ presets, docs, busy, onStart, onUploaded, toast }: {
  presets: Preset[]; docs: DocT[]; busy: boolean; onStart: (b: Record<string, unknown>, title: string) => void; onUploaded: (d: DocT) => void; toast: (m: string, k?: "error") => void;
}) {
  const [docId, setDocId] = useState("");
  const [consent, setConsent] = useState(false);
  const [consentH, setConsentH] = useState(false);
  const [planner, setPlanner] = useState(false);
  const [disc, setDisc] = useState<any>(null);
  const [cfg, setCfg] = useState<any>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  useEffect(() => { api.get<any>("/api/config").then(setCfg).catch(() => setCfg(null)); }, []);
  useEffect(() => { if (docId) api.post("/api/investigations/disclosure", { document_id: docId }).then(setDisc).catch(() => setDisc(null)); }, [docId]);
  useEffect(() => {   // /investigate#own or #focused from the Overview
    const h = window.location.hash.slice(1);
    if (h && presets.length) document.getElementById(`${h}-t`)?.closest("section")?.scrollIntoView({ block: "start" });
  }, [presets.length]);
  const featured = presets.find((p) => p.id === "halvern");
  const others = presets.filter((p) => p.id !== "halvern");
  const aiOn = !!cfg?.ai?.configured;
  const upload = async (f: File) => {
    const fd = new FormData(); fd.append("file", f);
    try { const d = await api.post<DocT>("/api/documents", fd); onUploaded(d); setDocId(d.id); toast("Document uploaded"); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Upload failed", "error"); }
  };
  return (
    <div className="grid gap-4 lg:grid-cols-[1.25fr_1fr]">
      <div className="space-y-4">
        {featured && (
          <Card title={<span className="flex items-center gap-2">Guided investigation <Badge tone="brand">about 90 seconds</Badge></span>}
            subtitle="A synthetic university report with five hidden problems. Uses the saved reference extraction, so it works without an AI key.">
            <h3 className="font-semibold text-ink">Halvern Institute of Technology: Student Experience Report</h3>
            <p className="text-[0.8125rem] text-ink2 mt-1">{featured.summary}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <button className="btn-primary" disabled={busy} onClick={() => onStart({ preset_id: "halvern", mode: "reference" }, featured.title)} data-testid="start-halvern">
                {busy ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />}Start guided investigation</button>
              {aiOn && <button className="btn-secondary" disabled={busy || !consentH} onClick={() => onStart({ preset_id: "halvern", mode: "ai", consent: true, ai_planner: planner }, featured.title + " (live AI)")}
                aria-describedby="live-ai-why"><Bot size={15} />Run with live AI extraction</button>}
            </div>
            {aiOn && <label className="mt-2 flex gap-2 items-start text-[0.8125rem] text-ink">
              <input type="checkbox" className="mt-0.5" checked={consentH} onChange={(e) => setConsentH(e.target.checked)} data-testid="consent-halvern" />
              <span>Send this synthetic report's text to {cfg.ai.provider} ({cfg.ai.model}) for live claim extraction.</span></label>}
            <p id="live-ai-why" className="text-[0.75rem] text-muted mt-1">
              {!cfg ? "Checking whether live AI is configured…"
                : !aiOn ? "Live AI extraction is off: no AI key is configured on this server. The guided run uses the saved reference extraction."
                : consentH ? "Live AI is ready. A new extraction is made now; it is not the saved reference result."
                : "Live AI extraction is available but nothing is sent until you tick the box above. The guided run needs no consent: it uses the saved reference extraction."}</p>
            <p className="text-[0.75rem] text-muted mt-2">Synthetic document: Halvern Institute is fictional.</p>
          </Card>
        )}
        <Card id="focused" title="Focused cases" subtitle="Each shows one kind of problem. All synthetic, each with ground truth.">
          <ul className="divide-y divide-line">
            {others.map((p) => (
              <li key={p.id} className="py-2.5 flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="text-[0.875rem] font-medium text-ink">{p.title}</div>
                  <div className="text-[0.75rem] text-ink2">{p.summary}</div>
                </div>
                <button className="btn-secondary btn-sm shrink-0" disabled={busy} onClick={() => onStart({ preset_id: p.id, mode: "reference" }, p.title)}>Investigate<ChevronRight size={14} /></button>
              </li>
            ))}
          </ul>
        </Card>
      </div>
      <Card id="own" title="Investigate my own evidence" subtitle="PDF, text, CSV, Excel or JSON. Uploads stay in your session and are deleted after two hours.">
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2 items-end">
            <label className="flex-1 min-w-[200px]"><span className="label">Report</span>
              <select className="select mt-1" value={docId} onChange={(e) => setDocId(e.target.value)} aria-label="Report to investigate">
                <option value="">{docs.length ? "Choose an uploaded report" : "No report uploaded yet"}</option>
                {docs.map((d) => <option key={d.id} value={d.id}>{d.label}</option>)}
              </select></label>
            <input ref={fileRef} type="file" className="hidden" accept=".pdf,.txt,.md,.csv,.xlsx,.json" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
            <button className="btn-secondary" onClick={() => fileRef.current?.click()}><Upload size={15} />Upload</button>
          </div>
          {!aiOn && <Note tone="warn">No AI key is configured on this server, so claims cannot be extracted automatically. Try a case on the left, which uses saved reference extractions.</Note>}
          {aiOn && (
            <>
              {disc && (
                <div className="rounded-md border border-line bg-subtle p-3 text-[0.8125rem]">
                  <div className="font-medium text-ink">What will be sent to {cfg.ai.provider} ({cfg.ai.model})</div>
                  <ul className="mt-1 list-disc pl-5 text-ink2">{disc.sent.map((s: string) => <li key={s}>{s} ({disc.document_characters.toLocaleString()} characters)</li>)}</ul>
                  <div className="mt-1 text-ink2">Not sent: {disc.not_sent.join(", ")}.</div>
                </div>
              )}
              <label className="flex gap-2 items-start text-[0.8125rem] text-ink"><input type="checkbox" className="mt-0.5" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                I consent to sending the selected document text to the external AI provider for claim extraction.</label>
              <label className="flex gap-2 items-start text-[0.8125rem] text-ink"><input type="checkbox" className="mt-0.5" checked={planner} onChange={(e) => setPlanner(e.target.checked)} />
                <span>Let the AI plan which analyses to run <InfoTip>One extra request with a structured summary (counts and flags, no document text). The plan is validated: unknown tools are dropped, mandatory checks are added, prerequisites are enforced.</InfoTip></span></label>
              <button className="btn-primary" disabled={busy || !docId || !consent} onClick={() => onStart({ document_id: docId, mode: "ai", consent, ai_planner: planner }, docs.find((d) => d.id === docId)?.label ?? "Your report")}>
                <Bot size={15} />Start autonomous investigation</button>
              {(!docId || !consent) && <p className="text-[0.75rem] text-ink2" data-testid="own-why">{!docId ? "Upload or choose a report first." : "Tick the consent box above to send it for extraction."}</p>}
              <p className="text-[0.75rem] text-muted">Extraction usually takes 10–40 seconds. The agent will show you the claims and constraints before any analysis runs.</p>
            </>
          )}
        </div>
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------------------------------ */
function RunView({ inv, report, running, paused, busy, onPause, act }: {
  inv: Inv; report: any; running: boolean; paused: boolean; busy: string | null; onPause: () => void; act: (p: string, b?: unknown, l?: string) => Promise<void>;
}) {
  const tone = inv.state === "completed" ? "pos" : inv.terminal ? (inv.state === "partial" ? "warn" : "neg") : String(inv.state).startsWith("awaiting") ? "warn" : "brand";
  const toolSteps = inv.steps.filter((s) => s.kind === "tool" && s.status === "done").length;
  return (
    <div className="space-y-4">
      <Card pad>
        <div className="flex flex-wrap items-center gap-3 justify-between">
          <div className="flex flex-wrap items-center gap-3 min-w-0">
            <Badge tone={tone as any} icon={running ? <Loader2 size={12} className="animate-spin" /> : undefined}>{STATE_TEXT[inv.state] ?? inv.state}</Badge>
            <span className="text-[0.8125rem] text-ink2 num" aria-live="polite">{inv.steps.length} steps · {toolSteps} tools run · {inv.pending.length} pending · revision {inv.revision}</span>
            <ExtractionBadge meta={inv.extraction_meta} />
          </div>
          <div className="flex flex-wrap gap-2">
            {!inv.terminal && !String(inv.state).startsWith("awaiting") && (
              <button className="btn-secondary btn-sm" onClick={onPause}>{running && !paused ? <><Pause size={14} />Pause</> : <><Play size={14} />Resume</>}</button>)}
            {!inv.terminal && <button className="btn-ghost btn-sm" onClick={() => act("cancel", undefined, "cancel")}><Square size={14} />Cancel</button>}
            {inv.compiled && (inv.terminal ? inv.state !== "cancelled" : false) && <button className="btn-ghost btn-sm" onClick={() => act("rerun", undefined, "rerun")}><RotateCcw size={14} />Re-run</button>}
          </div>
        </div>
        <PhaseStrip inv={inv} />
        {inv.error && (
          <div className="mt-3"><Note tone={inv.error.recoverable ? "warn" : "crit"}>{inv.error.message}
            {inv.recoverable && <span className="ml-2 inline-flex gap-2">
              {inv.preset_id && <button className="btn-secondary btn-sm" onClick={() => act("retry", { mode: "reference" }, "retry")}>Continue with the saved reference extraction</button>}
              <button className="btn-ghost btn-sm" onClick={() => act("retry", {}, "retry")}>Retry AI</button></span>}
            {inv.recoverable && <div className="mt-1 text-[0.75rem]">Deterministic features keep working without AI.</div>}
          </Note></div>
        )}
      </Card>
      <div className="grid gap-4 xl:grid-cols-[340px_1fr]">
        <Timeline inv={inv} running={running} />
        <div className="space-y-4 min-w-0">
          {inv.state === "awaiting_confirmation" && inv.compiled && <ConfirmPanel inv={inv} busy={busy} act={act} />}
          {inv.state === "awaiting_repair_confirmation" && <RepairPanel inv={inv} busy={busy} act={act} />}
          {report && <ReportPanel inv={inv} report={report} />}
          {inv.compiled && <ClaimsPanel inv={inv} />}
          {!inv.compiled && !inv.terminal && <Card><div className="flex items-center gap-2 text-ink2 text-[0.875rem]"><Loader2 size={16} className="animate-spin" />
            {inv.mode === "ai" && inv.steps.length <= 1 ? "Waiting for the AI extraction (usually 10–40 seconds)…" : "Working…"}</div></Card>}
        </div>
      </div>
    </div>
  );
}

function ExtractionBadge({ meta }: { meta: any }) {
  if (!meta?.source) return null;
  if (meta.source === "ai") return <Badge tone="brand" icon={<Bot size={12} />}>Live AI extraction · {meta.model}</Badge>;
  if (meta.source === "reference") return <Badge tone="warn">Saved reference extraction (not AI)</Badge>;
  return <Badge>Entered by you</Badge>;
}

function Timeline({ inv, running }: { inv: Inv; running: boolean }) {
  return (
    <Card title="Agent progress" subtitle="Each line is a step that actually ran, in order." pad={false} className="self-start">
      <ol className="px-4 py-3 space-y-1.5 max-h-[720px] overflow-auto" aria-label="Investigation steps">
        {inv.steps.map((s) => {
          const Icon = s.status === "failed" ? XCircle : s.status === "skipped" ? CircleDashed : s.kind === "event" ? ShieldCheck : CheckCircle2;
          const col = s.status === "failed" ? "text-neg" : s.status === "skipped" ? "text-muted" : s.kind === "event" ? "text-brand" : "text-pos";
          return (
            <li key={`${s.n}-${s.name}`} className="flex gap-2 items-start text-[0.8125rem]">
              <Icon size={15} className={`mt-0.5 shrink-0 ${col}`} aria-hidden />
              <div className="min-w-0 flex-1">
                <div className="flex justify-between gap-2"><span className="text-ink">{label(s.name)}</span>{s.ms != null && s.kind !== "event" && <span className="num text-muted text-[0.6875rem]">{s.ms < 1 ? "<1" : Math.round(s.ms)} ms</span>}</div>
                {(s.reason || s.warning) && <div className="text-[0.75rem] text-ink2 [overflow-wrap:anywhere]">{s.warning ?? s.reason}</div>}
              </div>
            </li>
          );
        })}
        {running && inv.pending[0] && <li className="flex gap-2 items-center text-[0.8125rem] text-brand"><Loader2 size={15} className="animate-spin" />{label(inv.pending[0])}</li>}
        {inv.pending.slice(running ? 1 : 0).map((p, i) => <li key={`p${i}`} className="flex gap-2 items-center text-[0.8125rem] text-muted"><CircleDashed size={15} />{label(p)}</li>)}
      </ol>
      {inv.plan && <div className="px-4 pb-3 text-[0.75rem] text-ink2 border-t border-line pt-2">Plan: {inv.plan.source === "ai" ? `proposed by ${inv.plan.model}, validated` : "deterministic"} · {inv.plan.tools.length} analyses
        {inv.plan.dropped?.length > 0 && <> · {inv.plan.dropped.length} AI suggestion(s) rejected</>}</div>}
    </Card>
  );
}

function ConfirmPanel({ inv, busy, act }: { inv: Inv; busy: string | null; act: (p: string, b?: unknown, l?: string) => Promise<void> }) {
  const c = inv.compiled!;
  const material = c.dimensions.filter((d) => c.material.includes(d.key));
  const [ans, setAns] = useState<Record<string, string>>({});
  const compiled = c.statements.filter((s) => s.status === "compiled" || s.status === "conclusion");
  return (
    <Card title="Review before the analysis runs" subtitle={material.length ? `${material.length} question(s) change the answer. Everything else is recorded as an assumption.` : "No open question changes the answer. Confirm the constraint model to continue."}>
      {material.map((d) => (
        <fieldset key={d.key} className="mb-4 rounded-md border border-[#F1D9B5] bg-warnbg p-3">
          <legend className="px-1 text-[0.8125rem] font-semibold text-ink">{d.question}</legend>
          {d.quote && <div className="text-[0.75rem] text-ink2 italic mb-1">“{d.quote}”</div>}
          <div className="space-y-1">{d.options.map((o) => (
            <label key={o.id} className="flex gap-2 items-start text-[0.8125rem] text-ink"><input type="radio" name={d.key} className="mt-0.5" checked={(ans[d.key] ?? d.current) === o.id} onChange={() => setAns({ ...ans, [d.key]: o.id })} />
              {o.label}{o.id === d.default && <span className="text-muted"> (default)</span>}</label>))}</div>
          <div className="text-[0.75rem] text-warn mt-1">Why it matters: {d.effect}</div>
        </fieldset>
      ))}
      <div className="grid gap-3 md:grid-cols-2">
        <div>
          <div className="label mb-1">Constraints ({compiled.length})</div>
          <ul className="text-[0.75rem] text-ink space-y-0.5 max-h-56 overflow-auto">{compiled.map((s) => <li key={s.id} className="num"><span className="text-muted">{s.id}</span> {s.status === "conclusion" ? <Badge tone="hyp">tested, not assumed</Badge> : null} {s.constraint}</li>)}</ul>
        </div>
        <div>
          <div className="label mb-1">Assumptions recorded</div>
          <ul className="text-[0.75rem] text-ink2 space-y-0.5">{c.assumptions.map((a) => <li key={a.key}>• {a.text}</li>)}
            {c.dimensions.filter((d) => d.material === false).map((d) => <li key={d.key}>• {d.options.find((o) => o.id === d.current)?.label} <span className="text-muted">(does not change the answer)</span></li>)}</ul>
          {c.decision?.status === "compiled" && <div className="mt-2 text-[0.75rem] text-ink"><span className="label">Decision tested: </span>{c.decision.text}</div>}
        </div>
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <button className="btn-primary" disabled={!!busy} onClick={() => act("confirm", { choices: ans }, "confirm")} data-testid="confirm-constraints">
          {busy === "confirm" ? <Loader2 size={15} className="animate-spin" /> : <CheckCircle2 size={15} />}{material.length && Object.keys(ans).length < material.length ? "Confirm (unanswered questions stay conditional)" : "Confirm and run the analysis"}</button>
      </div>
    </Card>
  );
}

function RepairPanel({ inv, busy, act }: { inv: Inv; busy: string | null; act: (p: string, b?: unknown, l?: string) => Promise<void> }) {
  const w = inv.waiting ?? {};
  const st = Object.fromEntries((inv.compiled?.statements ?? []).map((s) => [s.id, s]));
  const conflict = inv.steps.find((s) => s.name === "identify_conflicting_constraints")?.result;
  return (
    <Card title={<span className="flex items-center gap-2 text-neg"><AlertTriangle size={18} />The report contradicts itself</span>}
      subtitle="These statements cannot all be true in any world. The contradiction is proved relative to the stated constraint model.">
      <ul className="space-y-2 mb-3">
        {(conflict?.claims ?? []).map((id: string) => (
          <li key={id} className="rounded-md border border-[#F1CACA] bg-critbg px-3 py-2 text-[0.8125rem]">
            <div className="font-medium text-ink"><span className="num text-muted mr-1">{id}</span>{st[id]?.constraint ?? id}</div>
            {st[id]?.quote ? <div className="text-ink2 italic">“{st[id].quote}”</div> : st[id]?.origin === "dataset" ? <div className="text-ink2">Counted from the attached dataset (observed fact).</div> : null}
            {conflict?.explanations?.[id] && <div className="text-[0.75rem] text-ink2 mt-0.5">{conflict.explanations[id]}</div>}
          </li>))}
      </ul>
      <Note>{w.message}</Note>
      <div className="mt-3 space-y-2">
        {(w.options ?? []).slice(0, 2).map((o: any) => (
          <button key={o.index} className="btn-secondary w-full justify-start text-left h-auto py-2" disabled={!!busy || !o.verified}
            onClick={() => act("repair", { option: { type: "minimum_correction", index: o.index } }, "repair")}>
            <span>Use minimum correction {o.index + 1}: {o.changes.map((c: any) => `${c.claim_id} → ${c.repaired_value ?? "removed"}`).join(", ")} <Badge tone="hyp">hypothetical</Badge></span></button>))}
        {(w.set_aside_options ?? []).filter((id: string) => st[id]?.origin !== "dataset").map((id: string) => (
          <button key={id} className="btn-secondary w-full justify-start text-left h-auto py-2" disabled={!!busy} data-testid={`set-aside-${id}`}
            onClick={() => act("repair", { option: { type: "set_aside", claim_id: id } }, "repair")}>
            <span>Set aside {id} ({st[id]?.value}) and explore the rest <Badge tone="hyp">hypothetical</Badge></span></button>))}
        <button className="btn-ghost" disabled={!!busy} onClick={() => act("repair", { option: null }, "repair")}>Continue without a correction</button>
      </div>
    </Card>
  );
}

function ClaimsPanel({ inv }: { inv: Inv }) {
  const c = inv.compiled!;
  const [open, setOpen] = useState(inv.state === "awaiting_confirmation");
  useEffect(() => { if (inv.report_ready) setOpen(false); }, [inv.report_ready]);
  const tone = (s: string) => (s === "compiled" ? "pos" : s === "conclusion" ? "hyp" : s === "excluded" ? "warn" : "neg");
  return (
    <Card title={`Extracted statements (${c.statements.length})`} subtitle="Every document statement is tied to a quote found verbatim in the document. Rejected statements are never approximated."
      actions={<button className="btn-ghost btn-sm" onClick={() => setOpen((v) => !v)}>{open ? "Hide" : "Show"}</button>}>
      {open && (
        <div className="overflow-x-auto">
          <table className="tbl w-full text-[0.75rem]">
            <thead><tr><th>id</th><th>group</th><th>what</th><th>value</th><th>status</th><th>source</th></tr></thead>
            <tbody>{c.statements.map((s) => (
              <tr key={s.id}>
                <td className="num">{s.id}</td><td>{s.group}</td><td>{QTY[s.interpreted_as ?? s.quantity]}{s.role === "conclusion" && " (conclusion)"}</td>
                <td className="num">{s.op !== "=" ? s.op + " " : ""}{s.value}</td>
                <td><Badge tone={tone(s.status) as any}>{s.status === "conclusion" ? "tested" : s.status}</Badge>{s.reason && <div className="text-ink2 mt-0.5 max-w-[220px]">{s.reason}</div>}</td>
                <td className="max-w-[360px] text-ink2 [overflow-wrap:anywhere]">{s.quote ? `“${s.quote}”` : s.kind}</td>
              </tr>))}</tbody>
          </table>
        </div>
      )}
      {!open && <div className="text-[0.8125rem] text-ink2">{c.counts?.claims} constraints · {c.counts?.conclusions} conclusions tested · {c.counts?.rejected} rejected · {c.counts?.excluded} excluded</div>}
    </Card>
  );
}

function ReportPanel({ inv, report }: { inv: Inv; report: any }) {
  const R = report.results ?? {};
  const [verify, setVerify] = useState<Record<string, any>>({});
  const [certs, setCerts] = useState<any[] | null>(null);
  const [show, setShow] = useState<any>(null);
  useEffect(() => { api.get<any[]>(`/api/investigations/${inv.id}/certificates`).then(setCerts).catch(() => setCerts([])); }, [inv.id, report.report_sha256]);
  const v = report.verdict;
  const vt = v.code.includes("contradiction") ? "neg" : v.code.endsWith("established") && !v.code.includes("not_") ? "pos" : v.code === "inconclusive" ? "neg" : "warn";
  const b = R.calculate_identification_bounds, tp = R.calculate_tipping_point, a = R.generate_adversarial_counterexample, d = R.compare_decision_strategies;
  const mdDownload = async () => { const t = await (await fetch(`${API_BASE}/api/investigations/${inv.id}/report.md`, { headers: { "X-MW-Session": localStorage.getItem("mw.session") ?? "" } })).text(); download(`missingworld-investigation-${inv.id}.md`, t, "text/markdown"); };
  const checkCert = async (c: any) => { try { setVerify((x) => ({ ...x, [c.name]: { status: "running" } })); const r = await api.post<any>("/api/certificates/verify", c.certificate); setVerify((x) => ({ ...x, [c.name]: r })); } catch (e) { setVerify((x) => ({ ...x, [c.name]: { status: "error", error: String(e) } })); } };
  const passed = report.checks.filter((c: any) => c.status === "pass").length;
  const failed = report.checks.filter((c: any) => c.status === "fail").length;
  return (
    <>
      <section className={`card border-l-4 ${vt === "pos" ? "border-l-pos" : vt === "neg" ? "border-l-neg" : "border-l-warn"}`} aria-label="Verdict">
        <div className="card-pad">
          <div className="label">Verdict</div>
          <div className="text-[1.125rem] font-semibold text-ink mt-0.5" data-testid="verdict">{v.text}</div>
          {report.hypothetical_correction?.changes?.length > 0 && <div className="mt-1 text-[0.8125rem] text-[#4B3F72]">Hypothetical correction applied for exploration: {report.hypothetical_correction.changes.join(" ")} The original evidence is unchanged.</div>}
          <div className="mt-3 grid gap-4 grid-cols-2 md:grid-cols-4">
            {b?.lower_pct != null && <Stat label="True rate lies between" value={`${fmtPct(b.lower_pct)} – ${fmtPct(b.upper_pct)}`} sub="no assumptions" />}
            {tp?.required_unknown_positives != null && <Stat label="Needed among unknowns" value={`${fmtInt(tp.required_unknown_positives)} / ${fmtInt(tp.unknown)}`} sub={fmtPct(tp.tipping_rate_pct)} tone="warn" />}
            {a?.counterexample?.flips != null && <Stat label="Flips that reverse it" value={fmtInt(a.counterexample.flips)} sub="vs labelled reference world" tone="neg" />}
            {d && <Stat label="Lowest worst-case loss" value={d.strategies.find((s: any) => s.id === d.recommended)?.label} sub={fmtInt(d.strategies.find((s: any) => s.id === d.recommended)?.total)} tone="brand" />}
          </div>
        </div>
      </section>
      <Card title="Findings" subtitle={`Every number below was traced to the tool result it cites (${report.summary_validation.status === "pass" ? "all traced" : "tracing failed"}).`}
        actions={<><button className="btn-secondary btn-sm" onClick={mdDownload}><FileText size={14} />Report (Markdown)</button>
          <button className="btn-secondary btn-sm" onClick={() => download(`missingworld-investigation-${inv.id}.json`, JSON.stringify(report, null, 2), "application/json")}><Download size={14} />Report (JSON)</button></>}>
        <ul className="space-y-2">{report.findings.map((f: any) => (
          <li key={f.id} className="text-[0.875rem] text-ink flex gap-2"><ChevronRight size={15} className="mt-0.5 shrink-0 text-brand" />
            <span>{f.text} {f.refs.map((r: string) => <span key={r} className="ml-1"><Badge>{TOOL_LABEL[r] ?? r}</Badge></span>)}</span></li>))}</ul>
        {report.conditional_on?.length > 0 && <div className="mt-3"><Note tone="warn"><b>Conditional:</b> {report.conditional_on.map((c: any) => `${c.question} The default was used. ${c.if_otherwise}`).join(" ")}</Note></div>}
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Cross-engine checks" subtitle={`${passed} passed · ${failed} failed · ${report.checks.length - passed - failed} not applicable`}>
          <ul className="space-y-1.5">{report.checks.map((c: any) => (
            <li key={c.id} className="text-[0.8125rem] flex gap-2"><span className="shrink-0">{c.status === "pass" ? <CheckCircle2 size={15} className="text-pos" /> : c.status === "fail" ? <XCircle size={15} className="text-neg" /> : <CircleDashed size={15} className="text-muted" />}</span>
              <span><span className="text-ink">{c.title}</span><span className="block text-[0.75rem] text-ink2">{c.detail}</span></span></li>))}</ul>
        </Card>
        <Card title="Proof certificates" subtitle="Each certificate can be checked by anyone with the standalone verifier (Python standard library).">
          {certs === null ? <Loader2 size={16} className="animate-spin" /> : (
            <ul className="space-y-2">{certs.map((c) => {
              const r = verify[c.name];
              return (
                <li key={c.name} className="rounded-md border border-line p-2.5 text-[0.8125rem]">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium text-ink">{c.name.replace(/-/g, " ")} {c.name.includes("hypothetical") && <Badge tone="hyp">hypothetical</Badge>}</span>
                    <span className="flex gap-1.5">
                      <button className="btn-ghost btn-sm" onClick={() => checkCert(c)}><FileCheck2 size={14} />Verify</button>
                      <button className="btn-ghost btn-sm" onClick={() => download(`missingworld-${c.name}.json`, JSON.stringify(c.certificate, null, 2), "application/json")}><Download size={14} />JSON</button>
                      <button className="btn-ghost btn-sm" onClick={() => setShow(c)}>View</button>
                    </span>
                  </div>
                  <div className="text-[0.75rem] text-ink2">{c.certificate.summary}</div>
                  <div className="num text-[0.6875rem] text-muted [overflow-wrap:anywhere]">sha256 {c.certificate.integrity.digest}</div>
                  {r && <div className="mt-1">{r.status === "running" ? <Loader2 size={14} className="animate-spin" /> :
                    <Badge tone={r.exit_code === 0 ? "pos" : r.exit_code === 3 ? "warn" : "neg"}>{r.exit_code === 0 ? "Every claimed result verified" : r.exit_code === 3 ? "Nothing failed; some parts solver-reported" : `Failed: ${r.status}`}</Badge>}{r.authenticity && <span className="ml-1.5"><AuthBadge a={r.authenticity} /></span>}</div>}
                </li>);
            })}</ul>)}
          <a className="btn-ghost btn-sm mt-2" href={`${API_BASE}/api/certificates/verifier.py`} download="verify_certificate.py"><Download size={14} />verify_certificate.py</a>
        </Card>
      </div>
      {inv.ai_calls.length > 0 && <Card title="AI use"><ul className="text-[0.8125rem] text-ink2">{inv.ai_calls.map((c, i) => <li key={i}>{c.purpose}: {c.provider} {c.model} · {Math.round(c.latency_ms ?? 0).toLocaleString()} ms · {c.usage?.total_tokens?.toLocaleString() ?? "?"} tokens</li>)}</ul>
        <p className="text-[0.75rem] text-muted mt-1">Model outputs are shown with their validation results. Model reasoning is not shown.</p></Card>}
      <Modal open={!!show} onClose={() => setShow(null)} title={show?.name ?? ""} wide>
        <pre className="text-[0.6875rem] max-h-[60vh] overflow-auto bg-subtle p-2 rounded">{show ? JSON.stringify(show.certificate, null, 2) : ""}</pre>
      </Modal>
    </>
  );
}
