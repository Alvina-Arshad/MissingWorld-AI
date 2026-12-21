# MissingWorld AI

**Evidence Intelligence & Decision Integrity. See what your data doesn't show.**

Other AI tools explain the data you have. MissingWorld looks at the evidence you *don't* have. It challenges conclusions the data doesn't support and calculates what information you need next.

> What if everything your data tells you is correct, but your conclusion is still unsupported?

**Give it a report. It finds the claims, compiles them into exact constraints, asks only the questions that change the answer, runs the mathematics, checks its own engines against each other and hands back signed certificates anyone can verify.**

![Autonomous Investigation: a report with five hidden problems, investigated end to end](docs/screenshots/final/02-halvern-report-1440.png)

- **Live demo:** https://missingworld-ai.onrender.com (Render free tier; no API key needed to try it).
  - The first request after 15 idle minutes can take about a minute while the free instance wakes up.
  - Verified on 2026-12-21 (release `v2.0.0`, commit `7036704`): `/api/version`, all 23 pages, a live Gemini run through the server, no secrets in frontend assets, and 23 of 25 browser tests run against the public URL (the other 2 assume a server *without* an AI key). See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
- **Source:** https://github.com/Alvina-Arshad/MissingWorld-AI
- **Built for:** SLAY HACKS 2026 and GenHacks 2026 (AI / Agentic Systems track).

---

## The problem

A report says *"98% of respondents are satisfied, so the overwhelming majority of our 1,000 students are satisfied, above our 80% target."*

The 98% is correct: 196 of 200 respondents said yes. But 800 students never answered. Using only the supplied evidence, the true satisfaction rate for the whole population could be anywhere from **19.6%** to **99.6%**. The 80% target is met only if at least **604 of the 800** non-respondents (75.5%) are satisfied. No data supports that.

The statistic is right and the conclusion still isn't established. Missing data like this is common in surveys, service metrics, clinical follow-up and AI evaluations. People rarely check for it, because every number they *can* see is correct.

## What MissingWorld does

| Step | Who does it | Output |
|---|---|---|
| Extract measurable claims from a report | **AI** (Gemini, structured JSON, quote-grounded) | Typed claim specification, marked *AI-extracted* |
| Review scope, population, threshold and assumptions | **Person** | Claim marked *user-confirmed*; nothing runs until this happens |
| Reproduce the statistic | **Deterministic engine** (pandas **and** DuckDB, cross-checked) | Verified or inconsistent observed statistic |
| Measure what is missing | Engine | Missing records vs missing outcomes, coverage by subgroup |
| Bound the population value | Engine (exact rational arithmetic) | Worst-case identification bounds |
| Build contrasting worlds | Engine + **Z3** integer solver | Feasible worlds on both sides of the decision, each independently re-verified |
| Find the tipping point | Engine | Exact integer counterexample: *604 of 800* |
| Stress-test the decision | Engine | Robustness classification under stated assumption ranges |
| Explain the result | **AI** (optional; numbers checked against the engine) | Plain-language summary |
| Record everything | Engine | Integrity Report (JSON / Markdown / CSV / print) with input hashes |

The AI never does the final arithmetic. Uploaded documents are treated as untrusted data and are never followed as instructions.

### Decide, repair, audit, research (P1)

