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
9. **Evidence Collection Optimizer.** Answers "what should we collect next?" under a budget. Groups can have different costs, capacities, required minimums and priorities. Z3 finds the plan with the largest *guaranteed* reduction in uncertainty, without assuming what the new outcomes will show. It shows the before/after uncertainty corridor, the marginal value of one more observation, a budget curve, and whether a decision *could* become established. On Aldermoor, no follow-up plan smaller than 604 can establish the 80% target.
10. **Evidence Repair Studio.** Rewrites an unsupported conclusion as a statement the evidence supports. Every number in it comes from the engine and is checked again. The optional AI rewording is rejected if it adds or drops a single statistic.
11. **Investigation Replay.** A tamper-evident, hash-chained record of the whole investigation. Anyone can export it and verify it. Deterministic steps are re-computed. AI steps are shown as stored replays, never re-run.
12. **AI Challenge Arena.** The same Gemini model answers the same evidence twice: alone, and with MissingWorld's verified tools. Both are scored against brute-force ground truth.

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

MissingWorld applies anywhere a sample statistic becomes a population decision: survey-based funding decisions, service-level reports, clinical follow-up, and AI model evaluations where only some outputs were graded.

We tested it on three real public datasets (UCI Student Performance, Adult and Bank Marketing, all CC BY 4.0), with simulated non-response:

- Under outcome-dependent masks, the respondent-based conclusion was wrong in **every** replication: 500 of 500 for Student Performance, and 250 of 250 each for Adult and Bank.
- MissingWorld's bounds contained the hidden truth every time, and it never gave a confident wrong answer.

The masks are simulations on complete data. They say nothing about how any real organisation reported.

## Challenges

- **Exact integer boundaries.** Getting strict and non-strict inequalities right at the integer boundary, and never quietly clamping an impossible threshold.
- **Visualisation.** Making alternative worlds honest: exact counts, no misleading rounding, and every world re-verified.
- **AI boundary.** Keeping the AI useful while making sure it can't change the analysis.

## What we're proud of

- **Brute-force agreement:** 1,000 of 1,000 random decision cases match exhaustive enumeration.
- **Solver agreement:** 500 of 500 subgroup problems, and 900 of 900 evidence-collection plans, match exhaustive enumeration.
- **Tools change what the AI concludes.** In the AI Challenge Arena, the same model reached the correct verdict 78% of the time alone and 100% with MissingWorld's tools. Unsupported conclusions fell from 22% to 0%. This is a small, developer-written benchmark (12 scenarios × 3 runs), and the tools cost about 6× the tokens.
- **Better extraction, measured on held-out data.** On documents written before the new pipeline existed: precision 1.00, recall 0.94, F1 0.97 (v1 on the same documents: 0.71, 0.88, 0.79).
- **A reproducible artifact:** every investigation ends in something you can check and replay, not a chat transcript.

## What's next

- Independent evaluation data, written by people other than the developer.
- More providers, including a local model.
- Richer constraints (cross-group relations), and planning for follow-up non-response.
- Persistent, shareable investigations, with real accounts.

## Honest status

- **Live AI:** needs a Gemini key on the server. All evaluation sets are developer-authored and small (27 extraction documents, 12 Arena scenarios), so they aren't independent validation. Every extracted claim is still confirmed by a person. The public demo uses Gemini's free tier (default `gemini-3.5-flash-lite`), so its quota can run out.
- **Honest answers can be unexciting.** With most outcomes unknown and no confirmed assumptions, MissingWorld usually says *not established*. It never gave a confident wrong answer, but it rarely gives a confident right one either. The Optimizer then shows what evidence would settle it.
- **Deployment:** live at https://missingworld-ai.onrender.com (free Render instance; it sleeps when idle, so the first request can take about a minute). See `docs/DEPLOYMENT.md`. Source: https://github.com/Alvina-Arshad/MissingWorld-AI
- **Development:** built with the help of an AI coding assistant. See the README disclosure.

## Built with

react · typescript · vite · tailwindcss · react-flow · recharts · python · fastapi · pydantic · pandas · duckdb · z3 · gemini · playwright · axe-core · hypothesis · docker
