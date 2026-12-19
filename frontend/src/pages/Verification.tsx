import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge, Card, InfoTip, NeedsAnalysis, Note, PageHeader, VerdictBanner } from "../components/ui";
import { humanStatus, int, pct } from "../lib/format";
import { useInv } from "../state/Investigation";

const POP_LABEL: Record<string, [string, "pos" | "neg" | "warn" | "neutral"]> = {
  population_claim_established: ["Population claim established", "pos"],
  population_claim_not_established: ["Population claim not established", "warn"],
  population_claim_contradicted: ["Population claim contradicted", "neg"],
  insufficient_evidence: ["Insufficient evidence", "neutral"],
  not_applicable: ["Not a population claim", "neutral"],
};

export default function Verification() {
  const { analysis: a, claim, settings } = useInv();
  if (!a || !claim) return (<div className="max-w-[1320px] mx-auto"><PageHeader title="Statistical Verification" /><NeedsAnalysis /></div>);
  const v = a.verification;
  const verified = v.status === "observed_statistic_verified";
  const inconsistent = v.status === "observed_statistic_inconsistent";
  const [plabel, ptone] = POP_LABEL[a.population_status] ?? [a.population_status, "neutral"];
  const d = settings.decimals;
  const funnel: [string, number, string?][] = [
    ["Rows in observed dataset", v.rows_total],
    ["Rows within claim filters", v.rows_after_filters],
    ...Object.entries(v.excluded_counts).map(([k, n]) => [k, -n, "excluded"] as [string, number, string]),
    ["Unique individuals with a valid outcome (n)", v.denominator ?? 0, "result"],
  ];
  return (
    <div className="max-w-[1320px] mx-auto">
      <PageHeader title="Statistical Verification" subtitle="The reported statistic is recomputed by two independent engines. Verifying the observed figure is a different question from establishing the population conclusion." />
      <div className="grid gap-4">
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title="Question 1 · Is the reported figure correct for the observed records?" id="v-q1">
            <div className="flex flex-wrap items-end gap-6">
              <div>
                <div className="label">Independently computed</div>
                <div className={`num text-[2.125rem] font-semibold leading-none ${verified ? "text-pos" : inconsistent ? "text-neg" : "text-ink"}`}>{v.observed_mean != null ? v.observed_mean.toFixed(3) : pct(v.observed_value, Math.max(d, 2))}</div>
                <div className="text-[0.75rem] text-muted num mt-1">{v.pandas_result}{v.observed_fraction ? ` = ${v.observed_fraction}` : ""}</div>
              </div>
              <div>
                <div className="label">Reported</div>
                <div className="num text-[1.5rem] font-semibold">{v.reported_value == null ? "—" : claim.claim_type === "count" || claim.claim_type === "mean" ? v.reported_value : pct(v.reported_value, claim.reported_decimals)}</div>
                {v.tolerance != null && v.tolerance > 0 && <div className="text-[0.75rem] text-muted num">rounding tolerance ±{claim.claim_type === "mean" ? v.tolerance : pct(v.tolerance, claim.reported_decimals + 1)}</div>}
              </div>
              <div className="ml-auto">
                <Badge tone={verified ? "pos" : inconsistent ? "neg" : "neutral"}>{verified ? "Observed statistic verified" : inconsistent ? "Observed statistic inconsistent" : humanStatus(v.status)}</Badge>
              </div>
            </div>
            {v.notes.map((n) => <p key={n} className="text-[0.8125rem] text-ink2 mt-3">{n}</p>)}
            <div className="grid sm:grid-cols-2 gap-3 mt-4">
              <div className="rounded-md border border-line p-3"><div className="label">Engine 1 · pandas</div><div className="num font-semibold">{v.pandas_result ?? "—"}</div></div>
              <div className="rounded-md border border-line p-3"><div className="label">Engine 2 · DuckDB SQL</div><div className="num font-semibold">{v.duckdb_result ?? "—"}</div></div>
            </div>
            <div className="mt-2">{v.engines_agree ? <Badge tone="pos">Engines agree exactly</Badge> : <Badge tone="neg">Engines disagree — review required</Badge>}</div>
          </Card>

          <Card title="Question 2 · Does it establish the population conclusion?" id="v-q2">
            <div className="flex items-center gap-2 mb-3"><Badge tone={ptone === "neutral" ? "neutral" : ptone}>{plabel}</Badge><span className="text-[0.75rem] text-muted">scope: {claim.scope.replace(/_/g, " ")}</span></div>
            <VerdictBanner verdict={a.verdict} reason={a.verdict_reason} compact />
            {claim.generalizes_to_population && a.missingness.coverage != null && (
              <p className="text-[0.8125rem] mt-3">The verified {pct(v.observed_value)} describes <b>{int(v.denominator)}</b> individuals — <b>{pct(a.missingness.coverage)}</b> of the target population. It is never treated as a population figure without justification.</p>
            )}
            <Link to="/population" className="btn-secondary btn-sm mt-3">Investigate the unknowns<ArrowRight size={14} /></Link>
            {v.sampling_ci && (
              <div className="mt-4 rounded-md border border-line bg-subtle p-3 text-[0.8125rem]">
                <div className="label flex items-center gap-1">Sampling confidence interval (not an identification bound)
                  <InfoTip>A sampling interval quantifies random-sampling error only. It is valid only if {v.sampling_ci.valid_only_if}. It says nothing about non-random non-response.</InfoTip></div>
                <div className="num font-semibold">{pct(v.sampling_ci.lower)} – {pct(v.sampling_ci.upper)}</div>
                <div className="text-muted text-[0.75rem]">{v.sampling_ci.method}; valid only if {v.sampling_ci.valid_only_if}.</div>
              </div>
            )}
          </Card>
        </div>

        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
          <Card title="How the denominator was formed" id="v-den">
            <ol className="grid gap-1.5">
              {funnel.map(([l, n, kind]) => (
                <li key={l} className={`flex items-center justify-between gap-3 rounded-md px-3 py-2 ${kind === "result" ? "bg-brand-soft font-semibold" : kind === "excluded" ? "bg-warnbg" : "bg-subtle"}`}>
                  <span className="text-[0.8125rem] min-w-0">{kind === "excluded" ? `− ${l}` : l}</span>
                  <span className="num">{kind === "excluded" ? `−${int(-n)}` : int(n)}</span>
                </li>
              ))}
            </ol>
            <p className="text-[0.75rem] text-muted mt-2">Records are never removed silently. “Outcome value missing” records stay in the population as unknown outcomes.</p>
          </Card>
          <Card title="Excluded or reclassified records" id="v-exc" pad={false}>
            {v.excluded.length ? (
              <div className="overflow-auto max-h-[320px]" tabIndex={0} role="region" aria-label="Excluded and transformed records">
                <table className="tbl">
                  <thead className="sticky top-0"><tr><th className="text-right">Row</th><th>Record ID</th><th>Reason</th><th>Value</th></tr></thead>
                  <tbody>{v.excluded.map((e, i) => <tr key={i}><td className="text-right num text-muted">{e.row_index + 2}</td><td className="font-mono text-[0.75rem]">{e.record_id ?? "—"}</td><td>{e.reason}</td><td>{e.value ?? "—"}</td></tr>)}</tbody>
                </table>
              </div>
            ) : <div className="card-pad text-ink2">No records were excluded.</div>}
            <div className="px-4 py-2 text-[0.6875rem] text-muted border-t border-line">Row numbers refer to source file lines (header = line 1).</div>
          </Card>
        </div>

        {a.warnings.length > 0 && <div className="grid gap-2">{a.warnings.map((w) => <Note key={w} tone="warn">{w}</Note>)}</div>}

        <Card title="Executed SQL (DuckDB, parameterised)" id="v-sql">
          <details>
            <summary className="cursor-pointer text-[0.8125rem] text-brand font-medium">Show query</summary>
            <pre className="mt-2 text-[0.75rem] font-mono bg-subtle border border-line rounded-md p-3 overflow-x-auto">{v.sql}</pre>
          </details>
          <p className="text-[0.75rem] text-muted mt-2">Column identifiers are validated against the dataset and quoted; all values are bound parameters. No AI-generated code or SQL is executed.</p>
        </Card>
      </div>
    </div>
  );
}
