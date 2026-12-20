# Test report

These are the latest local results, from 2026-12-20 on macOS arm64 with Python 3.13.7, Node 24 and Chromium (Playwright 1.49). CI (`.github/workflows/ci.yml`) runs the same commands on Ubuntu with Python 3.12 and Node 22. Its frontend, backend and docker jobs are green on GitHub.

| Suite | Command | Result |
|---|---|---|
| Backend unit, property and API tests | `cd backend && .venv/bin/python -m pytest -q` | **93 passed** |
| Frontend unit tests | `cd frontend && npm test` | **4 passed** |
| Type check and production build | `cd frontend && npx tsc --noEmit && npm run build` | **clean** |
| Browser end-to-end and accessibility | `cd frontend && npx playwright test` | **11 passed** |
| Deterministic benchmarks | `backend/.venv/bin/python benchmarks/run_benchmarks.py` | all suites pass (see BENCHMARK_REPORT.md) |

## Backend (93)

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

## Live AI checks (separate from the automated suite)

These ran on 2026-12-20 against the real Gemini API. Details are in AI_INTEGRATION.md and BENCHMARK_REPORT.md §6.

- **Connection probe:** passed.
- **Live extraction:** Aldermoor, the UCI brief and the injection document behaved as expected.
- **Live agent run:** 6 tool steps, and its summary had no ungrounded numbers.
- **Live extraction benchmark:** 12/12 valid outputs, P 0.42, R 1.00, F1 0.59.
- **Live browser workflow** for Aldermoor and UCI: passed, using a scripted Playwright run against a local server with the key. There were no console errors.

## Browser (11, Chromium, 1440×900 unless noted)

1. The complete investigation workflow reproduces the specified numbers across Overview, Verification, Population, Reality Split, Tipping Lab, Robustness, Evidence Graph and Reports, including the JSON and Markdown downloads.
2. Changing the threshold recomputes the tipping point.
3. The claim-review gate works, and an inconsistent reported value gives *Contradicted*.
4. A prompt-injection document is flagged.
5. The public-dataset experiment shows the hidden ground truth inside the bounds.
6. Dataset upload works: validation errors, profiling and removal.
7. The guided demo runs all ten steps on live state.
8. Settings toggles work: high contrast, reduced motion, text size.
9. The mobile drawer works at 390 px, and there's no document-level horizontal overflow at 390, 320 and 768 px.
10. **axe-core** finds no serious or critical violations (WCAG 2.0/2.1/2.2 A and AA tags) on any of the 12 pages.
11. Keyboard: the skip link is the first Tab stop, and modal focus is trapped and released on Escape.

## Accessibility

Issues found and fixed during testing:

- Muted text (#64748B) on tinted surfaces had a contrast ratio of 4.34:1. It's now raised to #526174 on those surfaces.
- The verdict label's opacity reduced its contrast.
- Two scrollable regions couldn't be reached by keyboard. They now have `tabIndex` and a label.
- The skip link was bypassed on first load, because route focus moved to main. Focus now moves only on navigation.
- The React Flow attribution link had low contrast.

Automated checks can't prove WCAG conformance, and **no formal WCAG 2.2 AA conformance is claimed**. Manual screen-reader testing (VoiceOver or NVDA) hasn't been done.

## Visual and responsive checks

Screenshots were taken and reviewed at 1440×960, 1366×768, 1280×800, 768×1024, 390×844 and 320×700 across all 12 pages. Issues fixed:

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
