# MissingWorld AI

**Evidence Intelligence & Decision Integrity. See what your data doesn't show.**

Other AI tools explain the data you have. MissingWorld looks at the evidence you *don't* have. It challenges conclusions the data doesn't support and calculates what information you need next.

> What if everything your data tells you is correct, but your conclusion is still unsupported?

![Reality Split: two feasible worlds from one dataset](docs/screenshots/p0/07-reality-split.png)

- **Live demo:** https://missingworld-ai.onrender.com (Render free tier; no API key needed to try it).
  - The first request after 15 idle minutes can take about a minute while the free instance wakes up.
  - Verified on 2026-12-20: JSON API, all pages, a live Gemini extraction through the server, no secrets in frontend assets, and 15 of 17 browser tests run against the public URL (the other 2 assume a server *without* an AI key). See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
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

## Screens

| | |
|---|---|
| ![Overview](docs/screenshots/p0/01-overview.png) Overview: verdict, bounds, progress | ![Claim Investigator](docs/screenshots/p0/03-ai-claim-investigator-live-extraction.png) AI Claim Investigator, live Gemini extraction with source grounding |
| ![Minimum counterexample](docs/screenshots/p0/08-minimum-counterexample.png) Boundary worlds: 604 satisfies, 603 fails | ![Tipping Point Lab](docs/screenshots/p0/09-tipping-point-lab.png) Tipping Point Lab |
| ![Evidence Graph](docs/screenshots/p0/04-evidence-graph.png) Evidence Graph | ![Integrity Report](docs/screenshots/p0/11-integrity-report.png) Integrity Report |
| ![Evidence Optimizer](docs/screenshots/p1/01-evidence-optimizer.png) Evidence Collection Optimizer: exact plan and uncertainty corridor | ![AI Challenge Arena](docs/screenshots/p1/05-ai-challenge-arena-scoreboard.png) AI Challenge Arena: same model, alone vs with verified tools |
| ![Evidence Repair Studio](docs/screenshots/p1/03-evidence-repair-studio.png) Evidence Repair Studio: every number engine-verified | ![Investigation Replay](docs/screenshots/p1/04-investigation-replay.png) Investigation Replay: hash chain, re-computed steps |

Screenshots: P0 (all 12 original modules, live AI runs, UCI masking, mobile) in [docs/screenshots/p0/](docs/screenshots/p0/), and P1 (Optimizer, Repair Studio, Replay, Arena, UCI Adult and Bank experiments, mobile) in [docs/screenshots/p1/](docs/screenshots/p1/).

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
│ Overview · Data Workspace · Claim Investigator · Evidence Graph · Verification ·   │
│ Population · Reality Split · Tipping Lab · Robustness · Evidence Optimizer ·       │
│ Repair Studio · Reports · Investigation Replay · AI Challenge Arena · Settings     │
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
| `VITE_API_BASE` | *(empty = same origin)* | Frontend API base when hosted separately |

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

Read [docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md) before quoting these numbers. **Every evaluation set is developer-authored, and none of this is independent validation.** The frozen-set v2 extraction scores (P 0.93, R 1.00) are optimistic, because the v2 rules were designed after reading v1's failures on that set. The held-out set is the fairer check.

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q          # 185 tests: unit, property-based (Hypothesis), API, AI-boundary, isolation
cd frontend && npm test                               # 4 Vitest tests
cd frontend && npm run build && npx playwright test   # 17 browser tests incl. axe-core on all 16 pages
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

- Supported claim types: binary proportions, counts, threshold comparisons and two-group proportion comparisons, plus means *only* when finite outcome limits are given.
- Absent populations can't be found without a reference list or a known total.
- Live AI quality was measured on small developer-authored sets: 27 documents for extraction, 12 scenarios for the Arena. Every claim still needs human confirmation.
- The public demo runs on Gemini's free tier (default model `gemini-3.5-flash-lite`). With several judges the quota can run out; the deterministic features and saved Arena results keep working.
- On heavily masked data, decisions are usually *not established*, because the worst-case bounds are wide. That's the honest answer, and the Optimizer shows what would settle it.
- The public demo is on Render's free tier: it sleeps when idle, and in-memory sessions are cleared when it restarts.

## AI-assisted development disclosure

This project was built with heavy help from an AI coding assistant (Claude, via Claude Code), working from a detailed specification written by the author. The assistant wrote most of the code, tests and documentation, and the work was run and checked in this environment. The product's own AI features use Google Gemini at runtime.

## Licence

Code: MIT ([LICENSE](LICENSE)). The UCI Student Performance, Adult and Bank Marketing datasets are redistributed under CC BY 4.0 with attribution. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
