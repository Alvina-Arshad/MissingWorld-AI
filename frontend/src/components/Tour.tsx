import { ChevronLeft, ChevronRight, RotateCcw, X } from "lucide-react";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useInv } from "../state/Investigation";
import { Modal } from "./ui";
import { pct } from "../lib/format";

interface TourCtx { active: boolean; step: number; start: () => void; stop: () => void }
const T = createContext<TourCtx>({ active: false, step: 0, start: () => undefined, stop: () => undefined });
export const useTour = () => useContext(T);

type Inv = ReturnType<typeof useInv>;
interface Step { route: string; title: string; body: (s: Inv) => ReactNode; enter?: (s: Inv) => void; onNext?: (s: Inv) => void }

const STEPS: Step[] = [
  { route: "/investigator", title: "1 · Open the report",
    body: () => <>The fictional <b>Aldermoor University</b> report (left) states that 98% of respondents are satisfied and concludes the 80% target for <i>all</i> students is exceeded.</> },
  { route: "/investigator", title: "2 · Extract the claim",
    body: (s) => s.config?.ai.configured
      ? <>A live Gemini extraction is available — press <b>Extract claims with AI</b> to compare it with the saved reference extraction shown now. Every quote is checked against the source.</>
      : <>No AI key is configured on this server, so the <b>saved reference extraction</b> is shown. It is developer-authored and labelled as such — never presented as live AI output.</> },
  { route: "/investigator", title: "3 · Review scope & mapping",
    body: () => <>The claim generalises a <b>respondent</b> statistic to the <b>whole population</b>. Pressing Next confirms the claim specification on your behalf — verification only runs after review.</>,
    onNext: (s) => { if (s.claim && s.claim.status !== "confirmed") s.updateClaim({ status: "confirmed", provenance: s.claim.provenance === "ai_extracted" ? "user_confirmed" : s.claim.provenance }); } },
  { route: "/verification", title: "4 · Verify the 98%",
    body: (s) => <>Pandas and DuckDB independently reproduce <b>{s.analysis?.verification.numerator}/{s.analysis?.verification.denominator}</b> = {pct(s.analysis?.verification.observed_value)}. Two duplicate submissions and one test entry are shown, not silently removed.</> },
  { route: "/population", title: "5 · Reveal coverage",
    body: (s) => <>Those respondents are only <b>{pct(s.analysis?.missingness.coverage)}</b> of the {s.analysis?.missingness.reference_total?.toLocaleString()} enrolled students. {s.analysis?.missingness.unknown_total?.toLocaleString()} outcomes are unknown.</>,
    enter: (s) => s.mark("unknowns") },
  { route: "/reality", title: "6 · Two worlds, one dataset",
    body: (s) => <>Both worlds keep every observed answer and the 1,000-student total. In one, satisfaction is {pct(s.analysis?.bounds.upper)}; in the other, {pct(s.analysis?.bounds.lower)}.</>,
    enter: (s) => s.mark("worlds") },
  { route: "/reality?mode=boundary", title: "7 · Contrasting feasible worlds",
    body: () => <>Closest to the decision boundary: one hypothetical answer separates a world that meets the target from one that fails it. Both are independently verified.</> },
  { route: "/tipping", title: "8 · The tipping point",
    body: (s) => <>The 80% target holds only if at least <b>{s.analysis?.counterexample.required_positive_missing}</b> of {s.analysis?.bounds.m} unknown outcomes are positive — <b>{pct(s.analysis?.counterexample.required_rate_among_missing)}</b> of non-respondents.</> },
  { route: "/", title: "9 · Qualified conclusion",
    body: (s) => <>Verdict: <b>{s.analysis?.verdict}</b>. The 98% is correct; the population conclusion is not established by the supplied evidence.</> },
  { route: "/reports", title: "10 · Export the findings",
    body: () => <>Download the reproducible Integrity Report as JSON, Markdown, CSV or print it. It records hashes, methods, assumptions and every calculation.</>,
    enter: (s) => s.mark("export") },
];

export function TourProvider({ children }: { children: ReactNode }) {
  const [active, setActive] = useState(false);
  const [step, setStep] = useState(0);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const inv = useInv();
  const nav = useNavigate();

  const begin = useCallback(async () => {
    await inv.loadDemo("aldermoor");
    setStep(0); setActive(true); nav(STEPS[0].route);
  }, [inv, nav]);

  const start = useCallback(() => {
    if (inv.hasUserWork) setConfirmOpen(true);
    else begin().catch((e) => inv.toast(e.message, "error"));
  }, [inv, begin]);

  const go = (i: number) => {
    const s = STEPS[i];
    s.enter?.(inv);
    setStep(i);
    nav(s.route);
  };

  const s = STEPS[step];
  return (
    <T.Provider value={{ active, step, start, stop: () => setActive(false) }}>
      {children}
      <Modal open={confirmOpen} onClose={() => setConfirmOpen(false)} title="Start the guided demo?"
        footer={<>
          <button className="btn-secondary" onClick={() => setConfirmOpen(false)}>Keep my investigation</button>
          <button className="btn-primary" onClick={() => { setConfirmOpen(false); begin().catch((e) => inv.toast(e.message, "error")); }}>Load demo</button>
        </>}>
        <p>The guided demo replaces the current claim, mapping and assumptions with the Aldermoor demonstration. Your uploaded files stay in the Data Workspace.</p>
      </Modal>
      {active && (
        <aside aria-label="Guided demo" className="fixed z-40 bottom-3 right-3 left-3 sm:left-auto sm:w-[380px] card shadow-lg">
          <div className="flex items-center justify-between px-4 pt-3">
            <span className="label">Guided demo · step {step + 1} of {STEPS.length}</span>
            <button className="btn-ghost btn-sm" onClick={() => setActive(false)} aria-label="Exit guided demo"><X size={15} /></button>
          </div>
          <div className="h-1 mx-4 mt-2 bg-subtle rounded"><div className="h-1 bg-brand rounded transition-all" style={{ width: `${((step + 1) / STEPS.length) * 100}%` }} /></div>
          <div className="px-4 py-3" aria-live="polite">
            <h2 className="h-sec">{s.title}</h2>
            <p className="text-[0.8125rem] text-ink2 mt-1">{s.body(inv)}</p>
          </div>
          <div className="flex items-center justify-between gap-2 px-4 pb-3">
            <button className="btn-ghost btn-sm" onClick={() => { go(0); }} aria-label="Restart guided demo"><RotateCcw size={14} />Restart</button>
            <div className="flex gap-2">
              <button className="btn-secondary btn-sm" disabled={step === 0} onClick={() => go(step - 1)}><ChevronLeft size={14} />Back</button>
              {step < STEPS.length - 1
                ? <button className="btn-primary btn-sm" onClick={() => { STEPS[step].onNext?.(inv); go(step + 1); }}>Next<ChevronRight size={14} /></button>
                : <button className="btn-primary btn-sm" onClick={() => setActive(false)}>Finish</button>}
            </div>
          </div>
        </aside>
      )}
    </T.Provider>
  );
}