| Module | What it does |
|---|---|
| **Evidence Collection Optimizer** | Which missing outcomes should be collected next, under a budget? Exact integer optimisation (Z3) of the **guaranteed** reduction in uncertainty, with per-group costs, capacities, required minimums and priorities. Shows the plan, the uncertainty corridor before and after, the marginal value of one more observation, a budget curve, and whether a decision *could* become established. It never says it *will*. It's compared with random, proportional and cheapest-first collection, and matches exhaustive enumeration on 900 of 900 small problems. |
| **Evidence Repair Studio** | Turns an unsupported conclusion into an evidence-qualified statement. It shows the original claim, each problem, the verified findings, the remaining uncertainty and the evidence that would settle it. Every number is an engine value, and is checked again. Optional AI rewording is rejected if it adds or drops a statistic. |
| **Investigation Replay** | A hash-chained timeline of the investigation: dataset hashes, the AI model that answered, confirmed assumptions, analyses, plans and repairs. Export it as a bundle, and verify it anywhere. Deterministic steps are re-computed. Stored AI responses are replays, labelled as such, and never re-run. |
| **AI Challenge Arena** | The same Gemini model answers the same evidence twice: alone, and with MissingWorld's verified tools. Both answers are scored against brute-force ground truth. Saved results (with raw responses) are labelled as saved. A live run is available with consent. |
| **Claim extraction v2** | Separates primary claims from supporting evidence, merges duplicates, checks scope, denominators, thresholds and quotes deterministically, flags ambiguity, and abstains when nothing is investigable. |

### Investigate a whole report autonomously (P3)

| Module | What it does |
|---|---|
| **Autonomous Investigation** (`/investigate`) | A bounded **Evidence Discovery Agent**. **Start guided investigation** runs the Halvern case end to end in about 90 seconds: figures that cannot all be true, the minimal conflicting set (proved), a hypothetical correction you accept, then the decision, tipping point, adversarial world, sensitivity, collection plan and strategy. **Investigate my own evidence** does the same for your upload, after showing what will be sent to Gemini. [docs](docs/AUTONOMOUS_INVESTIGATION.md) |
| **Multi-claim AI extraction** | Gemini returns a typed claim model with groups, subgroups, six quantity types, decisions, costs, losses, ambiguities and a flag for embedded instructions. Every statement needs a verbatim quote. |
| **Document-to-constraint compiler** | The only place text becomes mathematics, and it is deterministic. Quotes and values must be found in the document; ambiguous or unsupported statements are rejected with a reason. Respondents and the whole population are separate groups. A **denominator safeguard** reads "90% of customers" conservatively when only some outcomes are known. [docs](docs/CONSTRAINT_COMPILER.md) |
| **Material clarification** | Each open choice is re-solved both ways. You are asked **only** if the answer changes; otherwise the default is recorded as an assumption. Unanswered questions give a labelled conditional result. |
| **29 typed tools, 8 cross-engine checks** | The agent can only call registered tools with validated inputs. The bounds, worlds, adversarial, tipping-point, sensitivity, decision and certificate engines must agree, and any disagreement is shown. |
| **Traced report and signed certificates** | Every number in the summary is traced to a tool output. Certificates are **Ed25519-signed**, and the standalone verifier checks the signature (RFC 8032, standard library) as well as the mathematics. |

### Reason across claims, attack, decide, prove (P2)

| Module | What it does |
|---|---|
| **Multi-Claim Reality Engine** | Several claims about related groups (sizes, counts, rates, comparisons; partitions, subsets, unions only when stated; rounding as an explicit model). Z3 decides whether one population can make them all true, names an inclusion-minimal conflicting set, finds the smallest weighted correction, and decides thresholds across every consistent world. Every world is re-checked without the solver. [docs](docs/MULTI_CLAIM_ENGINE.md) |
| **Adversarial Evidence Engine** | The closest world, consistent with every observation, in which the decision is wrong, with optimality proven by Z3. Six objectives; "closest" is always measured from an explicit, labelled reference world. [docs](docs/ADVERSARIAL_ENGINE.md) |
| **Decision Strategy Optimizer** | Approve now, reject now, or collect evidence first, compared by worst-case loss under the user's stated losses, including the worst observations a collection plan could return. Exact dynamic programming; expected loss only with explicit probabilities. [docs](docs/DECISION_OPTIMIZER.md) |
| **Statistical Sensitivity Laboratory** | Worst case, confirmed ranges, MCAR, MAR, MNAR (odds ratio and difference): bounds and verdicts under each, exact tipping points, subgroup swings, verdict matrix and two-way surface. No assumption is presented as true. [docs](docs/SENSITIVITY_ANALYSIS.md) |
| **Proof Certificates** | Results as JSON certificates with witness worlds, Farkas infeasibility proofs and minimality witnesses, checked by a standalone standard-library verifier. Solver-only results are labelled as such. [docs](docs/PROOF_CERTIFICATES.md) |
| **Evidence Dependency Graph** | Every recorded step (documents, quotes, data, claims, assumptions, calculations, verdicts, counterexamples, recommendations, certificates) with lineage and impact tracing; results computed from an earlier version of the investigation are marked stale. |
| **AI Reliability Laboratory** | 16 generated failure templates with brute-force answers, a frozen split, metamorphic variants, the same model alone vs with tools, saved live runs with raw output, and a blind workflow for independent cases. [docs](docs/AI_EVALUATION_METHODOLOGY.md) |
| **Scenario Builder** | Build a fictional report from subgroup numbers, check it, and introduce the smallest contradiction the solver confirms. |
| **Guided demo** | Eight steps from an unsupported claim to a checkable certificate, on live application state. |

