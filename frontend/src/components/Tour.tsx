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
  { route: "/investigator", title: "1 · An unsupported claim",
    body: () => <>The fictional <b>Aldermoor University</b> report says 98% of respondents are satisfied, then concludes the 80% target is exceeded for <i>all</i> students. The number may be right; the conclusion is what we test.</> },
  { route: "/investigator", title: "2 · AI reads the evidence",
    body: (s) => s.config?.ai.configured
      ? <>Press <b>Extract claims with AI</b> for a live Gemini extraction, or continue with the saved reference shown now. Every quote is matched against the source. Next confirms the claim for you: nothing is verified before review.</>
      : <>No AI key on this server, so the <b>saved reference extraction</b> is shown, labelled as such and never presented as live output. Next confirms the claim for you: nothing is verified before review.</>,
    onNext: (s) => { if (s.claim && s.claim.status !== "confirmed") s.updateClaim({ status: "confirmed", provenance: s.claim.provenance === "ai_extracted" ? "user_confirmed" : s.claim.provenance }); } },
  { route: "/verification", title: "3 · The 98% checks out",
    body: (s) => <>Pandas and DuckDB independently reproduce <b>{s.analysis?.verification.numerator}/{s.analysis?.verification.denominator}</b> = {pct(s.analysis?.verification.observed_value)}. But those respondents are only {pct(s.analysis?.missingness.coverage)} of the {s.analysis?.missingness.reference_total?.toLocaleString()} students.</> },
  { route: "/reality", title: "4 · Two realities, one dataset",
    body: (s) => <>Both worlds keep every observed answer and the student total. In one, satisfaction is {pct(s.analysis?.bounds.upper)}; in the other, {pct(s.analysis?.bounds.lower)}. Verdict: <b>{s.analysis?.verdict}</b>.</>,
    enter: (s) => s.mark("worlds") },
  { route: "/multiclaim", title: "5 · Claims that cannot all be true",
    body: () => <>A second fictional report: 600 engineers at 90%, 400 operations staff at 50%, and 85% overall. Z3 derives that the groups imply 74%, finds the conflicting claims and the smallest hypothetical repair.</> },
  { route: "/adversarial", title: "6 · The closest counterexample",
    body: () => <>Back to Aldermoor: the adversarial engine searches for the fewest changed answers among the unknowns that would flip the verdict, and proves no smaller change exists.</> },
  { route: "/decision", title: "7 · What should be done",
    body: () => <>The decision optimizer compares acting now with collecting more evidence first, using the worst-case loss over every world the evidence allows. It never assumes how the missing answers came out.</> },
  { route: "/certificates", title: "8 · Proof anyone can check",
    body: () => <>Issue a certificate and verify it with the standalone script, which imports only the Python standard library. Edit a number and verification fails. The Integrity Report is under Verify &amp; export.</>,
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
