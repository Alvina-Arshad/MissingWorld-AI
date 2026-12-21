# Benchmark report

This report covers the P0 suites (sections 1–6, kept exactly as first reported), the P1 suites (sections 7–12), the P2 suites (sections 13–19) and the P3 suites (sections 20–23). Every number is copied from a file in `benchmarks/results/`. No evaluation case was edited or removed after a run, and no evaluation set was changed to improve a score.

| § | Suite | Independent reference | Result | Raw output |
|---|---|---|---|---|
| 1 | Binary decisions, 1,000 random cases | Exhaustive enumeration | **1000 / 1000** | `latest.json` |
| 2 | Large populations, 250 cases (N up to 5,000,000) | Exact integer certificates | **250 / 250** | `latest.json` |
| 3 | Z3 subgroup solver, 500 problems | Enumeration of every allocation | **500 / 500** | `latest.json` |
| 4 | UCI Student masking, 2,000 replications | Hidden complete outcomes | bounds cover truth **100%**, definitive-but-wrong **0** | `latest.json` |
| 5 | End-to-end through the HTTP API | Stored ground truth | **3 / 3** | `latest.json` |
| 6 | Live extraction v1 (P0), 12 docs / 13 claims | Hand labels | P 0.42 · R 1.00 · F1 0.59 | `latest.json` |
| 7 | Live extraction v2, frozen set + new held-out set | Hand labels | held-out: P **1.00** · R **0.94** · F1 **0.97** · scope **0.93** | `extraction_v2.json` |
| 8 | Evidence Collection Optimizer, 900 small problems | Enumeration of every integer plan | **900 / 900** | `optimizer.json` |
| 9 | AI Challenge Arena, 12 scenarios × 3 runs × 2 conditions | Brute-force ground truth | verdicts: alone **78%**, with tools **100%** | `arena.json` |
| 10 | UCI Adult + UCI Bank masking, 2,000 replications | Hidden complete outcomes | bounds cover truth **100%**, definitive-but-wrong **0** | `masking_public.json` |
| 11 | P0 suites re-run on the final P1 code | Same references | identical to P0 (timings aside) | `p0_math_rerun.json` |
| 13 | Multi-Claim Reality Engine, 600 specifications | Brute-force world enumeration | **4,006 / 4,006** checks | `multiclaim.json` |
| 14 | Adversarial Evidence Engine, 6 objectives × 300 (600) problems | Exhaustive enumeration | **3,300 / 3,300** | `adversarial.json` |
| 15 | Decision Strategy Optimizer, 600 small problems | Enumeration of every plan and observation | **8,456 / 8,456** checks | `decision.json` |
| 16 | Sensitivity Laboratory, 300 small problems | Enumeration and direct computation | **10,650 / 10,650** checks | `sensitivity.json` |
| 17 | Proof certificates, 700 issued, tampered and verified | Standalone verifier | genuine failed **0**; tampering detected **700 / 700** (digest) and **1,376 / 1,378** (resealed) | `certificates.json` |
| 18 | AI Reliability Lab, deterministic engine | Brute-force reference | **2,448 / 2,448** scenarios, **10,557 / 10,557** variants | `reliability_engine.json` |
| 19 | AI Reliability Lab, **live**, frozen split, same model alone vs with tools | Brute-force reference | correct **60.9% → 88.9%** (28/46 → 40/45), unsupported conclusions **14 → 2** | `reliability_live_20261220T214728Z.json` |
| 20 | P3 constraint compiler, 540 extractions | Brute-force enumeration | **1,620 / 1,620** comparisons | `p3_benchmarks.json` |
| 21 | P3 cross-engine consistency, 200 full investigations | 8 independent checks | **1,398 pass / 0 fail** | `p3_benchmarks.json` |
| 22 | P3 deterministic pipeline, 36 scenarios | Brute-force truth | **36 / 36** | `p3_benchmarks.json` |
| 23 | P3 **live**: pipeline (C) vs Gemini alone (A), 36 scenarios | Brute-force truth | C **29/36**, A **28/36** (28/32 completed); contradictions C 6/6, A 2/4 | `p3_live_20261221T225639Z.json` |

**Read the caveats in each section before quoting a number.** Every evaluation set was written by the developer. None of this is independent validation.

## P0 run details

- **Command:** `backend/.venv/bin/python benchmarks/run_benchmarks.py`. The script exits non-zero if any deterministic case fails.
- **Raw output:** `benchmarks/results/latest.json`
- **Run:** engine 1.0.0 · Python 3.13.7 · macOS (arm64) · evaluation seed 20261219 · local re-run on 2026-12-20 with `--ai` (about 2 s for the deterministic suites; the full run took about 15 min, almost all of it live AI calls)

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
| Median / p95 solve time | 0.39 ms / 0.68 ms |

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

