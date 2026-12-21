# MissingWorld AI: SLAY HACKS 2026 submission (draft)

**Tagline:** See what your data doesn't show.

**Links**
- Live demo: https://missingworld-ai.onrender.com (free instance; the first request after idle time can take about a minute)
- Source: https://github.com/Alvina-Arshad/MissingWorld-AI (MIT)
- Video: *(add after recording, following `docs/DEMO_SCRIPT.md`)*

## Inspiration

A university reports that 98% of students are satisfied, comfortably above its 80% target. The 98% is real: 196 of 200 respondents said yes. But 800 students never answered.

Using only what was observed, the true rate for all 1,000 students could be anywhere from 19.6% to 99.6%. The target is met only if at least 604 of the 800 silent students are satisfied. The headline is correct. The conclusion still isn't supported.

Reports, dashboards and AI evaluations make this jump constantly. It is hard to catch, because every number you *can* check is right. We wanted a tool that checks the part you can't see.

## What it does

MissingWorld AI investigates the evidence you don't have. An AI reads the report, exact engines do the reasoning, and a person stays in charge.

**Investigate**

- **AI Claim Investigator.** Gemini turns a report into typed claims (population, numerator, denominator, threshold), each tied to an exact quote. It catches the jump from "respondents" to "all students". A person confirms every claim before anything runs.
- **Statistical verification.** pandas and DuckDB independently reproduce the statistic.
- **Reality Split.** Two concrete, record-level worlds that both agree with every observation, one meeting the target and one failing it. Each is re-verified.
- **Multi-Claim Reality Engine.** Reports make several claims at once. Z3 checks whether one population can make them all true. If not, it names the smallest set of conflicting claims and the smallest correction. Example: "600 engineers at 90%, 400 operations staff at 50%, 85% overall" is impossible, because the groups imply 74%.

**Analyse**

- **Adversarial Evidence.** The closest world, consistent with every answer, in which the decision is wrong, proven minimal. For the university: 178 changed answers in one faculty.
- **Sensitivity Laboratory.** The verdict under each missing-data assumption (worst case, MCAR, MAR, MNAR), with the exact tipping points where it flips.

**Decide**

- **Decision Strategy.** Approve now, reject now, or collect more evidence first, compared by worst-case loss under the user's own costs.
- **Evidence Collection Optimizer.** Which follow-ups give the largest *guaranteed* reduction in uncertainty for a budget.
- **Evidence Repair Studio.** Rewrites an unsupported conclusion as one the evidence supports. Every number comes from the engine.

**Prove**

- **Proof Certificates.** Any result exports as a certificate that a standalone script, using only Python's standard library, re-checks with exact arithmetic. Change one number and verification fails, even if the hash is recomputed.
- **Evidence Dependency Graph.** Traces every result to its sources and assumptions, and flags results that went stale.
- **Integrity Report and Investigation Replay.** A reproducible record of the whole investigation.

**Research**

- **AI Reliability Lab and AI Challenge Arena.** Do verified tools make an AI more reliable? We measured it (below).
- **Scenario Builder.** Build a fictional report from subgroup numbers and watch the solver find the contradiction.

A **guided demo** walks through all of this in eight steps on live application state.

## How we built it

- **Frontend:** React, TypeScript, Vite, Tailwind, React Flow and Recharts. 23 pages, keyboard accessible, tested with axe-core.
- **Backend:** FastAPI, Pydantic, pandas, DuckDB and the Z3 solver. All decision arithmetic uses exact rational numbers.
- **AI:** Gemini with response schemas and function calling, server-side only.
- **Engine checks:** each engine is checked against an independent brute-force reference:

| Engine | Agreement with the reference |
|---|---|
| Multi-claim | 4,006 / 4,006 |
| Adversarial | 3,300 / 3,300 |
| Decision | 8,456 / 8,456 |
| Sensitivity | 10,650 / 10,650 |
| Earlier core engines | 1,000 / 1,000, 500 / 500, 900 / 900 |

- **Tests:** 379 backend tests, including property-based and concurrency tests; 25 browser tests; 4 unit tests.

## Responsible AI

- The AI handles language only. It never computes the final numbers, and it never writes code or SQL that runs.
- Uploaded documents are treated as untrusted data. Injected instructions are flagged and have no effect.
- The user consents before any AI call, and data rows are never sent.
- Saved results are labelled as saved, never shown as live.
- Alternative worlds and counterexamples are always labelled hypothetical, never predictions.
- Certificates say what they prove and what only the solver established. A hash is not presented as a signature.

## Real-world impact

MissingWorld applies anywhere a sample statistic becomes a population decision:

- survey-based funding
- service-level reports
- clinical follow-up
- quality audits
- AI model evaluations where only some outputs were graded

We tested it on three public datasets (UCI Student Performance, Adult and Bank Marketing; CC BY 4.0) with simulated non-response:

- Under outcome-dependent masks, the respondent-based conclusion was wrong in **every** replication: 500 of 500 for Student Performance, and 250 of 250 each for Adult and Bank.
- MissingWorld's bounds contained the hidden truth every time, and it never gave a confident wrong answer.

The masks are simulations on complete data. They say nothing about how any real organisation reported.

## Challenges

- **Strictness at the integer boundary.** Getting strict and non-strict inequalities exactly right, and treating rounded percentages as intervals, not equalities.
- **Proofs a sceptic can check.** Farkas certificates for conflicts, witness worlds for feasibility, and honest labels for what only the solver knows.
- **A real concurrency bug.** Z3's shared context was corrupted by garbage collection on other threads, which crashed the server under parallel sessions. We gave each solver section its own context, added a strict mode that fails any unguarded use, and added a concurrency test.
- **Honest answers can be unexciting.** "Not established" is often the correct verdict. We built the decision, sensitivity and optimizer tools so that it comes with a next step.

## What we're proud of

- **Engines that agree with brute force:** 26,412 comparisons across the four P2 engines, with zero disagreements.
- **Certificates that catch forgery:**
  - 700 certificates, no genuine one fails.
  - 1,376 of 1,378 forged edits caught, even with the hash recomputed.
  - The 2 misses changed a witness into another valid witness. We report them rather than hide them.
- **Measured AI reliability.** The same Gemini model on 48 frozen scenarios was correct 61% of the time alone and 89% with MissingWorld's tools. Its unsupported conclusions fell from 14 to 2. This is a small, developer-written benchmark, and the tools cost about 6× the tokens.

## What's next

- Independent evaluation cases from outside authors. The blind import workflow is ready.
- More AI providers, including a local model.
- Signed certificates, persistent investigations and accounts.

## Honest status

- **Evaluation:** every benchmark and evaluation set was written by the developer. None is independent validation.
- **AI quota:** the public demo uses Gemini's free tier, so live AI can run out of quota. Every engine, saved result and demo keeps working without it.
- **Decision search:** the Decision Strategy search is exact only up to 20,000 plans. Larger problems use a labelled approximate search.
- **Development:** built with heavy help from an AI coding assistant (Claude, via Claude Code), from the author's specification. See the README disclosure.

## Built with

react · typescript · vite · tailwindcss · react-flow · recharts · python · fastapi · pydantic · pandas · duckdb · z3 · gemini · playwright · axe-core · hypothesis · docker · render
