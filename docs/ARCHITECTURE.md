# Architecture

## Overview

MissingWorld is a monorepo with a single deployable unit: a FastAPI process that serves the JSON API under `/api` and the built React app on every other path.

```
missingworld-ai/
  backend/app/
    main.py              HTTP routes, sessions, CORS, security headers, sanitized errors, SPA serving
    models.py            Pydantic data contracts (source of truth; mirrored in frontend/src/lib/types.ts)
    demos.py             built-in investigations (Aldermoor synthetic; UCI Student, Adult and Bank masked)
    repair.py            Evidence Repair Studio: evidence-qualified statements, number re-validation
    replay.py            Investigation Replay: canonical events, hash chain, bundle export and verification
    report.py            Integrity Report, Markdown, CSV (formula-injection safe)
    data/ingest.py       file parsing, validation, profiling, prompt-injection heuristics
    data/store.py        per-session in-memory store (TTL 2 h), AI call accounting, bounded event timeline
    engines/core.py      exact bounds, integer decision boundaries, tipping points, Wilson CI
    engines/solver.py    Z3 Optimize subgroup solver, allocation, independent verification
    engines/population.py record resolution against the reference population
    engines/sqlcheck.py  independent DuckDB reproduction
    engines/analysis.py  orchestration: verification → missingness → bounds → worlds → robustness → verdict → graph
    engines/optimizer.py Evidence Collection Optimizer: Z3 plans, strategies, reachability, illustrative model
    engines/multiclaim.py   Multi-Claim Reality Engine: shared-world consistency, MUS, minimum repair, decisions (P2)
    engines/mc_reference.py brute-force world enumerator used only by tests and benchmarks
    engines/adversarial.py  Adversarial Evidence Engine: minimum counterexamples, six objectives (P2)
    engines/decision.py     Decision Strategy Optimizer: approve / reject / collect under worst-case loss (P2)
    engines/decision_reference.py  enumeration reference for the decision engine
    engines/sensitivity.py  Statistical Sensitivity Laboratory: MCAR/MAR/MNAR, tipping points, surfaces (P2)
    engines/lineage.py      Evidence Dependency Graph built from the session's recorded events (P2)
    engines/scenario_builder.py  Scenario Builder: synthetic reports → multi-claim specs, contradictions (P2)
    certificates/issue.py   proof certificates: witnesses, Farkas multipliers, minimality witnesses (P2)
    certificates/verify_certificate.py  standalone verifier, standard library only (P2)
    api/p2.py            P2 routes: multi-claim, adversarial/decision/sensitivity solve, certificates, builder
    ai/provider.py       provider interface + Gemini REST implementation
    ai/extract.py        schema-constrained claim extraction, validation, quote grounding (v1)
    ai/extract_v2.py     primary vs supporting claims, abstention, deterministic claim checks (default)
    ai/arena.py          AI Challenge Arena: scenarios, brute-force ground truth, both conditions, scoring
    ai/agent.py          bounded tool-calling investigation agent + deterministic planner
    ai/explain.py        AI explanation of aggregate results with numeric grounding check
    ai/reliability.py    AI Reliability Laboratory: 16 templates, splits, metamorphic variants, import, blind sealing (P2)
  backend/tests/         pytest + Hypothesis
  frontend/src/
    lib/                 typed API client, types, formatting
    state/Investigation.tsx  investigation context (claim, mapping, assumptions, analysis, milestones)
    components/          shell, mosaic, bounds bar, threshold control, tour, UI kit
    pages/               23 routed pages: 11 P0 pages (the 12th P0 module is the guided demo overlay),
                         4 P1 (Optimizer, Repair Studio, Replay, Arena), 7 P2 (Multi-Claim, Adversarial,
                         Decision Strategy, Sensitivity, Certificates, Reliability Lab, Scenario Builder), Methodology
  frontend/e2e/          Playwright + axe-core
  scripts/               synthetic data generator, UCI preparation (Student; Adult and Bank from pinned archives)
  datasets/              synthetic + public (raw and derived)
  benchmarks/            runners (P0 suites, extraction v2, optimizer, Arena, public masking; P2: multiclaim, adversarial,
                         decision, sensitivity, certificates, reliability, external blind, performance), eval sets,
                         hidden ground truth, frozen reliability split (benchmarks/data), results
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

## P2 additions

- **Engines share one population model** (N, observed outcomes that never change, unknown outcomes with confirmed bounds). Each P2 engine has an independent reference (enumeration or direct computation) used by its benchmark.
- **Session events.** Analyses, multi-claim solves, adversarial, decision and sensitivity runs and certificates are recorded with an `input_hash` and a `problem_id` (SHA-256 of the canonical problem, first 16 hex characters, the same id a certificate carries). `engines/lineage.py` builds the Evidence Dependency Graph from these events and marks results computed from an earlier version of the investigation as *stale*.
- **Version.** `GET /api/version` returns the deployed commit (from `RENDER_GIT_COMMIT` or `MW_GIT_COMMIT`, validated) and every engine's version.
- **Z3 concurrency.** `_Z3_LOCK` is re-entrant; its outermost acquisition installs a fresh `z3.Context` for that section. With `MW_Z3_STRICT=1` (set for all tests) any Z3 use outside a section raises.

## P3 additions

![Architecture](architecture-final.svg)

- **Pipeline.** `ai/extract_mc.py` (typed multi-claim extraction) → `engines/compiler.py` (the only text-to-constraint step, deterministic) → `investigation/orchestrator.py` (bounded state machine, one step per `/advance` call) → `investigation/tools.py` (29 typed tools with prerequisites and SHA-256 provenance) → `engines/consistency.py` (8 cross-engine checks) → `investigation/report.py` (traced findings, sealed report) → `certificates/issue.py` + `certificates/signing.py` (Ed25519). See [AUTONOMOUS_INVESTIGATION.md](AUTONOMOUS_INVESTIGATION.md) and [CONSTRAINT_COMPILER.md](CONSTRAINT_COMPILER.md).
- **Encoding.** Each group g becomes engine groups `g` and `g__obs`, the known-outcome subset, so respondent figures and population figures can never be confused by the solver.
- **State.** Investigations live in an in-memory registry per session, with a 2-hour TTL and at most 6 per session. Each has its own lock, so one session cannot advance another's run.
- **HTTP hardening.** `security.py` adds a CSP and Permissions-Policy, per-session and per-address rate limits on calculation, AI and upload endpoints, and a queueing cap on calculations in progress.
- **Split hosting.** The frontend maps `missingworld-ai.deployxa.online` to the Render API (`lib/api.ts`), and CORS allows only that origin.

## Trust boundaries

| Boundary | Control |
|---|---|
| Browser → API | No secrets in the frontend. Session id in the `X-MW-Session` header. Upload size limits (10 MB, 250k rows, 500 cols). CORS allow-list. |
| Uploaded files | Parsed as data only. XLSX formulas are never evaluated (cached values only). PDF text is extracted only. No macros. |
| Uploaded text → model | Wrapped as untrusted data. The system prompt forbids following embedded instructions. Heuristic injection flags are shown to the user. The model's output can only fill a fixed JSON schema. |
| Model → engine | Output is validated by Pydantic. Quotes must occur verbatim in the source or they're flagged. The model never produces code or SQL. Claims start as `proposed` and need user confirmation. |
| Agent | Fixed tool allow-list, aggregates-only tool results, 8-step limit. It can't modify data or assumptions. |
| Arena (assisted) | Two engine-backed calculation tools plus `submit_answer`, 6-turn limit. Answers are scored, never fed into an investigation. |
| Repair rewording | The model receives only the deterministic statement. The rewording is rejected unless every number is an engine value and none is dropped. |
| AI → multi-claim specification | Typed `MCSpec` JSON validated by Pydantic; relations are never assumed; a person reviews before solving. |
| Solver | Z3 runs only inside a guarded section with its own context (`engines/solver.py`); per-check timeouts; `unknown` is reported, never treated as a result. Every world is re-checked without the solver. |
| Certificates | The verifier is a separate, standard-library program; it trusts nothing in the certificate except the stated problem, and a recomputed digest does not make an altered result pass. |
| Reliability runs | Consent and the session AI cap apply; saved runs are labelled saved; runs never overwrite earlier result files. |
| Replay | Deterministic steps are re-computed on verification. Stored AI responses are shown as replays and never re-run. Any edit to a bundle breaks the hash chain. |
| Public AI use | Each AI request needs a session, consent and a server key. Per-session, per-minute and per-day caps apply. |
| API → user | Errors are sanitized (no stack traces). Logs record only sizes, counts and error types. |

## Extensibility

- `AIProvider` is an abstract class. A local-model or second-provider implementation needs `generate_json` and `generate_tools`.
- `ClaimType` and the verifier dispatch let new verifiable claim types be added without touching the UI shell.
- The solver takes generic group boxes. More linear constraints can be added in `solve_boundary`, and the optimizer's Z3 model accepts more constraints in the same way.
- `/api/analysis` and `/api/optimizer/plan` are stable typed endpoints that could back an external investigation API.
- Replay events are plain JSON with a canonical serialisation, so another implementation can verify a bundle independently.
