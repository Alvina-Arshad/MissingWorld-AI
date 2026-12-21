import { Download, FileCheck2, ShieldAlert, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { AuthBadge, Badge, Card, InfoTip, Note, PageHeader, Spinner, type Authenticity } from "../components/ui";
import { api, ApiError, download } from "../lib/api";
import { useInv } from "../state/Investigation";

type Level = "verified_arithmetic" | "verified_feasibility" | "independently_checked_proof" | "exhaustively_checked" | "reproduced_solver_result" | "verified_signature" | "not_independently_checked" | "failed";
interface CheckRow { check: string; level: Level; detail: string }
interface VerifyOut { status: "verified" | "unverified_parts" | "failed" | "malformed"; exit_code: number; digest?: string; checks: CheckRow[]; error?: string; kind?: string; authenticity?: Authenticity }
interface Cert { kind: string; summary: string; investigation_id: string; created_at: string; engine: { name: string }; integrity: { digest: string; note: string }; limitations: string[]; source_hashes: string[] }
type Source = "multiclaim" | "adversarial" | "decision";

const LEVEL: Record<Level, { label: string; tone: "pos" | "brand" | "neutral" | "neg" | "warn"; hint: string }> = {
  independently_checked_proof: { label: "Proof checked", tone: "pos", hint: "A proof object (Farkas multipliers, or a witness meeting a proven lower bound) was checked with exact arithmetic." },
  exhaustively_checked: { label: "Exhaustive", tone: "pos", hint: "The verifier enumerated every possibility itself." },
  verified_feasibility: { label: "Witness checked", tone: "brand", hint: "A supplied world was checked against every constraint." },
  verified_arithmetic: { label: "Arithmetic", tone: "brand", hint: "Recomputed exactly from the stated inputs." },
  reproduced_solver_result: { label: "Re-solved", tone: "brand", hint: "Re-solved with Z3 by the verifier (--reproduce)." },
  verified_signature: { label: "Signature", tone: "pos", hint: "Ed25519 signature checked against the official MissingWorld key (RFC 8032)." },
  not_independently_checked: { label: "Solver-reported", tone: "warn", hint: "Stated by the engine's solver; the certificate holds no proof the verifier can check." },
  failed: { label: "Failed", tone: "neg", hint: "The check did not pass." },
};
const STATUS = {
  verified: { title: "Every claimed result verified", tone: "pos" as const, exit: "exit code 0" },
  unverified_parts: { title: "Nothing failed; some results are solver-reported only", tone: "warn" as const, exit: "exit code 3" },
  failed: { title: "Verification failed", tone: "neg" as const, exit: "exit code 1" },
  malformed: { title: "Not a readable certificate", tone: "neg" as const, exit: "exit code 2" },
};

function Checks({ out, limit = 8 }: { out: VerifyOut; limit?: number }) {
  const s = STATUS[out.status];
  const [all, setAll] = useState(false);
  // strongest and weakest results first: failures, proofs, exhaustive checks, solver-only claims, then the rest
  const rank: Partial<Record<Level, number>> = { failed: 0, independently_checked_proof: 1, exhaustively_checked: 2, not_independently_checked: 3 };
  const sorted = out.checks.map((c, i) => ({ c, i })).sort((a, b) => (rank[a.c.level] ?? 4) - (rank[b.c.level] ?? 4) || a.i - b.i).map((x) => x.c);
  const shown = all ? sorted : sorted.slice(0, limit);
  return (
    <div>
      <div className={`rounded-md border-l-4 px-3 py-2 ${s.tone === "pos" ? "border-l-pos bg-subtle" : s.tone === "warn" ? "border-l-warn bg-warnbg" : "border-l-neg bg-critbg"}`} role="status">
        <div className="font-semibold text-ink text-[0.9375rem]">{s.title}</div>
        <div className="text-[0.75rem] text-ink2 num">{out.error ?? `${out.checks.length} checks · verifier ${s.exit}`}</div>
        {out.authenticity && <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[0.75rem] text-ink2"><AuthBadge a={out.authenticity} /><span>{out.authenticity.detail}</span></div>}
      </div>
      {out.checks.length > 0 && (
        <ul className="mt-3 divide-y divide-line">
          {shown.map((c, i) => (
            <li key={i} className="py-2 flex gap-3 items-start">
              <span className="w-[112px] shrink-0"><Badge tone={LEVEL[c.level]?.tone ?? "neutral"}>{LEVEL[c.level]?.label ?? c.level}</Badge></span>
              <span className="min-w-0">
                <span className="block text-[0.8125rem] text-ink [overflow-wrap:anywhere]">{c.check}</span>
                <span className="block text-[0.75rem] text-ink2 [overflow-wrap:anywhere]">{c.detail}</span>
              </span>
            </li>
          ))}
        </ul>
      )}
      {out.checks.length > limit && <button className="btn-ghost btn-sm mt-1" onClick={() => setAll((v) => !v)}>{all ? "Show fewer checks" : `Show all ${out.checks.length} checks`}</button>}
    </div>
  );
}

export default function Certificates() {
  const { analysis: a, claim, mapping, assumptions } = useInv();
  const [source, setSource] = useState<Source>("multiclaim");
  const [presets, setPresets] = useState<{ id: string; title: string }[]>([]);
  const [preset, setPreset] = useState("employee-contradiction");
  const [cert, setCert] = useState<(Cert & Record<string, unknown>) | null>(null);
  const [out, setOut] = useState<VerifyOut | null>(null);
  const [tamper, setTamper] = useState<{ change: string; resealed: boolean; out: VerifyOut; cert: unknown } | null>(null);
  const [upload, setUpload] = useState<{ name: string; out: VerifyOut } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const invReady = !!a && !!claim && claim.status === "confirmed" && !!claim.threshold && (a.bounds.kind === "binary_proportion" || a.bounds.kind === "count");

  useEffect(() => { api.get<{ id: string; title: string }[]>("/api/multiclaim/presets").then(setPresets).catch(() => setPresets([])); }, []);

  async function issue() {
    setBusy(true); setErr(null); setTamper(null);
    try {
      let c: Cert & Record<string, unknown>;
      if (source === "multiclaim") {
        const spec = await api.get<Record<string, unknown>>(`/api/multiclaim/presets/${preset}`);
        delete spec.summary;
        c = await api.post("/api/certificates/multiclaim", { spec });
      } else if (source === "adversarial") {
        const r = await api.post<{ problem: unknown }>("/api/adversarial/plan", { analysis: { claim, mapping, assumptions }, objective: "min_changes", reference: "observed_rate" });
        c = await api.post("/api/certificates/adversarial", { problem: r.problem, source_hashes: a?.input_hash ? [a.input_hash] : [] });
      } else {
        const r = await api.post<{ problem: unknown }>("/api/decision/plan", { analysis: { claim, mapping, assumptions }, fixed_false_approve: 5000, fixed_false_reject: 2000, delay_cost: 250 });
        c = await api.post("/api/certificates/decision", { problem: r.problem, source_hashes: a?.input_hash ? [a.input_hash] : [] });
      }
      setCert(c);
      setOut(await api.post<VerifyOut>("/api/certificates/verify", c));
    } catch (e) { setErr((e as ApiError).message); }
    finally { setBusy(false); }
  }

  async function doTamper(reseal: boolean) {
    if (!cert) return;
    setBusy(true); setErr(null);
    try {
      const t = await api.post<{ certificate: unknown; change: string; resealed: boolean }>("/api/certificates/tamper", { certificate: cert, reseal });
      const o = await api.post<VerifyOut>("/api/certificates/verify", t.certificate);
      setTamper({ change: t.change, resealed: t.resealed, out: o, cert: t.certificate });
    } catch (e) { setErr((e as ApiError).message); }
    finally { setBusy(false); }
  }

  async function onFile(f: File | undefined) {
    if (!f) return;
    setErr(null);
    try {
      if (f.size > 600_000) throw new ApiError("too_large", "That file is larger than 600 kB. Run verify_certificate.py locally instead.", 413);
      const j = JSON.parse(await f.text());
      setUpload({ name: f.name, out: await api.post<VerifyOut>("/api/certificates/verify", j) });
    } catch (e) {
      setUpload({ name: f.name, out: { status: "malformed", exit_code: 2, checks: [], error: e instanceof ApiError ? e.message : "The file is not valid JSON." } });
    }
  }

  return (
    <div>
      <PageHeader title="Proof Certificates"
        subtitle="Export a result with the evidence needed to check it. A reviewer runs one standard-library Python script; no MissingWorld server, solver or trust in this app is needed." />

      <div className="grid lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)] gap-4 items-start">
        <div className="space-y-4">
          <Card title="Issue a certificate">
            <fieldset className="space-y-1.5">
              <legend className="sr-only">Result to certify</legend>
              {([["multiclaim", "Multi-claim consistency", "Synthetic report presets: conflicts, repairs and decisions."],
                 ["adversarial", "Minimum counterexample", "For the current investigation's claim."],
                 ["decision", "Decision strategy", "Approve, reject or collect, for the current investigation."]] as const).map(([v, l, h]) => {
                const off = v !== "multiclaim" && !invReady;
                return (
                  <label key={v} className={`flex gap-2 rounded-md border px-2.5 py-2 ${off ? "opacity-60 cursor-not-allowed" : "cursor-pointer"} ${source === v ? "border-brand bg-brand-soft" : "border-line hover:bg-subtle"}`}>
                    <input type="radio" name="certsrc" className="mt-0.5" disabled={off} checked={source === v} onChange={() => setSource(v)} />
                    <span><span className="block text-[0.8125rem] font-medium text-ink">{l}</span><span className="block text-[0.75rem] text-ink2">{off ? "Needs a confirmed binary claim with a threshold." : h}</span></span>
                  </label>
                );
              })}
            </fieldset>
            {source === "multiclaim" && (
              <select className="select mt-3" aria-label="Preset" value={preset} onChange={(e) => setPreset(e.target.value)}>
                {presets.map((p) => <option key={p.id} value={p.id}>{p.title.replace(/\s*\(.*\)$/, "")}</option>)}
              </select>
            )}
            <button className="btn-primary w-full mt-3" onClick={issue} disabled={busy}><FileCheck2 size={16} />Issue and verify</button>
          </Card>

          <Card title="Check a certificate file" subtitle="Runs the same verifier on the server. Nothing is stored.">
            <input ref={fileRef} type="file" accept="application/json,.json" className="sr-only" aria-label="Certificate file" onChange={(e) => { onFile(e.target.files?.[0]); e.target.value = ""; }} />
            <button className="btn-secondary w-full" onClick={() => fileRef.current?.click()}><Upload size={16} />Choose certificate.json</button>
            {upload && <div className="mt-3"><div className="label mb-1 truncate" title={upload.name}>{upload.name}</div><Checks out={upload.out} /></div>}
          </Card>

          <Card title="What the levels mean">
            <ul className="space-y-1.5">
              {(Object.keys(LEVEL) as Level[]).filter((l) => l !== "failed").map((l) => (
                <li key={l} className="flex gap-2 items-start text-[0.75rem]"><span className="w-[112px] shrink-0"><Badge tone={LEVEL[l].tone}>{LEVEL[l].label}</Badge></span><span className="text-ink2">{LEVEL[l].hint}</span></li>
              ))}
            </ul>
            <p className="text-[0.75rem] text-ink2 mt-2">A feasible witness alone does not establish optimality or unsatisfiability, so those claims need a proof object, an exhaustive check or are marked solver-reported.</p>
          </Card>
        </div>

        <div className="space-y-4 min-w-0">
          {err && <Note tone="crit">{err}</Note>}
          {busy && !out && <Spinner label="Issuing certificate" />}
          {!cert && !busy && (
            <Card title="How it works">
              <ol className="list-decimal pl-5 space-y-1 text-[0.8125rem] text-ink">
                <li>The engine solves the problem and writes the canonical problem, the claimed result and proof objects into <code>certificate.json</code>.</li>
                <li>A SHA-256 digest of the canonical JSON is added. It shows whether the content changed; it is not a signature.</li>
                <li><code>verify_certificate.py</code> re-derives every constraint from the problem with its own code and checks each claim with exact fractions.</li>
              </ol>
              <p className="text-[0.75rem] text-ink2 mt-2">Choose a result on the left and press <b>Issue and verify</b>.</p>
            </Card>
          )}
          {cert && out && (
            <>
              <Card title={cert.summary} subtitle={`${cert.kind} certificate · ${cert.engine.name} · ${new Date(cert.created_at).toLocaleString()}`}
                actions={<div className="flex flex-wrap gap-1.5">
                  <button className="btn-primary btn-sm" onClick={async () => { try { download(`missingworld-certificate-${cert.kind}.zip`, await api.blob("/api/certificates/package", cert)); } catch (e) { setErr((e as ApiError).message); } }}><Download size={14} />Package (.zip)</button>
                  <button className="btn-secondary btn-sm" onClick={() => download(`certificate-${cert.kind}.json`, JSON.stringify(cert, null, 2), "application/json")}>certificate.json</button>
                </div>}>
                <div className="mb-3">
                  <div className="label flex items-center gap-1">SHA-256 digest <InfoTip>{cert.integrity.note}</InfoTip></div>
                  <code className="block text-[0.75rem] num text-ink2 [overflow-wrap:anywhere]">{cert.integrity.digest}</code>
                </div>
                <Checks out={out} />
                <div className="mt-3 rounded-md bg-subtle px-3 py-2">
                  <div className="label">Run it yourself</div>
                  <code className="block text-[0.75rem] text-ink [overflow-wrap:anywhere]">python verify_certificate.py certificate.json</code>
                </div>
              </Card>

              <Card title="Tamper test" subtitle="Change one claimed number in a copy and verify the copy. The original is untouched.">
                <div className="flex flex-wrap gap-2">
                  <button className="btn-secondary btn-sm" onClick={() => doTamper(false)} disabled={busy}><ShieldAlert size={14} />Alter, keep old digest</button>
                  <button className="btn-secondary btn-sm" onClick={() => doTamper(true)} disabled={busy}><ShieldAlert size={14} />Alter and recompute digest</button>
                </div>
                {tamper && (
                  <div className="mt-3">
                    <p className="text-[0.8125rem] text-ink mb-2">Changed: <b>{tamper.change}</b>{tamper.resealed ? ", then recomputed the digest as a forger could." : ", digest left unchanged."}</p>
                    <Checks out={{ ...tamper.out, checks: tamper.out.checks.filter((c) => c.level === "failed").concat(tamper.out.checks.filter((c) => c.level !== "failed").slice(0, 2)) }} />
                    {tamper.resealed && <p className="text-[0.75rem] text-ink2 mt-2">The digest now matches, so integrity alone would accept it. The mathematical checks are what reject it.</p>}
                  </div>
                )}
              </Card>

              <Card title="Limitations stated in the certificate">
                <ul className="list-disc pl-5 space-y-1 text-[0.8125rem] text-ink2">{cert.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
                {cert.source_hashes.length > 0 && <p className="text-[0.75rem] text-muted mt-2 [overflow-wrap:anywhere]">Source hashes: {cert.source_hashes.join(", ")}. Raw records are not included.</p>}
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
