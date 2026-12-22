# Test report

These are the latest local results, from **2026-12-22** on macOS arm64 with Python 3.13.7, Node 24 and Chromium (Playwright 1.66.1). CI (`.github/workflows/ci.yml`) runs the same commands on Ubuntu with Python 3.12 and Node 22. The P0, P1 and P2 sections below are kept as first reported; the P3 section lists what was added.

| Suite | Command | Result |
|---|---|---|
| Backend unit, property, API, concurrency, security and signature tests | `cd backend && .venv/bin/python -m pytest -q` | **491 passed** in 76 s (re-run 2026-12-22 after the certificate fix in `8f1e592`; P0: 93, P1: 185, P2: 379 total, P3: +112), with `MW_Z3_STRICT=1`. One signing test runs only when a signing key is configured. The local `.env` has one, so it ran; without a key it is skipped. |
| Frontend unit tests | `cd frontend && npm test` | **4 passed** |
| Type check and production build | `cd frontend && npx tsc --noEmit && npm run build` | **clean** |
| Browser end-to-end, accessibility and CSP | `cd frontend && npx playwright test` | **29 passed** in 2.0 min (P2: 25; P3: +3 autonomous investigation, +1 CSP on all 24 pages). axe-core: no serious or critical violations on any of the 24 pages. |
| UI layout audit | `node frontend/scripts/ui-audit.mjs <url>` | 24 pages × 7 sizes (1920×1080 down to 320×640): no page-level horizontal overflow. Controls outside the viewport occur only inside tables that scroll sideways on purpose (Data Workspace at ≤ 768 px, Scenario Builder at 320 px). |
| Deterministic benchmarks | all P0–P2 runners, plus `run_p3_benchmarks.py` | all agree with their references (see BENCHMARK_REPORT.md) |

## Against production (2026-12-22, commit `8f1e592`)

| Target | Result |
|---|---|
| `https://missingworld-ai.onrender.com` | **27 of 29 passed** (6.5 min). The 2 failures are `p1.spec.ts` tests that assert AI buttons are disabled on a server without a key; in production they are correctly enabled. |
| `https://missingworld-ai.deployxa.online` (frontend calling the Render API) | **26 of 29 passed** (6.0 min). The same 2, plus the CSP test: Deployxa's static hosting sends no CSP header. |

The production run includes the Halvern test, which clicks every certificate's **Verify** button and expects no failure, and axe-core on all 24 pages.

## P3 additions (2026-12-22)

### Backend (+112, total 491)

| File | Tests | Covers |
|---|---|---|
| `test_investigation.py` | 69 | compiler grounding, typing and rejection; partitions, periods and rounding; material vs immaterial questions; the denominator safeguard and conservative scope defaults; presets and ground truth; orchestrator states, pauses, repair, cancel, retry and re-run; fake provider; AI planner validation (unknown tools dropped); API session isolation; parallel runs |
| `test_consistency_checks.py` | 19 | sensitivity label mapping, no-missing-outcome case, unknown statuses never pass, tipping-point minimality, checks skipped (never passed) without results |
| `test_security_p3.py` | 10 | CSP on the API and SPA, the Swagger exception, malformed Content-Length, rate limit 429 with Retry-After, per-session separation, in-flight cap 503, queueing for a slot, release after errors, forwarded-for trust, invalid session headers |
| `test_signing.py` | 14 | RFC 8032 test vectors, agreement with `cryptography` on random keys, malformed inputs, unsigned and unlisted-key outcomes, official key via `--trusted-key`, resealed tampering breaks the signature, swapped keys, bad blocks, CLI, endpoint never exposes the seed, bad configuration issues unsigned; certificates survive a JavaScript JSON round trip (integral floats, the `8f1e592` fix) |

### Browser (+4, total 29)

`e2e/p3.spec.ts` covers three flows:

- the full Halvern run: confirmation, contradiction, hypothetical correction, traced report, 8 checks and a verified certificate;
- only the material question asked, with a conditional result;
- AI buttons disabled without a key.

`e2e/ui.spec.ts` adds the CSP check: every page is loaded, any `securitypolicyviolation` fails the test, and a chart must render.

## P2 additions (2026-12-21)

### Backend (+194, total 379)

