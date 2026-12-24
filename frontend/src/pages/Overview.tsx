import { ArrowRight, CheckCircle2, ChevronRight, Circle, Database, Layers, PlayCircle, RotateCcw } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { BoundsBar } from "../components/BoundsBar";
import { Badge, Card, Empty, PageHeader, ProvBadge, Spinner, VerdictBanner } from "../components/ui";
import { int, opText, pct } from "../lib/format";
import { useInv, type Milestone } from "../state/Investigation";

const STEPS: [Milestone, string, string][] = [
  ["evidence", "Load evidence", "/data"], ["claim", "Extract claim", "/investigator"], ["review", "Review mapping", "/investigator"],
  ["reproduce", "Reproduce statistic", "/verification"], ["unknowns", "Investigate unknowns", "/population"],
  ["worlds", "Generate alternative worlds", "/reality"], ["export", "Export findings", "/reports"],
];

export default function Overview() {
  const inv = useInv();
  const nav = useNavigate();
  const { claim, analysis: a, analyzing, milestones } = inv;
  const done = new Set(milestones);
  if (claim) done.add("claim");
  if (inv.mapping.observed_dataset_id) done.add("evidence");
  if (claim?.status === "confirmed") done.add("review");

  const load = (id: string) => inv.loadDemo(id).then(() => inv.toast("Investigation loaded")).catch((e) => inv.toast(e.message, "error"));
  const confirm = () => { if (claim) { inv.updateClaim({ status: "confirmed" }); inv.toast("Claim specification confirmed — verification running"); } };

  return (
    <div className="max-w-[1320px] mx-auto">
      <div className="text-[0.75rem] font-semibold tracking-wider uppercase text-brand mb-1">MissingWorld AI</div>
      <PageHeader title="See what your data doesn't show."
        subtitle={<>MissingWorld verifies reported statistics, measures how much of the target population the evidence actually covers, and constructs alternative worlds that agree with every observation — so you can see whether a conclusion survives what is missing.</>}
        actions={<>
          <button className="btn-primary" onClick={() => nav("/investigate?preset=halvern")} data-testid="start-guided"><PlayCircle size={15} />Start guided investigation</button>
          <button className="btn-secondary" onClick={() => nav("/investigate#own")}><Database size={15} />Investigate my own evidence</button>
          <button className="btn-secondary" onClick={() => nav("/investigate#focused")}><Layers size={15} />Explore focused scenarios</button>
        </>} />
      {inv.autoInv && (
        <div className="card px-4 py-3 mb-4 flex flex-wrap items-center justify-between gap-3" data-testid="resume">
          <div className="min-w-0 text-[0.875rem]"><span className="text-ink2">Your autonomous investigation: </span><b className="text-ink">{inv.autoInv.title}</b>
            <span className="text-ink2"> · {inv.autoInv.terminal ? "finished" : inv.autoInv.state.startsWith("awaiting") ? "waiting for you" : "in progress"}</span></div>
          <Link to="/investigate" className="btn-primary btn-sm"><RotateCcw size={14} />Resume investigation</Link>
        </div>
      )}
      <ol className="mb-4 grid gap-2 sm:grid-cols-5 text-[0.8125rem]" aria-label="How MissingWorld works">
        {["Evidence", "AI claim extraction", "Mathematical verification", "Decision analysis", "Verifiable results"].map((t, i, all) => (
          <li key={t} className="flex items-center gap-2 min-w-0">
            <span className="flex-1 min-w-0 rounded-md border border-line bg-surface px-3 h-10 flex items-center gap-2">
              <span className="num text-brand font-semibold">{i + 1}</span><span className="truncate text-ink font-medium">{t}</span></span>
            {i < all.length - 1 && <ChevronRight size={14} className="hidden sm:block text-muted shrink-0" aria-hidden />}
          </li>))}
      </ol>

      {!claim && (
        <Card>
          <Empty title="What if everything your data tells you is correct, but your conclusion is still unsupported?"
            action={<>
              <button className="btn-primary" onClick={() => load("aldermoor")}>Open the Aldermoor investigation<ArrowRight size={15} /></button>
              <Link className="btn-secondary" to="/data">Upload your own data</Link>
            </>}>
            Other AI tools explain the data you have. MissingWorld investigates the evidence you don't have, challenges unsupported conclusions and calculates what information is needed next.
          </Empty>
          <div className="border-t border-line mt-2 pt-3 flex flex-wrap items-center justify-center gap-2 text-[0.8125rem]">
            <span className="text-ink2">Controlled experiments on real public data (CC BY 4.0), with hidden ground truth:</span>
            <button className="btn-secondary btn-sm" onClick={() => load("uci-mnar")} aria-label="Load Public Dataset: Student performance">Student performance</button>
            <button className="btn-secondary btn-sm" onClick={() => load("adult-mnar")}>Adult income</button>
            <button className="btn-secondary btn-sm" onClick={() => load("bank-mnar")}>Bank marketing</button>
          </div>
        </Card>
      )}

      {claim && (
        <div className="grid gap-4">
          {a ? <VerdictBanner verdict={a.verdict} reason={a.verdict_reason} />
            : claim.status !== "confirmed" ? (
              <div className="card px-4 py-3 flex flex-wrap items-center gap-3 justify-between">
                <div className="min-w-0">
                  <div className="font-semibold">Review required before verification</div>
                  <p className="text-ink2 text-[0.8125rem]">Confirm the claim, its population scope and data mapping. Nothing is verified until a reviewer accepts the specification.</p>
                </div>
                <div className="flex gap-2"><Link to="/investigator" className="btn-secondary">Review in detail</Link><button className="btn-primary" onClick={confirm}>Confirm specification &amp; verify</button></div>
              </div>
            ) : <div className="card px-4 py-3">{analyzing ? <Spinner label="Running deterministic analysis…" /> : <span className="text-neg">{inv.analysisError}</span>}</div>}

          <div className="grid gap-4 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
            <Card title="Claim under investigation" id="ov-claim" actions={<><ProvBadge kind={claim.provenance} />{claim.status === "confirmed" ? <Badge tone="pos">User-confirmed</Badge> : <Badge tone="warn">Awaiting review</Badge>}</>}>
              <blockquote className="border-l-[3px] border-brand pl-3 text-[0.9375rem] text-ink">“{claim.text}”</blockquote>
              <dl className="grid grid-cols-2 md:grid-cols-4 gap-x-4 gap-y-3 mt-4">
                <div><dt className="label">Scope</dt><dd className="font-medium">{claim.scope.replace(/_/g, " ")}</dd></div>
                <div><dt className="label">Target population</dt><dd className="font-medium">{claim.target_population ?? "—"}</dd></div>
                <div><dt className="label">Reported statistic</dt><dd className="font-medium num">{claim.reported_value != null ? pct(claim.reported_value, claim.reported_decimals) : "—"}</dd></div>
                <div><dt className="label">Decision threshold</dt><dd className="font-medium num">{claim.threshold ? `${opText[claim.threshold.operator]} ${pct(claim.threshold.value)}` : "—"}</dd></div>
              </dl>
              {claim.generalizes_to_population && <p className="mt-3 text-[0.8125rem] text-warn">Generalises a statistic about observed records to the whole target population.</p>}
            </Card>

            <Card title="Evidence at a glance" id="ov-ev">
              {a ? (
                <>
                  <dl className="grid grid-cols-3 gap-x-4 gap-y-3">
                    <div><dt className="label">Observed statistic</dt><dd className="num text-[1.625rem] font-semibold text-brand leading-tight">{pct(a.verification.observed_value)}</dd><dd className="text-[0.6875rem] text-muted num">{a.verification.numerator}/{a.verification.denominator} verified</dd></div>
                    <div><dt className="label">Population coverage</dt><dd className="num text-[1.625rem] font-semibold text-warn leading-tight">{pct(a.missingness.coverage)}</dd><dd className="text-[0.6875rem] text-muted num">{int(a.missingness.observed_valid)} of {int(a.missingness.reference_total)}</dd></div>
                    <div><dt className="label">Unknown outcomes</dt><dd className="num text-[1.625rem] font-semibold text-ink leading-tight">{int(a.missingness.unknown_total)}</dd><dd className="text-[0.6875rem] text-muted">not observed</dd></div>
                  </dl>
                  {a.bounds.available && a.bounds.lower != null && a.bounds.upper != null && (
                    <div className="mt-3">
                      <div className="label mb-1">Population rate — mathematical identification bounds</div>
                      <BoundsBar lower={a.bounds.lower} upper={a.bounds.upper} observed={a.verification.observed_value} threshold={claim.threshold?.value} truth={inv.groundTruth?.true_rate} />
                    </div>
                  )}
                </>
              ) : <p className="text-ink2">Key figures appear after the claim specification is confirmed.</p>}
            </Card>
          </div>

          <div className="grid gap-4 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
            <Card title="Reality Split preview" subtitle="Two worlds consistent with every observation." id="ov-rs"
              actions={<Link to="/reality" className="btn-secondary btn-sm">Open Reality Split<ArrowRight size={14} /></Link>}>
              {a && a.worlds.length >= 2 ? (
                <div className="grid sm:grid-cols-2 gap-3">
                  {a.worlds.filter((w) => w.id === "upper" || w.id === "lower").map((w) => (
                    <div key={w.id} className={`rounded-md border p-3 ${w.satisfies_threshold ? "tinted border-[#C3DDD3] bg-[#F3F9F6]" : "tinted border-[#F1CACA] bg-[#FDF6F6]"}`}>
                      <div className="label">{w.id === "upper" ? "World A" : "World B"} · {w.name}</div>
                      <div className={`num text-[1.75rem] font-semibold ${w.satisfies_threshold ? "text-pos" : "text-neg"}`}>{pct(w.population_rate)}</div>
                      <div className="text-[0.75rem] text-ink2">{w.population_positive.toLocaleString()} of {w.population_total.toLocaleString()} positive · threshold {w.satisfies_threshold ? "met" : "not met"}</div>
                    </div>
                  ))}
                </div>
              ) : <p className="text-ink2">{a ? a.counterexample.reason ?? "Alternative worlds need a known reference population and binary outcome." : "Available after verification."}</p>}
              {a?.counterexample.available && a.counterexample.status === "contingent" && (
                <p className="mt-3 text-[0.8125rem]">Tipping point: {a.counterexample.operator === "<=" || a.counterexample.operator === "<" ? "the threshold holds only if at most " : "at least "}
                  <b className="num">{a.counterexample.required_positive_missing?.toLocaleString()}</b> of {a.bounds.m?.toLocaleString()} unknown outcomes ({pct(a.counterexample.required_rate_among_missing)})
                  {a.counterexample.operator === "<=" || a.counterexample.operator === "<" ? " are positive." : " must be positive."}</p>
              )}
            </Card>

            <Card title="Investigation progress" id="ov-prog">
              <ol className="space-y-1">
                {STEPS.map(([k, label, to], i) => (
                  <li key={k}>
                    <Link to={to} className="flex items-center gap-2.5 rounded-md px-2 py-1.5 hover:bg-subtle">
                      {done.has(k) ? <CheckCircle2 size={16} className="text-pos shrink-0" aria-hidden /> : <Circle size={16} className="text-unk shrink-0" aria-hidden />}
                      <span className="text-muted num w-4">{i + 1}</span>
                      <span className={done.has(k) ? "text-ink" : "text-ink2"}>{label}</span>
                      <span className="sr-only">{done.has(k) ? "complete" : "not complete"}</span>
                    </Link>
                  </li>
                ))}
              </ol>
            </Card>
          </div>

          {a && (
            <Card title="Qualified conclusion" id="ov-conc">
              <p className="text-[0.9375rem] leading-relaxed">{a.qualified_conclusion}</p>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
