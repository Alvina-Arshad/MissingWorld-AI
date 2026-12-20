import { Bot, Crosshair, Database, Download, FileCheck2, FileText, Link2, RefreshCw, ShieldCheck, Swords, Upload, Wrench } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { BoundsBar } from "../components/BoundsBar";
import { Badge, Card, Empty, Note, PageHeader, Spinner } from "../components/ui";
import { api, download } from "../lib/api";
import { int } from "../lib/format";
import type { ReplayEvent, ReplayVerification } from "../lib/types";
import { useInv } from "../state/Investigation";

const KIND: Record<string, { label: string; icon: ReactNode; ai?: boolean }> = {
  dataset_added: { label: "Dataset added", icon: <Database size={15} /> },
  document_added: { label: "Document added", icon: <FileText size={15} /> },
  ai_extraction: { label: "AI claim extraction", icon: <Bot size={15} />, ai: true },
  analysis_run: { label: "Verified analysis", icon: <ShieldCheck size={15} /> },
  agent_run: { label: "Investigation agent", icon: <Bot size={15} />, ai: true },
  ai_explanation: { label: "AI explanation", icon: <Bot size={15} />, ai: true },
  optimizer_run: { label: "Evidence collection plan", icon: <Crosshair size={15} /> },
  evidence_repair: { label: "Evidence repair", icon: <Wrench size={15} /> },
  repair_ai_wording: { label: "AI rewording (validated)", icon: <Bot size={15} />, ai: true },
  arena_run: { label: "Arena live run", icon: <Swords size={15} />, ai: true },
  report_generated: { label: "Integrity report", icon: <FileCheck2 size={15} /> },
};
const STATUS: Record<string, ["pos" | "neg" | "warn" | "brand" | "neutral", string]> = {
  reproduced: ["pos", "re-computed: identical"], equivalent: ["pos", "re-computed: equally optimal plan"], differs: ["neg", "re-computed: differs"], not_recomputable: ["warn", "cannot re-compute"],
  replayed_stored_response: ["brand", "stored AI response replayed"], deterministic_planner_replayed: ["neutral", "planner trace replayed"], recorded: ["neutral", "recorded"],
};
const frac = (s?: string | null) => { if (!s) return null; const [a, b] = s.split("/").map(Number); return b ? a / b : Number(a); };

function summaryLine(e: ReplayEvent): ReactNode {
  const p = e.payload;
  switch (e.kind) {
    case "dataset_added": return <>{p.label} · {int(p.rows)} rows · <span className="font-mono">{String(p.sha256).slice(0, 12)}…</span></>;
    case "document_added": return <>{p.label} · {int(p.characters)} characters{p.injection_flags ? ` · ${p.injection_flags} embedded-instruction flag(s)` : ""}</>;
    case "ai_extraction": return <>{p.claims?.length ?? 0} claim(s){p.abstained ? " · abstained" : ""} · {p.supporting_evidence ?? 0} supporting item(s) · {int(p.usage?.total_tokens)} tokens</>;
    case "analysis_run": return <>{p.summary?.verdict} · bounds [{p.summary?.bounds?.lower_fraction ?? "—"}, {p.summary?.bounds?.upper_fraction ?? "—"}] · counterexample {p.summary?.counterexample?.status}</>;
    case "agent_run": return <>{p.live_ai ? "AI agent" : "Deterministic planner"} · {p.steps?.length ?? 0} step(s)</>;
    case "optimizer_run": return <>{p.request?.objective?.replace(/_/g, " ")} · budget {p.request?.budget ?? "—"} · {p.status}{p.value != null ? ` · guaranteed reduction ${p.value}` : ""}</>;
    case "evidence_repair": return <>{p.problems?.length ?? 0} problem(s) · numbers {p.all_numbers_grounded ? "all engine-verified" : "NOT all verified"}</>;
    case "repair_ai_wording": return <>{p.accepted ? "accepted" : "rejected"}{p.reason ? `: ${p.reason}` : ""}</>;
    case "arena_run": return <>{p.scenario_id} · alone {String(p.correct?.unassisted)} · with tools {String(p.correct?.assisted)}</>;
    case "report_generated": return <>{p.report_id} · {p.verdict}</>;
    default: return null;
  }
}