| File | Tests | Covers |
|---|---|---|
| `test_multiclaim.py` | 26 | consistency, MUS minimality, minimum cardinality, rounding models, relations, repairs, decisions, non-linear `unknown`, re-check of every world |
| `test_adversarial.py` | 11 | six objectives against enumeration, explicit reference required, locks and ranges, verdicts |
| `test_decision.py` | 52 | worst-case DP against brute force, regret = loss, expected loss only with probabilities, candidate search labelled approximate, frontier |
| `test_sensitivity.py` | 11 | identification intervals, MCAR/MAR/MNAR, exact δ and bracketed γ tipping points, empty user ranges reported |
| `test_certificates.py` | 21 | issue and verify each kind, Farkas proofs, minimality witnesses, tampering with and without resealing, exit codes, standalone verifier |
| `test_reliability.py` | 49 | 16 templates, truth by brute force, accepted alternatives, metamorphic invariance, frozen file unchanged, live run with mocked provider, consent, saved results labelled, version endpoint, providers not executed |
| `test_external_import.py` | 6 | import limits and validation, independence only when stated, blind sealing and scoring, digest mismatch refused |
| `test_lineage.py` | 5 | graph from recorded events, lineage and impact, staleness, certificate links |
| `test_builder.py` | 12 | domains, implied rates, partition flags, contradiction introduced only when the solver confirms it |
| `test_p2_concurrency.py` | 1 | 16 sessions on 8 threads; every result equals the sequential result; process exits cleanly |
| `conftest.py` | — | sets `MW_Z3_STRICT=1`: any Z3 use outside a guarded section fails the test run |

### Browser (+8, total 25)

`p2.spec.ts`: Multi-Claim (signature contradiction derived, repairs labelled hypothetical), Adversarial (minimum counterexample against an explicit reference), Decision Strategy (total loss, regions, honest search label), Proof Certificates (issue, verify, tamper with and without resealing, package download), Sensitivity Laboratory (assumptions, tipping points, computed charts), AI Reliability Lab (generated challenge, independent truth, engine agrees on variants), Evidence Dependency Graph (lineage and impact of an assumption), Scenario Builder (contradiction and solver-confirmed edit). `ui.spec.ts`: the guided demo now runs 8 steps; **axe-core finds no serious or critical violations on all 23 pages**.

### Found and fixed during P2 testing

- **Z3 crash under concurrent sessions.** A shared global Z3 context was corrupted by garbage collection on other threads: a native crash, or a hang at interpreter exit. Fixed with a per-section context; strict mode then found two unguarded Z3 uses in certificate issuing, also fixed.
- Reliability Lab tables broke words on mobile; the workspace card hid sidebar items at 1440×960; a raw `refuted` label in the Scenario Builder; duplicate-text locators after a saved run existed (CI run 50686781990).
- After `npm audit fix` upgraded Playwright, the browser binary had to be reinstalled; all 25 tests then passed.

No test was skipped, and none is marked as an expected failure.

## Backend (185)

| File | Tests | Covers |
|---|---|---|
| `test_core.py` | 19 | exact bounds, decisions, boundaries (P0) |
| `test_solver.py` | 5 | Z3 subgroup solver (P0) |
| `test_analysis.py` | 23 | analysis pipeline (P0) |
| `test_ingest.py` | 13 | file handling (P0) |
| `test_ai.py` | 24 | AI boundary, mocked provider (P0) |
| `test_api.py` | 9 | HTTP API (P0) |
| `test_public.py` | 7 | public-deployment safety: isolation, concurrency, hardening |
| `test_extract_v2.py` | 10 | extraction v2 post-processing, mocked provider |
| `test_optimizer.py` | 12 | Evidence Collection Optimizer |
| `test_arena.py` | 11 | AI Challenge Arena scoring and runs, mocked provider |
| `test_replay_repair.py` | 38 | Evidence Repair Studio and Investigation Replay |
| `test_public_experiments.py` | 14 | UCI Adult and UCI Bank Marketing experiments |

### P0 suites (93)

**`test_core.py`:** mathematics

- the demo numbers come out exactly (98%, 19.6%, 99.6%, 604, 75.5%), and the threshold 0.8 parses as exactly 4/5
- full population observed; no outcomes observed; unknown N; N = 0; invalid count relationships
- threshold already guaranteed; impossible threshold not clamped; exact equality under strict and non-strict operators
- restricted k range; mean bounds with and without limits; Wilson interval kept separate from identification bounds
- **Hypothesis properties:**
  - decisions match brute-force enumeration
  - lower ≤ upper, and both bounds can be attained
  - adding correctly observed outcomes never widens the bounds for a fixed N

