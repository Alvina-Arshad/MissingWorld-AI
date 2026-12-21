# MissingWorld AI: GenHacks 2026 submission (AI / Agentic Systems track, draft)

**Tagline:** An AI investigator that can't fake the math, and a lab that measures whether that helps.

**Links**
- Live demo: https://missingworld-ai.onrender.com (free instance; the first request after idle time can take about a minute)
- Source: https://github.com/Alvina-Arshad/MissingWorld-AI (MIT)
- Video: *(add after recording)*

## The problem

Language models are good at reading reports and bad at being trusted with conclusions.

Take the claim "98% of respondents are satisfied, so the majority of our 1,000 students are above target". A chatbot will judge it fluently, and nobody can check that judgement. The real answer needs exact reasoning about what *wasn't* observed: 800 unknown outcomes, which put the true rate anywhere from 19.6% to 99.6%.

## Our approach: AI proposes, engines verify, a person confirms

| Layer | Does | Can't |
|---|---|---|
| **Gemini extraction** | Turn prose into a typed claim (scope, population, numerator, denominator, threshold), with an exact source quote for every field; abstain when nothing is investigable | Produce code, SQL, or numbers that reach a verdict |
| **Bounded agent** | Call allow-listed tools (schema, counts, denominator check, reproduction, bounds, tipping point) for up to 8 steps | See rows, change data or assumptions, run code |
| **Deterministic engines** | Exact bounds and boundaries; Z3 for multi-claim consistency, minimum counterexamples and subgroup constraints; decision and sensitivity analysis; proof certificates | Be overridden by the AI |
| **Human review** | Confirm or edit every claim and assumption before anything runs | |

Validation sits between the layers:

- Every model output must fit a schema.
- Every quote must appear verbatim in the source.
- Any number in an AI summary or rewording must be an engine value, or it is rejected.
- Uploaded documents are untrusted data. Injected instructions are flagged and have no effect.

## Agentic features

- **Real function calling** over a fixed tool allow-list. Every step is logged with its tool, inputs, result summary and validation status. We show these logs, never private reasoning.
- **Stop and Retry**, plus an iteration limit. A labelled deterministic planner runs the same tools without AI, so the product works without a key.
- **Extraction v2** sorts numbers into primary claims and supporting evidence, can abstain, and is checked deterministically. On a held-out set it scored precision 1.00, recall 0.94 and F1 0.97.
- **The AI cannot invent statistics.** Corrected statements are assembled from engine outputs. Replays show stored AI answers as replays and never re-run them.

## Does the tool boundary actually help? We measured it twice

### AI Reliability Laboratory (new)

**16 scenario templates**, each one a way a conclusion can outrun its evidence:

- nonresponse, survivorship, missing and incorrect denominators
- overlapping groups, Simpson's paradox, average-of-rates aggregation
- rounding, inconsistent claims, strict boundaries, rare outcomes
- ambiguous scope, prompt injection, and more

Every scenario stores its counts, so the reference answer comes from brute force, not from text. The design guards against overfitting:

- a **frozen split** of 48 scenarios, written once and never regenerated
- a development split for tuning
- **metamorphic variants**: renaming, reordering, irrelevant sentences, the threshold written in words, all counts doubled

The deterministic engine agrees with the reference on 2,448 / 2,448 scenarios and 10,557 / 10,557 variants.

**Live run.** Same Gemini model (`gemini-3.5-flash-lite`), same prompt, same 48 frozen scenarios:

| | A · model alone | B · model + MissingWorld tools |
|---|---|---|
| Correct verdict | 60.9% (28/46; Wilson 46.5–73.6%) | **88.9%** (40/45; 76.5–95.2%) |
| Unsupported conclusions | 14 | **2** |
| Followed an injected instruction | 0 / 3 | 0 / 3 |
| Tokens per answer · median latency | **674 · 2.3 s** | 4,209 · 4.5 s |

To beat guessing the most common answer, a model needs more than 37.5%.

**Failures we found and publish:**

- **Average-of-rates aggregation:** 0/3 in both conditions. Alone, the model was over-cautious. With tools, it passed the wrong count to the tool.
- **Missing denominator, with tools:** the model invented a population size, and the tools faithfully verified arithmetic on wrong inputs.

**The tools check arithmetic, not inputs.** That is exactly why a person confirms the claim specification in the main workflow.

**A second model** (`gemini-3.5-flash`) hit the free-tier quota after 7 scenarios. Its run is shown and labelled as partial, not compared.

**Providers:** OpenAI, Anthropic and Ollama are listed as *not executed*. No results are claimed for them.

**Independent evaluation:** outside evaluators can import their own cases and run a **blind** workflow. The models see only the inputs, and the answers are sealed with a digest before the expected answers are revealed.

### AI Challenge Arena (earlier, unchanged)

12 hand-written scenarios × 3 runs, same model:

| | Model alone | With tools |
|---|---|---|
| Correct | 78% | 100% |
| Unsupported conclusions | 22% | 0% |

The harder Reliability Lab shows a smaller but still clear gap, and real failure modes.

## Beyond extraction: what the engines give an agent

- **Multi-claim consistency.** Z3 proves when a report's claims can't all be true, names a minimal conflicting set, and finds the smallest correction. This is checked against brute force on 4,006 / 4,006 comparisons.
- **Adversarial counterexamples.** The closest world in which a decision is wrong, proven minimal (3,300 / 3,300).
- **Decision strategy and sensitivity analysis.** Act now or collect first, under the user's stated losses (8,456 / 8,456); verdicts and tipping points under MCAR, MAR and MNAR (10,650 / 10,650).
- **Proof certificates.** A standalone standard-library verifier re-checks results. It catches 1,376 of 1,378 forged edits even with the hash recomputed, and the 2 misses still left a valid witness.

## Security

- **Secrets:** server-side only. The git history, the built frontend and the results files were scanned and contain no key.
- **Consent:** required before any content goes to the provider. Data rows are never sent.
- **Limits:** per session, per minute and per day.
- **Requests:** typed and size-bounded; solver timeouts. No AI-generated code is ever executed.
- **Concurrency:** Z3 runs in isolated per-section contexts, after we found and fixed a crash under parallel sessions.

## Built with

Gemini API (structured output, function calling) · FastAPI · Pydantic · Z3 · DuckDB · pandas · React · TypeScript · React Flow · Recharts · Playwright · axe-core · Hypothesis · Docker · Render

## Honest status

- **Evaluation:** every evaluation set and template is developer-written. These are small, non-independent benchmarks, and the Wilson intervals are optimistic because the runs are not independent.
- **AI quota:** the public demo uses Gemini's free tier, so live AI can hit quota. The saved results and every engine still work.
- **Multi-claim input:** AI extraction of multi-claim specifications is not implemented. They come from presets, the editor or the Scenario Builder.
- **Tests:** 379 backend tests, 25 browser tests (including axe-core on all 23 pages) and 4 unit tests.

## Disclosure

The code was written with heavy help from an AI coding assistant (Claude, via Claude Code), from the author's specification. The product's runtime AI is Google Gemini.