function modelOf(e: ReplayEvent): string | null {
  const p = e.payload;
  return p.model ?? (p.models?.join?.(", ") || null);
}

export default function Replay() {
  const inv = useInv();
  const [events, setEvents] = useState<ReplayEvent[] | null>(null);
  const [head, setHead] = useState<string | null>(null);
  const [sel, setSel] = useState<number | null>(null);
  const [includeData, setIncludeData] = useState(false);
  const [ver, setVer] = useState<ReplayVerification | null>(null);
  const [verName, setVerName] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);

  const load = useCallback(() => {
    api.get<{ events: ReplayEvent[]; chain_head: string | null }>("/api/replay/timeline")
      .then((r) => { setEvents(r.events); setHead(r.chain_head); setSel((s) => s ?? (r.events.length ? r.events[r.events.length - 1].seq : null)); })
      .catch((e) => setErr(e.message));
  }, []);
  useEffect(() => { load(); }, [load, inv.analysis?.input_hash]);

  const exportBundle = async () => {
    setErr(null);
    try {
      const b = await api.post<Record<string, unknown>>("/api/replay/export", { include_data: includeData });
      download(`missingworld_replay_${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-")}.json`, JSON.stringify(b, null, 1), "application/json");
      inv.toast("Replay bundle downloaded");
    } catch (e) { setErr((e as Error).message); }
  };
  const verify = async (f: File) => {
    setBusy(true); setErr(null); setVer(null);
    try {
      const text = await f.text();
      const r = await fetch(`${(import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, "") ?? ""}/api/replay/verify`, {
        method: "POST", headers: { "Content-Type": "application/json", "X-MW-Session": localStorage.getItem("mw.session") ?? "" }, body: text,
      });
      const j = await r.json();
      if (!r.ok) throw new Error(j.message ?? `Verification failed (HTTP ${r.status}).`);
      setVer(j); setVerName(f.name);
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); if (file.current) file.current.value = ""; }
  };
  const verifyCurrent = async () => {
    setBusy(true); setErr(null);
    try {
      const b = await api.post<Record<string, unknown>>("/api/replay/export", { include_data: true });
      setVer(await api.post<ReplayVerification>("/api/replay/verify", b)); setVerName("this session (exported and re-verified now)");
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  const e = events?.find((x) => x.seq === sel) ?? null;
  const vrow = (seq: number) => ver?.events.find((x) => x.seq === seq);

  return (
    <div className="max-w-[1320px] mx-auto">
      <PageHeader title="Investigation Replay"
        subtitle="An auditable, hash-chained record of this investigation. Export it, then verify it anywhere: deterministic steps are re-computed, AI steps are replayed from storage and never re-run."
        actions={<>
          <button className="btn-secondary" onClick={load}><RefreshCw size={15} />Refresh</button>
          <button className="btn-secondary" onClick={verifyCurrent} disabled={busy || !events?.length}><ShieldCheck size={15} />Re-verify now</button>
          <button className="btn-primary" onClick={exportBundle} disabled={!events?.length}><Download size={15} />Export bundle</button>
        </>} />
      {err && <div className="mb-4"><Note tone="crit">{err}</Note></div>}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Card title="Timeline" id="rp-tl" pad={false}
          subtitle={head ? <>Chain head <span className="font-mono">{head.slice(0, 16)}…</span> · {events?.length} step(s), oldest first</> : "Steps are recorded by the server as you work."}>
          {!events ? <div className="p-6"><Spinner /></div> : events.length === 0 ? (
            <Empty title="Nothing recorded yet" action={<Link to="/" className="btn-primary">Start an investigation</Link>}>Load a demo or upload data, confirm a claim and run the analysis. Each step then appears here.</Empty>
          ) : (
            <ol className="relative">
              {events.map((x, i) => {
                const k = KIND[x.kind] ?? { label: x.kind, icon: <Link2 size={15} /> };
                const v = vrow(x.seq);
                return (
                  <li key={x.seq} className="relative">
                    {i < events.length - 1 && <span className="absolute left-[27px] top-9 bottom-0 w-px bg-line" aria-hidden />}
                    <button className={`w-full text-left flex gap-3 px-4 py-3 ${sel === x.seq ? "bg-brand-soft tinted" : "hover:bg-subtle"}`} onClick={() => setSel(x.seq)} aria-pressed={sel === x.seq}>
                      <span className={`relative z-10 shrink-0 w-6 h-6 rounded-full border flex items-center justify-center bg-surface ${k.ai ? "border-[#C9D9E8] text-brand" : "border-line text-ink2"}`} aria-hidden>{k.icon}</span>
                      <span className="min-w-0 flex-1">
                        <span className="flex flex-wrap items-center gap-1.5">
                          <span className="text-[0.8125rem] font-medium">{x.seq}. {k.label}</span>
                          {k.ai && (x.payload.live_ai !== false) && <Badge tone="brand">AI · {modelOf(x) ?? "?"}</Badge>}
                          {x.kind === "agent_run" && x.payload.live_ai === false && <Badge>no AI</Badge>}
                          {v && <Badge tone={(STATUS[v.status] ?? ["neutral", v.status])[0]}>{(STATUS[v.status] ?? ["neutral", v.status])[1]}</Badge>}
                        </span>
                        <span className="block text-[0.75rem] text-ink2 truncate">{summaryLine(x)}</span>
                        {x.changes && x.changes.length > 0 && <span className="block text-[0.6875rem] text-muted truncate">{x.changes.join(" · ")}</span>}
                        <span className="block text-[0.6875rem] text-muted num">{x.at.replace("T", " ").replace("Z", " UTC")}</span>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ol>
          )}
        </Card>

        <div className="grid gap-4 content-start min-w-0">
          <Card title="Export and verify" id="rp-ev">
            <div className="grid gap-3 text-[0.8125rem]">
              <label className="inline-flex items-start gap-2"><input type="checkbox" className="mt-0.5" checked={includeData} onChange={(ev) => setIncludeData(ev.target.checked)} />
                <span>Embed my uploaded datasets (canonical CSV) so their steps can be re-computed anywhere. <span className="text-muted">Built-in demo data is referenced by hash and never embedded. The bundle is downloaded to your device only.</span></span></label>
              <div className="flex flex-wrap gap-2">
                <input ref={file} type="file" accept="application/json,.json" className="sr-only" id="rp-file" onChange={(ev) => ev.target.files?.[0] && verify(ev.target.files[0])} />
                <label htmlFor="rp-file" className="btn-secondary cursor-pointer"><Upload size={15} />Verify a bundle file</label>
                {busy && <Spinner label="Re-computing…" />}
              </div>
              {ver && (
                <div className="grid gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="label">Verified: {verName}</span>
                    {ver.chain_intact ? <Badge tone="pos">hash chain intact</Badge> : <Badge tone="neg">hash chain broken: the bundle was edited</Badge>}
                    {Object.entries(ver.counts).map(([k, n]) => <Badge key={k} tone={(STATUS[k] ?? ["neutral", k])[0]}>{n} × {(STATUS[k] ?? ["neutral", k])[1]}</Badge>)}
                  </div>
                  {Object.entries(ver.datasets).map(([id, d]) => <div key={id} className="text-[0.75rem]">{d.ok ? "✓" : "✗"} <span className="font-mono">{id}</span> — {d.detail}</div>)}
                  <p className="text-[0.75rem] text-muted">{ver.note}</p>
                </div>
              )}
            </div>
          </Card>

          <Card title={e ? `Step ${e.seq}: ${(KIND[e.kind] ?? { label: e.kind }).label}` : "Step detail"} id="rp-detail">
            {!e ? <p className="text-ink2">Select a step.</p> : (
              <div className="grid gap-3 text-[0.8125rem]">
                {(KIND[e.kind]?.ai && e.payload.live_ai !== false) && (
                  <Note>{ver ? "Replay of a stored AI response: shown exactly as recorded, no new inference was made." : "AI step recorded at the time it ran. The model named here is the one that actually answered."}
                    {" "}Provider {e.payload.provider ?? "?"} · model {modelOf(e) ?? "?"}{e.payload.usage?.total_tokens ? ` · ${int(e.payload.usage.total_tokens)} tokens` : ""}.</Note>
                )}
                {e.kind === "analysis_run" && e.payload.summary && (() => {
                  const sm = e.payload.summary, lo = frac(sm.bounds?.lower_fraction), hi = frac(sm.bounds?.upper_fraction);
                  const th = e.payload.request?.claim?.threshold;
                  return (
                    <>
                      <div className="font-semibold">{sm.verdict}</div>
                      {lo != null && hi != null && <BoundsBar lower={lo} upper={hi} threshold={th?.value ?? null} observed={frac(sm.verification?.observed_fraction)} height={96} />}
                      <ul className="list-disc ml-4 text-ink2">{(e.changes ?? []).map((c) => <li key={c}>{c}</li>)}</ul>
                      <dl className="grid grid-cols-2 gap-2 text-[0.75rem]">
                        <div><dt className="label">Engine</dt><dd>{e.payload.engine_version}</dd></div>
                        <div><dt className="label">Input hash</dt><dd className="font-mono break-all">{String(e.payload.input_hash).slice(0, 24)}…</dd></div>
                        <div><dt className="label">Result fingerprint</dt><dd className="font-mono break-all">{String(e.payload.result_fingerprint).slice(0, 24)}…</dd></div>
                        <div><dt className="label">Datasets</dt><dd>{(e.payload.datasets ?? []).map((d: any) => `${d.label} (${String(d.sha256).slice(0, 8)}…)`).join(", ")}</dd></div>
                      </dl>
                    </>
                  );
                })()}
                {e.kind === "ai_extraction" && (
                  <ul className="grid gap-1">{(e.payload.claims ?? []).map((c: any) => <li key={c.id} className="rounded border border-line px-2 py-1"><Badge>{c.scope}</Badge> {c.text}</li>)}
                    {e.payload.abstained && <li><Badge tone="warn">model abstained</Badge></li>}</ul>
                )}
                {e.kind === "agent_run" && (
                  <ol className="grid gap-1">{(e.payload.steps ?? []).map((st: any) => <li key={st.step} className="text-[0.75rem]"><span className="kbd">{st.tool}</span> {st.summary}</li>)}</ol>
                )}
                {e.kind === "optimizer_run" && <pre className="text-[0.75rem] bg-subtle rounded p-2 whitespace-pre-wrap">{JSON.stringify({ objective: e.payload.request?.objective, budget: e.payload.request?.budget, plan: e.payload.plan, guaranteed_reduction: e.payload.value, cost: e.payload.cost }, null, 1)}</pre>}
                {e.kind === "evidence_repair" && <blockquote className="border-l-2 border-pos pl-3 text-ink">{e.payload.statement}</blockquote>}
                {e.kind === "repair_ai_wording" && <blockquote className={`border-l-2 pl-3 ${e.payload.accepted ? "border-pos" : "border-neg"}`}>{e.payload.statement}</blockquote>}
                {vrow(e.seq) && <div className="text-[0.75rem]"><span className="label">Verification: </span>{vrow(e.seq)!.detail}</div>}
                <details><summary className="text-[0.75rem] cursor-pointer text-ink2">Recorded payload</summary>
                  <pre className="text-[0.6875rem] bg-subtle rounded p-2 mt-1 max-h-[320px] overflow-auto whitespace-pre-wrap break-words">{JSON.stringify(e.payload, null, 1)}</pre></details>
                {e.chain_hash && <div className="text-[0.6875rem] text-muted">Chain hash <span className="font-mono break-all">{e.chain_hash}</span></div>}
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
