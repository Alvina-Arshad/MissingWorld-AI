import { Download, FileJson, Printer, Sparkles } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Badge, Card, Modal, NeedsAnalysis, Note, PageHeader, Spinner, VerdictBanner } from "../components/ui";
import { api, download } from "../lib/api";
import { int, pct } from "../lib/format";
import { useInv } from "../state/Investigation";

interface Report { report_id: string; generated_at: string; engine_version: string; input_hash: string; title: string; disclaimer: string; sections: Record<string, any>; ai: Record<string, any> }

function Sec({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <section className="py-4 border-b border-line break-inside-avoid">
      <h3 className="text-[0.9375rem] font-semibold mb-2"><span className="text-muted num mr-2">{n}.</span>{title}</h3>
      <div className="text-[0.8125rem] grid gap-1.5">{children}</div>
    </section>
  );
}

export default function Reports() {
  const inv = useInv();
  const { analysis: a, claim, mapping, assumptions, documentId, demoId, extraction, agent, config } = inv;
  const [rep, setRep] = useState<Report | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [explain, setExplain] = useState<Record<string, any> | null>(null);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const body = { analysis: { claim, mapping, assumptions }, document_id: documentId, demo_id: demoId,
    ai_info: { extraction_model: extraction?.model, extraction_live: !!extraction?.live, agent_mode: agent?.mode, agent_model: agent?.model, explanation_model: explain?.model } };

  useEffect(() => {
    if (!a) return;
    setErr(null);
    api.post<Report>("/api/report", body).then(setRep).catch((e) => setErr(e.message));
  }, [a?.input_hash, explain?.model]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!a || !claim) return (<div className="max-w-[1100px] mx-auto"><PageHeader title="Integrity Reports" /><NeedsAnalysis /></div>);
  const exported = () => inv.mark("export");
  const s = rep?.sections;

  return (
    <div className="max-w-[1100px] mx-auto">
      <div className="no-print">
        <PageHeader title="Integrity Reports" subtitle="A reproducibility artifact recording inputs, hashes, assumptions, methods and results. It is not an external certification."
          actions={<>
            <button className="btn-secondary" disabled={!rep} onClick={() => { download(`${rep!.report_id}.json`, JSON.stringify(rep, null, 2), "application/json"); exported(); inv.toast("JSON report downloaded"); }}><FileJson size={15} />JSON</button>
            <button className="btn-secondary" onClick={async () => { try { const md = await api.text("/api/report/markdown", body); download(`missingworld_report.md`, md, "text/markdown"); exported(); inv.toast("Markdown summary downloaded"); } catch (e) { inv.toast((e as Error).message, "error"); } }}><Download size={15} />Markdown</button>
            <button className="btn-secondary" onClick={async () => { try { const csv = await api.text("/api/export/worlds.csv", { claim, mapping, assumptions }); download("missingworld_worlds.csv", csv, "text/csv"); exported(); inv.toast("Worlds CSV downloaded"); } catch (e) { inv.toast((e as Error).message, "error"); } }}><Download size={15} />Worlds CSV</button>
            <button className="btn-primary" onClick={() => { exported(); window.print(); }}><Printer size={15} />Print / PDF</button>
          </>} />
        <Card title="AI explanation for decision makers" id="r-ai" className="mb-4"
          actions={<button className="btn-secondary btn-sm" disabled={!config?.ai.configured || busy} onClick={() => setConsent(true)}><Sparkles size={14} />Explain with AI</button>}>
          {busy && <Spinner label="Generating explanation…" />}
          {!explain && !busy && <p className="text-ink2 text-[0.8125rem]">{config?.ai.configured ? "Generate a plain-language explanation of the computed results. Only aggregate results are sent; every number is checked." : "Unavailable: no AI key configured on this server. The deterministic qualified conclusion below is complete without it."}</p>}
          {explain && (
            <div className="grid gap-2 text-[0.8125rem]">
              <div className="flex gap-2"><Badge tone="brand">Live AI · {explain.model}</Badge>{explain.usage?.total_tokens ? <Badge>{explain.usage.total_tokens} tokens</Badge> : null}</div>
              <p className="font-semibold text-[0.9375rem]">{explain.headline}</p><p>{explain.explanation}</p>
              <p><span className="label">What would change the conclusion: </span>{explain.what_would_change_the_conclusion}</p>
              {explain.caveats?.length > 0 && <ul className="list-disc ml-4">{explain.caveats.map((c: string) => <li key={c}>{c}</li>)}</ul>}
              {explain.ungrounded_numbers?.length > 0 && <Note tone="warn">Numbers not present in the computed results: {explain.ungrounded_numbers.join(", ")}. Treat as unverified.</Note>}
            </div>
          )}
        </Card>
      </div>
      {err && <Note tone="crit">{err}</Note>}
      {!rep && !err && <Card><Spinner label="Assembling report…" /></Card>}
      {rep && s && (
        <article className="card print-area px-6 md:px-10 py-8" aria-label="Integrity report">
          <header className="border-b border-line pb-4">
            <div className="flex flex-wrap justify-between gap-2 text-[0.75rem] text-muted"><span>MissingWorld AI · Integrity Report</span><span className="num">{rep.report_id} · {rep.generated_at}</span></div>
            <h2 className="text-[1.375rem] font-semibold mt-2 leading-snug">{claim.text}</h2>
            <p className="text-[0.75rem] text-muted mt-2">{rep.disclaimer}</p>
          </header>
          <div className="pt-4"><VerdictBanner verdict={s.verdict.verdict} reason={s.verdict.reason} /></div>
          <Sec n={1} title="Qualified conclusion"><p className="text-[0.875rem] leading-relaxed">{s.qualified_conclusion}</p></Sec>
          <Sec n={2} title="Original claim and source references">
            <p>Scope: <b>{s.original_claim.scope}</b> · Target population: <b>{s.original_claim.target_population ?? "—"}</b> · Provenance: <b>{s.original_claim.provenance}</b> · Review: <b>{s.original_claim.review_status}</b></p>
            {s.original_claim.source_quote && <blockquote className="border-l-2 border-line pl-3 italic">“{s.original_claim.source_quote}” {s.original_claim.source_grounded ? <Badge tone="pos">verbatim in source</Badge> : null}</blockquote>}
            {s.source_references.length > 0 && <ul className="list-disc ml-4">{s.source_references.filter((r: any) => r.quote).map((r: any) => <li key={r.field}><b>{r.field}</b>: “{r.quote}” {r.grounded ? "(verbatim)" : r.grounded === false ? "(NOT found)" : ""}</li>)}</ul>}
          </Sec>
          <Sec n={3} title="Dataset provenance">
            <table className="tbl"><thead><tr><th>Dataset</th><th>Rows</th><th>SHA-256</th><th>Source / licence</th></tr></thead>
              <tbody>{s.dataset_provenance.map((d: any) => <tr key={d.id}><td>{d.label}<div className="text-[0.6875rem] text-muted">{d.filename}</div></td><td className="num">{int(d.row_count)}</td><td className="font-mono text-[0.6875rem] break-all">{d.sha256}</td><td>{d.synthetic ? "Synthetic (fictional)" : d.license ?? "User upload"}{d.source_url && <div className="text-[0.6875rem] break-all">{d.source_url}</div>}</td></tr>)}</tbody></table>
            {s.document && <p>Document: {s.document.label} · sha256 <span className="font-mono text-[0.6875rem]">{s.document.sha256.slice(0, 24)}…</span>{s.document.synthetic ? " · synthetic" : ""}{s.document.injection_flags?.length ? " · embedded instructions detected and ignored" : ""}</p>}
          </Sec>
          <Sec n={4} title="Verified observed result">
            <p><b className="num">{s.verified_observed_result.numerator} / {s.verified_observed_result.denominator} = {pct(s.verified_observed_result.value, 2)}</b> (exact {s.verified_observed_result.exact}); reported {s.verified_observed_result.reported != null ? pct(s.verified_observed_result.reported, claim.reported_decimals) : "—"} → <b>{s.verified_observed_result.status.replace(/_/g, " ")}</b>.</p>
            <p>pandas: {s.verified_observed_result.pandas} · DuckDB: {s.verified_observed_result.duckdb} · engines agree: {String(s.verified_observed_result.engines_agree)}</p>
            <p>Exclusions: {Object.entries(s.verified_observed_result.exclusions).map(([k, v]) => `${k} (${v})`).join("; ") || "none"}</p>
          </Sec>
          <Sec n={5} title="Target population and missingness">
            <p>Reference population N = <b className="num">{int(s.missingness.reference_total)}</b> ({s.missingness.reference_source}); valid observed outcomes n = <b className="num">{int(s.missingness.observed_valid)}</b>; coverage <b>{pct(s.missingness.coverage)}</b>; unknown outcomes <b className="num">{int(s.missingness.unknown_total)}</b> ({int(s.missingness.unobserved_reference)} never observed, {s.missingness.missing_outcomes_matched} blank, {s.missingness.invalid_outcomes} invalid).</p>
          </Sec>
          <Sec n={6} title="Identification bounds and decision threshold">
            {s.identification_bounds.available ? <p>Population rate ∈ <b>[{pct(s.identification_bounds.lower)}, {pct(s.identification_bounds.upper)}]</b> (exact {s.identification_bounds.lower_fraction} – {s.identification_bounds.upper_fraction}). {s.identification_bounds.method}. These are identification bounds, not confidence intervals.</p> : <p>{s.identification_bounds.reason}</p>}
            {s.decision_threshold && <p>Decision threshold: population rate {s.decision_threshold.operator} {pct(s.decision_threshold.value)} ({s.decision_threshold.label}).</p>}
          </Sec>
          <Sec n={7} title="Alternative worlds and counterexample validity">
            {s.alternative_worlds.length ? (
              <table className="tbl"><thead><tr><th>World (hypothetical)</th><th className="text-right">Hyp. positives</th><th className="text-right">Rate</th><th>Threshold</th><th>Checks</th></tr></thead>
                <tbody>{s.alternative_worlds.map((w: any) => <tr key={w.id}><td>{w.name}</td><td className="text-right num">{int(w.hypothetical_positive)}</td><td className="text-right num">{pct(w.population_rate, 2)}</td><td>{w.satisfies_threshold == null ? "—" : w.satisfies_threshold ? "satisfied" : "violated"}</td><td>{w.verified ? "all passed" : "FAILED"}</td></tr>)}</tbody></table>
            ) : <p>Not available.</p>}
            {s.counterexample.available && <ul className="list-disc ml-4">{s.counterexample.explanation.map((e: string) => <li key={e}>{e}</li>)}<li>Solver {s.counterexample.solver}; {s.counterexample.optimality}; {s.counterexample.execution_ms.toFixed(1)} ms.</li></ul>}
          </Sec>
          <Sec n={8} title="Applied assumptions and robustness">
            <p>Robustness: <b>{s.robustness.classification}</b></p>
            <ul className="list-disc ml-4">{s.applied_assumptions.map((x: string) => <li key={x}>{x}</li>)}</ul>
            {(claim.assumptions?.length ?? 0) > 0 && <><p className="label mt-1">Claim assumptions reviewed</p><ul className="list-disc ml-4">{claim.assumptions!.map((x) => <li key={x.id}>{x.text} — <i>{x.status}</i></li>)}</ul></>}
          </Sec>
          {s.controlled_experiment && (
            <Sec n={9} title="Controlled experiment (public data)">
              <p>Hidden ground truth from the complete public dataset: true rate <b>{pct(s.controlled_experiment.true_rate, 2)}</b> ({s.controlled_experiment.true_positive} of {s.controlled_experiment.N}). Within identification bounds: <b>{s.controlled_experiment.within_bounds ? "yes" : "no"}</b>. {s.controlled_experiment.note}</p>
            </Sec>
          )}
          <Sec n={s.controlled_experiment ? 10 : 9} title="Calculation methods"><ul className="list-disc ml-4">{s.calculation_methods.map((m: string) => <li key={m}>{m}</li>)}</ul></Sec>
          <Sec n={s.controlled_experiment ? 11 : 10} title="Unresolved information and suggested evidence collection">
            {s.unresolved_information.length > 0 && <ul className="list-disc ml-4">{s.unresolved_information.map((x: string) => <li key={x}>{x}</li>)}</ul>}
            <ul className="list-disc ml-4">{s.evidence_collection_questions.map((q: string) => <li key={q}>{q}</li>)}</ul>
          </Sec>
          <footer className="pt-4 text-[0.6875rem] text-muted grid gap-1">
            <div>Analysis engine {rep.engine_version} · input hash <span className="font-mono break-all">{rep.input_hash}</span></div>
            <div>AI: provider {rep.ai.provider} ({rep.ai.configured ? `configured, default model ${rep.ai.default_model}` : "not configured"}) · claim provenance {rep.ai.claim_provenance}{rep.ai.extraction_live ? ` · live extraction ${rep.ai.extraction_model}` : ""}{rep.ai.agent_mode ? ` · agent ${rep.ai.agent_mode}` : ""}</div>
          </footer>
        </article>
      )}
      <Modal open={consent} onClose={() => setConsent(false)} title="Send aggregate results to the AI provider?"
        footer={<><button className="btn-secondary" onClick={() => setConsent(false)}>Cancel</button><button className="btn-primary" onClick={async () => {
          setConsent(false); setBusy(true);
          try { setExplain(await api.post("/api/ai/explain", { analysis: { claim, mapping, assumptions }, consent: true, model: inv.settings.model })); } catch (e) { inv.toast((e as Error).message, "error"); } finally { setBusy(false); }
        }}>I consent — send</button></>}>
        <p className="text-[0.8125rem]">Sent to {config?.ai.provider} ({inv.settings.model ?? config?.ai.model}): the claim text and aggregate results (counts, rates, bounds, verdict). No data rows, identifiers or document text.</p>
      </Modal>
    </div>
  );
}
