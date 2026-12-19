# Benchmark report

- **Command:** `backend/.venv/bin/python benchmarks/run_benchmarks.py`. The script exits non-zero if any deterministic case fails.
- **Raw output:** `benchmarks/results/latest.json`
- **Run:** engine 1.0.0 · Python 3.13.7 · macOS (arm64) · evaluation seed 20261219 · local run on 2026-12-19 · about 2 s in total

All numbers below are copied from that file. No case was edited or removed after it was run.

## Independence and separation

- The deterministic suites compare the engine with **independent references**: exhaustive enumeration of every completion, enumeration of every subgroup allocation, and exact integer certificates. They share none of the engine's decision logic.
- The evaluation seed (20261219) differs from the seeds used in development tests. The Hypothesis property tests in `backend/tests` use their own generated examples.
- **Every evaluation set was written by the developer.** No independent real-world validation has taken place.

## 1. Binary decision exactness: 1000 / 1000

Random cases with N between 1 and 60. They cover all four operators and a mix of thresholds:

- exact-equality boundaries
- thresholds outside the identification interval
- thresholds on a 1/20 grid
- thresholds with denominator 997

About 28% of cases also use a restricted feasible range. For each case, every k in the feasible range is enumerated, and the reference status, minimum satisfying world and closest failing world are derived independently.

| Case mix | Count |
|---|---|
| guaranteed | 239 |
| impossible | 252 |
| contingent | 453 |
| no missing outcomes | 56 |
| restricted feasible range | 276 |
| threshold exactly attainable (equality boundary) | 336 |

Result: **1000 / 1000 match** (status, boundary worlds and both bounds). Time: 29 ms.

## 2. Large populations: 250 / 250

N ranges from 1,000 to 5,000,000. Each case is checked with an exact certificate:

- the returned boundary k satisfies the decision
- its neighbour towards failure fails
- the extreme completion satisfies it
- the closest failing world fails

Result: **250 / 250**.

## 3. Subgroup solver (Z3): 500 / 500

250 random problems, each solved for both *satisfy* and *fail*:

- 1–3 groups, each with 0–12 unknowns
- random rate boxes on a 0.1 grid
- about 8% of groups deliberately given empty integer boxes

The reference enumerates every allocation in the Cartesian product of the boxes.

| Metric | Value |
|---|---|
| Agree with enumeration (status and optimal total) | **500 / 500** |
| Feasible solutions independently verified | 184 / 184 |
| Feasible solutions reported optimal | 184 / 184 |
| Infeasible problems correctly reported unsat | 316 |
| Median / p95 solve time | 0.44 ms / 0.97 ms |

Many problems are infeasible for one direction (the threshold falls outside the boxes), so there are more unsat cases than sat ones.

## 4. UCI controlled masking: 4 mechanisms × 500 replications

The dataset is UCI Student Performance (`student-por.csv`, CC BY 4.0), with outcome pass = G3 ≥ 10:

- N = 649, of whom 549 pass, so the true rate is **84.6%**
- the decision tested is *population pass rate ≥ 85%*, which is false

The analysis sees only the masked observations. The complete outcomes are hidden.

| Mechanism | Bound coverage | Mean bound width | Naive decision wrong | Mean abs. error, observed rate vs truth | Wilson CI covers truth | MissingWorld definitive-but-wrong |
|---|---|---|---|---|---|---|
| MCAR p = 0.40 | **100%** | 0.600 | 39.4% | 0.013 | 97.0% | 0 |
| MCAR p = 0.20 | **100%** | 0.800 | 42.2% | 0.022 | 95.0% | 0 |
| MNAR pass 0.45 / fail 0.15 | **100%** | 0.596 | **100%** | 0.098 | **0%** | 0 |
| MNAR pass 0.30 / fail 0.60 | **100%** | 0.653 | 0% | 0.114 | 0% | 0 |

How to read this:

- **Bound coverage is 100% by construction.** Worst-case bounds always contain the truth. This row checks that the implementation is correct, not that the method is especially good.
- Under **outcome-dependent non-response**, generalising the respondent rate gave the wrong decision every time. The usual sampling interval (Wilson, with FPC) never contained the truth. This is the failure MissingWorld is built to expose.
- The naive error rates under MCAR (around 40%) are high mainly because the 85% threshold is **within 0.4 points of the true rate**. That was a deliberate choice for a hard decision. With thresholds further from the truth, naive MCAR decisions would be wrong far less often.
- In every replication, MissingWorld classified the decision as *contingent* (not established). It never gave a definitive wrong answer. The price is that it never gave a definitive right answer either: unrestricted bounds are wide. Confirmed assumptions (group bounds, rate ranges) are how users narrow them.

## 5. End-to-end: 3 / 3

These checks run through the HTTP API (`TestClient`) for `aldermoor`, `uci-mnar` and `uci-random`:

- counts match the stored ground truth
- pandas and DuckDB agree
- the required count matches (604 for Aldermoor)
- every world is verified and keeps N
- the true UCI rate lies inside the bounds
- JSON report, Markdown report and worlds CSV are all generated

Result: **3 / 3**.

## 6. AI claim extraction: not run

`benchmarks/extraction/eval_set.json` has 12 short fictional documents with 13 gold claims. They cover:

- respondent and population scope, subgroups and causal language
- counts and means
- ≥, > and < thresholds
- a qualitative document with no claims
- a prompt-injection document

The harness reports precision, recall, F1, field accuracy (type, scope, threshold, generalisation flag), whether injection was flagged, and latency.

**It has not been run**, because no Gemini API key was available. No extraction-quality numbers exist yet, and none are claimed. To run it: `benchmarks/run_benchmarks.py --ai` with `GEMINI_API_KEY` set.