## Screens

| | |
|---|---|
| ![Overview](docs/screenshots/p0/01-overview.png) Overview: verdict, bounds, progress | ![Claim Investigator](docs/screenshots/p0/03-ai-claim-investigator-live-extraction.png) AI Claim Investigator, live Gemini extraction with source grounding |
| ![Minimum counterexample](docs/screenshots/p0/08-minimum-counterexample.png) Boundary worlds: 604 satisfies, 603 fails | ![Tipping Point Lab](docs/screenshots/p0/09-tipping-point-lab.png) Tipping Point Lab |
| ![Evidence Graph](docs/screenshots/p0/04-evidence-graph.png) Evidence Graph | ![Integrity Report](docs/screenshots/p0/11-integrity-report.png) Integrity Report |
| ![Evidence Optimizer](docs/screenshots/p1/01-evidence-optimizer.png) Evidence Collection Optimizer: exact plan and uncertainty corridor | ![AI Challenge Arena](docs/screenshots/p1/05-ai-challenge-arena-scoreboard.png) AI Challenge Arena: same model, alone vs with verified tools |
| ![Evidence Repair Studio](docs/screenshots/p1/03-evidence-repair-studio.png) Evidence Repair Studio: every number engine-verified | ![Investigation Replay](docs/screenshots/p1/04-investigation-replay.png) Investigation Replay: hash chain, re-computed steps |

| ![Adversarial Evidence](docs/screenshots/p2/05-adversarial-evidence-1440.png) Adversarial Evidence: the closest counterexample, proven minimal | ![Decision Strategy](docs/screenshots/p2/07-decision-strategy-1440.png) Decision Strategy: act now or collect first |
| ![Sensitivity Laboratory](docs/screenshots/p2/08-sensitivity-laboratory-1440.png) Sensitivity Laboratory: verdicts under each missing-data assumption | ![AI Reliability Lab](docs/screenshots/p2/10-ai-reliability-lab-1440.png) AI Reliability Lab: same model, alone vs with tools, frozen split |
| ![Proof Certificates](docs/screenshots/p2/12-proof-certificates-1440.png) Proof Certificates: issued and verified independently | ![Evidence lineage](docs/screenshots/p2/11b-evidence-lineage-1440.png) Evidence Dependency Graph: lineage of every result |

Screenshots: P0 in [docs/screenshots/p0/](docs/screenshots/p0/), P1 in [docs/screenshots/p1/](docs/screenshots/p1/), P2 (19 images with captions) in [docs/screenshots/p2/](docs/screenshots/p2/).

## What's new here, and what isn't

The statistical ideas are established, and the code cites them: Manski's partial identification, worst-case bounds, sensitivity analysis and tipping-point analysis. See [docs/MATHEMATICAL_METHODOLOGY.md](docs/MATHEMATICAL_METHODOLOGY.md).

