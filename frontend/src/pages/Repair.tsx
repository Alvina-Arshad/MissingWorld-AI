import { ArrowRight, Bot, Check, Copy, Download, XCircle } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Badge, Card, Modal, NeedsAnalysis, Note, PageHeader, Spinner } from "../components/ui";
import { api, ApiError, download } from "../lib/api";
import type { RepairResult, RewordResult } from "../lib/types";
import { useInv } from "../state/Investigation";

const SEV: Record<string, "neg" | "warn" | "neutral"> = { critical: "neg", major: "warn", minor: "neutral" };

/** Highlights every number in the statement; hovering shows the engine output it came from.
 *  Screen readers hear the statement as plain prose; each number's source is in the provenance table below. */
function Verified({ text, numbers }: { text: string; numbers: RepairResult["validation"]["numbers"] }) {
  const out: ReactNode[] = [];
  const re = /(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(\s?%)?/g;
  let pos = 0, i = 0, m: RegExpExecArray | null;
  while ((m = re.exec(text))) {
    out.push(text.slice(pos, m.index));
    const raw = m[0];
    const chk = numbers.find((n) => n.text.replace(/\s/g, "") === raw.replace(/\s/g, ""));
    out.push(
      <mark key={i++} className={`rounded px-0.5 num ${chk?.ok ? "bg-[#E7F2EE] text-pos" : "bg-critbg text-neg"}`} title={chk?.ok ? `From: ${chk.source}` : "Not an engine value"}>
        {raw}{!chk?.ok && <span className="sr-only"> (not an engine value)</span>}
      </mark>);
    pos = m.index + raw.length;
  }
  out.push(text.slice(pos));
  return <>{out}</>;
}

export default function Repair() {
  const inv = useInv();
  const { analysis: a, claim, mapping, assumptions, config } = inv;
  const [rep, setRep] = useState<RepairResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [consent, setConsent] = useState(false);
  const [rw, setRw] = useState<RewordResult | null>(null);
  const [rwBusy, setRwBusy] = useState(false);

  useEffect(() => {
    if (!a || !claim || claim.status !== "confirmed") return;
    let live = true;
    setBusy(true); setRw(null);
    api.post<RepairResult>("/api/repair", { claim, mapping, assumptions })
      .then((r) => { if (live) { setRep(r); setErr(null); } })
      .catch((e: ApiError) => { if (live) setErr(e.message); })
      .finally(() => { if (live) setBusy(false); });
    return () => { live = false; };
  }, [a?.input_hash]); // eslint-disable-line react-hooks/exhaustive-deps

  const md = useMemo(() => rep ? [
    "# Evidence repair", "", "## Original claim", "", `> ${rep.original_claim}`, "", "## Problems", "",
    ...rep.problems.map((p) => `- **${p.title}** (${p.severity}): ${p.detail}`), "", "## Evidence-qualified statement", "", rep.corrected_statement, "",
    "## Verified findings", "", ...rep.findings.map((f) => `- ${f.text} _(${f.source})_`), "", "## Remaining uncertainty", "", rep.remaining_uncertainty, "",
    "## Additional evidence required", "", ...rep.additional_evidence.map((x) => `- ${x}`), "", "## Number provenance", "",
    ...rep.validation.numbers.map((n) => `- ${n.text}: ${n.ok ? n.source : "NOT VERIFIED"}`), "",
    `_MissingWorld ${rep.engine_version} · input ${rep.input_hash.slice(0, 16)} · statement fingerprint ${rep.statement_fingerprint.slice(0, 16)}_`,
  ].join("\n") : "", [rep]);

  if (!a || !claim) return (<div className="max-w-[1320px] mx-auto"><PageHeader title="Evidence Repair Studio" /><NeedsAnalysis /></div>);

  const reword = async () => {
    setConsent(false); setRwBusy(true); setErr(null);
    try { setRw(await api.post<RewordResult>("/api/repair/ai-wording", { analysis: { claim, mapping, assumptions }, consent: true, model: inv.settings.model })); }
    catch (e) { setErr((e as Error).message); } finally { setRwBusy(false); }
  };

  return (
    <div className="max-w-[1320px] mx-auto">
      <PageHeader title="Evidence Repair Studio"
        subtitle="Turn an unsupported conclusion into a statement the evidence supports. Every number comes from the deterministic engine and is checked again; the AI may only reword, never add a statistic."
        actions={rep && <>
          <button className="btn-secondary" onClick={() => { navigator.clipboard?.writeText(rep.corrected_statement); inv.toast("Statement copied"); }}><Copy size={15} />Copy statement</button>
          <button className="btn-secondary" onClick={() => download("missingworld_evidence_repair.md", md, "text/markdown")}><Download size={15} />Download</button>
        </>} />
      {err && <div className="mb-4"><Note tone="crit">{err}</Note></div>}
      {busy && !rep && <Card><div className="py-8 flex justify-center"><Spinner label="Re-deriving the statement from engine outputs…" /></div></Card>}
      {rep && (
        <div className="grid gap-4">
          <section className="card overflow-hidden" aria-labelledby="rs-cmp">
            <h2 id="rs-cmp" className="sr-only">Original claim and evidence-qualified statement</h2>
            <div className="grid lg:grid-cols-[minmax(0,1fr)_40px_minmax(0,1.2fr)]">
              <div className="p-4 md:p-5 bg-[#FEF8F8] border-b lg:border-b-0 border-line">
                <div className="flex items-center gap-2 mb-2"><XCircle size={16} className="text-neg" aria-hidden /><span className="label text-neg">Original claim</span></div>
                <blockquote className="text-[1.0625rem] leading-relaxed text-ink">“{rep.original_claim}”</blockquote>
                <ul className="mt-3 grid gap-1.5">
                  {rep.problems.map((p) => (
                    <li key={p.id} className="flex items-start gap-2 text-[0.8125rem]"><span className="w-14 shrink-0"><Badge tone={SEV[p.severity]}>{p.severity}</Badge></span><span><b className="font-medium">{p.title}.</b> <span className="text-ink2">{p.detail}</span></span></li>
                  ))}
                  {rep.problems.length === 0 && <li className="text-[0.8125rem] text-ink2">No problem detected: the claim matches what the evidence supports.</li>}
                </ul>
              </div>
              <div className="hidden lg:flex items-center justify-center border-x border-line bg-subtle" aria-hidden><ArrowRight size={18} className="text-muted" /></div>
              <div className="p-4 md:p-5">
                <div className="flex flex-wrap items-center gap-2 mb-2">
                  <Check size={16} className="text-pos" aria-hidden /><span className="label text-pos">Evidence-qualified statement</span>
                  {rep.validation.all_numbers_grounded ? <Badge tone="pos">{rep.validation.numbers.length} of {rep.validation.numbers.length} numbers engine-verified</Badge>
                    : <Badge tone="neg">unverified numbers: {rep.validation.ungrounded.join(", ")}</Badge>}
                </div>
                <p className="text-[1.0625rem] leading-relaxed text-ink"><Verified text={rep.corrected_statement} numbers={rep.validation.numbers} /></p>
                <p className="text-[0.75rem] text-muted mt-2">Hover a highlighted number to see the engine output it comes from. {rep.method}</p>
                <div className="mt-3 flex flex-wrap gap-2 items-center">
                  <button className="btn-secondary btn-sm" disabled={!config?.ai.configured || rwBusy} onClick={() => setConsent(true)}><Bot size={14} />Reword for a general audience (AI)</button>
                  {rwBusy && <Spinner label="Rewording…" />}
                </div>
                {rw && (
                  <div className={`mt-3 rounded-md border p-3 ${rw.accepted ? "border-[#C3DDD3]" : "border-[#F1CACA] bg-[#FEF8F8]"}`}>
                    <div className="flex flex-wrap gap-1.5 mb-1">
                      <Badge tone="brand">Live AI · {rw.model}</Badge>
                      {rw.accepted ? <Badge tone="pos">accepted: every number is an engine value</Badge> : <Badge tone="neg">rejected</Badge>}
                    </div>
                    <p className="text-[0.875rem]"><Verified text={rw.statement} numbers={rw.validation.numbers} /></p>
                    {!rw.accepted && <p className="text-[0.75rem] text-neg mt-1">{rw.reason} The engine's statement above stays the reference.</p>}
                  </div>
                )}
              </div>
            </div>
          </section>

          <div className="grid gap-4 xl:grid-cols-3">
            <Card title="Verified findings" id="rs-find">
              <ul className="grid gap-2 text-[0.8125rem]">
                {rep.findings.map((f, i) => <li key={i}><div>{f.text}</div><div className="text-[0.6875rem] text-muted">{f.source}</div></li>)}
              </ul>
            </Card>
            <Card title="Remaining uncertainty" id="rs-unc">
              <p className="text-[0.8125rem]">{rep.remaining_uncertainty}</p>
              <div className="label mt-3 mb-1">Supporting evidence</div>
              <dl className="grid gap-1 text-[0.75rem]">{rep.supporting_evidence.map((s) => <div key={s.label}><dt className="inline font-medium">{s.label}: </dt><dd className="inline text-ink2 break-words">{s.detail}</dd></div>)}</dl>
            </Card>
            <Card title="Evidence that would settle it" id="rs-add">
              <ul className="list-disc ml-4 grid gap-1.5 text-[0.8125rem]">{rep.additional_evidence.map((x) => <li key={x}>{x}</li>)}</ul>
              <p className="text-[0.75rem] text-muted mt-2">Collection counts come from the exact optimizer. Collecting them makes a decision possible, not certain.</p>
            </Card>
          </div>

          <Card title="Number provenance" id="rs-prov" subtitle="Every number in the statement, re-extracted from the text and matched to an engine output.">
            <table className="tbl">
              <thead><tr><th>Number</th><th>Engine output</th><th>Check</th></tr></thead>
              <tbody>{rep.validation.numbers.map((n, i) => (
                <tr key={i}><td className="num font-medium">{n.text}</td><td className="text-ink2">{n.source ?? "—"}</td><td>{n.ok ? <Badge tone="pos">verified</Badge> : <Badge tone="neg">not an engine value</Badge>}</td></tr>
              ))}</tbody>
            </table>
          </Card>
        </div>
      )}

      <Modal open={consent} onClose={() => setConsent(false)} title="Send the statement to an external AI provider?"
        footer={<><button className="btn-secondary" onClick={() => setConsent(false)}>Cancel</button><button className="btn-primary" onClick={reword}>I consent — send</button></>}>
        <div className="grid gap-2 text-[0.8125rem]">
          <p>Only the evidence-qualified statement shown on this page is sent to <b>{config?.ai.provider}</b> ({inv.settings.model ?? config?.ai.model}). No rows, identifiers or documents are sent.</p>
          <p className="text-muted">The rewording is accepted only if it keeps every engine number and adds none.</p>
        </div>
      </Modal>
    </div>
  );
}
