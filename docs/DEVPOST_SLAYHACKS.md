# MissingWorld AI: SLAY HACKS 2026 submission

**Tagline:** See what your data doesn't show.

## Inspiration

A university reports that 98% of students are satisfied, above its 80% target. The 98% is real: 196 of 200 respondents said yes. But 800 students never answered.

Using only what was observed, the true rate could be anywhere from 19.6% to 99.6%. The headline is correct, and the conclusion still isn't supported.

Reports, dashboards and AI evaluations make this jump all the time. It's hard to spot, because every number you *can* check is right.

## What it does

MissingWorld AI investigates the evidence you don't have.

1. **AI Claim Investigator.** Gemini reads a report and pulls out measurable claims as a typed specification: population, numerator, denominator, threshold and assumptions. Every field is tied to an exact quote. It flags the jump from "respondents" to "all students". A person confirms or corrects each claim.
2. **Statistical verification.** Two independent engines, pandas and DuckDB, reproduce the statistic. Duplicates, unmatched records and invalid values are handled openly and listed.
3. **Population Explorer.** Shows coverage against a reference population and separates missing *outcomes* from missing *records*, by subgroup.
4. **Reality Split.** This is the signature screen. It builds two concrete, record-level worlds that both agree with every observation. One meets the decision threshold and one fails it. Each world is re-verified independently and can be exported.
5. **Minimum counterexample and Tipping Point Lab.** These find the exact integer boundary: 604 of 800 unknowns must be positive (75.5%). With 603, the decision fails. With subgroup constraints, Z3 finds the boundary, and the closed form cross-checks it.
6. **Decision Robustness.** Classifies the conclusion across the assumption ranges you state: robustly supported, robustly contradicted, sensitive, or not evaluable.
7. **Evidence Graph and Integrity Report.** A claim-to-evidence dependency graph, and an exported reproducible report (JSON, Markdown, CSV or print) with input hashes and every assumption.
8. **Guided demo.** Walks through all of this in about 90 seconds on live application state.

## How we built it

- **Frontend:** React, TypeScript, Vite, Tailwind, React Flow and Recharts.
- **Backend:** FastAPI, Pydantic, pandas, DuckDB and Z3.
- **AI:** The Gemini REST API with response schemas.
- **Engines:** All decision arithmetic uses exact rational numbers.
- **Testing:** Hypothesis property tests compare the engines with brute-force enumeration. Playwright and axe-core test the UI.

## Responsible AI

- The AI only handles language. It never computes the final numbers, and it never writes code or SQL.
- Uploaded documents are treated as untrusted data. A test document full of injected instructions gets flagged, and it has no effect.
- Consent comes before any AI call, and dataset rows are never sent.
- Saved demo extractions are labelled *not AI*.
- Alternative worlds are always labelled hypothetical, never predictions.

## Real-world impact

MissingWorld applies anywhere a sample statistic becomes a population decision: survey-based funding decisions, service-level reports, clinical follow-up, and AI model evaluations where only some outputs were graded. On real public data (UCI Student Performance with simulated outcome-dependent non-response), the respondent-based conclusion was wrong in 500 of 500 replications. MissingWorld's bounds contained the hidden truth every time.

## Challenges

- **Exact integer boundaries.** Getting strict and non-strict inequalities right at the integer boundary, and never quietly clamping an impossible threshold.
- **Visualisation.** Making alternative worlds honest: exact counts, no misleading rounding, and every world re-verified.
- **AI boundary.** Keeping the AI useful while making sure it can't change the analysis.

## What we're proud of

- **Brute-force agreement:** 1,000 of 1,000 random decision cases match exhaustive enumeration.
- **Solver agreement:** 500 of 500 subgroup problems match exhaustive enumeration.
- **A reproducible artifact:** every investigation ends in something you can check, not a chat transcript.

## What's next

- An evidence-collection optimiser (which follow-ups would settle the decision fastest).
- More providers, including a local model.
- More public datasets.
- Richer constraints.

## Honest status

- **Live AI:** needs a Gemini key on the server. On 12 developer-authored documents, live extraction found every gold claim (recall 1.00), but precision was 0.42. Every claim is therefore confirmed by a person. The free Gemini tier allows about 20 requests a day.
- **Deployment:** no working public deployment yet. See `docs/DEPLOYMENT.md`. Source: https://github.com/Alvina-Arshad/MissingWorld-AI
- **Development:** built with the help of an AI coding assistant. See the README disclosure.

## Built with

react · typescript · vite · tailwindcss · react-flow · recharts · python · fastapi · pydantic · pandas · duckdb · z3 · gemini · playwright · hypothesis · docker