**`test_solver.py`:** subgroup solver

- Z3 boundary worlds match brute force (Hypothesis)
- infeasible group constraints are reported with a reason
- allocations respect the boxes and the total; infeasible totals are rejected
- concurrent solves from 16 threads are safe (Z3 calls are serialised; without the lock this test crashes the process)

**`test_analysis.py`:** pipeline

- the main demo matches the specification
- an unconfirmed claim leads to *review*
- a respondent-scope claim is supported; an inconsistent reported value is contradicted; rounding tolerance holds exactly at the boundary
- population claims that are guaranteed or contradicted are classified correctly
- unknown N gives *insufficient*, never *false*; zero denominator
- missing values are distinguished from missing records; conflicting duplicates become unknown; duplicate reference IDs are rejected
- manual population totals, including invalid ones; filters apply to both datasets
- subgroup constraints are respected; infeasible constraints are reported; robustness works with an assumption range
- strict thresholds; mean claims; group comparison; causal claims go to review
- the public experiment's truth lies inside the bounds
- **Hypothesis:** the true complete-population rate is always inside the bounds under random masking

**`test_ingest.py`:** file handling

- CSV profile; semicolon delimiter; empty file; header-only file; duplicate headers; ragged rows reported
- malformed JSON; nested JSON wrappers; unsupported file type; size limit
- **XLSX formulas are never executed**
- PDF and text documents; injection heuristics

**`test_ai.py`:** AI boundary, with a **mocked** provider

- structured output is validated and grounded; fabricated quotes are flagged
- incorrect mappings are rejected; invalid values are dropped; percentages are normalised and out-of-range values discarded
- ambiguous denominator flag; generalisation detected deterministically; unsupported claims stay unsupported; schema violations raise
- **an injection document is isolated**; only schemas are sent, never rows
- missing credentials; timeout; rate limiting; invalid JSON; key sent in a header, not the URL; disallowed model
- daily quota falls back to the next allowed model; quota used up everywhere gives a clear `quota_exceeded`; fallback can be turned off
- agent tool loop with numeric grounding; step limit; planner is labelled; agent tools return aggregates only

**`test_api.py`:** HTTP API

- secrets don't leak through `/api/config`
- demo round trip
- upload validation and session isolation
- consent and credentials are enforced; agent falls back to the labelled planner without AI
- reports and exports; UCI ground truth in the report; sanitised errors; CSV cells cannot start spreadsheet formulas

**About the AI tests:** they use a fake HTTP transport and say **nothing about live model quality**.

### P1 suites (92)

**`test_optimizer.py`:** Evidence Collection Optimizer

- the guaranteed-width closed form matches enumeration of every outcome
- **the Z3 plan matches exhaustive enumeration of every integer plan** for all three objectives
- decision reachability and the extreme-outcome windows match enumeration of outcomes
- Aldermoor: a decision needs at least 604 favourable follow-ups to become possible
- **infeasible problems are reported with a reason:** a budget below the required minimums, a minimum above capacity, an unreachable target width, an unreachable decision. Invalid inputs are rejected
- **every strategy respects the budget**, and the optimized plan is never worse than cheapest-first, proportional or random
- greedy is suboptimal when confirmed ranges create slack (a constructed counterexample)
- the illustrative probabilities are labelled as an assumption, sum to 1, are 0 when too few outcomes are collected to reach the decision, and are offered only without rate assumptions
- the plan is canonical whatever the solver did before (same inputs, same plan)

**`test_arena.py`:** AI Challenge Arena, with a **mocked** provider

- the brute-force reference answers agree with the engine on every scenario
- the scenarios cover every required category and a mix of verdicts
- the tools return engine values and reject bad inputs
- **scoring:** truth is rewarded, over-generalisation is flagged as unsupported, abstention is scored separately
- the unassisted run uses the shared prompt and schema; the assisted run executes engine tools, then submits
- an assisted run without `submit_answer` fails cleanly; **provider failures are recorded, not hidden**
- aggregate metrics; saved results are labelled as saved; the live-run endpoint requires consent and a session, and rejects unknown scenarios