What MissingWorld adds is an **integrated, verifiable investigation loop**:

1. A language model turns prose into a restricted, typed claim specification, never into code.
2. A person confirms it.
3. Exact engines turn it into bounds, counterexamples and **concrete alternative worlds**. Each world is a record-level completion of the data that keeps every observation. It is re-checked independently, and you can export it.
4. The result is a reproducible artifact, not a chat transcript.

## Architecture

```
┌──────────── React + TypeScript (Vite, Tailwind, React Flow, Recharts) ─────────────┐
│ Overview · Autonomous Investigation · Data Workspace · Claim Investigator ·        │
│ Multi-Claim · Evidence Graph ·                                                     │
│ Verification · Population · Reality Split · Adversarial · Tipping Lab ·            │
│ Sensitivity · Robustness · Decision Strategy · Evidence Optimizer · Repair Studio · │
│ AI Challenge Arena · AI Reliability Lab · Scenario Builder · Reports ·             │
│ Proof Certificates · Investigation Replay · Settings · Methodology  (24 pages)     │
└──────────────────────────────┬─────────────────────────────────────────────────────┘
                               │ typed JSON (/api, session header, no secrets)
┌──────────────────────────────▼──────────── FastAPI ────────────────────────────────┐
│ data/ingest   CSV·XLSX·JSON·TXT·PDF, validation, profiling, injection flags          │
│ ai/provider   Gemini REST (key server-side), limits, retries, error mapping          │
│ ai/extract    schema-constrained extraction → Pydantic → quote grounding             │
│ ai/extract_v2 primary vs supporting claims, abstention, deterministic claim checks   │
│ ai/arena      same model with and without verified tools, brute-force ground truth   │
│ ai/agent      bounded tool loop (allow-listed, aggregates only, ≤ 8 steps)            │
│ engines/population  record resolution, duplicates, unmatched, reference coverage     │
│ engines/core        exact bounds, integer decision boundaries, tipping points        │
│ engines/solver      Z3 Optimize for subgroup constraints + closed-form cross-check   │
│ engines/sqlcheck    independent DuckDB reproduction (parameterised SQL)              │
│ engines/analysis    orchestration, worlds, robustness, verdict, evidence graph       │
│ engines/optimizer   exact evidence-collection plans (Z3), strategies, reachability   │
│ repair        evidence-qualified statements, every number re-validated               │
│ replay        hash-chained timeline, export, re-computation and tamper detection     │
│ report              Integrity Report, Markdown, CSV (formula-injection safe)         │
│ engines/multiclaim  shared-world consistency, MUS, minimum repair (Z3)        P2    │
│ engines/adversarial minimum counterexamples, six objectives (Z3 Optimize)     P2    │
│ engines/decision    approve / reject / collect, exact worst-case DP           P2    │
│ engines/sensitivity MCAR · MAR · MNAR, exact tipping points                   P2    │
│ engines/lineage     evidence dependency graph from recorded session events    P2    │
│ certificates        issuer + standalone stdlib verifier (Farkas, witnesses)   P2    │
│ ai/reliability      generated scenarios, metamorphic variants, blind import   P2    │
│ ai/extract_mc       multi-claim typed extraction, injection flag              P3    │
│ engines/compiler    extraction → constraints, grounding, material questions   P3    │
│ investigation/      bounded agent: 29 tools, planner, report, certificates    P3    │
│ engines/consistency 8 cross-engine checks                                     P3    │
│ certificates/signing Ed25519 signatures (key from env only)                   P3    │
│ security            CSP, rate limits, in-flight cap                           P3    │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start

Requirements: Python 3.12+, Node 20+.

```bash
# backend
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp ../.env.example ../.env            # optional: add GEMINI_API_KEY for live AI
.venv/bin/uvicorn app.main:app --reload --port 8000

