# MissingWorld AI

**Evidence Intelligence & Decision Integrity. See what your data doesn't show.**

Other AI tools explain the data you have. MissingWorld looks at the evidence you *don't* have. It challenges conclusions the data doesn't support and calculates what information you need next.

> What if everything your data tells you is correct, but your conclusion is still unsupported?

![Reality Split: two feasible worlds from one dataset](docs/screenshots/p0/07-reality-split.png)

- **Live demo:** not available yet. A Deployxa project exists, but its builds serve only the static frontend without the API, so it isn't a working deployment. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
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

## Screens

| | |
|---|---|
| ![Overview](docs/screenshots/p0/01-overview.png) Overview: verdict, bounds, progress | ![Claim Investigator](docs/screenshots/p0/03-ai-claim-investigator-live-extraction.png) AI Claim Investigator, live Gemini extraction with source grounding |
| ![Minimum counterexample](docs/screenshots/p0/08-minimum-counterexample.png) Boundary worlds: 604 satisfies, 603 fails | ![Tipping Point Lab](docs/screenshots/p0/09-tipping-point-lab.png) Tipping Point Lab |
| ![Evidence Graph](docs/screenshots/p0/04-evidence-graph.png) Evidence Graph | ![Integrity Report](docs/screenshots/p0/11-integrity-report.png) Integrity Report |

Final P0 screenshots (all 12 modules, live AI runs, UCI masking and mobile) are in [docs/screenshots/p0/](docs/screenshots/p0/).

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
│ Population · Reality Split · Tipping Lab · Robustness · Reports · Settings · Tour  │
└──────────────────────────────┬─────────────────────────────────────────────────────┘
                               │ typed JSON (/api, session header, no secrets)
┌──────────────────────────────▼──────────── FastAPI ────────────────────────────────┐
│ data/ingest   CSV·XLSX·JSON·TXT·PDF, validation, profiling, injection flags          │
│ ai/provider   Gemini REST (key server-side), limits, retries, error mapping          │
│ ai/extract    schema-constrained extraction → Pydantic → quote grounding             │
│ ai/agent      bounded tool loop (allow-listed, aggregates only, ≤ 8 steps)            │
│ engines/population  record resolution, duplicates, unmatched, reference coverage     │
│ engines/core        exact bounds, integer decision boundaries, tipping points        │
│ engines/solver      Z3 Optimize for subgroup constraints + closed-form cross-check   │
│ engines/sqlcheck    independent DuckDB reproduction (parameterised SQL)              │
│ engines/analysis    orchestration, worlds, robustness, verdict, evidence graph       │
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
| `MW_AI_GLOBAL_PER_MINUTE` | `30` | Server-wide AI request cap |
| `MW_AI_SESSION_LIMIT` | `25` | AI calls per browser session |
| `MW_AI_TEMPERATURE` | *(unset = provider default)* | Sampling temperature. Gemini 3 models are tuned for the default. |
| `MW_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed cross-origin callers |
| `PORT` | `8000` | Container port |
| `VITE_API_BASE` | *(empty = same origin)* | Frontend API base when hosted separately |

Without a key, every deterministic feature works. AI features say *"AI offline"* and don't fake output. The Aldermoor demo ships a saved **reference extraction**, labelled *"Saved reference extraction (not AI)"*.

## Datasets

| Dataset | Kind | Licence |
|---|---|---|
| Aldermoor University satisfaction survey (1,000 students, 200 respondents) | **Synthetic**, fictional institution, generated by `scripts/generate_synthetic.py` (seed 20260101) | Project licence |
| UCI Student Performance, `student-por.csv` (649 students), with reproducible MCAR and outcome-dependent masks | **Public**, controlled masking experiment, prepared by `scripts/prepare_uci.py` | CC BY 4.0. Cortez, P. (2008), doi:10.24432/C5TG7T |

The UCI data has no missing outcomes. The masks simulate non-response, and the complete outcomes are kept as hidden ground truth. The schools never made the claims used in the experiment. See [docs/DATASETS.md](docs/DATASETS.md).

## Benchmarks

Run `backend/.venv/bin/python benchmarks/run_benchmarks.py`. Results from the latest local run (engine 1.0.0, evaluation seed 20261219), stored in `benchmarks/results/latest.json`:

| Suite | Independent reference | Result |
|---|---|---|
| Binary decisions, 1,000 random cases (N ≤ 60, all four operators, 336 exact-equality boundaries, 276 restricted ranges) | Exhaustive enumeration | **1000 / 1000** |
| Large populations, 250 cases (N up to 5,000,000) | Exact integer boundary certificates | **250 / 250** |
| Subgroup solver, 500 problems (1–3 groups, rate boxes, empty boxes) | Enumeration of every allocation | **500 / 500**. Median 0.39 ms, p95 0.68 ms |
| UCI masking, 4 mechanisms × 500 replications | Hidden complete outcomes | Identification bounds contained the true rate in **100%** of replications. Under outcome-dependent masking (pass 0.45 / fail 0.15), the naive "observed rate = population rate" decision was wrong in 100% and the Wilson CI covered the truth in 0%. |
| End-to-end, 3 built-in investigations through the HTTP API | Stored ground truth | **3 / 3** |
| AI extraction, **live** `gemini-3.5-flash-lite`, 12 developer-authored documents / 13 gold claims | Hand labels | Recall **1.00**, precision **0.42**, F1 **0.59**. Valid structured output 12/12, quotes found verbatim in the source 103/103. Scope correct 0.69, generalisation flagged on 3 of 4. |

Read [docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md) before quoting these numbers. The evaluation sets are developer-authored, and the masking threshold sits close to the true rate by design.

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q          # 93 tests: unit, property-based (Hypothesis), API, AI-boundary
cd frontend && npm test                               # Vitest
cd frontend && npx playwright test                    # 11 browser tests incl. axe-core on all 12 pages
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
- Live AI quality was measured on only 12 developer-authored documents. Precision is low (0.42), because the model also extracts supporting counts. The free Gemini tier allows about 20 requests a day on `gemini-3.8-flash`.

## AI-assisted development disclosure

This project was built with heavy help from an AI coding assistant (Claude, via Claude Code), working from a detailed specification written by the author. The assistant wrote most of the code, tests and documentation, and the work was run and checked in this environment. The product's own AI features use Google Gemini at runtime.

## Licence

Code: MIT ([LICENSE](LICENSE)). The UCI dataset is redistributed under CC BY 4.0 with attribution. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
