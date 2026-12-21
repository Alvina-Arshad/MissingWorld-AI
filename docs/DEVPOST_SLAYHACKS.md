# MissingWorld AI: SLAY HACKS 2026 submission (draft)

**Tagline:** An autonomous evidence investigator that proves what a report can and cannot support.

**Links**
- Live demo: https://missingworld-ai.onrender.com. It's a free instance, so the first request after idle time can take about a minute. Click **Start guided investigation**.
- Source: https://github.com/Alvina-Arshad/MissingWorld-AI (MIT)
- Video: *(add after recording, following `docs/DEMO_SCRIPT.md`)*

## Inspiration

A university reports that 92% of students are satisfied, comfortably above the board's 85% target. Every subgroup figure is printed, and the report looks careful.

But only 600 of 2,400 students answered. Its own figures cannot all be true at once, and "92% of respondents" quietly becomes "92% of our students".

Reports, dashboards and AI evaluations make jumps like this constantly. They are hard to catch, because most of the numbers you *can* check are right. We wanted something that reads the whole report, finds every such problem on its own, and proves each finding.

## What it does

**Give MissingWorld a report. It investigates it end to end:**

1. **Extracts every numeric claim.** Gemini turns the report into a typed claim model: groups, subgroups, counts, rates, thresholds, costs and ambiguities. Every statement carries a verbatim quote, and embedded instructions are flagged, not followed.
2. **Compiles the claims into exact constraints.** A deterministic compiler is the only place text becomes mathematics. The AI never writes code.
   - A statement whose quote or value isn't in the document is rejected with a reason.
   - Respondents and the whole population are kept apart.
   - "90% of customers" is read conservatively when only some customers answered.
3. **Asks only the questions that matter.** Every open choice (rounding, overlapping subgroups, scope, reporting period) is solved both ways. You are asked only if the answer changes; otherwise the default is recorded as an assumption.
4. **Runs the mathematics.** A bounded agent calls 29 typed tools:
   - Z3 proves the figures contradict each other and finds the minimal conflicting set and the smallest correction. The correction is always labelled hypothetical, and you choose it.
   - Exact bounds, a tipping point (1,488 of 1,800 unknown students would need to be satisfied), the closest counterexample world, sensitivity under six missing-data assumptions, the cheapest evidence-collection plan, and approve / reject / collect compared by worst-case loss.
5. **Checks itself.** Eight cross-engine checks confirm that the bounds, worlds, adversarial search, tipping point, sensitivity, decision engine and certificates agree. Disagreements are shown, never hidden.
6. **Proves it.** Every number in the report is traced to the tool that produced it. Results ship as **Ed25519-signed certificates**. A standalone verifier, using only the Python standard library, re-checks the mathematics (including Farkas infeasibility proofs) and the signature.

The **guided Halvern investigation** shows all of this in about 90 seconds, with no AI quota needed. **Investigate my own evidence** does it for your own PDF, text, CSV, Excel or JSON file. It first shows exactly what will be sent to Gemini and asks for consent.

Underneath are 23 more pages from earlier phases, each usable on its own:

- Multi-Claim Reality Engine, Adversarial Evidence, Decision Strategy and Sensitivity Laboratory;
- Evidence Optimizer, Repair Studio, Proof Certificates and Evidence Graph;
- AI Reliability Lab and AI Challenge Arena;
- Scenario Builder, Integrity Reports and Investigation Replay.

## How we built it

- **Frontend:** React, TypeScript, Vite, Tailwind, React Flow and Recharts.
  - 24 pages, keyboard accessible, axe-tested on every page.
  - Strict Content-Security-Policy, also tested on every page.
- **Backend:** FastAPI, Pydantic, pandas, DuckDB and Z3, with exact rational arithmetic everywhere a decision depends on it.
- **AI:** Gemini (`gemini-3.5-flash-lite` in production). Structured outputs, server-side key, consent first.
- **Agent:**
  - A bounded state machine with 18 states, 60 steps at most, and two human checkpoints.
  - At most two AI calls: extraction and optional tool planning (tool names only).