# frontend (second terminal)
cd frontend
npm ci
npm run dev                           # http://localhost:5173, proxies /api to :8000
```

Single process, as in production:

```bash
cd frontend && npm run build && cd ../backend && .venv/bin/uvicorn app.main:app --port 8000
# open http://localhost:8000
```

Docker: `docker compose up --build`, then open http://localhost:8000.

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | *(empty)* | Enables live AI extraction, agent and explanations. Read on the server only. |
| `MW_GEMINI_MODEL` | `gemini-3.8-flash` | Default model |
| `MW_ALLOWED_MODELS` | `gemini-3.8-flash,gemini-3.5-flash-lite,gemini-3.5-flash` | Models the UI may select. They're also the fallback order when a model's daily quota runs out. |
| `MW_AI_MODEL_FALLBACK` | `1` | `0` turns off the fallback to the next allowed model |
| `MW_AI_TIMEOUT_SECONDS` | `90` | Provider timeout |
| `MW_AI_MAX_RETRIES` | `2` | Retries on 429/5xx |
| `MW_AI_GLOBAL_PER_MINUTE` | `30` | Server-wide AI request cap per minute |
| `MW_AI_GLOBAL_PER_DAY` | `0` (no cap) | Server-wide AI request cap per day |
| `MW_AI_SESSION_LIMIT` | `25` | AI calls per browser session |
| `MW_AI_TEMPERATURE` | *(unset = provider default)* | Sampling temperature. Gemini 3 models are tuned for the default. |
| `MW_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed cross-origin callers |
| `PORT` | `8000` | Container port |
| `VITE_API_BASE` | *(empty = same origin)* | Frontend API base when hosted separately. The Deployxa host is mapped to the Render API automatically. |
| `MW_SIGNING_KEY` | *(empty = unsigned)* | Base64 Ed25519 seed for signing certificates. Secret: environment only. |
| `MW_RATE_PER_MINUTE` / `MW_MAX_INFLIGHT` / `MW_QUEUE_SECONDS` | `240` / `12` / `20` | Calculation rate limit per session, server-wide calculations in progress, and the wait for a slot |
| `MW_TRUST_PROXY` | `0` | Use the right-most `X-Forwarded-For` entry as the client address |

`render.yaml` sets the public-demo limits to 15 calls per session, 20 a minute and 200 a day.

Without a key, every deterministic feature works. AI features say *"AI offline"* and don't fake output. The Aldermoor demo ships a saved **reference extraction**, labelled *"Saved reference extraction (not AI)"*.

## Datasets

| Dataset | Kind | Licence |
|---|---|---|
| Aldermoor University satisfaction survey (1,000 students, 200 respondents) | **Synthetic**, fictional institution, generated by `scripts/generate_synthetic.py` (seed 20260101) | Project licence |
| UCI Student Performance, `student-por.csv` (649 students), with reproducible MCAR and outcome-dependent masks | **Public**, controlled masking experiment, prepared by `scripts/prepare_uci.py` | CC BY 4.0. Cortez, P. (2008), doi:10.24432/C5TG7T |
| UCI Adult (48,842 census records; outcome: income over $50K), random and outcome-dependent masks | **Public**, controlled masking experiment, prepared by `scripts/prepare_public_experiments.py` from the official archive (SHA-256 pinned) | CC BY 4.0. Becker, B. & Kohavi, R. (1996), doi:10.24432/C5XW20 |
| UCI Bank Marketing (45,211 client contacts; outcome: subscribed a term deposit), random and selective-reporting masks | **Public**, controlled masking experiment, same script | CC BY 4.0. Moro, S., Rita, P. & Cortez, P. (2014), doi:10.24432/C5K306 |

The public datasets have no missing outcomes. The masks simulate non-response, and the complete outcomes are kept as hidden ground truth. **The claims used in the experiments were never made by the schools, the census or the bank, and the masked records aren't evidence of any real-world reporting misconduct.** See [docs/DATASETS.md](docs/DATASETS.md).

## Benchmarks

