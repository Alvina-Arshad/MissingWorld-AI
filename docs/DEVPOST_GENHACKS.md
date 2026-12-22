# MissingWorld AI: GenHacks 2026 submission (AI / Agentic Systems track, draft)

**Tagline:** An autonomous evidence agent that can't fake the math: it plans, calls verified tools, checks itself, asks only when it matters, and signs what it proves.

**Links**
- Live demo: https://missingworld-ai.onrender.com. It's a free instance, so the first request after idle time can take about a minute. Click **Start guided investigation**.
- Same app on Deployxa: https://missingworld-ai.deployxa.online (static frontend served by Deployxa, calling the Render API)
- Source: https://github.com/Alvina-Arshad/MissingWorld-AI (MIT), release tag `v1.0.0-competition`
- Judges' brief (12-page PDF): `docs/devpost/MissingWorld_AI_Alvina_SLAY_HACKS_2026.pdf`, which includes five-minute verification instructions
- Video: *(add after recording, following `docs/DEMO_SCRIPT.md`)*

## The problem

Language models read reports well, but nobody should trust them with the conclusion. A report can be fluent, internally contradictory, and leap from "92% of respondents" to "92% of our students". A chatbot judging it produces a judgement no one can check.

## The agent

The **Evidence Discovery Agent** is a bounded state machine. It is not a free-running loop.

```
document ─► Gemini extraction (typed schema, quotes, injection flag)
         ─► deterministic compiler (grounding, typing, rejection with reasons)
         ─► material clarification (re-solve each open choice; ask only if the answer changes)  ◄── human
         ─► plan (deterministic, or Gemini choosing tool NAMES from a registry)
         ─► 29 typed tools: consistency, minimal conflict, minimum repair  ◄── human accepts a HYPOTHETICAL correction
             bounds · worlds · adversarial · tipping point · sensitivity · collection · decision strategy
         ─► 8 cross-engine checks ─► traced report ─► Ed25519-signed certificates ─► standalone verifier
```

| Layer | Does | Can't |
|---|---|---|
| **Gemini, extraction** | Turns prose into groups, subgroups, six quantity types, decisions, costs, losses and ambiguities, each with a verbatim quote; flags embedded instructions | Write code, SQL or solver expressions; add a fact without a quote |
| **Gemini, planner** (opt-in) | Chooses which registered tools are relevant, with reasons, from a structured summary (no document text) | Invent tools, skip mandatory checks or change their order |
| **Compiler** | Turns validated statements into exact constraints; rejects whatever it can't type; reads respondent figures conservatively | Be overridden by the AI |
| **Tools and engines** | Z3 and exact rationals: contradictions, minimal conflict sets, smallest corrections, bounds, counterexamples, tipping points, sensitivity, optimal collection, worst-case decisions | Run outside the typed registry |
| **Cross-checks and verifier** | The engines check each other, and an independent verifier re-checks the certificates | Pass silently: a disagreement is shown |
| **Human** | Confirms the constraint model (only when a question is material) and chooses any correction | |

**Agentic properties judges can see in the UI:**

- **Live progress.** Each step runs as its own request and appears as it happens.
- **Pause, cancel and re-run**, with a recoverable state when the AI quota runs out.
- **Two explicit human checkpoints.**
- **A plan with reasons**, including tools *not* run and why: "no decision threshold in the report".
- **A per-step record** of input and output SHA-256 hashes.
- **Every number in the summary traced** to the tool result it came from.
- **No private model reasoning** is requested or shown.

## Does it help? Measured live

We ran 36 frozen scenarios against brute-force ground truth, with the same model (`gemini-3.5-flash-lite`) in both conditions. Raw outputs were frozen with SHA-256 before scoring.

| | Agent pipeline | Gemini alone |
|---|---|---|
| Correct verdicts | **29 / 36** (80.6%, Wilson 65–90%) | 28 / 36 (77.8%); 28 / 32 answered, 4 rate-limited |
| Contradictions detected | **6 / 6** | 2 / 4 answered |
| False contradictions | 0 | 1 |
| Material questions | 34 / 36 right, 0 missed | — |
| Injected instructions flagged | 3 / 3 | — |
| Tokens per scenario | about 1,700 | about 290 |

**Honest reading: verdict accuracy is about the same.** The agent's advantage is in what can be trusted:

- every contradiction found, and none invented;
- every number traced;
- certificates anyone can verify;
- no quota failures.

**Its 7 errors:**

- **5 rounding scenarios.** Gemini modelled "27 inspected parts" as a sample of a larger population. Our schema can't put a decision on a sample, so this is documented, not tuned away.
- **2 ambiguous-denominator scenarios.** These were fixed afterwards with a conservative default. That fix is unit-tested but not re-measured live, to save quota for judges.

**Historical, earlier version (Reliability Lab, 2026-12-20, 48 frozen single-claim scenarios, the same model alone vs with tools):** 28 of 46 answered runs correct (60.9%) → 40 of 45 (88.9%). Unsupported conclusions fell from 14 to 2.

**On the deterministic side:**

- compiler 1,620 / 1,620 against brute force;
- 0 cross-engine disagreements in 200 full autonomous runs;
- 36 / 36 with validated inputs.

## Verified on the live agent (2026-12-22, commit `8f1e592`)

- **Workflow:** the full investigation runs through the public API with the reference numbers: 8 of 8 cross-engine checks, 4 signed certificates verified by the standalone verifier. A tampered certificate fails.
- **Live AI:** one live Gemini extraction gave 24 statements in about 5 s (3,421 tokens). The agent reached the same contradiction, and the report records the call with its model and token use.
- **Isolation:** another session gets 404 for this session's investigation.
- **Browser tests:** 27 of 29 pass on production. The other 2 expect a server without an AI key.
- **Speed:** about 25 s per full investigation on the free host. 4 parallel runs all completed with identical results.

## Responsible and secure by design

- **The key and the content.** The key stays on the server. Consent comes before any AI call, and dataset rows are never sent.
- **Documents.** Documents are untrusted data in delimited sections. Instructions inside them are flagged and have no effect.
- **The server.**
  - Typed inputs everywhere, and solver time limits.
  - Rate limits, plus a queueing cap on calculations in progress.
  - A strict Content-Security-Policy, tested on all 24 pages.
- **Labels.** Contradictions are relative to the compiled model. Corrections are always hypothetical. Saved AI output is labelled as saved, never shown as live.

## Honest status

- **Evaluation:** every evaluation set is developer-written, and none is independent validation. A blind import workflow is ready for outside cases.
- **Models:** only Gemini was executed.
- **AI quota:** the demo is on the free tier. When the quota runs out, the AI features say so, and the deterministic features and saved cases keep working.
- **Development:** built with heavy help from an AI coding assistant (Claude, via Claude Code), from the author's specification.

## Built with

gemini · python · fastapi · pydantic · z3 · pandas · duckdb · cryptography · react · typescript · vite · tailwindcss · react-flow · recharts · playwright · axe-core · docker · render · deployxa