**`test_extract_v2.py`:** extraction v2 post-processing, with a **mocked** provider

- a respondent restatement is merged into the population claim; a count that is a denominator moves to supporting evidence
- an impossible percentage for the stated denominator is flagged; the population total is never used as the respondent denominator
- no primary claims gives a **structured abstention**
- causal wording is flagged for review, and the scope is never changed automatically; ungrounded values and conflicting operators are flagged
- **model output can't set status or provenance**
- number parsing ("nine in ten", "four out of five", "three quarters", decimals, thousands separators); achievable counts match brute force (Hypothesis)

**`test_replay_repair.py`:** Evidence Repair Studio and Investigation Replay

- **every number in a corrected statement comes from the engine**, for all four operators
- the validator rejects invented and rounded statistics; **AI rewording can't add or drop a statistic**
- the AI wording endpoint needs consent and records the model that answered
- repair requires a confirmed claim; it states the collection needed, taken from the optimizer
- the coverage gap between groups is stated in percentage points
- **replay:** export and verify round trip; **tampering is detected** (hash chain); the bundle survives a browser JSON round trip
- an equally optimal recorded plan is reported as *equivalent*, not hidden; an identical re-analysis isn't a new step
- uploaded data is re-computable only when embedded; **AI steps are replayed, never re-inferred**
- the timeline is isolated per session and bounded in size; garbage bundles are rejected

**`test_public.py`:** public-deployment safety

- **sessions never see each other's uploads**; requests without a session header share nothing and aren't stored
- invalid session headers aren't honoured; AI endpoints require a session
- **concurrent users get correct, isolated results:** 48 users on 16 threads, each with their own upload, all get the exact Aldermoor results (19.6%, 99.6%, 604) and see only their own data
- hardening headers are present and errors are sanitised

**`test_public_experiments.py`:** UCI Adult and UCI Bank Marketing

- ground truth matches the official dataset sizes (48,842 and 45,211 records)
- the masked files are exact subsets of the complete data, with the true outcomes
- **the pinned archives are the official downloads** (SHA-256)
- each demo runs end to end, and its hidden truth lies inside the bounds (4 demos)
- the naive generalisation is wrong on the outcome-dependent masks
- "at most" claims are worded as upper limits; a report includes ground truth only for the demo data itself

**About the AI tests:** they use a fake HTTP transport and say **nothing about live model quality**. Live results are in BENCHMARK_REPORT §7 and §9.

## Live AI checks (separate from the automated suite)

These ran on 2026-12-20 against the real Gemini API, through the server-side key. Details are in AI_INTEGRATION.md and BENCHMARK_REPORT.md §6, §7 and §9.

- **P0:** connection probe passed. Live extraction on Aldermoor, the UCI brief and the injection document behaved as expected. A live agent run took 6 tool steps, and its summary had no ungrounded numbers. Extraction benchmark v1: 12/12 valid outputs, P 0.42, R 1.00, F1 0.59. The live browser workflow passed for Aldermoor and UCI, with no console errors.
- **P1 extraction v2:** held-out set P 1.00, R 0.94, F1 0.97, scope 0.93; frozen set P 0.93, R 1.00, F1 0.96. 27/27 valid structured outputs.
- **P1 AI Challenge Arena:** 72/72 runs answered. Correct verdicts: 78% alone, 100% with MissingWorld's tools.

## Browser (17, Chromium, 1440×900 unless noted)

P0 (`workflow.spec.ts`, `data.spec.ts`, `ui.spec.ts`):

1. The complete investigation workflow reproduces the specified numbers across Overview, Verification, Population, Reality Split, Tipping Lab, Robustness, Evidence Graph and Reports, including the JSON and Markdown downloads.
2. Changing the threshold recomputes the tipping point.
3. The claim-review gate works, and an inconsistent reported value gives *Contradicted*.
4. A prompt-injection document is flagged.
5. The public-dataset experiment shows the hidden ground truth inside the bounds.
6. Dataset upload works: validation errors, profiling and removal.
7. The guided demo runs all ten steps on live state.
8. Settings toggles work: high contrast, reduced motion, text size.
9. The mobile drawer works at 390 px, and there's no document-level horizontal overflow at 390, 320 and 768 px.
10. **axe-core** finds no serious or critical violations (WCAG 2.0/2.1/2.2 A and AA tags) on **all 16 pages**. That now includes the Evidence Optimizer, Evidence Repair Studio, Investigation Replay and AI Challenge Arena. The check waits until each page has finished loading.
11. Keyboard: the skip link is the first Tab stop, and modal focus is trapped and released on Escape.

