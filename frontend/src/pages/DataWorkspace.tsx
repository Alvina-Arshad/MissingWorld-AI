import { Eye, FileText, Pencil, Trash2, Upload } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Badge, Card, Empty, Modal, Note, PageHeader, Spinner } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { int, pct } from "../lib/format";
import type { Claim, Dataset, DocumentT } from "../lib/types";
import { useInv } from "../state/Investigation";

const TAB = ["csv", "tsv", "xlsx", "json"];
const DOC = ["txt", "md", "pdf"];

function manualClaim(): Claim {
  return { id: `manual-${Date.now().toString(36)}`, text: "Manually specified claim", claim_type: "proportion", scope: "reference_population",
    target_population: null, outcome_label: null, outcome: { column: null, positive_values: [], negative_values: [] }, reported_value: null,
    reported_decimals: 0, filters: [], comparison_groups: [], threshold: { value: 0.8, operator: ">=" }, generalizes_to_population: true,
    causal_language: false, uncertainty_flags: [], field_evidence: {}, provenance: "manual", status: "proposed" };
}

export default function DataWorkspace() {
  const inv = useInv();
  const nav = useNavigate();
  const { datasets, documents, mapping, claim } = inv;
  const [role, setRole] = useState<"observed" | "reference">("observed");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(mapping.observed_dataset_id ?? null);
  const [preview, setPreview] = useState<{ rows: Record<string, string>[]; offset: number; indices: number[] } | null>(null);
  const [rename, setRename] = useState<Dataset | null>(null);
  const [newLabel, setNewLabel] = useState("");
  const [confirmDel, setConfirmDel] = useState<{ kind: "ds" | "doc"; id: string; label: string } | null>(null);
  const [paste, setPaste] = useState(false);
  const [pasteText, setPasteText] = useState("");
  const [coverage, setCoverage] = useState<Record<string, any> | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const sel = datasets.find((d) => d.id === selected) ?? null;
  const obs = datasets.find((d) => d.id === mapping.observed_dataset_id) ?? null;
  const ref = datasets.find((d) => d.id === mapping.reference_dataset_id) ?? null;

  useEffect(() => { if (!selected && datasets.length) setSelected(mapping.observed_dataset_id ?? datasets[0].id); }, [datasets, selected, mapping.observed_dataset_id]);
  useEffect(() => {
    if (!sel) { setPreview(null); return; }
    api.get<{ rows: Record<string, string>[]; offset: number; row_indices: number[] }>(`/api/datasets/${sel.id}?offset=0&limit=25`)
      .then((r) => setPreview({ rows: r.rows, offset: r.offset, indices: r.row_indices })).catch(() => setPreview(null));
  }, [sel?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    setCoverage(null);
    if (!obs || !ref || !mapping.observed_key || !mapping.reference_key) return;
    const g = claim?.group_column ? `&group=${encodeURIComponent(claim.group_column)}` : "";
    api.get<Record<string, any>>(`/api/datasets/${obs.id}/coverage?reference_id=${ref.id}&observed_key=${encodeURIComponent(mapping.observed_key)}&reference_key=${encodeURIComponent(mapping.reference_key)}${g}`)
      .then(setCoverage).catch(() => setCoverage(null));
  }, [obs?.id, ref?.id, mapping.observed_key, mapping.reference_key, claim?.group_column]); // eslint-disable-line react-hooks/exhaustive-deps

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    setErr(null); setBusy(true);
    try {
      for (const f of Array.from(files)) {
        const ext = f.name.split(".").pop()?.toLowerCase() ?? "";
        const fd = new FormData(); fd.append("file", f);
        if (TAB.includes(ext)) {
          fd.append("role", role);
          const d = await api.post<Dataset>("/api/datasets", fd);
          if (role === "observed") inv.setMapping({ observed_dataset_id: d.id, observed_key: null });
          else inv.setMapping({ reference_dataset_id: d.id, reference_key: null });
          setSelected(d.id);
          inv.mark("evidence");
          inv.toast(`Imported ${d.label}: ${d.row_count.toLocaleString()} rows${d.warnings.length ? ` · ${d.warnings.length} warning(s)` : ""}`);
        } else if (DOC.includes(ext)) {
          const d = await api.post<DocumentT>("/api/documents", fd);
          inv.setDocumentId(d.id);
          inv.toast(`Imported document ${d.label} (${d.char_count.toLocaleString()} characters)`);
        } else throw new ApiError("invalid_input", `Unsupported file type '.${ext}'. Datasets: CSV, TSV, XLSX, JSON. Documents: TXT, MD, PDF.`, 422);
      }
      await inv.refreshLists();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); if (fileRef.current) fileRef.current.value = ""; }
  }

  const ensureClaim = (): Claim => claim ?? manualClaim();
  const setOutcome = (patch: Partial<Claim["outcome"]>) => { const c = ensureClaim(); inv.setClaim({ ...c, status: "proposed", outcome: { ...c.outcome, ...patch } }); };
  const outcomeCol = obs?.columns.find((c) => c.name === claim?.outcome.column);
  const keyStats = useMemo(() => {
    if (!sel) return null;
    const k = sel.id === mapping.observed_dataset_id ? mapping.observed_key : sel.id === mapping.reference_dataset_id ? mapping.reference_key : null;
    const c = sel.columns.find((x) => x.name === k);
    return c ? { col: c.name, unique: c.unique, dup: c.non_null - c.unique, missing: c.missing } : null;
  }, [sel, mapping]);

  return (
    <div className="max-w-[1320px] mx-auto">
      <PageHeader title="Data Workspace" subtitle="Load observed outcomes, the reference population and the report. Every exclusion and transformation is recorded; imported content is never executed."
        actions={<button className="btn-secondary" onClick={() => inv.loadDemo("aldermoor").then(() => inv.toast("Demonstration datasets loaded"))}>Load demonstration datasets</button>} />

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="grid gap-4 min-w-0">
          <Card title="Import files" id="dw-up" subtitle={`CSV, TSV, XLSX, JSON datasets · TXT, MD, text-based PDF documents · up to ${inv.config?.limits.max_file_mb ?? 10} MB`}>
            <div className="flex flex-wrap items-end gap-3">
              <div>
                <label htmlFor="role" className="label block mb-1">Import tabular files as</label>
                <select id="role" className="select w-[220px]" value={role} onChange={(e) => setRole(e.target.value as "observed" | "reference")}>
                  <option value="observed">Observed outcome dataset</option>
                  <option value="reference">Reference population dataset</option>
                </select>
              </div>
              <input ref={fileRef} id="file" type="file" className="sr-only" multiple accept=".csv,.tsv,.xlsx,.json,.txt,.md,.pdf" onChange={(e) => upload(e.target.files)} />
              <label htmlFor="file" className="btn-primary cursor-pointer"><Upload size={15} />Choose files</label>
              <button className="btn-secondary" onClick={() => setPaste(true)}><FileText size={15} />Paste report text</button>
              {busy && <Spinner label="Validating…" />}
            </div>
            <div className="mt-3 rounded-md border border-dashed border-line bg-subtle px-4 py-5 text-center text-ink2 text-[0.8125rem]"
              onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); upload(e.dataTransfer.files); }}>
              Drop files here. Spreadsheet formulas are not evaluated; uploads are held in server memory for this browser session only.
            </div>
            {err && <div className="mt-3"><Note tone="crit">{err}</Note></div>}
          </Card>

          <Card title="Datasets" id="dw-ds" pad={false}>
            <div className="overflow-x-auto">
              <table className="tbl">
                <thead><tr><th>Dataset</th><th>Role in investigation</th><th className="text-right">Rows</th><th className="text-right">Columns</th><th>Source</th><th className="text-right">Actions</th></tr></thead>
                <tbody>
                  {datasets.map((d) => {
                    const r = d.id === mapping.observed_dataset_id ? "Observed" : d.id === mapping.reference_dataset_id ? "Reference" : "—";
                    return (
                      <tr key={d.id} className={selected === d.id ? "bg-brand-soft tinted" : ""}>
                        <td className="min-w-[200px]"><div className="font-medium">{d.label}</div><div className="text-[0.6875rem] text-muted">{d.filename}</div></td>
                        <td>
                          <label className="sr-only" htmlFor={`role-${d.id}`}>Role of {d.label}</label>
                          <select id={`role-${d.id}`} className={`select h-8 w-[130px] text-[0.75rem] ${r !== "—" ? "border-brand text-brand font-medium" : ""}`} value={r === "Observed" ? "observed" : r === "Reference" ? "reference" : ""}
                            onChange={(e) => {
                              const v = e.target.value;
                              if (v === "observed") { inv.setMapping({ observed_dataset_id: d.id, observed_key: null, ...(mapping.reference_dataset_id === d.id ? { reference_dataset_id: null, reference_key: null } : {}) }); inv.mark("evidence"); }
                              else if (v === "reference") inv.setMapping({ reference_dataset_id: d.id, reference_key: null, ...(mapping.observed_dataset_id === d.id ? { observed_dataset_id: null, observed_key: null } : {}) });
                              else inv.setMapping(r === "Observed" ? { observed_dataset_id: null, observed_key: null } : { reference_dataset_id: null, reference_key: null });
                            }}>
                            <option value="">Not used</option><option value="observed">Observed</option><option value="reference">Reference</option>
                          </select>
                        </td>
                        <td className="text-right num">{int(d.row_count)}</td>
                        <td className="text-right num">{d.columns.length}</td>
                        <td>{d.synthetic ? <Badge tone="warn">Synthetic</Badge> : d.license ? <Badge tone="pos">Public · CC BY 4.0</Badge> : <Badge>Uploaded</Badge>}</td>
                        <td className="text-right whitespace-nowrap">
                          <button className="btn-ghost btn-sm" onClick={() => setSelected(d.id)} aria-label={`Inspect ${d.label}`}><Eye size={14} />Inspect</button>
                          {!d.builtin && <>
                            <button className="btn-ghost btn-sm" onClick={() => { setRename(d); setNewLabel(d.label); }} aria-label={`Rename ${d.label}`}><Pencil size={14} /></button>
                            <button className="btn-ghost btn-sm text-neg" onClick={() => setConfirmDel({ kind: "ds", id: d.id, label: d.label })} aria-label={`Remove ${d.label}`}><Trash2 size={14} /></button>
                          </>}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {!datasets.length && <Empty title="No datasets">Upload a file or load the demonstration datasets.</Empty>}
            </div>
          </Card>

          {sel && (
            <Card title={`Profile · ${sel.label}`} id="dw-prof" subtitle={`sha256 ${sel.sha256.slice(0, 16)}… · ${sel.file_type.toUpperCase()} · ${(sel.size_bytes / 1024).toFixed(1)} KB`}>
              <dl className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                <div><dt className="label">Rows</dt><dd className="num text-[1.25rem] font-semibold">{int(sel.row_count)}</dd></div>
                <div><dt className="label">Missing cells</dt><dd className="num text-[1.25rem] font-semibold">{int(sel.columns.reduce((s, c) => s + c.missing, 0))}</dd></div>
                <div><dt className="label">Invalid numeric values</dt><dd className="num text-[1.25rem] font-semibold">{int(sel.columns.reduce((s, c) => s + c.invalid_numeric, 0))}</dd></div>
                <div><dt className="label">{keyStats ? `Unique ${keyStats.col}` : "Identifier"}</dt>
                  <dd className="num text-[1.25rem] font-semibold">{keyStats ? int(keyStats.unique) : "—"}</dd>
                  {keyStats && <dd className={`text-[0.75rem] ${keyStats.dup ? "text-warn" : "text-muted"}`}>{keyStats.dup} duplicate · {keyStats.missing} missing</dd>}
                </div>
              </dl>
              {(sel.warnings.length > 0 || sel.transformations.length > 0) && (
                <div className="mt-4 grid gap-2">
                  {sel.warnings.map((w) => <Note key={w} tone="warn">{w}</Note>)}
                  {sel.transformations.map((t) => <Note key={t.step}><b>{t.step.replace(/_/g, " ")}</b>: {t.detail} {t.rows_affected ? `(${t.rows_affected} affected)` : ""}</Note>)}
                </div>
              )}
              <h3 className="h-sec mt-5 mb-2">Columns</h3>
              <div className="overflow-x-auto border border-line rounded-md">
                <table className="tbl">
                  <thead><tr><th>Column</th><th>Type</th><th className="text-right">Non-null</th><th className="text-right">Missing</th><th className="text-right">Unique</th><th>Distribution</th></tr></thead>
                  <tbody>
                    {sel.columns.map((c) => {
                      const top = c.top_values.slice(0, 4);
                      return (
                        <tr key={c.name}>
                          <td className="font-medium font-mono text-[0.75rem]">{c.name}</td>
                          <td><Badge>{c.dtype}</Badge>{c.invalid_numeric > 0 && <Badge tone="warn">{c.invalid_numeric} invalid</Badge>}</td>
                          <td className="text-right num">{int(c.non_null)}</td>
                          <td className={`text-right num ${c.missing ? "text-warn" : ""}`}>{int(c.missing)}</td>
                          <td className="text-right num">{int(c.unique)}</td>
                          <td className="min-w-[220px]">
                            {c.unique <= 12 ? (
                              <div className="flex flex-col gap-0.5">
                                {top.map(([v, n]) => (
                                  <div key={v} className="flex items-center gap-2 text-[0.75rem]">
                                    <span className="w-24 truncate" title={v}>{v}</span>
                                    <span className="flex-1 h-1.5 bg-subtle rounded"><span className="block h-1.5 bg-brand rounded" style={{ width: `${(n / Math.max(1, c.non_null)) * 100}%` }} /></span>
                                    <span className="num text-muted w-10 text-right">{n}</span>
                                  </div>
                                ))}
                              </div>
                            ) : c.numeric_min != null ? <span className="text-[0.75rem] text-ink2 num">range {c.numeric_min} – {c.numeric_max}</span>
                              : <span className="text-[0.75rem] text-muted truncate block max-w-[260px]">e.g. {c.sample_values.slice(0, 3).join(", ")}</span>}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {preview && (
                <>
                  <h3 className="h-sec mt-5 mb-2">Preview <span className="text-muted font-normal text-[0.8125rem]">(first {preview.rows.length} of {int(sel.row_count)} rows)</span></h3>
                  <div className="overflow-auto max-h-[340px] border border-line rounded-md" tabIndex={0} role="region" aria-label="Dataset preview rows">
                    <table className="tbl">
                      <thead className="sticky top-0"><tr><th className="text-right">#</th>{sel.columns.map((c) => <th key={c.name}>{c.name}</th>)}</tr></thead>
                      <tbody>{preview.rows.map((r, i) => (
                        <tr key={i}><td className="text-right text-muted num">{preview.indices[i] + 1}</td>
                          {sel.columns.map((c) => <td key={c.name} className="whitespace-nowrap">{r[c.name] === "" ? <span className="text-muted italic">missing</span> : r[c.name]}</td>)}</tr>
                      ))}</tbody>
                    </table>
                  </div>
                </>
              )}
            </Card>
          )}
        </div>

        <div className="grid gap-4 content-start min-w-0">
          <Card title="Mapping" id="dw-map" subtitle="Connect the claim to the data. Changes require re-confirmation in the Claim Investigator.">
            <div className="grid gap-3">
              <div>
                <label className="label block mb-1" htmlFor="m-obs">Observed outcome dataset</label>
                <select id="m-obs" className="select" value={mapping.observed_dataset_id ?? ""} onChange={(e) => inv.setMapping({ observed_dataset_id: e.target.value || null, observed_key: null })}>
                  <option value="">—</option>{datasets.map((d) => <option key={d.id} value={d.id}>{d.label}</option>)}
                </select>
              </div>
              <div>
                <label className="label block mb-1" htmlFor="m-okey">Observed identifier (matching key)</label>
                <select id="m-okey" className="select" value={mapping.observed_key ?? ""} onChange={(e) => inv.setMapping({ observed_key: e.target.value || null })} disabled={!obs}>
                  <option value="">— none —</option>{obs?.columns.map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
                </select>
              </div>
              <div>
                <label className="label block mb-1" htmlFor="m-ref">Reference population dataset</label>
                <select id="m-ref" className="select" value={mapping.reference_dataset_id ?? ""} onChange={(e) => inv.setMapping({ reference_dataset_id: e.target.value || null, reference_key: null })}>
                  <option value="">— none —</option>{datasets.map((d) => <option key={d.id} value={d.id}>{d.label}</option>)}
                </select>
              </div>
              <div>
                <label className="label block mb-1" htmlFor="m-rkey">Reference identifier</label>
                <select id="m-rkey" className="select" value={mapping.reference_key ?? ""} onChange={(e) => inv.setMapping({ reference_key: e.target.value || null })} disabled={!ref}>
                  <option value="">—</option>{ref?.columns.map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
                </select>
              </div>
              {!ref && (
                <div>
                  <label className="label block mb-1" htmlFor="m-N">Manual population total (N)</label>
                  <input id="m-N" className="input num" type="number" min={0} step={1} value={mapping.manual_population_total ?? ""} placeholder="Unknown"
                    onChange={(e) => { const v = e.target.value === "" ? null : Math.floor(Number(e.target.value)); inv.setMapping({ manual_population_total: v !== null && v >= 0 ? v : null }); }} />
                  <p className="text-[0.6875rem] text-muted mt-1">Without a reference dataset or total, completely absent records cannot be counted.</p>
                </div>
              )}
              <hr className="border-line" />
              <div>
                <label className="label block mb-1" htmlFor="m-out">Outcome column</label>
                <select id="m-out" className="select" value={claim?.outcome.column ?? ""} disabled={!obs}
                  onChange={(e) => setOutcome({ column: e.target.value || null, positive_values: [], negative_values: [] })}>
                  <option value="">—</option>{obs?.columns.map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
                </select>
              </div>
              {outcomeCol && outcomeCol.unique <= 30 && (
                <fieldset>
                  <legend className="label mb-1">Outcome values (positive / negative / other = invalid)</legend>
                  <div className="grid gap-1">
                    {outcomeCol.top_values.map(([v, n]) => {
                      const st = claim!.outcome.positive_values.includes(v) ? "pos" : claim!.outcome.negative_values.includes(v) ? "neg" : "none";
                      const set = (s: string) => setOutcome({
                        positive_values: s === "pos" ? [...claim!.outcome.positive_values.filter((x) => x !== v), v] : claim!.outcome.positive_values.filter((x) => x !== v),
                        negative_values: s === "neg" ? [...claim!.outcome.negative_values.filter((x) => x !== v), v] : claim!.outcome.negative_values.filter((x) => x !== v) });
                      return (
                        <div key={v} className="flex items-center gap-2">
                          <span className="flex-1 truncate text-[0.8125rem]">{v} <span className="text-muted num">({n})</span></span>
                          <label className="sr-only" htmlFor={`ov-${v}`}>Classification of {v}</label>
                          <select id={`ov-${v}`} className="select h-8 w-[130px] text-[0.75rem]" value={st} onChange={(e) => set(e.target.value)}>
                            <option value="pos">Positive</option><option value="neg">Negative</option><option value="none">Invalid / ignore</option>
                          </select>
                        </div>
                      );
                    })}
                  </div>
                </fieldset>
              )}
              <div>
                <label className="label block mb-1" htmlFor="m-grp">Group column (optional)</label>
                <select id="m-grp" className="select" value={claim?.group_column ?? ""} disabled={!obs}
                  onChange={(e) => { const c = ensureClaim(); inv.setClaim({ ...c, status: "proposed", group_column: e.target.value || null }); }}>
                  <option value="">— none —</option>{obs?.columns.filter((c) => c.unique <= 50).map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
                </select>
              </div>
              <div>
                <label className="label block mb-1" htmlFor="m-tp">Target population</label>
                <input id="m-tp" className="input" value={claim?.target_population ?? ""} placeholder="e.g. All enrolled students"
                  onChange={(e) => { const c = ensureClaim(); inv.setClaim({ ...c, target_population: e.target.value }); }} />
              </div>
              <button className="btn-primary" disabled={!claim || !claim.outcome.column || !obs} onClick={() => { inv.mark("evidence"); nav("/investigator"); }}>Review claim specification</button>
            </div>
          </Card>

          {coverage && (
            <Card title="Observed vs reference" id="dw-cov">
              <dl className="grid grid-cols-2 gap-3 text-[0.8125rem]">
                <div><dt className="label">Reference records</dt><dd className="num font-semibold">{int(coverage.reference_records)}</dd></div>
                <div><dt className="label">Matched observations</dt><dd className="num font-semibold">{int(coverage.matched)}</dd></div>
                <div><dt className="label">Unmatched observations</dt><dd className={`num font-semibold ${coverage.unmatched_observed ? "text-warn" : ""}`}>{int(coverage.unmatched_observed)}</dd></div>
                <div><dt className="label">Never observed</dt><dd className="num font-semibold">{int(coverage.unobserved_reference)}</dd></div>
                <div><dt className="label">Duplicate observed IDs</dt><dd className={`num font-semibold ${coverage.duplicate_observed_ids ? "text-warn" : ""}`}>{int(coverage.duplicate_observed_ids)}</dd></div>
                <div><dt className="label">Record coverage</dt><dd className="num font-semibold">{pct(coverage.matched / Math.max(1, coverage.reference_records))}</dd></div>
              </dl>
              {coverage.groups && (
                <table className="tbl mt-3">
                  <thead><tr><th>Group</th><th className="text-right">Reference</th><th className="text-right">Observed</th><th className="text-right">Coverage</th></tr></thead>
                  <tbody>{coverage.groups.map((g: any) => <tr key={g.group}><td>{g.group}</td><td className="text-right num">{g.reference}</td><td className="text-right num">{g.observed}</td><td className="text-right num">{pct(g.observed / Math.max(1, g.reference))}</td></tr>)}</tbody>
                </table>
              )}
            </Card>
          )}

          <Card title="Documents" id="dw-docs" pad={false}>
            <ul className="divide-y divide-line">
              {documents.map((d) => (
                <li key={d.id} className="px-4 py-3 flex items-start gap-2">
                  <FileText size={16} className="text-muted mt-0.5 shrink-0" aria-hidden />
                  <div className="flex-1 min-w-0">
                    <div className="font-medium truncate">{d.label}</div>
                    <div className="text-[0.6875rem] text-muted">{d.char_count.toLocaleString()} chars{d.synthetic ? " · synthetic" : ""}</div>
                    {d.injection_flags.length > 0 && <Badge tone="neg">Embedded instructions detected</Badge>}
                  </div>
                  <button className="btn-ghost btn-sm" onClick={() => { inv.setDocumentId(d.id); nav("/investigator"); }}>Open</button>
                  {!d.builtin && <button className="btn-ghost btn-sm text-neg" aria-label={`Remove ${d.label}`} onClick={() => setConfirmDel({ kind: "doc", id: d.id, label: d.label })}><Trash2 size={14} /></button>}
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>

      <Modal open={rename !== null} onClose={() => setRename(null)} title="Rename dataset"
        footer={<><button className="btn-secondary" onClick={() => setRename(null)}>Cancel</button>
          <button className="btn-primary" disabled={!newLabel.trim()} onClick={async () => {
            try { await api.patch(`/api/datasets/${rename!.id}`, { label: newLabel }); await inv.refreshLists(); inv.toast("Dataset renamed"); } catch (e) { inv.toast((e as Error).message, "error"); }
            setRename(null);
          }}>Save</button></>}>
        <label className="label block mb-1" htmlFor="rn">Label</label>
        <input id="rn" className="input" value={newLabel} maxLength={80} onChange={(e) => setNewLabel(e.target.value)} />
      </Modal>
      <Modal open={confirmDel !== null} onClose={() => setConfirmDel(null)} title="Remove from session?"
        footer={<><button className="btn-secondary" onClick={() => setConfirmDel(null)}>Cancel</button>
          <button className="btn-primary bg-neg border-neg hover:bg-neg" onClick={async () => {
            const c = confirmDel!; setConfirmDel(null);
            try {
              await api.del(c.kind === "ds" ? `/api/datasets/${c.id}` : `/api/documents/${c.id}`);
              if (c.kind === "ds" && mapping.observed_dataset_id === c.id) inv.setMapping({ observed_dataset_id: null, observed_key: null });
              if (c.kind === "ds" && mapping.reference_dataset_id === c.id) inv.setMapping({ reference_dataset_id: null, reference_key: null });
              if (c.kind === "doc" && inv.documentId === c.id) inv.setDocumentId(null);
              await inv.refreshLists(); inv.toast(`Removed ${c.label}`);
            } catch (e) { inv.toast((e as Error).message, "error"); }
          }}>Remove</button></>}>
        <p>“{confirmDel?.label}” will be deleted from server memory. This cannot be undone.</p>
      </Modal>
      <Modal open={paste} onClose={() => setPaste(false)} title="Paste report text" wide
        footer={<><button className="btn-secondary" onClick={() => setPaste(false)}>Cancel</button>
          <button className="btn-primary" disabled={!pasteText.trim()} onClick={async () => {
            try { const d = await api.post<DocumentT>("/api/documents/text", { text: pasteText, label: "Pasted report" }); inv.setDocumentId(d.id); await inv.refreshLists(); inv.toast("Report text added"); setPaste(false); setPasteText(""); nav("/investigator"); }
            catch (e) { inv.toast((e as Error).message, "error"); }
          }}>Add document</button></>}>
        <label htmlFor="pt" className="label block mb-1">Report or claim text (treated as untrusted data)</label>
        <textarea id="pt" className="input h-56 py-2" value={pasteText} onChange={(e) => setPasteText(e.target.value)} />
      </Modal>
    </div>
  );
}