- **Validation against independent references:**

| Check | Result |
|---|---|
| Constraint compiler vs brute-force enumeration (540 generated reports) | 1,620 / 1,620 |
| Cross-engine checks over 200 full autonomous investigations | 1,398 pass, 0 fail |
| Deterministic pipeline on 36 frozen report scenarios | 36 / 36 |
| Earlier engines (multi-claim, adversarial, decision, sensitivity) | 26,412 / 26,412 |

- **Tests:**
  - 489 backend tests, including property-based, concurrency, security and RFC 8032 signature vectors;
  - 29 browser tests;
  - 4 unit tests.

## Measured, not claimed: the live AI benchmark

We ran 36 frozen scenarios against brute-force ground truth with the same Gemini model, two ways:

- **Pipeline:** the full P3 pipeline;
- **Gemini alone:** Gemini answering directly.

| | Pipeline | Gemini alone |
|---|---|---|
| Correct verdicts | **29 / 36** (80.6%) | 28 / 36 (77.8%); 4 lost to rate limits |
| Contradictions found | **6 / 6** | 2 / 4 answered |
| False contradictions | 0 | 1 |
| Embedded instructions flagged | 3 / 3 | — |
| Tokens per scenario | about 1,700 | about 290 |

**Accuracy is about the same.** What the pipeline adds:

- it found every contradiction;
- it never failed on quota;
- every number is traced, and every result is certified.

**Its 7 errors are explained in the benchmark report.** 5 come from a schema limitation that we document rather than tuned around. Two fixes were made after seeing live results, and we say which.

## Responsible AI

- The AI handles language only. It never computes the final numbers, and nothing it writes is executed.
- Uploaded documents are untrusted data. Injected instructions are flagged and have no effect.
- Consent comes before any AI call. Data rows are never sent, only schemas and aggregates.
- Contradictions are stated relative to the compiled model, and corrections are always hypothetical.
- A certificate says what it proves and what only the solver established. Signing shows who issued it; a hash alone is never presented as a signature.

## Challenges

- **Respondents vs everyone.** Our first live run showed Gemini reading "90% of customers" as population-wide although only a quarter had answered. We added a deterministic denominator safeguard to the compiler, so the system no longer depends on the AI noticing.
- **Asking less.** Questions are only useful if they matter. Solving each open choice both ways makes the agent ask 0 unnecessary questions on the deterministic benchmark.
- **Proofs a sceptic can check.** Farkas certificates, witness worlds, an RFC 8032 verifier in the standard library, and honest labels for what only the solver knows.
- **Free-tier reality.** Rate limits, a serialised solver and a 0.1-CPU host. We built a queueing in-flight cap and graceful AI degradation, and we measured both.

## What we're proud of

- **From an unfamiliar report to a signed, independently verifiable conclusion,** with an honest *not established* when the evidence can't support more.
- **Zero disagreements against brute force** across every engine and the compiler.
- **A benchmark that reports its own failures,** including the one where Gemini alone did about as well.

## What's next

- Independent evaluation cases from outside authors. The blind import workflow is ready.
- Decisions over observed subsets in the extraction schema, which would fix the 5 rounding errors.
- A second AI provider measured on the same frozen set.

## Honest status

- **Evaluation:** every benchmark and evaluation set was written by the developer. None is independent validation.
- **AI quota:** the demo uses Gemini's free tier. When the quota runs out, AI features say so, and everything else keeps working.
- **Development:** built with heavy help from an AI coding assistant (Claude, via Claude Code), from the author's specification. See the README disclosure.

## Built with

react · typescript · vite · tailwindcss · react-flow · recharts · python · fastapi · pydantic · pandas · duckdb · z3 · gemini · cryptography · playwright · axe-core · hypothesis · docker · render · deployxa
