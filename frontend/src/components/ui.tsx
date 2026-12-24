import { AlertTriangle, CheckCircle2, CircleHelp, Info, Loader2, RotateCcw, ShieldAlert, X, XCircle } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { useInv } from "../state/Investigation";
import { VERDICTS } from "../lib/types";

export function Card({ title, subtitle, actions, children, className = "", pad = true, id }: {
  title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; pad?: boolean; id?: string;
}) {
  return (
    <section className={`card min-w-0 ${className}`} aria-labelledby={title && id ? `${id}-t` : undefined}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-2 px-4 md:px-5 pt-4 pb-3 border-b border-line">
          <div className="min-w-0">
            {title && <h2 id={id ? `${id}-t` : undefined} className="h-sec">{title}</h2>}
            {subtitle && <p className="text-[0.8125rem] text-ink2 mt-0.5">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={pad ? "card-pad" : ""}>{children}</div>
    </section>
  );
}

type Tone = "neutral" | "brand" | "pos" | "neg" | "warn" | "unk" | "hyp";
const toneCls: Record<Tone, string> = {
  neutral: "bg-subtle text-ink2 border-line",
  brand: "bg-brand-soft text-brand border-[#C9D9E8]",
  pos: "bg-[#E7F2EE] text-pos border-[#C3DDD3]",
  neg: "bg-critbg text-neg border-[#F1CACA]",
  warn: "bg-warnbg text-warn border-[#F1D9B5]",
  unk: "bg-subtle text-muted border-line",
  hyp: "bg-[#F4F1FA] text-[#4B3F72] border-[#DCD3EE]",
};
export function Badge({ tone = "neutral", children, icon }: { tone?: Tone; children: ReactNode; icon?: ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[0.6875rem] font-medium border whitespace-nowrap ${toneCls[tone]}`}>
      {icon}{children}
    </span>
  );
}

const provMap: Record<string, [Tone, string]> = {
  ai_extracted: ["brand", "AI-extracted"],
  user_confirmed: ["pos", "User-confirmed"],
  manual: ["neutral", "Manual"],
  reference_fixture: ["warn", "Saved reference extraction (not AI)"],
  deterministic: ["pos", "Deterministically verified"],
  hypothetical: ["hyp", "Hypothetical"],
  unknown: ["unk", "Unknown"],
  unsupported: ["neg", "Unsupported"],
};
export function ProvBadge({ kind }: { kind: string }) {
  const [t, l] = provMap[kind] ?? ["neutral", kind];
  return <Badge tone={t}>{l}</Badge>;
}

export function Stat({ label, value, sub, tone, big = false }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "pos" | "neg" | "warn" | "brand"; big?: boolean }) {
  const color = tone === "pos" ? "text-pos" : tone === "neg" ? "text-neg" : tone === "warn" ? "text-warn" : tone === "brand" ? "text-brand" : "text-ink";
  return (
    <div className="min-w-0">
      <div className="label">{label}</div>
      <div className={`num font-semibold ${big ? "text-[1.875rem] leading-tight" : "text-[1.25rem]"} ${color}`}>{value}</div>
      {sub && <div className="text-[0.75rem] text-muted mt-0.5">{sub}</div>}
    </div>
  );
}

export function verdictTone(v: string | undefined): Tone {
  if (v === VERDICTS.supported) return "pos";
  if (v === VERDICTS.contradicted) return "neg";
  if (v === VERDICTS.not_established) return "warn";
  return "neutral";
}

export function VerdictBanner({ verdict, reason, compact = false }: { verdict?: string; reason?: string; compact?: boolean }) {
  const tone = verdictTone(verdict);
  const Icon = tone === "pos" ? CheckCircle2 : tone === "neg" ? XCircle : tone === "warn" ? AlertTriangle : CircleHelp;
  const cls = tone === "pos" ? "bg-[#E7F2EE] border-[#C3DDD3] text-pos" : tone === "neg" ? "bg-critbg border-[#F1CACA] text-neg"
    : tone === "warn" ? "bg-warnbg border-[#F1D9B5] text-warn" : "bg-subtle border-line text-ink2";
  return (
    <div role="status" className={`rounded-card border ${cls} ${compact ? "px-3 py-2" : "px-4 py-3"} flex gap-3 items-start`}>
      <Icon className="shrink-0 mt-0.5" size={compact ? 16 : 20} aria-hidden />
      <div className="min-w-0">
        <div className="text-[0.6875rem] uppercase tracking-wide font-semibold">Decision verdict</div>
        <div className={`font-semibold ${compact ? "text-[0.875rem]" : "text-[1.0625rem]"}`}>{verdict ?? "No verdict yet"}</div>
        {reason && <p className="text-[0.8125rem] text-ink2 mt-0.5">{reason}</p>}
      </div>
    </div>
  );
}

export function Note({ tone = "info", children }: { tone?: "info" | "warn" | "crit"; children: ReactNode }) {
  const cls = tone === "warn" ? "bg-warnbg border-[#F1D9B5] text-warn" : tone === "crit" ? "bg-critbg border-[#F1CACA] text-neg" : "bg-brand-soft border-[#C9D9E8] text-brand";
  const Icon = tone === "crit" ? ShieldAlert : tone === "warn" ? AlertTriangle : Info;
  return (
    <div className={`rounded-md border px-3 py-2 text-[0.8125rem] flex gap-2 items-start ${cls}`}>
      <Icon size={15} className="shrink-0 mt-0.5" aria-hidden /><div className="min-w-0 text-ink">{children}</div>
    </div>
  );
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-10 px-4">
      <div className="h-sec">{title}</div>
      {children && <p className="text-ink2 mt-1 max-w-md">{children}</p>}
      {action && <div className="mt-4 flex gap-2 flex-wrap justify-center">{action}</div>}
    </div>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return <span className="inline-flex items-center gap-2 text-ink2" role="status"><Loader2 size={15} className="animate-spin" aria-hidden />{label}</span>;
}

/** What each dataset-analysis page does and needs: used for its empty state. */
const TOOL_HELP: Record<string, { does: string; needs: string }> = {
  "/population": { does: "Shows which members of the reference population are missing from the observed data, and how they differ from those who answered.", needs: "a reference population and the observed responses, linked by a shared ID" },
  "/reality": { does: "Builds the most optimistic and most pessimistic outcomes that are both consistent with exactly the same observed evidence.", needs: "a confirmed claim with known population size and observed outcomes" },
  "/adversarial": { does: "Searches for the strongest alternative explanation of the missing outcomes that still satisfies every hard constraint.", needs: "a confirmed claim and its observed data" },
  "/tipping": { does: "Finds how many unknown outcomes would have to go each way before the reported conclusion flips.", needs: "a confirmed claim with a decision threshold" },
  "/sensitivity": { does: "Varies each assumption about the missing data and shows which ones the conclusion actually depends on.", needs: "a confirmed claim and its assumptions" },
  "/robustness": { does: "Checks whether the decision survives across every feasible world, not just the reported one.", needs: "a confirmed claim with a decision threshold" },
  "/decision": { does: "Compares actions under uncertainty using the costs and losses you specify, across all feasible outcomes.", needs: "a confirmed claim with a decision threshold" },
  "/optimizer": { does: "Ranks which additional evidence would narrow the uncertainty most for the least collection effort.", needs: "a confirmed claim and its observed data" },
  "/repair": { does: "Proposes the smallest changes to the evidence that would make a contradictory report consistent, kept separate from the original.", needs: "a confirmed claim and its observed data" },
  "/verification": { does: "Recomputes the reported statistic from the raw rows and reports exact bounds for the full population.", needs: "a confirmed claim mapped to an observed dataset" },
  "/reports": { does: "Produces an integrity report of the confirmed claim with every number traced to its source.", needs: "a confirmed claim and a completed analysis" },
  "/graph": { does: "Draws how each conclusion depends on claims, data and assumptions.", needs: "a confirmed claim and a completed analysis" },
};

/** Shown on dataset-analysis pages when there is no analysis yet: compact, page-specific, only valid actions. */
export function NeedsAnalysis() {
  const { claim, analysisError, analyzing, loadDemo, toast, autoInv, demoId, switching } = useInv();
  const loc = useLocation();
  const help = TOOL_HELP[Object.keys(TOOL_HELP).find((k) => loc.pathname.startsWith(k)) ?? ""];
  const [busy, setBusy] = useState(false);
  const demo = (id: string) => { setBusy(true); loadDemo(id).then(() => toast("Aldermoor demo investigation loaded (synthetic data)")).catch((e) => toast(e.message, "error")).finally(() => setBusy(false)); };
  if (analyzing || switching) return <Card><div className="py-8 flex justify-center"><Spinner label="Running deterministic analysis…" /></div></Card>;
  const intro = help && <p className="text-ink2 text-[0.875rem]">{help.does} <span className="text-ink">It needs {help.needs}.</span></p>;
  if (analysisError) return (
    <Card><div className="space-y-3" data-testid="needs-analysis">
      <div className="font-semibold text-ink">The analysis could not run</div>
      <p className="text-[0.875rem] text-neg">{analysisError}</p>
      <p className="text-[0.8125rem] text-ink2">If the server restarted, uploaded files and session data are cleared. Reload the investigation, or upload your data again.</p>
      <div className="flex flex-wrap gap-2">
        {demoId && <button className="btn-primary" disabled={busy} onClick={() => demo(demoId)}>{busy ? <Loader2 size={15} className="animate-spin" /> : <RotateCcw size={15} />}Reload this investigation</button>}
        <Link to="/data" className="btn-secondary">Open Data Workspace</Link>
      </div>
    </div></Card>);
  return (
    <Card>
      <div className="space-y-3 max-w-[720px]" data-testid="needs-analysis">
        {intro}
        {claim ? (<>
          <div className="font-semibold text-ink">Confirm the claim specification first</div>
          <p className="text-[0.8125rem] text-ink2">Analysis only runs after you confirm the claim, its population scope and the data mapping.</p>
          <div><Link to="/investigator" className="btn-primary">Review claim</Link></div>
        </>) : (<>
          <div className="font-semibold text-ink">No dataset investigation loaded</div>
          <p className="text-[0.8125rem] text-ink2">This page works on one claim checked against row-level data. Load the synthetic Aldermoor demo, or link your own report and data.</p>
          <div className="flex flex-wrap gap-2">
            <button className="btn-primary" disabled={busy} onClick={() => demo("aldermoor")}>{busy && <Loader2 size={15} className="animate-spin" />}Load demo investigation</button>
            <Link to="/data" className="btn-secondary">Import my own evidence</Link>
          </div>
          {autoInv && <p className="text-[0.75rem] text-muted border-t border-line pt-2">
            Your autonomous investigation, <Link to="/investigate" className="text-brand hover:underline">{autoInv.title}</Link>, is analysed by the multi-claim engine: its worlds, decision and certificates are in its own report, not on this page.</p>}
        </>)}
      </div>
    </Card>
  );
}

export function Modal({ open, onClose, title, children, footer, wide = false }: {
  open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode; wide?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const id = useId();
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    const el = ref.current;
    const focusables = () => Array.from(el?.querySelectorAll<HTMLElement>("button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])") ?? []).filter((x) => !x.hasAttribute("disabled"));
    focusables()[0]?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "Tab") {
        const f = focusables(); if (!f.length) return;
        const first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); prev?.focus(); };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[rgba(15,23,42,0.45)]" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} role="dialog" aria-modal="true" aria-labelledby={id} className={`card w-full ${wide ? "max-w-3xl" : "max-w-lg"} max-h-[90vh] flex flex-col shadow-lg`}>
        <div className="flex items-center justify-between px-5 py-3 border-b border-line">
          <h2 id={id} className="h-sec">{title}</h2>
          <button className="btn-ghost btn-sm" onClick={onClose} aria-label="Close dialog"><X size={16} /></button>
        </div>
        <div className="px-5 py-4 overflow-auto">{children}</div>
        {footer && <div className="px-5 py-3 border-t border-line flex justify-end gap-2 flex-wrap">{footer}</div>}
      </div>
    </div>
  );
}

export function Toaster() {
  const { toasts, dismiss } = useInv();
  return (
    <div className="fixed bottom-4 left-1/2 -translate-x-1/2 z-[60] flex flex-col gap-2 w-[min(92vw,420px)]" aria-live="polite" role="region" aria-label="Notifications">
      {toasts.map((t) => (
        <div key={t.id} className={`card px-3 py-2 shadow-md flex items-start gap-2 text-[0.8125rem] ${t.kind === "error" ? "border-[#F1CACA]" : ""}`}>
          {t.kind === "error" ? <XCircle size={16} className="text-neg mt-0.5 shrink-0" aria-hidden /> : <CheckCircle2 size={16} className="text-pos mt-0.5 shrink-0" aria-hidden />}
          <span className="flex-1 min-w-0">{t.text}</span>
          <button className="text-muted hover:text-ink" onClick={() => dismiss(t.id)} aria-label="Dismiss notification"><X size={14} /></button>
        </div>
      ))}
    </div>
  );
}

export function InfoTip({ children, label = "More information" }: { children: ReactNode; label?: string }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <span className="relative inline-flex align-middle">
      <button type="button" className="text-muted hover:text-ink p-[5px] -m-[3px]" aria-label={label} aria-expanded={open} aria-controls={id}
        onClick={() => setOpen((o) => !o)} onBlur={() => setOpen(false)}>
        <CircleHelp size={14} aria-hidden />
      </button>
      {open && (
        <span id={id} role="tooltip" className="absolute left-1/2 -translate-x-1/2 top-full mt-1 z-40 w-64 card px-3 py-2 text-[0.75rem] text-ink2 shadow-md font-normal normal-case tracking-normal">
          {children}
        </span>
      )}
    </span>
  );
}

export type SwatchKind = "obs-pos" | "obs-neg" | "unknown" | "hyp-pos" | "hyp-neg";
export const SWATCH: Record<SwatchKind, { fill: string; label: string; pattern?: string }> = {
  "obs-pos": { fill: "var(--c-pos)", label: "Observed positive" },
  "obs-neg": { fill: "var(--c-neg)", label: "Observed negative" },
  unknown: { fill: "var(--c-unk)", label: "Unknown outcome", pattern: "dots" },
  "hyp-pos": { fill: "var(--c-hpos)", label: "Hypothetical positive", pattern: "stripes" },
  "hyp-neg": { fill: "var(--c-hneg)", label: "Hypothetical negative", pattern: "stripes" },
};

export function Swatch({ kind }: { kind: SwatchKind }) {
  const s = SWATCH[kind];
  return (
    <svg width="12" height="12" aria-hidden className="shrink-0">
      <rect width="12" height="12" rx="2" fill={s.fill} />
      {s.pattern === "stripes" && <path d="M-1 4 L4 -1 M-1 10 L10 -1 M5 13 L13 5" stroke="#FFFFFF" strokeWidth="1.4" opacity="0.85" />}
      {s.pattern === "dots" && <circle cx="6" cy="6" r="1.6" fill="#FFFFFF" />}
      {kind === "obs-neg" && <path d="M3 6 H9" stroke="#FFFFFF" strokeWidth="1.6" />}
    </svg>
  );
}

export function Legend({ kinds, counts }: { kinds: SwatchKind[]; counts?: Partial<Record<SwatchKind, number>> }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1.5 text-[0.75rem] text-ink2" aria-label="Legend">
      {kinds.map((k) => (
        <li key={k} className="inline-flex items-center gap-1.5">
          <Swatch kind={k} />{SWATCH[k].label}{counts?.[k] !== undefined && <span className="num font-semibold text-ink">{counts[k]!.toLocaleString()}</span>}
        </li>
      ))}
    </ul>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 mb-5">
      <div className="min-w-0">
        <h1 className="h-page">{title}</h1>
        {subtitle && <p className="text-ink2 mt-1 max-w-3xl">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Check({ ok, children }: { ok: boolean; children: ReactNode }) {
  return (
    <li className="flex items-center gap-2 text-[0.8125rem]">
      {ok ? <CheckCircle2 size={15} className="text-pos shrink-0" aria-hidden /> : <XCircle size={15} className="text-neg shrink-0" aria-hidden />}
      <span>{children}</span><span className="sr-only">{ok ? "passed" : "failed"}</span>
    </li>
  );
}

export interface Authenticity { status: "official" | "signed_unknown_key" | "unsigned" | "invalid_signature"; key_id?: string; detail?: string }
const AUTH: Record<Authenticity["status"], { tone: Tone; label: string }> = {
  official: { tone: "pos", label: "Signed by MissingWorld" },
  signed_unknown_key: { tone: "warn", label: "Signed by an unlisted key" },
  unsigned: { tone: "neutral", label: "Unsigned" },
  invalid_signature: { tone: "neg", label: "Signature invalid" },
};
/** Ed25519 authenticity result from the certificate verifier. */
export function AuthBadge({ a }: { a?: Authenticity | null }) {
  if (!a) return null;
  const s = AUTH[a.status] ?? AUTH.unsigned;
  return <span title={a.detail}><Badge tone={s.tone}>{s.label}{a.key_id ? <span className="num ml-1">{a.key_id.slice(0, 8)}</span> : null}</Badge></span>;
}
