import { RefreshCw, Trash2 } from "lucide-react";
import { useState } from "react";
import { Badge, Card, Modal, Note, PageHeader, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useInv } from "../state/Investigation";

function Toggle({ id, label, desc, checked, onChange }: { id: string; label: string; desc?: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex items-start justify-between gap-4 py-2">
      <div><label htmlFor={id} className="font-medium">{label}</label>{desc && <p className="text-[0.75rem] text-muted">{desc}</p>}</div>
      <button id={id} role="switch" aria-checked={checked} onClick={() => onChange(!checked)}
        className={`relative shrink-0 w-10 h-6 rounded-full transition-colors ${checked ? "bg-brand" : "bg-unk"}`}>
        <span className={`absolute top-0.5 left-0.5 w-5 h-5 rounded-full bg-white transition-transform ${checked ? "translate-x-4" : ""}`} />
      </button>
    </div>
  );
}

export default function Settings() {
  const inv = useInv();
  const { config, settings, setSettings } = inv;
  const [check, setCheck] = useState<Record<string, any> | null>(null);
  const [checking, setChecking] = useState(false);
  const [confirm, setConfirm] = useState<null | "clear" | "reset">(null);
  return (
    <div className="max-w-[1000px] mx-auto">
      <PageHeader title="Settings" subtitle="Provider status, analysis preferences, accessibility and data management." />
      <div className="grid gap-4">
        <Card title="AI provider" id="s-ai" actions={<button className="btn-secondary btn-sm" disabled={checking} onClick={async () => { setChecking(true); try { setCheck(await api.post("/api/ai/check")); } catch (e) { setCheck({ ok: false, message: (e as Error).message }); } finally { setChecking(false); } }}><RefreshCw size={14} />Check connection</button>}>
          {!config ? <Spinner /> : (
            <div className="grid gap-3 text-[0.8125rem]">
              <div className="flex flex-wrap gap-2 items-center">Provider <b>{config.ai.provider}</b> {config.ai.configured ? <Badge tone="pos">credentials configured (server-side)</Badge> : <Badge tone="warn">no credentials</Badge>}</div>
              <div>
                <label htmlFor="model" className="label block mb-1">Model</label>
                <select id="model" className="select max-w-xs" value={settings.model ?? config.ai.model} onChange={(e) => setSettings({ model: e.target.value === config.ai.model ? null : e.target.value })}>
                  {config.ai.allowed_models.map((m) => <option key={m} value={m}>{m}</option>)}
                </select>
              </div>
              <p className="text-muted">Per-session limit: {config.ai.session_limit} AI requests. API keys never leave the server.</p>
              {checking && <Spinner label="Contacting provider…" />}
              {check && (check.ok ? <Note>Connection OK. Models available to this key: {(check.available_models ?? []).join(", ") || "—"}.</Note> : <Note tone="warn">{check.message}</Note>)}
              {!config.ai.configured && <Note tone="warn">To enable live AI, set <span className="kbd">GEMINI_API_KEY</span> in the backend environment and restart the server. All deterministic features work without it.</Note>}
            </div>
          )}
        </Card>
        <Card title="Analysis" id="s-an">
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="dec" className="label block mb-1">Displayed decimal places for percentages</label>
              <select id="dec" className="select" value={settings.decimals} onChange={(e) => setSettings({ decimals: Number(e.target.value) })}>
                {[0, 1, 2, 3].map((d) => <option key={d} value={d}>{d}</option>)}
              </select>
              <p className="text-[0.75rem] text-muted mt-1">Display only. Decisions always use exact rational arithmetic.</p>
            </div>
            <div className="text-[0.8125rem]"><div className="label">Analysis engine</div><div className="num">v{config?.engine_version}</div><div className="text-[0.75rem] text-muted mt-1">Reported-value tolerance: half a unit of the reported precision (e.g. 98% ⇒ ±0.5 pp).</div></div>
          </div>
        </Card>
        <Card title="Appearance & accessibility" id="s-acc">
          <div className="divide-y divide-line">
            <Toggle id="hc" label="High-contrast mode" desc="Stronger borders and text contrast." checked={settings.highContrast} onChange={(v) => setSettings({ highContrast: v })} />
            <Toggle id="rm" label="Reduce motion" desc="Disables mosaic and chart transitions (also follows your OS setting)." checked={settings.reducedMotion} onChange={(v) => setSettings({ reducedMotion: v })} />
            <div className="py-2 flex flex-wrap items-center justify-between gap-3">
              <label htmlFor="ts" className="font-medium">Text size</label>
              <select id="ts" className="select w-40" value={settings.textScale} onChange={(e) => setSettings({ textScale: Number(e.target.value) })}>
                <option value={0.9}>Small (90%)</option><option value={1}>Default</option><option value={1.125}>Large (112%)</option><option value={1.25}>Larger (125%)</option>
              </select>
            </div>
            <div className="py-2 text-[0.8125rem] text-muted">Theme: light. Status is always conveyed with text and patterns, never colour alone.</div>
          </div>
        </Card>
        <Card title="Data management" id="s-data">
          <p className="text-[0.8125rem] mb-3">{config?.retention}</p>
          <div className="flex flex-wrap gap-2">
            <button className="btn-secondary" onClick={() => setConfirm("reset")}>Reset demonstration</button>
            <button className="btn-secondary text-neg" onClick={() => setConfirm("clear")}><Trash2 size={15} />Clear investigation data</button>
          </div>
        </Card>
      </div>
      <Modal open={confirm !== null} onClose={() => setConfirm(null)} title={confirm === "clear" ? "Clear all investigation data?" : "Reset the demonstration?"}
        footer={<><button className="btn-secondary" onClick={() => setConfirm(null)}>Cancel</button>
          <button className="btn-primary" onClick={async () => {
            const c = confirm; setConfirm(null);
            if (c === "clear") { await inv.clearInvestigation(true); inv.toast("All uploaded files and investigation state were deleted"); }
            else { await inv.loadDemo("aldermoor"); inv.toast("Demonstration reset"); }
          }}>{confirm === "clear" ? "Delete everything" : "Reset"}</button></>}>
        <p className="text-[0.8125rem]">{confirm === "clear" ? "Deletes your uploaded datasets and documents from server memory and clears the claim, mapping and assumptions stored in this browser." : "Reloads the Aldermoor demonstration and resets its claim and assumptions. Your uploads are kept."}</p>
      </Modal>
    </div>
  );
}
