import { useEffect, useState } from "react";
import type { Op } from "../lib/types";
import { useInv } from "../state/Investigation";

/** Edits the decision threshold of the confirmed claim (the decision being evaluated, not the extracted text). */
export function ThresholdControl({ compact = false }: { compact?: boolean }) {
  const { claim, updateClaim } = useInv();
  const t = claim?.threshold;
  const [draft, setDraft] = useState(t ? (t.value * 100).toFixed(1) : "80.0");
  useEffect(() => { if (t) setDraft((t.value * 100).toFixed(1)); }, [t?.value]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!claim || claim.claim_type === "mean") return null;
  const set = (v: number, op?: Op) => updateClaim({ threshold: { ...(t ?? { operator: ">=" as Op }), value: Math.min(1, Math.max(0, v)), operator: op ?? t?.operator ?? ">=" } });
  return (
    <div className={`flex flex-wrap items-center gap-2 ${compact ? "" : ""}`}>
      <label htmlFor="thr-op" className="label">Decision threshold</label>
      <select id="thr-op" className="select h-8 w-[76px] pl-2.5 pr-7 text-[0.8125rem]" value={t?.operator ?? ">="} onChange={(e) => set(t?.value ?? 0.8, e.target.value as Op)}>
        {[">=", ">", "<=", "<"].map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
      <label htmlFor="thr-range" className="sr-only">Threshold slider</label>
      <input id="thr-range" type="range" min={0} max={100} step={0.5} value={(t?.value ?? 0.8) * 100} className="w-36 accent-[var(--c-brand)]"
        onChange={(e) => set(Number(e.target.value) / 100)} />
      <label htmlFor="thr-num" className="sr-only">Threshold percent</label>
      <div className="relative">
        <input id="thr-num" className="input h-8 w-[84px] num pr-6" type="number" min={0} max={100} step={0.1} value={draft}
          onChange={(e) => setDraft(e.target.value)} onBlur={() => { const v = Number(draft); if (!Number.isNaN(v)) set(v / 100); }}
          onKeyDown={(e) => { if (e.key === "Enter") { const v = Number(draft); if (!Number.isNaN(v)) set(v / 100); } }} />
        <span className="absolute right-2 top-1/2 -translate-y-1/2 text-muted text-[0.75rem]" aria-hidden>%</span>
      </div>
    </div>
  );
}
