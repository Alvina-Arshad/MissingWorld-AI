import { AlertTriangle, Bot, Check, CircleSlash, Info, Play, RotateCcw, Sparkles, Square, Wrench, X, XCircle } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Badge, Card, Empty, Modal, Note, PageHeader, ProvBadge, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { pct } from "../lib/format";
import type { AgentResult, Claim, ClaimScope, ClaimType, DocumentT, EvidenceReference, ExtractionCheck, ExtractionResult, Op } from "../lib/types";
import { useInv } from "../state/Investigation";

const SCOPES: [ClaimScope, string][] = [["respondents", "Respondents only"], ["observed_dataset", "Observed dataset"], ["reference_population", "Entire reference population"], ["subgroup", "Subgroup"], ["causal", "Causal claim"]];
const TYPES: [ClaimType, string][] = [["proportion", "Binary proportion"], ["threshold_comparison", "Threshold comparison"], ["count", "Count"], ["group_comparison", "Group comparison"], ["mean", "Mean (bounded outcome)"], ["unsupported", "Unsupported claim type"]];

function Highlighted({ doc, spans, active }: { doc: DocumentT; spans: { ref: EvidenceReference; label: string }[]; active: string | null }) {
  const text = doc.text ?? "";
  const marks = spans.filter((s) => s.ref.char_start != null && s.ref.char_end != null && s.ref.document_id === doc.id)
    .sort((a, b) => a.ref.char_start! - b.ref.char_start!);
  const out: ReactNode[] = [];
  let pos = 0;
  marks.forEach((m, i) => {
    const s = m.ref.char_start!, e = m.ref.char_end!;
    if (s < pos) return; // overlapping spans: keep the first
    out.push(text.slice(pos, s));
    out.push(<mark key={i} data-field={m.label} title={m.label}
      className={`rounded-sm px-0.5 ${active === m.label ? "bg-[#FFE2B3] outline outline-1 outline-warn" : m.label === "claim" ? "bg-brand-soft" : m.label.startsWith("evidence:") ? "bg-[#E7F2EE]" : "bg-[#F3EBD9]"}`}>{text.slice(s, e)}</mark>);
    pos = e;
  });
  out.push(text.slice(pos));
  return <pre className="whitespace-pre-wrap font-sans text-[0.8125rem] leading-relaxed text-ink">{out}</pre>;
}

