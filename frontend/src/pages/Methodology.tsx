import { PlayCircle } from "lucide-react";
import type { ReactNode } from "react";
import { useTour } from "../components/Tour";
import { Card, PageHeader } from "../components/ui";

function S({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return <Card title={title} id={id}><div className="text-[0.875rem] leading-relaxed grid gap-2 max-w-3xl">{children}</div></Card>;
}
const M = ({ children }: { children: ReactNode }) => <code className="kbd">{children}</code>;

export default function Methodology() {
  const tour = useTour();
  return (
    <div className="max-w-[1000px] mx-auto">
      <PageHeader title="Help & Methodology" subtitle="What MissingWorld computes, what it assumes, and who is responsible for what."
        actions={<button className="btn-primary" onClick={tour.start}><PlayCircle size={15} />Start guided demo</button>} />
      <div className="grid gap-4">
        <S id="m-obs" title="Observed statistics">
          <p>For a binary outcome, the observed proportion is <M>y / n</M>: <M>y</M> positive outcomes among <M>n</M> unique individuals with a valid outcome who match the reference population. It is computed twice — with pandas and with parameterised DuckDB SQL — and compared to the reported value within half a unit of its stated precision.</p>
        </S>
        <S id="m-cov" title="Population coverage and missing outcomes">
          <p><M>N</M> is the size of the known reference population, <M>m = N − n</M> the number of individuals whose outcome is unknown, and coverage is <M>n / N</M>. Unknown outcomes include missing <i>records</i> (never observed), missing <i>values</i> (blank), invalid values and conflicting duplicates. Without a reference list or total, absent individuals cannot be counted.</p>
        </S>
        <S id="m-bounds" title="Identification bounds">
          <p>Without any assumption about the unknown outcomes, the population proportion lies in <M>[ y / N , (y + m) / N ]</M>. These worst-case bounds are exact for a finite population and are due to Manski's partial-identification framework. They are <b>not</b> confidence intervals: they describe what the data cannot rule out, not sampling error. A Wilson sampling interval is shown separately and is valid only under simple random sampling.</p>
          <p>For bounded numeric outcomes in <M>[a, b]</M>, the population mean lies in <M>[(Σobs + m·a)/N, (Σobs + m·b)/N]</M>.</p>
        </S>
        <S id="m-tip" title="Tipping points and minimum counterexamples">
          <p>A world with <M>k</M> positive unknown outcomes has population rate <M>(y + k)/N</M>. For a decision <M>rate ≥ t</M>, the minimum satisfying count is <M>k* = ⌈tN − y⌉</M>; for a strict inequality it is <M>⌊tN − y⌋ + 1</M>. If <M>k* ≤ 0</M> the decision is guaranteed; if <M>k* &gt; m</M> it is impossible — never clamped and reported as feasible. Thresholds are converted to exact rationals from their decimal form (0.8 → 4/5). The minimally sufficient and closest failing worlds sit at <M>k*</M> and <M>k* − 1</M>; the distance metric is the number of unknown outcomes set positive, relative to an all-negative baseline. Tipping-point analysis is an established sensitivity technique (e.g. Yan, Lee &amp; Li, 2009).</p>
        </S>
        <S id="m-z3" title="Constraint solving">
          <p>With subgroup constraints, each group <M>g</M> receives an integer <M>x_g ∈ [⌈r_min·m_g⌉, ⌊r_max·m_g⌋]</M>. Boundary worlds and allocations are found with the Z3 SMT solver's Optimize engine (de Moura &amp; Bjørner, 2008) and every solution is independently re-verified with exact integer arithmetic and cross-checked against the closed form. Infeasible constraint sets (e.g. a rate with no integer count) are reported, not repaired.</p>
        </S>
        <S id="m-sens" title="Sensitivity analysis and missingness assumptions">
          <p>Decision Robustness evaluates the decision at both ends of a user-specified range of positive rates among unknown outcomes. MCAR, MAR and MNAR scenarios (Rubin, 1976; Little &amp; Rubin, 2019) are labelled illustrative; the MNAR rows use a δ-adjusted pattern-mixture device. No probabilities are assigned to alternative worlds because no probability model is assumed. A conclusion supported under one assumption is never labelled universally robust.</p>
        </S>
        <S id="m-resp" title="Responsibilities: AI vs deterministic engines">
          <p><b>AI (Gemini, optional):</b> extracts claims, scope, denominators, thresholds and assumptions from untrusted documents; suggests column mappings; runs a bounded tool-calling investigation; explains computed results. Output is validated against a schema, quotes are checked verbatim against the source, suggested columns against the real schema, and numbers in explanations against tool results.</p>
          <p><b>Deterministic engines:</b> every number, bound, world, tipping point, verdict and report. AI-generated code or SQL is never executed; claims are compiled from a restricted typed specification into parameterised calculations. A human must confirm the specification before verification.</p>
        </S>
        <S id="m-lim" title="Limitations">
          <ul className="list-disc ml-5 grid gap-1">
            <li>Supported claim types: binary proportions, counts, threshold comparisons, two-group proportion comparisons, and means with known finite outcome limits.</li>
            <li>Worst-case bounds are often wide; they show what the evidence alone supports, and narrower conclusions require explicit, justified assumptions or more data.</li>
            <li>Correctness of the reference population (who belongs to it) is the user's responsibility.</li>
            <li>Causal claims are flagged for review; association never establishes causation.</li>
            <li>MissingWorld is decision support, not a statistical, legal or scientific certification service, and must not be used to make automatic decisions about individuals.</li>
          </ul>
        </S>
        <S id="m-ref" title="References">
          <ul className="list-disc ml-5 grid gap-1 text-[0.8125rem]">
            <li>Manski, C. F. (1989). Anatomy of the selection problem. <i>Journal of Human Resources</i>, 24(3), 343–360.</li>
            <li>Manski, C. F. (2003). <i>Partial Identification of Probability Distributions</i>. Springer.</li>
            <li>Rubin, D. B. (1976). Inference and missing data. <i>Biometrika</i>, 63(3), 581–592.</li>
            <li>Little, R. J. A., &amp; Rubin, D. B. (2019). <i>Statistical Analysis with Missing Data</i> (3rd ed.). Wiley.</li>
            <li>Rosenbaum, P. R. (2002). <i>Observational Studies</i> (2nd ed.). Springer.</li>
            <li>Yan, X., Lee, S., &amp; Li, N. (2009). Missing data handling methods in medical device clinical trials. <i>Journal of Biopharmaceutical Statistics</i>, 19(6), 1085–1098.</li>
            <li>Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference. <i>JASA</i>, 22(158), 209–212.</li>
            <li>de Moura, L., &amp; Bjørner, N. (2008). Z3: An efficient SMT solver. <i>TACAS</i>, LNCS 4963, 337–340.</li>
            <li>Cortez, P., &amp; Silva, A. (2008). Using data mining to predict secondary school student performance. <i>FUBUTEC</i>. Dataset: doi:10.24432/C5TG7T (CC BY 4.0).</li>
          </ul>
        </S>
      </div>
    </div>
  );
}