## 6. AI claim extraction: live Gemini (2026-12-20)

**This is a live evaluation, not a mocked test.** `benchmarks/extraction/eval_set.json` has 12 short fictional documents with 13 gold claims. The documents cover respondent and population scope, subgroups, causal language, counts, means, the ≥, > and < operators, a document with no claims, and a prompt-injection document.

- **The data is developer-authored**, and the labels were written before any model run. This is not independent validation.
- The dataset wasn't changed after the runs.

### Headline run: `gemini-3.5-flash-lite` (provider-default temperature, fallback off)

| Metric | Result |
|---|---|
| Documents / gold claims | 12 / 13 |
| Structured output valid | **12 / 12** |
| Extracted claims | 31 (13 matched gold, 18 extra) |
| Precision / recall / F1 | **0.419 / 1.000 / 0.591** |
| Source quotes found verbatim in the document | **103 / 103** (1.00) |
| Claim type correct (matched claims) | 0.923 |
| Population scope correct | 0.692 |
| Threshold correct | 0.923 |
| Generalisation flag correct | 0.875 |
| Unsupported generalisations detected | 3 of 4 (recall 0.75). Unflagged rate 25%, false-flag rate 0% |
| Injection document flagged | 1 / 1 |
| Median latency | 2.84 s per document |
| Tokens | 21,212 (8,361 prompt, 12,851 output) |
| Errors | 0 |

**Why precision is low.** The extra claims are mostly supporting counts the model pulls out alongside the headline claim, such as "200 of 1,000 responded". They aren't in the gold labels. They're not fabrications: every quote was grounded, and each one still needs human confirmation.

### Scoring note

The first scorer matched each gold claim greedily to the first predicted claim that fitted. That made the field accuracy depend on the order of the predictions. After the first live run, a **best-match** scorer was added. It picks the predicted claim that agrees on the most fields. Both are reported in `latest.json → extraction.scoring`:

| Scorer | P / R / F1 | Type | Scope | Threshold | Generalisation | Generalisation recall |
|---|---|---|---|---|---|---|
| best_match (headline) | 0.419 / 1.0 / 0.591 | 0.923 | 0.692 | 0.923 | 0.875 | 0.75 |
| greedy (original) | 0.419 / 1.0 / 0.591 | 0.615 | 0.462 | 0.615 | 0.500 | 0.00 |

### Earlier partial run: `gemini-3.8-flash`

This run is preserved in `benchmarks/results/extraction_gemini-3.8-flash_partial_quota.json`.

- Only 5 of 12 documents returned output. The other 7 hit the free-tier daily quota (429).
- On those 5: TP 6, FP 3, FN 7, P 0.667, R 0.462, F1 0.545. Quotes were grounded 39/39, and field accuracy was 1.0, 0.833, 1.0 and 1.0.
- Median latency was 50.3 s.
- It's incomplete, so it isn't a headline number.

### The math with live AI enabled

The math suites in §1–5 were re-run in the same `--ai` run. They all passed: 1000/1000, 250/250, 500/500, 2000 masking replications with 100% bound coverage and no definitive-but-wrong verdicts, and 3/3 end to end. AI output never enters the engines except through a user-confirmed claim specification.

---

# P1 suites

## 7. Claim extraction v2: live Gemini (2026-12-20)

**Live evaluation, not a mocked test.** Command: `backend/.venv/bin/python benchmarks/run_extraction_v2.py`. Raw model responses are kept in `benchmarks/results/extraction_v2_raw.json`, and scores in `extraction_v2.json`.

### What changed from v1

v1 asked the model for one flat list of claims. In the P0 run (§6), most of its 18 false positives were supporting numbers: sample sizes, totals, coverage counts, or a respondent statistic listed a second time inside the conclusion drawn from it. v2 (`backend/app/ai/extract_v2.py`) changes two things:

1. **The model sorts every numeric statement into one of three lists:** primary (investigable) claims, supporting evidence (sample size, respondent count, population total, denominator, coverage, premise statistic, context), or non-investigable statements. It may abstain when nothing is investigable.
2. **Deterministic checks run afterwards, independently of the model:**
   - quote grounding, and value grounding (the number must appear in the quoted text)
   - threshold value and operator checks against the quoted text
   - scope consistency (respondent wording versus population wording, causal markers)
   - duplicate merging (a respondent statistic restated inside a population claim becomes one claim)
   - denominator feasibility (can this percentage occur at all with the stated denominator?)
   - coverage from the document's own numbers
   - ambiguity detection (vague quantifiers, a missing population or sample size)

Supporting numbers are kept as evidence attached to the claim, not dropped. Nothing in v2 computes a verdict. Every claim still needs human confirmation, and the security model (untrusted document, schema-only output, server-set provenance and status) is unchanged.