export default function ClaimInvestigator() {
  const inv = useInv();
  const { claim, candidates, documents, documentId, mapping, datasets, config, extraction } = inv;
  const [doc, setDoc] = useState<DocumentT | null>(null);
  const [activeField, setActiveField] = useState<string | null>(null);
  const [consent, setConsent] = useState<null | "extract" | "agent">(null);
  const [disc, setDisc] = useState<Record<string, any> | null>(null);
  const [busy, setBusy] = useState<null | "extract" | "agent">(null);
  const [err, setErr] = useState<string | null>(null);
  const cancelled = useRef(false);

  useEffect(() => {
    setDoc(null);
    if (documentId) api.get<DocumentT>(`/api/documents/${documentId}`).then(setDoc).catch(() => setDoc(null));
  }, [documentId]);

  const spans = useMemo(() => {
    if (!claim) return [];
    const s: { ref: EvidenceReference; label: string }[] = [];
    if (claim.evidence) s.push({ ref: claim.evidence, label: "claim" });
    Object.entries(claim.field_evidence ?? {}).forEach(([k, v]) => s.push({ ref: v, label: k }));
    if (claim.threshold?.evidence) s.push({ ref: claim.threshold.evidence, label: "threshold" });
    (extraction?.supporting_evidence ?? []).filter((e) => e.supports_claim_id === claim.id && e.grounded && e.char_start != null)
      .forEach((e) => s.push({ ref: { document_id: documentId, quote: e.quote, char_start: e.char_start, char_end: e.char_end, grounded: true }, label: `evidence:${e.kind}` }));
    return s;
  }, [claim, extraction, documentId]);
  const v2 = extraction?.pipeline === "v2" ? extraction : null;
  const claimChecks: ExtractionCheck[] = (claim && v2?.checks?.[claim.id]) || [];
  const clarify = !!(claim && v2?.needs_clarification?.[claim.id]);
  const support = v2?.supporting_evidence ?? [];

  const obs = datasets.find((d) => d.id === mapping.observed_dataset_id);
  const ref = datasets.find((d) => d.id === mapping.reference_dataset_id);
  const confirmed = claim?.status === "confirmed";
  const edit = (p: Partial<Claim>) => inv.updateClaim({ ...p, status: "proposed" });

  const checks: [boolean, string][] = claim ? [
    [!!obs, "Observed dataset mapped"],
    [!!claim.outcome.column, "Outcome column mapped"],
    [claim.claim_type === "mean" ? claim.outcome.lower_limit != null && claim.outcome.upper_limit != null : claim.outcome.positive_values.length > 0,
      claim.claim_type === "mean" ? "Finite outcome limits supplied" : "Positive outcome defined"],
    [!!(ref && mapping.reference_key) || mapping.manual_population_total != null, "Reference population size known"],
    [!!mapping.observed_key, "Identifier selected for matching / deduplication"],
    [claim.evidence?.grounded !== false, "Claim quote grounded in source"],
    [claim.claim_type !== "unsupported", "Claim type is verifiable"],
  ] : [];
  const missing = checks.filter(([ok]) => !ok).map(([, l]) => l);

  async function openConsent(kind: "extract" | "agent") {
    setErr(null);
    if (kind === "extract" && documentId) {
      try { setDisc(await api.post("/api/ai/extract/disclosure", { document_id: documentId, observed_dataset_id: mapping.observed_dataset_id, reference_dataset_id: mapping.reference_dataset_id })); }
      catch (e) { setErr((e as Error).message); return; }
    } else setDisc(null);
    setConsent(kind);
  }

  async function runExtract() {
    setConsent(null); setBusy("extract"); cancelled.current = false;
    try {
      const r = await api.post<ExtractionResult>("/api/ai/extract", { document_id: documentId, observed_dataset_id: mapping.observed_dataset_id,
        reference_dataset_id: mapping.reference_dataset_id, consent: true, model: inv.settings.model });
      if (cancelled.current) return;
      inv.setExtraction(r);
      const fixture = candidates.filter((c) => c.provenance === "reference_fixture");
      inv.setCandidates([...r.claims, ...fixture]);
      if (r.claims[0]) inv.setClaim(r.claims[0]);
      inv.mark("claim");
      inv.toast(`Live AI extracted ${r.claims.length} claim(s) with ${r.model}`);
    } catch (e) { if (!cancelled.current) setErr((e as Error).message); } finally { setBusy(null); }
  }

  async function runAgent(useAI: boolean) {
    setConsent(null); setBusy("agent"); cancelled.current = false; setErr(null);
    try {
      const r = await api.post<AgentResult>("/api/agent/run", { analysis: { claim, mapping, assumptions: inv.assumptions }, document_id: documentId, consent: useAI, use_ai: useAI, model: inv.settings.model });
      if (!cancelled.current) inv.setAgent(r);
    } catch (e) { if (!cancelled.current) setErr((e as Error).message); } finally { setBusy(null); }
  }

  const accept = () => {
    if (!claim) return;
    inv.updateClaim({ status: "confirmed", provenance: claim.provenance === "ai_extracted" ? "user_confirmed" : claim.provenance,
      assumptions: (claim.assumptions ?? []).map((a) => (a.status === "proposed" ? { ...a, status: "confirmed" } : a)) });
    inv.mark("review");
    inv.toast("Claim specification confirmed. Deterministic verification is running.");
  };

  return (
    <div className="max-w-[1440px] mx-auto">
      <PageHeader title="AI Claim Investigator" subtitle="Extract measurable claims, ground every field in the source, and confirm the specification before any verification runs."
        actions={<>
          <button className="btn-primary" disabled={!documentId || !config?.ai.configured || busy !== null} onClick={() => openConsent("extract")}
            title={config?.ai.configured ? "" : "No AI key configured on this server"}><Sparkles size={15} />Extract claims with AI</button>
        </>} />
      {!config?.ai.configured && <div className="mb-4"><Note tone="warn">Live AI is unavailable on this server (no <span className="kbd">GEMINI_API_KEY</span>). You can use the saved reference extraction, edit the claim manually, and run the deterministic investigation plan. Nothing shown here is presented as AI output unless labelled “AI-extracted”.</Note></div>}
      {err && <div className="mb-4"><Note tone="crit">{err}</Note></div>}
      {busy === "extract" && <div className="mb-4 card px-4 py-3 flex items-center justify-between"><Spinner label="Live AI extraction in progress…" /><button className="btn-secondary btn-sm" onClick={() => { cancelled.current = true; setBusy(null); }}><Square size={13} />Stop</button></div>}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.3fr)_300px]">
        <Card title="Source document" id="ci-doc" subtitle={doc ? `${doc.label} · ${doc.char_count.toLocaleString()} characters` : undefined}
          actions={<>
            <label className="sr-only" htmlFor="doc-sel">Document</label>
            <select id="doc-sel" className="select h-8 w-[200px] text-[0.75rem]" value={documentId ?? ""} onChange={(e) => inv.setDocumentId(e.target.value || null)}>
              <option value="">Select document…</option>{documents.map((d) => <option key={d.id} value={d.id}>{d.label}</option>)}
            </select></>}>
          {doc ? (
            <>
              {doc.synthetic && <div className="mb-2"><Badge tone="warn">Synthetic / fictional document</Badge></div>}
              {doc.injection_flags.length > 0 && <div className="mb-3"><Note tone="crit"><b>Embedded instructions detected.</b> This text is treated as untrusted data; it cannot change the agent's tools, rules or results.<ul className="list-disc ml-4 mt-1">{doc.injection_flags.slice(0, 3).map((f) => <li key={f}>{f}</li>)}</ul></Note></div>}
              <div className="max-h-[560px] overflow-auto pr-1" tabIndex={0} role="region" aria-label="Document text with highlighted claims"><Highlighted doc={doc} spans={spans} active={activeField} /></div>
              <p className="text-[0.6875rem] text-muted mt-2">Highlights mark verbatim source spans for the selected claim. Hover a field on the right to locate it.</p>
            </>
          ) : <Empty title="No document selected">Choose a report above or add one in the Data Workspace.</Empty>}
        </Card>

        <div className="grid gap-4 content-start min-w-0">
          <Card title="Extracted claims" id="ci-list" pad={false}>
            {candidates.length ? (
              <ul className="divide-y divide-line">
                {candidates.map((c) => (
                  <li key={c.id}>
                    <button className={`w-full text-left px-4 py-3 ${claim?.id === c.id ? "bg-brand-soft tinted" : "hover:bg-subtle"}`} onClick={() => inv.setClaim(c)} aria-pressed={claim?.id === c.id}>
                      <div className="flex flex-wrap gap-1.5 mb-1"><ProvBadge kind={c.provenance} /><Badge>{c.scope.replace(/_/g, " ")}</Badge>{c.claim_type === "unsupported" && <ProvBadge kind="unsupported" />}{c.generalizes_to_population && <Badge tone="warn">Generalises to population</Badge>}</div>
                      <div className="text-[0.8125rem] line-clamp-2">{c.text}</div>
                    </button>
                  </li>
                ))}
              </ul>
            ) : <Empty title="No claims yet" action={<button className="btn-secondary" onClick={() => inv.loadDemo("aldermoor")}>Load demo claim</button>}>Run AI extraction on a document, or specify the claim manually in the Data Workspace.</Empty>}
            {extraction && <div className="px-4 py-2 border-t border-line text-[0.6875rem] text-muted">Live AI · {extraction.provider} {extraction.model} · {extraction.usage.total_tokens ?? "?"} tokens · {Math.round(extraction.latency_ms)} ms{extraction.model_flagged_instructions ? " · model flagged embedded instructions" : ""}{v2 ? ` · extraction pipeline v2${v2.removed_duplicates ? ` · ${v2.removed_duplicates} duplicate(s) merged` : ""}` : ""}</div>}
          </Card>

          {v2?.abstained && (
            <Note tone="warn"><b>The AI abstained: no investigable claim.</b> {v2.abstain_reason} Nothing was invented to fill the gap. You can still specify a claim manually in the Data Workspace.</Note>
          )}

          {v2 && (support.length > 0 || (v2.non_investigable?.length ?? 0) > 0) && (
            <Card title="Supporting evidence" id="ci-support" subtitle="Counts and context the AI kept as evidence rather than as claims. Quotes are checked against the source text.">
              {support.length > 0 && (
                <ul className="grid gap-2">
                  {[...support].sort((x, y) => Number(y.supports_claim_id === claim?.id) - Number(x.supports_claim_id === claim?.id)).map((e) => (
                    <li key={e.id} className={`rounded-md border px-3 py-2 ${e.supports_claim_id === claim?.id ? "border-[#C3DDD3]" : "border-line"}`}
                      onMouseEnter={() => setActiveField(`evidence:${e.kind}`)} onMouseLeave={() => setActiveField(null)}>
                      <div className="flex flex-wrap items-center gap-1.5 mb-1">
                        <Badge tone="neutral">{e.kind.replace(/_/g, " ")}</Badge>
                        {e.value != null && <span className="num text-[0.75rem] font-semibold">{e.value.toLocaleString()}</span>}
                        {e.grounded ? <Badge tone="pos">quoted</Badge> : <Badge tone="neg">quote not found</Badge>}
                        {e.supports_claim_id === claim?.id ? <Badge tone="brand">supports selected claim</Badge> : e.supports_claim_id ? <Badge>other claim</Badge> : null}
                        {e.source !== "model" && <Badge tone="warn">moved by deterministic check</Badge>}
                      </div>
                      <q className="text-[0.8125rem] text-ink2">{e.quote}</q>
                    </li>
                  ))}
                </ul>
              )}
              {(v2.non_investigable?.length ?? 0) > 0 && (
                <details className="mt-3">
                  <summary className="text-[0.8125rem] font-medium cursor-pointer">Not investigable ({v2.non_investigable!.length})</summary>
                  <ul className="grid gap-1.5 mt-2">
                    {v2.non_investigable!.map((n, i) => <li key={i} className="text-[0.8125rem]"><q className="text-ink2">{n.quote}</q> <span className="text-muted">— {n.reason}</span></li>)}
                  </ul>
                </details>
              )}
            </Card>
          )}

          {claim && (
            <Card title="Structured claim specification" id="ci-spec" actions={<><ProvBadge kind={claim.provenance} />{confirmed ? <Badge tone="pos" icon={<Check size={11} />}>Confirmed</Badge> : claim.status === "rejected" ? <Badge tone="neg">Rejected</Badge> : <Badge tone="warn">Proposed</Badge>}</>}>
              <div className="grid gap-3">
                <Field label="Claim text" fe={claim.evidence} onFocus={() => setActiveField("claim")}>
                  <textarea id="f-text" className="input h-20 py-2" value={claim.text} onChange={(e) => edit({ text: e.target.value })} />
                </Field>
                <div className="grid sm:grid-cols-2 gap-3">
                  <Field label="Claim type"><select id="f-type" className="select" value={claim.claim_type} onChange={(e) => edit({ claim_type: e.target.value as ClaimType })}>{TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
                  <Field label="Claim scope"><select id="f-scope" className="select" value={claim.scope} onChange={(e) => { const sc = e.target.value as ClaimScope; edit({ scope: sc, generalizes_to_population: sc === "reference_population" || sc === "subgroup" }); }}>{SCOPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
                  <Field label="Target population" fe={claim.field_evidence?.target_population} onFocus={() => setActiveField("target_population")}><input id="f-tp" className="input" value={claim.target_population ?? ""} onChange={(e) => edit({ target_population: e.target.value })} /></Field>
                  <Field label="Outcome definition"><input id="f-out" className="input" value={claim.outcome.column ? `${claim.outcome.column} ∈ {${claim.outcome.positive_values.join(", ")}}` : "Not mapped"} readOnly aria-readonly /></Field>
                  <Field label="Reported statistic (%)" fe={claim.field_evidence?.reported_value} onFocus={() => setActiveField("reported_value")}>
                    <input id="f-rv" className="input num" type="number" step="any" value={claim.reported_value != null ? +(claim.reported_value * (claim.claim_type === "count" || claim.claim_type === "mean" ? 1 : 100)).toFixed(6) : ""}
                      onChange={(e) => edit({ reported_value: e.target.value === "" ? null : Number(e.target.value) / (claim.claim_type === "count" || claim.claim_type === "mean" ? 1 : 100) })} />
                  </Field>
                  <Field label="Reported decimals"><input id="f-dec" className="input num" type="number" min={0} max={6} value={claim.reported_decimals} onChange={(e) => edit({ reported_decimals: Math.max(0, Math.min(6, Math.floor(Number(e.target.value) || 0))) })} /></Field>
                  <Field label="Numerator (as stated)"><input id="f-num" className="input" value={claim.numerator_text ?? ""} onChange={(e) => edit({ numerator_text: e.target.value })} /></Field>
                  <Field label="Denominator (as stated)" fe={claim.field_evidence?.denominator_text} onFocus={() => setActiveField("denominator_text")}><input id="f-den" className="input" value={claim.denominator_text ?? ""} onChange={(e) => edit({ denominator_text: e.target.value })} /></Field>
                  <Field label="Time period" fe={claim.field_evidence?.time_period} onFocus={() => setActiveField("time_period")}><input id="f-tpd" className="input" value={claim.time_period ?? ""} onChange={(e) => edit({ time_period: e.target.value })} /></Field>
                  <Field label="Decision threshold" fe={claim.threshold?.evidence ?? undefined} onFocus={() => setActiveField("threshold")}>
                    <div className="flex gap-2">
                      <label className="sr-only" htmlFor="f-op">Operator</label>
                      <select id="f-op" className="select w-[84px] pl-2.5 pr-7" value={claim.threshold?.operator ?? ">="} onChange={(e) => edit({ threshold: { ...(claim.threshold ?? { value: 0.8 }), operator: e.target.value as Op } })}>
                        {[">=", ">", "<=", "<"].map((o) => <option key={o} value={o}>{o}</option>)}
                      </select>
                      <label className="sr-only" htmlFor="f-thr">Threshold percent</label>
                      <input id="f-thr" className="input num" type="number" min={0} max={claim.claim_type === "mean" ? undefined : 100} step="0.1" placeholder="none"
                        value={claim.threshold ? +(claim.threshold.value * (claim.claim_type === "mean" ? 1 : 100)).toFixed(4) : ""}
                        onChange={(e) => edit({ threshold: e.target.value === "" ? null : { ...(claim.threshold ?? { operator: ">=" as Op }), value: Number(e.target.value) / (claim.claim_type === "mean" ? 1 : 100) } })} />
                    </div>
                  </Field>
                </div>
                {claim.claim_type === "mean" && (
                  <div className="grid sm:grid-cols-2 gap-3">
                    <Field label="Outcome lower limit (a)"><input id="f-lo" className="input num" type="number" value={claim.outcome.lower_limit ?? ""} onChange={(e) => edit({ outcome: { ...claim.outcome, lower_limit: e.target.value === "" ? null : Number(e.target.value) } })} /></Field>
                    <Field label="Outcome upper limit (b)"><input id="f-hi" className="input num" type="number" value={claim.outcome.upper_limit ?? ""} onChange={(e) => edit({ outcome: { ...claim.outcome, upper_limit: e.target.value === "" ? null : Number(e.target.value) } })} /></Field>
                  </div>
                )}
                <div className="flex flex-wrap gap-4 text-[0.8125rem]">
                  <label className="inline-flex items-center gap-2"><input type="checkbox" checked={claim.generalizes_to_population} onChange={(e) => edit({ generalizes_to_population: e.target.checked })} />Conclusion generalises to the population</label>
                  <label className="inline-flex items-center gap-2"><input type="checkbox" checked={claim.causal_language} onChange={(e) => edit({ causal_language: e.target.checked })} />Uses causal language</label>
                </div>
                {claim.claim_type === "unsupported" && <Note tone="warn">{claim.unsupported_reason ?? "This claim cannot be checked against tabular outcome data."} No numerical verification result will be produced.</Note>}
                {claim.uncertainty_flags.length > 0 && (
                  <div><div className="label mb-1">Uncertainty flags</div><ul className="grid gap-1">{claim.uncertainty_flags.map((f) => <li key={f} className="text-[0.8125rem] text-warn flex gap-1.5"><span aria-hidden>•</span>{f}</li>)}</ul></div>
                )}
                {(claim.assumptions?.length ?? 0) > 0 && (
                  <div>
                    <div className="label mb-1">Assumptions the conclusion relies on</div>
                    <ul className="grid gap-1.5">
                      {claim.assumptions!.map((a) => (
                        <li key={a.id} className="flex items-start gap-2 text-[0.8125rem]">
                          <span className="flex-1">{a.text} {a.kind === "explicit_in_source" && <Badge>stated in source</Badge>}</span>
                          <button className={`btn-sm ${a.status === "confirmed" ? "btn-primary" : "btn-secondary"}`} aria-pressed={a.status === "confirmed"}
                            onClick={() => inv.updateClaim({ assumptions: claim.assumptions!.map((x) => x.id === a.id ? { ...x, status: "confirmed" } : x) })}>Accept</button>
                          <button className={`btn-sm ${a.status === "rejected" ? "btn-primary" : "btn-secondary"}`} aria-pressed={a.status === "rejected"}
                            onClick={() => inv.updateClaim({ assumptions: claim.assumptions!.map((x) => x.id === a.id ? { ...x, status: "rejected" } : x) })}>Reject</button>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                <div className="flex flex-wrap gap-2 pt-1">
                  <button className="btn-primary" disabled={missing.length > 0 && claim.claim_type !== "unsupported" || claim.claim_type === "unsupported"} onClick={accept}><Check size={15} />Accept &amp; confirm specification</button>
                  <button className="btn-secondary" onClick={() => inv.updateClaim({ status: "rejected" })}><X size={15} />Reject claim</button>
                  {claim.provenance === "ai_extracted" || claim.provenance === "user_confirmed" ? (
                    <button className="btn-ghost" onClick={() => { const orig = candidates.find((c) => c.id === claim.id); if (orig) inv.setClaim(orig); }}><RotateCcw size={15} />Reset to AI suggestion</button>) : null}
                </div>
              </div>
            </Card>
          )}
        </div>

        <div className="grid gap-4 content-start min-w-0">
          <Card title="Validation" id="ci-val">
            {claim ? (
              <ul className="grid gap-1.5">
                {checks.map(([ok, l]) => (
                  <li key={l} className="flex items-start gap-2 text-[0.8125rem]">
                    {ok ? <Check size={15} className="text-pos shrink-0 mt-0.5" aria-hidden /> : <CircleSlash size={15} className="text-warn shrink-0 mt-0.5" aria-hidden />}
                    <span className={ok ? "" : "text-warn"}>{l}</span><span className="sr-only">{ok ? "complete" : "missing"}</span>
                  </li>
                ))}
              </ul>
            ) : <p className="text-ink2">Select a claim.</p>}
            {claimChecks.length > 0 && (
              <div className="mt-3 pt-3 border-t border-line">
                <div className="flex items-center justify-between gap-2 mb-1.5"><span className="label">Deterministic extraction checks</span>{clarify && <Badge tone="warn">needs clarification</Badge>}</div>
                <ul className="grid gap-1.5">
                  {claimChecks.map((c, i) => (
                    <li key={i} className="flex items-start gap-2 text-[0.75rem]">
                      {c.status === "pass" ? <Check size={14} className="text-pos shrink-0 mt-0.5" aria-hidden /> : c.status === "fail" ? <XCircle size={14} className="text-neg shrink-0 mt-0.5" aria-hidden />
                        : c.status === "corrected" ? <Wrench size={14} className="text-brand shrink-0 mt-0.5" aria-hidden /> : c.status === "warn" ? <AlertTriangle size={14} className="text-warn shrink-0 mt-0.5" aria-hidden /> : <Info size={14} className="text-muted shrink-0 mt-0.5" aria-hidden />}
                      <span><b className="font-medium">{c.name.replace(/_/g, " ")}</b> <span className="text-ink2">{c.detail}</span></span><span className="sr-only">{c.status}</span>
                    </li>
                  ))}
                </ul>
                {clarify && <p className="text-[0.75rem] text-warn mt-2">Resolve the ambiguity above before confirming: edit the specification so it states exactly what was measured.</p>}
              </div>
            )}
          </Card>
          <Card title="Evidence mapping" id="ci-map">
            <dl className="grid gap-2 text-[0.8125rem]">
              <div><dt className="label">Observed dataset</dt><dd>{obs?.label ?? "—"}{mapping.observed_key && <span className="text-muted"> · key {mapping.observed_key}</span>}</dd></div>
              <div><dt className="label">Reference population</dt><dd>{ref ? `${ref.label} (${ref.row_count.toLocaleString()} records)` : mapping.manual_population_total != null ? `Manual N = ${mapping.manual_population_total}` : "Unknown"}</dd></div>
              <div><dt className="label">Group column</dt><dd>{claim?.group_column ?? "—"}</dd></div>
            </dl>
            <Link to="/data" className="btn-secondary btn-sm mt-3">Edit mapping</Link>
          </Card>
          <Card title="Suggested next action" id="ci-next">
            {!claim ? <p className="text-ink2">Load or extract a claim.</p>
              : missing.length ? <p className="text-[0.8125rem]">Resolve: <b>{missing[0]}</b>.</p>
              : !confirmed ? <p className="text-[0.8125rem]">Review the scope and threshold, then <b>accept the specification</b>.</p>
              : <div className="grid gap-2"><p className="text-[0.8125rem]">Specification confirmed{inv.analysis ? <> — observed {pct(inv.analysis.verification.observed_value)}, coverage {pct(inv.analysis.missingness.coverage)}.</> : "."}</p><Link to="/verification" className="btn-primary btn-sm">Open Statistical Verification</Link></div>}
            {extraction?.investigation_questions?.length ? (
              <div className="mt-3"><div className="label mb-1">AI-suggested investigation questions</div>
                <ul className="list-disc ml-4 text-[0.8125rem] grid gap-1">{extraction.investigation_questions.slice(0, 5).map((q) => <li key={q}>{q}</li>)}</ul></div>
            ) : null}
          </Card>
        </div>
      </div>

      <div className="mt-4">
        <Card title="Bounded investigation agent" id="ci-agent" subtitle="The agent may only call read-only, allow-listed tools that return aggregates. It cannot run code, modify data or change assumptions."
          actions={<>
            <button className="btn-secondary btn-sm" disabled={!confirmed || busy !== null} onClick={() => runAgent(false)}><Play size={14} />Run deterministic plan</button>
            <button className="btn-primary btn-sm" disabled={!confirmed || !config?.ai.configured || busy !== null} onClick={() => openConsent("agent")}><Bot size={14} />Run AI agent</button>
            {busy === "agent" && <button className="btn-secondary btn-sm" onClick={() => { cancelled.current = true; setBusy(null); }}><Square size={13} />Stop</button>}
          </>}>
          {busy === "agent" && <Spinner label="Investigation running…" />}
          {!inv.agent && busy !== "agent" && <p className="text-ink2">{confirmed ? "Run the agent to see each tool call, its inputs and its result." : "Confirm the claim specification to enable the investigation agent."}</p>}
          {inv.agent && (
            <>
              <div className="flex flex-wrap gap-2 mb-3">
                {inv.agent.live_ai ? <Badge tone="brand">Live AI agent · {inv.agent.model}</Badge> : <Badge tone="warn">Deterministic planner — no AI</Badge>}
                {inv.agent.usage?.total_tokens ? <Badge>{inv.agent.usage.total_tokens} tokens</Badge> : null}
                <button className="btn-ghost btn-sm" onClick={() => runAgent(inv.agent!.live_ai)} disabled={busy !== null}><RotateCcw size={13} />Retry</button>
              </div>
              <div className="overflow-x-auto">
                <table className="tbl">
                  <thead><tr><th>#</th><th>Step</th><th>Tool</th><th>Inputs</th><th>Result</th><th>Status</th></tr></thead>
                  <tbody>{inv.agent.steps.map((s) => (
                    <tr key={s.step}><td className="num text-muted">{s.step}</td><td className="font-medium whitespace-nowrap">{s.name}</td><td className="font-mono text-[0.75rem]">{s.tool}</td>
                      <td className="font-mono text-[0.6875rem] text-ink2 max-w-[180px] break-words">{Object.keys(s.inputs).length ? JSON.stringify(s.inputs) : "—"}</td>
                      <td className="text-[0.8125rem] min-w-[260px]">{s.summary}</td>
                      <td>{s.status === "ok" ? <Badge tone="pos">ok</Badge> : s.status === "error" ? <Badge tone="neg">rejected</Badge> : <Badge tone="warn">{s.status}</Badge>}</td></tr>
                  ))}</tbody>
                </table>
              </div>
              {inv.agent.final && (
                <div className="mt-3 rounded-md border border-line bg-subtle p-3">
                  <div className="label mb-1">{inv.agent.final.source}</div>
                  <p className="text-[0.8125rem]">{inv.agent.final.summary}</p>
                  {inv.agent.final.ungrounded_numbers && inv.agent.final.ungrounded_numbers.length > 0 && <div className="mt-2"><Note tone="warn">Numbers not found in any tool result: {inv.agent.final.ungrounded_numbers.join(", ")}. Treat them as unverified.</Note></div>}
                  {inv.agent.final.recommended_next_steps.length > 0 && <ul className="list-disc ml-4 mt-2 text-[0.8125rem]">{inv.agent.final.recommended_next_steps.map((x) => <li key={x}>{x}</li>)}</ul>}
                </div>
              )}
            </>
          )}
        </Card>
      </div>

      <Modal open={consent !== null} onClose={() => setConsent(null)} title="Send content to an external AI provider?"
        footer={<><button className="btn-secondary" onClick={() => setConsent(null)}>Cancel</button>
          <button className="btn-primary" onClick={() => (consent === "extract" ? runExtract() : runAgent(true))}>I consent — send</button></>}>
        <div className="grid gap-3 text-[0.8125rem]">
          <p>This request is processed by <b>{config?.ai.provider}</b> ({inv.settings.model ?? config?.ai.model}), an external service. It is not local or offline processing.</p>
          {consent === "extract" && disc ? (
            <>
              <div><div className="label">Will be sent</div><ul className="list-disc ml-4">{disc.sent.map((s: string) => <li key={s}>{s}</li>)}</ul>
                <p className="text-muted mt-1">{disc.document_characters.toLocaleString()} document characters · {disc.dataset_schema_columns} column summaries · {disc.rows_sent} data rows</p></div>
              <div><div className="label">Not sent</div><ul className="list-disc ml-4">{disc.not_sent.map((s: string) => <li key={s}>{s}</li>)}</ul></div>
            </>
          ) : (
            <div><div className="label">Will be sent</div><ul className="list-disc ml-4"><li>The confirmed claim specification</li><li>Aggregate tool results (counts, rates, bounds) — no individual rows or identifiers</li></ul></div>
          )}
          <p className="text-muted">AI output is treated as a suggestion and must be reviewed. All numbers are computed by the deterministic engine.</p>
        </div>
      </Modal>
    </div>
  );
}

function Field({ label, children, fe, onFocus }: { label: string; children: ReactNode; fe?: EvidenceReference | null; onFocus?: () => void }) {
  const child = children as any;
  const id: string | undefined = child?.props?.id;
  return (
    <div className="min-w-0" onMouseEnter={onFocus} onFocus={onFocus}>
      <div className="flex items-center justify-between gap-2 mb-1">
        <label className="label" htmlFor={id}>{label}</label>
        {fe && (fe.grounded ? <Badge tone="pos">quoted</Badge> : fe.grounded === false ? <Badge tone="neg">quote not found</Badge> : fe.inferred ? <Badge tone="unk">inferred</Badge> : null)}
      </div>
      {children}
    </div>
  );
}