P1 (`p1.spec.ts`, `ui.spec.ts`):

12. **Evidence Optimizer:** an exact plan, the uncertainty corridor, and an example with confirmed ranges where the optimizer beats cheapest-first.
13. **Evidence Repair Studio:** the corrected statement is engine-verified, numbers show their provenance, the download contains the statement, and AI rewording needs a server key.
14. **Investigation Replay:** the hash chain, re-computation, export, re-verification of the exported bundle, and detection of a tampered bundle.
15. **AI Challenge Arena:** saved results are labelled as saved, the side-by-side answers render, and a live run needs a key.
16. **Public experiments:** UCI Adult (an "at most" claim) and UCI Bank Marketing load with hidden ground truth, and switching between them works.
17. **axe on interaction states:** hovered and selected list items keep readable text. This test failed before the fix described below.

## Accessibility

Issues found and fixed during testing:

- Muted text (#64748B) on tinted surfaces had a contrast ratio of 4.34:1. It's now raised to #526174 on those surfaces.
- The verdict label's opacity reduced its contrast.
- Two scrollable regions couldn't be reached by keyboard. They now have `tabIndex` and a label.
- The skip link was bypassed on first load, because route focus moved to main. Focus now moves only on navigation.
- The React Flow attribution link had low contrast.

Found and fixed in P1:

- **Selected and hovered list rows.** The theme colours are CSS variables, so Tailwind opacity classes such as `bg-brand-soft/60` were never generated. Selected rows had no highlight, and muted text on a hovered row measured 4.34:1. CI caught it (run 50593296885 failed). The fix uses solid tints and a hover rule, and the new interaction-state axe test (browser test 17) fails without it.
- The Arena's "A · model alone" colour and the ground-truth box label didn't reach 4.5:1. The text colour is now #6E5183 (6.0:1 on the subtle background).
- In the Evidence Repair Studio, screen readers heard a provenance note after every number. Only unverified numbers are now annotated (*not an engine value*), so the statement reads as plain prose.

Automated checks can't prove WCAG conformance, and **no formal WCAG 2.2 AA conformance is claimed**. Manual screen-reader testing (VoiceOver or NVDA) hasn't been done.

## Visual and responsive checks

Screenshots were taken and reviewed at 1440×960, 1366×768, 1280×800, 768×1024, 390×844 and 320×700 across all 12 P0 pages. Issues fixed:

- empty operator select
- truncated investigation selector
- overlapping bounds-bar labels
- overlapping y-axis label on the tipping chart
- crowded labels and backward edges in the Evidence Graph
- Data Workspace table actions overflowing
- a 5 px top-bar overflow at 320 px
- tables widening the page on mobile, fixed with `min-width: 0` on grid children and scrolling inside each table

- top-bar badges wrapping at 1440 px, when the dataset name is long
- agent step summaries cut mid-word, now cut at a sentence or word boundary
- tipping-chart region labels crowded at 320 px. Below 520 px they're shortened to "met"/"not met" and moved to the bottom of the chart.

The final P0 screenshots (1440×960, 22 images including mobile) are in `docs/screenshots/p0/`. They were inspected, and every page has `scrollWidth ≤ clientWidth`.

P1 pages were checked the same way. Issues fixed:

- the Arena answer table overflowed its card (scroll width 1,450 px). Each answer is now a label row plus an answer, truth and mark row
- at 1440×960, the longer sidebar pushed "Help & Methodology" under the workspace card. Items are now slightly more compact on desktop, and touch targets on mobile are unchanged
- long public-dataset names were truncated in the top bar. The masking mechanism moved to the tooltip, because the investigation selector already shows it
- the Repair Studio's severity badges have different widths, so the problem text didn't line up. They now sit in a fixed-width column
- the Arena legend wrapped mid-phrase at 390 px. The answer counts now go on their own line

The P1 screenshots are in `docs/screenshots/p1/`: 8 at 1440×960 and 3 mobile at 390×844. Each was inspected after the fixes, and the mobile pages have a scroll width of 390.