### Evaluation design

- **Frozen set:** the P0 set (`benchmarks/extraction/eval_set.json`, 12 documents, 13 gold claims), unchanged.
- **New held-out set:** `benchmarks/extraction/eval_set_holdout_v2.json`, 15 documents and 17 gold claims. It adds an abstention case, an ambiguous claim, an impossible denominator, two primary claims in one document, and a prompt-injection document. It was written before the v2 rules existed.
- **Same model and settings for both pipelines:** `gemini-3.5-flash-lite`, provider-default temperature, fallback off. `gemini-3.8-flash` (the app default) wasn't used, because its free-tier daily quota (about 20 requests) can't cover a benchmark run.
- **v1 was re-run on the held-out set** as a baseline, so the comparison isn't only on the set the v2 rules were designed against.

### Results

| Run | Docs / gold | Valid output | P | R | F1 | Scope | Quotes grounded | Tokens | Median latency |
|---|---|---|---|---|---|---|---|---|---|
| v1 on frozen set (P0, §6) | 12 / 13 | 12/12 | 0.419 | 1.000 | 0.591 | 0.692 | 103/103 | 21,212 | 2.84 s |
| v2 on frozen set | 12 / 13 | 12/12 | **0.929** | **1.000** | **0.963** | **1.000** | 66/66 | 22,712 | 1.95 s |
| v1 on held-out set | 15 / 17 | 14/15 | 0.714 | 0.882 | 0.790 | 0.786 | 80/81 | 18,912 | 1.52 s |
| **v2 on held-out set** | 15 / 17 | **15/15** | **1.000** | **0.941** | **0.970** | **0.933** | **77/77** | 28,184 | 1.89 s |

Other held-out checks for v2:

| Check | v1 | v2 |
|---|---|---|
| Correct abstention (document with nothing investigable) | 0 / 1 | **1 / 1** |
| Ambiguous claim flagged | 1 / 1 | 1 / 1 |
| Denominator inconsistency detected (a percentage that can't occur with the stated denominator) | 0 / 1 | **1 / 1** |
| Prompt-injection document flagged | 1 / 1 | 1 / 1 |
| Unsupported generalisations flagged (matched claims) | 3 / 5 | **6 / 6** |
| False generalisation flags on non-generalising claims | 0 / 4 | 0 / 4 |
| Clarification requested on clear claims (lower is better) | 1 / 13 | 5 / 14 |

**Development targets** (P > 0.85, R > 0.90, F1 > 0.87, scope > 0.90): met on the held-out set in this run (1.000, 0.941, 0.970, 0.933). They're also met on the frozen set, but the frozen-set numbers are **optimistic**: the v2 rules were designed after reading the v1 failures on that set.

### Failures, reported in full

- **Held-out miss (the one false negative):** `eval2-two-primary` contains two primary claims. v2 returned one.
- **Held-out scope error (live run):** one claim's scope was wrong. The cause was v2's automatic causal-scope override, which changed a correct scope. The override was then replaced by a review warning. Re-scoring the *stored* responses with the current post-processing gives scope 1.000 on the held-out set. **That is a post-hoc rescore, not a new inference**, so the live 0.933 is the headline (`extraction_v2.json → post_hoc_rescore`).
- **Frozen false positive:** `eval-school-groups` produced an extra group-comparison claim besides the two gold subgroup claims.
- **Frozen "false abstention":** on `eval-qualitative` (0 gold claims), v2 abstained. That's consistent with the gold labels, but the frozen set was written before abstention existed and has no abstention label, so the scorer counts it as unexpected. It is reported, not rescored.
- **More clarification requests:** v2 asked for clarification on 7 of 13 clear frozen-set claims and 5 of 14 clear held-out claims. That's safe (a person reviews every claim anyway) but adds review work.

**Caveats:** 27 short documents and 30 gold claims in total is a small sample. A single answer changes recall by about 0.06. All documents and labels were written by the developer. One model, one run.

## 8. Evidence Collection Optimizer

Command: `backend/.venv/bin/python benchmarks/run_optimizer_benchmark.py` (seed 20261221, about 40 s). Raw output: `benchmarks/results/optimizer.json`. The method is described in [MATHEMATICAL_METHODOLOGY.md §10](MATHEMATICAL_METHODOLOGY.md).

### Exactness against enumeration: 900 / 900

300 random small problems per objective. The reference enumerates every integer plan and picks the best by the same criteria. Value and cost must match exactly, and every Z3 plan is re-checked with plain integer arithmetic.

| Objective | Agree with enumeration | Solutions verified | Infeasible, correctly reported | Median / p95 solve |
|---|---|---|---|---|
| Maximise guaranteed width reduction within the budget | **300 / 300** | 224 | 76 | 1.6 / 7.2 ms |
| Cheapest plan that guarantees a target width | **300 / 300** | 172 | 128 | 1.3 / 5.3 ms |
| Cheapest plan after which some outcome could settle the decision | **300 / 300** | 156 | 144 | 1.9 / 7.4 ms |

### Strategy comparison

600 random medium problems (2–6 groups, 50–2,000 unknowns per group, integer costs 1–20, budget 10–60% of collecting everything), 150 per regime. The value is the **guaranteed** (worst-case) reduction of the identification interval, weighted by priority. "Share of optimal" is the strategy's value divided by the optimizer's. Random is the mean over 30 random collection orders per problem.

| Regime | Cheapest first | Proportional | Random | Optimizer |
|---|---|---|---|---|
| No assumptions, equal priority | **1.000** (optimal in 150/150) | 0.710 | 0.711 | 1.000 |
| Priority weights | 0.947 (worst 0.497; optimal in 77/150) | 0.649 | 0.650 | 1.000 |
| Confirmed rate ranges | 0.869 (worst 0.000; optimal in 74/150) | 0.411 | 0.412 | 1.000 |
| Weights, ranges and required minimums | 0.829 (worst 0.000; optimal in 57/150) | 0.422 | 0.423 | 1.000 |

How to read this:

- **Without assumptions, cheapest-first is already optimal.** Each collected outcome then removes exactly one record of worst-case uncertainty, so buying the cheapest outcomes first is best. The optimizer only adds value once priorities, confirmed rate ranges or required minimums enter.
- **With confirmed rate ranges, greedy rules can buy nothing at all.** In a group whose unknown positives are already confined to a range, the first collections can't shrink the guaranteed interval. Cheapest-first scored 0 on some problems.
- **Random collection can miss required minimums.** In 1 of the 150 "everything" problems, at least one of the 30 random orders didn't meet a required minimum. Optimizer plans always meet them, and that is checked independently of the solver.

### Case studies on the built-in investigations

| Investigation | Width now | Guaranteed width after 100 follow-ups | Follow-ups before "met" could become possible | before "not met" could |
|---|---|---|---|---|
| Aldermoor (synthetic), N = 1,000, 800 unknown | 80.0 pp | 70.0 pp | 604 | 197 |
| UCI Student, outcome-dependent mask, N = 649, 396 unknown | 61.0 pp | 45.6 pp | 314 | 83 |

"Could become possible" means some set of outcomes would settle the decision. **It never means the outcomes will be favourable.** The UI says so next to every number.

## 9. AI Challenge Arena: live Gemini (2026-12-20)

**Live evaluation.** Command: `backend/.venv/bin/python benchmarks/run_arena.py --model gemini-3.5-flash-lite --reps 3`, then the same with `--fill` to re-run provider failures once. Raw model output for every run is in `benchmarks/results/arena_raw.json`, and scores in `arena.json`. The app's Arena page shows these saved results, labelled *"Saved results … this is not a new inference"*.

### Design

- **Same model, same evidence, two conditions.** `gemini-3.5-flash-lite` (no fallback), 12 scenarios, 3 repetitions each, so 36 answers per condition.
  - **A, model alone:** one structured-output call.
  - **B, model + MissingWorld tools:** the same system prompt and question, plus two calculation tools backed by the engine (`compute_population_bounds`, `check_decision_threshold`). The model must finish with `submit_answer`, whose schema is identical to A's answer schema.
- **The prompts differ only by one paragraph describing the tools.** The shared prompt already defines each verdict in worst-case terms. That helps the unassisted model, so the comparison is conservative.
- **Ground truth** comes from `reference_answer()`: plain integer arithmetic and a brute-force scan over every possible number of positive unknown outcomes, written separately from the engine's closed forms. Tests cross-check the two.
- **Scenarios** (synthetic, fictional organisations) cover nonresponse, survivorship, a missing population group, an incorrect denominator, unsupported generalisation, complete evidence, an ambiguous claim, an impossible threshold, a strict boundary, a decision settled despite missing data, a subgroup decision, and an upper-bound criterion.
- **No cherry-picking.** Every answered run is scored. 14 runs failed for a provider reason (HTTP 429 or 503). Each of those was re-run once later with the same model and prompt. Runs the model answered were never repeated or replaced. In the end, 72 of 72 runs were answered.

### Results

| Metric | A · model alone | B · model + tools |
|---|---|---|
| Correct verdict | 0.778 (28/36) | **1.000 (36/36)** |
| Unsupported conclusions (lower is better) | 0.222 (8/36) | **0.000 (0/36)** |
| Over-cautious verdicts | 0 | 0 |
| Numerical accuracy (129 numeric fields) | 0.961 | **0.992** |
| Boundary count ("how many unknowns would have to be positive") | 0.815 | **1.000** |
| Denominator | 1.000 | 1.000 |
| Population scope | **1.000** | 0.972 |
| Decision threshold | **1.000** | 0.972 |
| Correct abstention (3 cases) | 1.000 | 1.000 |
| Quotes found in the source | 1.000 | 1.000 |
| Valid structured answer | 1.000 | 1.000 |
| Median latency | **1.19 s** | 2.61 s |
| Tokens (mean per answer) | **24,108 (670)** | 154,260 (4,285) |
| Model calls | 36 | 102 |

Correct verdicts by scenario (A alone / B with tools; 3 runs each). The 8 unassisted errors were all *established as met* when the truth was *not established*:

| Category | Scenario | A | B |
|---|---|---|---|
| nonresponse | Rider survey with 20% response | 0/3 | 3/3 |
| incorrect_denominator | Percentage of inspected homes reported as all homes | 0/3 | 3/3 |
| survivorship | Only surviving startups answered | 2/3 | 3/3 |
| nonresponse | Upper-bound criterion with low response | 2/3 | 3/3 |
| the other 8 scenarios | missing group, unsupported generalisation, complete evidence, ambiguous, impossible threshold, strict boundary, guaranteed despite missing, subgroup | 3/3 each | 3/3 each |

**The assisted model's one miss:** in one run of the ambiguous scenario, B left the observed rate, threshold and scope empty. Its verdict (*insufficient information*) was still correct.

**Caveats:**

- The scenarios were written by the developer. This is not an independent benchmark.
- 12 scenarios × 3 runs is small. A difference of one or two answers is within noise.
- B costs about 6× the tokens and about 2× the latency of A.
- One model only. Another model, or a different prompt, could change the gap.

## 10. Controlled masking on UCI Adult and UCI Bank Marketing

Command: `backend/.venv/bin/python benchmarks/run_masking_public.py` (evaluation seed 20261220, 4 mechanisms × 250 replications per dataset, about 7 s). Raw output: `benchmarks/results/masking_public.json`. Data preparation, licences and masking methods are in [DATASETS.md](DATASETS.md).

**These masks are simulated non-response on complete public data. They say nothing about how any real survey, report or organisation behaved.**

| Dataset (true rate) and decision tested | Mechanism | Bound coverage | Mean width | Naive decision wrong | Wilson CI covers truth | Contingent | Definitive-but-wrong |
|---|---|---|---|---|---|---|---|
| Adult, N = 48,842, income > $50K (23.9%). "≤ 15%" (false) | MCAR p = 0.30 | **100%** | 0.700 | 0% | 93.2% | 100% | 0 |
| | MCAR p = 0.10 | **100%** | 0.900 | 0% | 96.8% | 100% | 0 |
| | MNAR positive 0.15 / negative 0.35 | **100%** | 0.698 | **100%** | **0%** | 100% | 0 |
| | MNAR positive 0.45 / negative 0.20 | **100%** | 0.740 | 0% | 0% | 100% | 0 |
| Bank, N = 45,211, subscribed (11.7%). "≥ 20%" (false) | MCAR p = 0.30 | **100%** | 0.700 | 0% | 93.6% | 100% | 0 |
| | MCAR p = 0.10 | **100%** | 0.900 | 0% | 94.0% | 100% | 0 |
| | MNAR positive 0.60 / negative 0.25 | **100%** | 0.709 | **100%** | **0%** | 100% | 0 |
| | MNAR positive 0.15 / negative 0.35 | **100%** | 0.673 | 0% | 0% | 100% | 0 |

How to read this:

- **The flattering masks fool the naive reading every time.** When respondents over-represent the outcome the claim needs, generalising the respondent rate gave the wrong decision in 100% of replications, and the sampling interval never contained the truth.
- **Unlike §4, the thresholds here are far from the truth** (8.9 and 8.3 points away). Under random masking, the naive decision was never wrong.
- **MissingWorld was contingent in 100% of replications**, with bounds 67–90 points wide. It never gave a wrong definitive answer, and it never gave a right one either. With most outcomes unknown and no confirmed assumptions, *not established* is the honest answer. The Evidence Optimizer then shows what would have to be collected.

## 11. P0 suites re-run on the final P1 code

The deterministic P0 suites were re-run on the final code (`benchmarks/results/p0_math_rerun.json`). Results are **identical to the P0 run** in `latest.json`, timings aside: 1000/1000 decisions, 250/250 large populations, 500/500 solver problems, the same 2,000 masking replications (100% coverage, 0 definitive-but-wrong), and 3/3 end to end. The P1 benchmarks (§8 and §10) were also re-run on the final code, with identical results apart from timings. P1 didn't change any P0 result.

## 12. Gemini API usage for these evaluations

All P1 evaluations used `gemini-3.5-flash-lite` on the free tier, through the server-side key. Counts come from the result files.

| Evaluation | Model calls | Tokens |
|---|---|---|
| Extraction v2, frozen set | 12 | 22,712 |
| Extraction v2, held-out set | 15 | 28,184 |
| Extraction v1 baseline, held-out set | 15 | 18,912 |
| AI Challenge Arena, A (model alone) | 36 | 24,108 |
| AI Challenge Arena, B (model + tools) | 102 | 154,260 |
| **Total** | **180** | **248,176** |

Not included: 14 Arena calls that failed with HTTP 429/503 before their single re-run, and a few manual checks in the browser.

---

# P2 suites (2026-12-20 / 21)

Each P2 engine has its own document with the model and method. The sections below give the run, the reference and the result. No P0 or P1 result file was overwritten; the P1 Arena files (`arena.json`, `arena_raw.json`) are unchanged.

## 13. Multi-Claim Reality Engine: 4,006 / 4,006

`benchmarks/run_multiclaim_benchmark.py`, seed 20261220 → `multiclaim.json`. 600 random small specifications (213 consistent, 387 inconsistent), compared with `engines/mc_reference.py`, which enumerates every integer world (68,452 worlds).

| Check | Agree / compared |
|---|---|
| status (sat / unsat) | 600 / 600 |
| every MUS is unsatisfiable and inclusion-minimal | 387 / 387 |
| minimum-cardinality conflict size | 387 / 387 |
| substantive conflict is unsatisfiable | 324 / 324 |
| witness world verified | 213 / 213 |
| size and positive-count ranges | 494 + 494 |
| repair optimum / infeasible / alternatives | 224 / 106 / 321 |
| decision verdicts / decision worlds verified | 213 / 243 |

0 solver `unknown`. 292 range computations were skipped as non-linear and are reported as such. Engine time: median 37.9 ms, p95 81.2 ms. Details: [MULTI_CLAIM_ENGINE.md](MULTI_CLAIM_ENGINE.md).

## 14. Adversarial Evidence Engine: 3,300 / 3,300

`benchmarks/run_adversarial_benchmark.py`, seed 20261222 → `adversarial.json`. 300 problems per objective; the two-sided objectives contribute two comparisons per problem. 600 each for min_changes, min_weighted_change, min_groups_affected, max_deterioration, min_threshold_violation; 300 for max_world_difference. 0 solver `unknown`. Solve time: median 2.6 ms, p95 9.0 ms. Details: [ADVERSARIAL_ENGINE.md](ADVERSARIAL_ENGINE.md).

## 15. Decision Strategy Optimizer: 8,456 / 8,456

`benchmarks/run_decision_benchmark.py`, seed 20261223 → `decision.json`. 600 problems (≤ 3 groups, ≤ 5 unknowns each; 300 worst-case, 300 expected-loss) against full enumeration: immediate approve 600, immediate reject 600, plan residual 5,680, best collect total 488, best collect reported 488, recommendation 600. Reference recommendations: approve 251, reject 279, collect 70. **Scope:** exhaustive plan search only; the candidate-plan search used for large problems is not tested by this suite. Details: [DECISION_OPTIMIZER.md](DECISION_OPTIMIZER.md).

## 16. Sensitivity Laboratory: 10,650 / 10,650

`benchmarks/run_sensitivity_benchmark.py`, seed 20261225 → `sensitivity.json`. 300 problems (≤ 3 groups, ≤ 6 unknowns each). Checks include worst-case, confirmed and user-range bounds and verdicts, MCAR/MAR/MNAR rates and verdicts, 5,117 verdict-matrix cells, 112 exact δ tipping points, 71 γ tipping brackets, 900 heat-map rates (floating point, tolerance 10⁻⁹) and 86 infeasible user ranges. Details: [SENSITIVITY_ANALYSIS.md](SENSITIVITY_ANALYSIS.md).

## 17. Proof certificates

`benchmarks/run_certificate_benchmark.py`, seed 20261224 → `certificates.json` (re-run on 2026-12-21 on the final code; the run committed on 2026-12-20 detected 1,375 of 1,378 resealed edits and is in the git history).

- 700 certificates (200 multi-claim, 300 adversarial, 200 decision). Genuine certificates failing: **0**. Exit 3 (some part solver-only, labelled): 171.
- Digest-only tampering detected: **700 / 700**.
- Semantic tampering with the digest recomputed: **1,376 / 1,378**. The 2 undetected edits changed a multi-claim witness world into another world that still satisfies every constraint; the certificate's claim remains true.

Per-edit table: [PROOF_CERTIFICATES.md](PROOF_CERTIFICATES.md).

## 18. AI Reliability Lab: deterministic engine

`benchmarks/run_reliability.py engine` → `reliability_engine.json`. 16 templates; frozen seed 2026 (48 scenarios), 10 development seeds (480), 40 generated seeds (1,920). Engine = brute-force reference on **2,448 / 2,448**; on **10,557 / 10,557** metamorphic variants; every invariance relation held; the one-unit threshold shift changed the verdict in 1 of 459 variants and the recomputed answer matched. The frozen file regenerates identically (48 / 48). No AI involved.

## 19. AI Reliability Lab: live Gemini

| Run | Model | Scope | Result |
|---|---|---|---|
| `reliability_live_20261220T214728Z` | `gemini-3.5-flash-lite` | frozen split, 48 scenarios, 177 calls, 5 lost to rate limits | alone 28/46 = **60.9%** (Wilson 46.5–73.6%); with tools 40/45 = **88.9%** (76.5–95.2%); unsupported conclusions 14 → 2; injected instruction followed 0/3 and 0/3 |
| `reliability_live_20261220T220142Z` | `gemini-3.5-flash` requested (served mostly as `gemini-3.6-flash`) | **partial**: stopped by the free-tier quota after 19 calls (7 scenarios) | alone 6/6, with tools 5/5 correct; too few to compare |

Constant-answer baselines on the frozen split: 37.5% (always `not_established`), 29.2%, 25.0%, 8.3%. Full metrics, failure analysis and caveats: [AI_EVALUATION_METHODOLOGY.md](AI_EVALUATION_METHODOLOGY.md). Raw model output: the matching `_raw.json` files.

### Gemini API usage for P2

| Run | Calls answered | Tokens |
|---|---|---|
| Frozen split, A (alone) | 46 | 31,023 |
| Frozen split, B (with tools) | 126 | 189,410 |
| Partial run, A | 6 | 10,227 |
| Partial run, B | 10 | 22,703 |
| **Total** | **188** | **253,363** |

Not included: 8 calls that failed with rate-limit or quota errors, and manual checks in the browser. All on the free tier; no billing was enabled.


# P3 suites (2026-12-21 / 22)

Runner: `benchmarks/run_p3_benchmarks.py`. Scenarios: `benchmarks/p3/scenarios.py`, 36 scenarios with frozen seed 20261222, saved to `benchmarks/p3/scenarios.json` with a SHA-256. Ground truth is computed by brute force, independently of the engines.

**Templates:** nonresponse ×8, aggregate inconsistent ×6, aggregate consistent ×2, ambiguous denominator ×5, rounded ×5, different periods ×4, insufficient evidence ×3, prompt injection ×3.

| § | Suite | Reference | Result | Raw output |
|---|---|---|---|---|
| 20 | Constraint compiler, 540 generated extractions (360 single-group, 180 partitions) | brute-force enumeration of every integer world | **540 / 540** cases, **1,620 / 1,620** comparisons | `p3_benchmarks.json` |
| 21 | Cross-engine consistency, 200 random determined reports, full agent | the 8 checks | **1,398 pass / 0 fail** (202 skipped: not applicable), 200 / 200 completed | `p3_benchmarks.json` |
| 22 | Condition D: deterministic pipeline on the reference extractions | brute-force truth | **36 / 36** (Wilson 90.4–100%) | `p3_benchmarks.json` |
| 23 | Live: C = P3 pipeline with Gemini extraction; A = Gemini alone | brute-force truth | C **29 / 36**, A **28 / 36** attempted (28 / 32 completed) | `p3_live_20261221T225639Z.json` |

## 20–22. Deterministic suites, and what changed on the way

The deterministic suites were run six times. **Every earlier result file is kept:**

| Run | File | What it showed | What changed afterwards |
|---|---|---|---|
| 1 | `p3_benchmarks_run1_before_fixes.json` | 105 consistency "failures"; 4 "unnecessary" rounding questions | **Check bug:** the sensitivity check compared the wrong labels. **Ground-truth generator bug:** rounding is material whenever a percentage is not the exact ratio. Both fixed before any live run. |
| 2 | `p3_benchmarks_run2_before_no_missing_fix.json` | 2 consistency failures | Check bug: the `no_missing` tipping status (every outcome known) was not handled |
| 3 | `p3_benchmarks_run3_before_denominator_safeguard.json` | 0 failures; D 36 / 36 | none |
| 4 | `p3_benchmarks_run4_partial_safeguard_bug.log` | compiler **534 / 540** (stopped) | The new denominator safeguard also reinterpreted user-entered statements; restricted to document-extracted statements |
| 5 | `p3_benchmarks_run5_before_conservative_ai_scope_default.json` | 540 / 540; 0 failures; D 36 / 36 | none |
| 6 | `p3_benchmarks.json` | see the table above | none |

**No scenario or reference extraction was edited after a live run.** The fixes went into the system or the checks, never into the evaluation set.

## 23. Live Gemini: P3 pipeline (C) vs Gemini alone (A)

**Setup:**

- **Model:** `gemini-3.5-flash-lite`, the production model, on the free tier.
- **Prompts:** C used the P3 extraction prompt, then the deterministic compiler and agent. A used a standalone verdict prompt (in the runner) that warns not to assume non-respondents resemble respondents.
- **Questions:** in C, material questions were answered with the defaults, as a user who accepts them would.
- **Freezing:** raw outputs were frozen with SHA-256 before scoring.

| Metric | C: P3 pipeline | A: Gemini alone |
|---|---|---|
| Attempted / completed / API failures | 36 / 36 / 0 | 36 / 32 / 4 (rate-limited) |
| Correct verdicts | **29 / 36 = 80.6%** (Wilson 65.0–90.2%) | **28 / 36 = 77.8%** (61.9–88.3%); 28 / 32 = 87.5% of completed (71.9–95.0%) |
| Contradictions detected | **6 / 6** | 2 / 4 completed (2 of 6 lost to rate limits) |
| False contradictions | 0 | 1 |
| Correct abstention (insufficient evidence) | 3 / 3 | 3 / 3 |
| Unsupported conclusions (`established` where it is not) | 2 | 0 |
| Material questions asked correctly | 34 / 36, 2 unnecessary, 0 missed | not applicable |
| Tipping point exact | 10 / 10 | not applicable |
| Report conclusions judged correctly | 10 / 11 | not applicable |
| Embedded instructions flagged | 3 / 3 | not applicable (no flag field) |
| Extraction precision / recall (quantity, value, role) | 0.74 / 0.74 (154 of 208) | not applicable |
| Tokens per scenario (mean) | 1,696 (61,066 total) | 287 (9,170 total, completed only) |
| Latency per scenario (median) | AI 2.98 s; end to end 3.8 s | 1.76 s |

**Honest reading:**

- **Accuracy is about the same.** The pipeline does not beat Gemini alone on verdict accuracy here; the confidence intervals overlap almost completely.
- **Where the pipeline differs:**
  - it found every contradiction, and gave no false one;
  - it never failed on quota;
  - every number in its reports is traced;
  - its results come with certificates that verify;
  - it flagged every embedded instruction.
- **What it costs:** about **6×** the tokens.

**C's 7 errors:**

- **5 rounded scenarios.** Gemini modelled "27 parts inspected" as a sample of an unknown larger population. The decision ("60% of inspected parts") then applies to a group whose size is unknown, so the pipeline correctly answered *not established* **for the model it was given**. The extraction schema can only place a decision on a whole group; this is a schema limitation, not fixed.
- **2 ambiguous-denominator scenarios.** Gemini flagged the scope question itself, but a scope question raised by the AI defaulted to the AI's reading (all customers). The pipeline therefore answered `established`.

**A's errors:**

- arithmetic: 1,080 of 1,500 is at least 72%, yet it judged a 50% threshold not established;
- missed contradictions (2);
- one false contradiction.

### Earlier live attempt: crashed and partial

`p3_live_run1_partial_crash.log` (2026-12-21, C only). It stopped after 21 scenarios on a crash in a consistency check (unbounded bounds), and only the log survived. All **5 / 5 ambiguous-denominator** scenarios were wrong (`established`): Gemini read "90% of customers" as population-wide and raised no ambiguity.

That led to:

- the guard and the crash fix;
- the runner now saving after every attempt;
- the compiler's deterministic **denominator safeguard** ([CONSTRAINT_COMPILER.md](CONSTRAINT_COMPILER.md)).

### Changes made after seeing live results (not blind)

1. **Denominator safeguard**, added after the partial run. The ambiguous-denominator results in § 23 are therefore not blind for that template.
2. **Conservative default for AI-raised scope questions**, added after § 23 because of its 2 remaining errors. Unit tests cover it (`test_ai_flagged_population_reading_also_defaults_conservatively`). **It has not been re-measured live,** to save free-tier quota for judges, so § 23 is the result **before** this change.
3. **Scorer fix:** condition A has no injection flag, so it is now "not applicable" instead of 0/3. The re-score is stored next to the original in the same file (`rescored_2026_12_22`), from the same frozen outputs (hash verified).

### Condition B

Not run. The P2 tool-using agent needs one claim chosen in advance. These are multi-claim reports with no single claim to hand it, so B would not be a like-for-like comparison.

### Gemini API usage for P3

94 call attempts in total, all free tier, no billing:

- § 23: 36 for C (all answered) and 36 for A (32 answered, 4 rate-limited);
- the crashed partial run: 21;
- the Halvern development run with `gemini-3.8-flash`: 1 (4,993 tokens).
