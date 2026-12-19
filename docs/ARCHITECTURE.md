# Architecture

## Overview

MissingWorld is a monorepo with a single deployable unit: a FastAPI process that serves the JSON API under `/api` and the built React app on every other path.

```
missingworld-ai/
  backend/app/
    main.py              HTTP routes, sessions, CORS, security headers, sanitized errors, SPA serving
    models.py            Pydantic data contracts (source of truth; mirrored in frontend/src/lib/types.ts)
    demos.py             built-in investigations (Aldermoor synthetic, UCI masked)
    report.py            Integrity Report, Markdown, CSV (formula-injection safe)
    data/ingest.py       file parsing, validation, profiling, prompt-injection heuristics
    data/store.py        per-session in-memory store (TTL 2 h), AI call accounting
    engines/core.py      exact bounds, integer decision boundaries, tipping points, Wilson CI
    engines/solver.py    Z3 Optimize subgroup solver, allocation, independent verification
    engines/population.py record resolution against the reference population
    engines/sqlcheck.py  independent DuckDB reproduction
    engines/analysis.py  orchestration: verification → missingness → bounds → worlds → robustness → verdict → graph
    ai/provider.py       provider interface + Gemini REST implementation
    ai/extract.py        schema-constrained claim extraction, validation, quote grounding
    ai/agent.py          bounded tool-calling investigation agent + deterministic planner
    ai/explain.py        AI explanation of aggregate results with numeric grounding check
  backend/tests/         pytest + Hypothesis
  frontend/src/
    lib/                 typed API client, types, formatting
    state/Investigation.tsx  investigation context (claim, mapping, assumptions, analysis, milestones)
    components/          shell, mosaic, bounds bar, threshold control, tour, UI kit
    pages/               the 12 modules
  frontend/e2e/          Playwright + axe-core
  scripts/               synthetic data generator, UCI preparation
  datasets/              synthetic + public (raw and derived)
  benchmarks/            runner, extraction eval set, hidden ground truth, results
```

## Request flow for one analysis

1. The frontend posts an `AnalysisRequest`: the confirmed claim, the data mapping (dataset ids, key, outcome, positive codes, group column) and explicit assumptions.
2. `main.py` looks up the datasets in the session (or built-ins) and calls `run_analysis`.
3. `population.resolve` builds the per-individual table: matched records, duplicates, invalid values, unknown keys and exclusions with reasons.
4. The verification engine computes the statistic in pandas. `sqlcheck` computes it again in DuckDB. Any disagreement downgrades the verdict.
5. `core` computes bounds and the decision boundary. If confirmed group constraints exist, `solver` runs Z3 and its result is compared with the closed form.
6. Worlds are built at record level. Each one is checked again (`checks` dict + `verified`).
7. The tipping curve, robustness classes, verdict, qualified conclusion, evidence questions and the evidence graph are all derived from the same result object.
8. Every step appends to `InvestigationTrace`. The response includes `input_hash` (SHA-256 of the request plus dataset hashes) and `engine_version`.

The analysis is deterministic: the same inputs give the same `input_hash` and the same result.

## Trust boundaries

| Boundary | Control |
|---|---|
| Browser → API | No secrets in the frontend. Session id in the `X-MW-Session` header. Upload size limits (10 MB, 250k rows, 500 cols). CORS allow-list. |
| Uploaded files | Parsed as data only. XLSX formulas are never evaluated (cached values only). PDF text is extracted only. No macros. |
| Uploaded text → model | Wrapped as untrusted data. The system prompt forbids following embedded instructions. Heuristic injection flags are shown to the user. The model's output can only fill a fixed JSON schema. |
| Model → engine | Output is validated by Pydantic. Quotes must occur verbatim in the source or they're flagged. The model never produces code or SQL. Claims start as `proposed` and need user confirmation. |
| Agent | Fixed tool allow-list, aggregates-only tool results, 8-step limit. It can't modify data or assumptions. |
| API → user | Errors are sanitized (no stack traces). Logs record only sizes, counts and error types. |

## Extensibility (P1 hooks)

- `AIProvider` is an abstract class. A local-model or second-provider implementation needs `generate_json` and `generate_tools`.
- `ClaimType` and the verifier dispatch let new verifiable claim types be added without touching the UI shell.
- The solver takes generic group boxes. More linear constraints can be added in `solve_boundary`.
- `/api/analysis` is a stable typed endpoint that could back an external investigation API.