Every number below is copied from `benchmarks/results/`. The engine benchmarks compare against independent references (enumeration or exact certificates). The AI rows are **live** Gemini runs, not mocks.

| Suite | Independent reference | Result |
|---|---|---|
| Binary decisions, 1,000 random cases (N ≤ 60, all four operators, 336 exact-equality boundaries, 276 restricted ranges) | Exhaustive enumeration | **1000 / 1000** |
| Large populations, 250 cases (N up to 5,000,000) | Exact integer boundary certificates | **250 / 250** |
| Subgroup solver, 500 problems | Enumeration of every allocation | **500 / 500**. Median 0.39 ms |
| UCI Student masking, 4 mechanisms × 500 replications | Hidden complete outcomes | Bounds contained the truth in **100%**. Under outcome-dependent masking, the naive "observed rate = population rate" decision was wrong in 100%, and the Wilson CI covered the truth in 0%. |
| UCI Adult + Bank masking, 2 × 4 mechanisms × 250 replications | Hidden complete outcomes | Bounds contained the truth in **100%**, with 0 definitive-but-wrong verdicts. The flattering masks made the naive decision wrong in 100%. |
| End-to-end, 3 built-in investigations through the HTTP API | Stored ground truth | **3 / 3** |
| Evidence Optimizer, 900 small problems, 3 objectives | Enumeration of every integer plan | **900 / 900**. Without assumptions, cheapest-first is already optimal. With confirmed ranges, it averages 0.87 of the optimal guaranteed reduction, and proportional 0.41. |
| AI extraction v2, **live** `gemini-3.5-flash-lite`, held-out set (15 docs, 17 claims) | Hand labels | P **1.00**, R **0.94**, F1 **0.97**, scope **0.93**, 15/15 valid, 77/77 quotes grounded. v1 on the same set: 0.71 / 0.88 / 0.79 / 0.79. |
| AI extraction v1 (P0), **live**, frozen set (12 docs, 13 claims) | Hand labels | P 0.42, R 1.00, F1 0.59, scope 0.69 |
| AI Challenge Arena, **live**, 12 scenarios × 3 runs, same model alone vs with tools | Brute-force ground truth | Correct verdicts **78% → 100%**, unsupported conclusions **22% → 0%**, at about 6× the tokens |
| P0 suites re-run on the final P1 code | Same references | Identical to the P0 results |
| Multi-Claim Reality Engine, 600 specifications | Brute-force world enumeration | **4,006 / 4,006** checks |
| Adversarial Evidence Engine, 6 objectives | Exhaustive enumeration | **3,300 / 3,300** |
| Decision Strategy Optimizer, 600 small problems | Enumeration of every plan and observation | **8,456 / 8,456** checks |
| Sensitivity Laboratory, 300 problems | Enumeration and direct computation | **10,650 / 10,650** checks |
| Proof certificates, 700 issued | Standalone verifier | 0 genuine failures; tampering caught **700 / 700** (digest) and **1,376 / 1,378** (digest recomputed; the 2 misses left a still-valid witness) |
| AI Reliability Lab, engine | Brute-force reference | **2,448 / 2,448** scenarios, **10,557 / 10,557** metamorphic variants |
| P3 constraint compiler, 540 generated extractions | Brute-force enumeration | **1,620 / 1,620** comparisons |
| P3 cross-engine consistency, 200 full autonomous investigations | 8 checks between engines | **1,398 pass, 0 fail** |
| P3 deterministic pipeline, 36 frozen report scenarios | Brute-force truth | **36 / 36** |
| P3 **live** `gemini-3.5-flash-lite`, 36 scenarios: full pipeline vs Gemini alone | Brute-force truth | Pipeline **29 / 36** (80.6%), Gemini alone **28 / 36** (77.8%; 4 rate-limited). Accuracy about the same. Contradictions **6 / 6 vs 2 / 4**, false contradictions 0 vs 1, and every pipeline result traced and certified, at about 6× the tokens. Some fixes were made after seeing live results; see the report. |
| AI Reliability Lab, **live** `gemini-3.5-flash-lite`, 48 frozen scenarios, same model alone vs with tools | Brute-force reference | Correct **60.9% → 88.9%** (Wilson 46.5–73.6% vs 76.5–95.2%), unsupported conclusions **14 → 2**, injected instruction followed 0/3 in both. About 6× the tokens. A second model's run stopped at the free-tier quota after 7 scenarios and is reported as partial. |

Read [docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md) before quoting these numbers. **Every evaluation set is developer-authored, and none of this is independent validation.** The frozen-set v2 extraction scores (P 0.93, R 1.00) are optimistic, because the v2 rules were designed after reading v1's failures on that set. The held-out set is the fairer check.

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q          # unit, property-based (Hypothesis), API, AI-boundary, isolation, concurrency
cd frontend && npm test                               # Vitest
cd frontend && npm run build && npx playwright test   # browser tests incl. axe-core and CSP checks on all 24 pages
```

Latest results are in [docs/TEST_REPORT.md](docs/TEST_REPORT.md). The automated AI tests use a **mocked** provider. They check schema validation, grounding, injection isolation, quota fallback and error handling. Live Gemini runs are reported separately in [docs/AI_INTEGRATION.md](docs/AI_INTEGRATION.md) and [docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md).

## Privacy and responsible AI

- The API key stays on the server. The browser never receives it.
- Before any AI call, the UI shows exactly what will be sent and asks for consent. That's the document text plus dataset *schemas* (column names, types, value examples), never data rows. The agent's tools return aggregates only.
- Uploaded data lives in server memory per browser session. It expires after 2 hours, and **Clear investigation data** deletes it right away. Uploads are never written to disk. Logs record sizes, counts and error types, never document text or data values.
- Statuses are always shown, and never by colour alone: *AI-extracted*, *user-confirmed*, *deterministically verified*, *hypothetical*, *unknown*, *unsupported*.
- Alternative worlds are labelled hypothetical and are never presented as predictions.
- MissingWorld supports decisions. It makes no decision about any person, and it doesn't certify anything.

## Limitations

See [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md). The main ones:

- Supported claim types: binary proportions, counts, threshold comparisons and two-group proportion comparisons, plus means *only* when finite outcome limits are given. Multi-claim checks cover sizes, counts, rates and rate comparisons of one binary outcome.
- The multi-claim extraction schema puts a decision only on a whole group. When Gemini models "27 inspected parts" as a sample of a larger, unknown population, the pipeline correctly answers *not established* for that model, although the report meant the inspected parts themselves (5 of 36 live benchmark errors).
- Every AI evaluation set and reliability template is developer-written; no independent cases have been run (a blind import workflow exists). Only Gemini was executed.
- The decision optimizer's plan search is exact only up to 20,000 plans; larger problems use a labelled approximate candidate search.
- Absent populations can't be found without a reference list or a known total.
- Live AI quality was measured on small developer-authored sets: 27 documents for extraction, 12 Arena scenarios, 48 frozen reliability scenarios. Every claim still needs human confirmation.
- The public demo runs on Gemini's free tier (default model `gemini-3.5-flash-lite`). With several judges the quota can run out; the deterministic features and saved Arena results keep working.
- On heavily masked data, decisions are usually *not established*, because the worst-case bounds are wide. That's the honest answer, and the Optimizer shows what would settle it.
- The public demo is on Render's free tier: it sleeps when idle, and in-memory sessions are cleared when it restarts.

## AI-assisted development disclosure

This project was built with heavy help from an AI coding assistant (Claude, via Claude Code), working from a detailed specification written by the author. The assistant wrote most of the code, tests and documentation, and the work was run and checked in this environment. The product's own AI features use Google Gemini at runtime.

## Licence

Code: MIT ([LICENSE](LICENSE)). The UCI Student Performance, Adult and Bank Marketing datasets are redistributed under CC BY 4.0 with attribution. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
