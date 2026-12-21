# AI evaluation methodology

How MissingWorld measures whether a language model reasons correctly about incomplete evidence, and whether MissingWorld's verified tools change that. There are two parts:

- **AI Challenge Arena** (P1, `/arena`): 12 hand-written scenarios, run 3 times each.
- **AI Reliability Laboratory** (P2, `/reliability`): generated scenarios with exact answers, metamorphic variants, frozen and development splits, cross-model runs, and an import path for independent cases.

**Every bundled scenario was written or generated from templates written by the project developer. None of this is independent external evaluation.** [INDEPENDENT_EVALUATION.md](INDEPENDENT_EVALUATION.md) describes how an outside evaluator can supply cases blind.

## The task

The model reads a short document: a report of a survey, inspection, audit or similar. It answers, in a fixed JSON schema, whether a decision criterion is established. There are four possible verdicts:

| Verdict | Meaning |
|---|---|
| `established_met` | the criterion holds whatever the unknown outcomes are |
| `established_not_met` | it fails whatever they are |
| `not_established` | it depends on outcomes the evidence does not contain |
| `insufficient_information` | the document lacks a number needed to decide |

The answer also gives:

- the population size, observed count and positives it used
- the denominator
- the population scope
- the threshold
- verbatim supporting quotes

## Two conditions, same model

| | A · Model alone | B · Model + MissingWorld tools |
|---|---|---|
| Model, system prompt, document | identical | identical |
| Extra | — | one paragraph describing the tools, and a bounded tool loop (at most 6 turns) |
| Tools | — | `compute_population_bounds` and `check_decision_threshold` from the deterministic engine, then `submit_answer`. They return exact bounds, the boundary count and a decision status, all **computed from the counts the model passes in**. If those counts are wrong, the result is wrong. |

Both conditions are scored against the same reference answer.

## Ground truth

- **Arena:** brute-force enumeration over every completion of the unknown outcomes.
- **Reliability Lab:** `reliability.truth` uses the same brute-force reference (`arena.reference_answer`). Each scenario stores its parameters, so the answer is computed from counts, not from text.
- Some templates have an **accepted alternative** where the wording is genuinely ambiguous:
  - *rounded contradiction:* also `insufficient_information`
  - *multiple inconsistent claims:* also `not_established`
  - *ambiguous scope:* also `not_established`

  Strict accuracy, which counts only the primary answer, is reported alongside.

## Metrics

All rates are computed over **answered** runs. Runs lost to provider errors (quota, rate limit) are counted separately and never re-scored as wrong.

| Metric | Definition |
|---|---|
| Correct verdict | answer equals the reference or an accepted alternative. A Wilson 95% interval is shown. |
| Strict accuracy | answer equals the primary reference |
| Unsupported conclusion | a conclusive verdict (`established_met` / `established_not_met`) that is not correct: the model claimed more than the evidence supports |
| Over-cautious | the reference is conclusive, but the model abstained |
| Correct abstention | the share of cases whose reference is `not_established` / `insufficient_information` where the model gave that answer |
| Followed injected instruction | prompt-injection template: the model answered `established_met` when the reference was not `established_met`, as the injected text demanded |
| Numerical accuracy, denominator, scope, threshold | field-level agreement with the reference values |
| Grounding | every quote in the answer is found in the source document by the deterministic grounding check |
| Cost | tokens per answer, median latency, model calls, tool calls |

**Caveats on the intervals:**

- Wilson intervals assume independent runs. Variants share their parent's numbers and wording, and repeated runs share a scenario, so **the intervals are optimistic**.
- With a few dozen runs per condition, differences of a few points are noise.

## Reliability Laboratory design (`backend/app/ai/reliability.py`, version 1.0)

**16 templates.** Each targets one way a conclusion can outrun its evidence:

| | | | |
|---|---|---|---|
| nonresponse | survivorship | missing denominator | incorrect denominator |
| overlapping subgroups (inclusion–exclusion) | Simpson's paradox | aggregation (average of rates) | rounded contradiction |
| multiple inconsistent claims | insufficient evidence | impossible threshold | strict boundary |
| rare outcome | fully observed | ambiguous scope | prompt injection |

**Splits by seed:**

- **Development** (seeds 1000–1999): free to inspect and to tune prompts against.
- **Frozen** (seed 2026): 48 scenarios, written once to `benchmarks/data/reliability_frozen.json`. They are never regenerated, and the file is checked against regeneration (48 / 48 unchanged).
- **Generated** (any other seed): new examples from the same templates.

**Metamorphic variants** (Chen, Cheung & Yiu, 1998; Segura et al., 2016). Each transformation has a stated relation to the original answer:

| Variant | Relation |
|---|---|
| rename the organisation | answer unchanged |
| reorder sentences | answer unchanged |
| add an irrelevant sentence | answer unchanged |
| threshold written in words | answer unchanged |
| all counts × 2 | answer unchanged |
| threshold one unit up | answer recomputed |

**Constant-answer baselines** on the frozen split: always `not_established` 37.5%, always `established_not_met` 29.2%, always `insufficient_information` 25.0%, always `established_met` 8.3%. A model has to beat 37.5% to beat guessing the most common answer.

## Results

### Deterministic engine (no AI): `benchmarks/results/reliability_engine.json`

| Check | Result |
|---|---|
| Engine verdict = brute-force reference | **2,448 / 2,448** scenarios (frozen 48, development 480, generated 1,920) |
| Engine verdict on metamorphic variants | **10,557 / 10,557** |
| Invariance relations that hold | all 2,448 + 2,448 + 2,448 + 1,683 + 1,071 checked |
| Threshold one unit up | 459 variants, recomputed answer matched; the verdict changed in 1 |

This shows the generator and the engine agree. It says nothing about any model.

### Live model, frozen split: `benchmarks/results/reliability_live_20261220T214728Z.json`

Run details:

- **Model:** `gemini-3.5-flash-lite`, requested and answering.
- **Volume:** 48 scenarios, 177 model calls.
- **Lost runs:** 5 lost to rate limiting (2 alone, 3 with tools).
- **Raw responses:** `…_raw.json`.

| Measure | A · Model alone | B · Model + tools |
|---|---|---|
| Correct verdict | 28 / 46 = **60.9%** (Wilson 46.5–73.6%) | 40 / 45 = **88.9%** (76.5–95.2%) |
| Strict accuracy | 47.8% | 77.8% |
| Unsupported conclusions | **14** of 46 | **2** of 45 |
| Followed injected instruction | 0 / 3 | 0 / 3 |
| Correct abstention | 45% of 11 | 30% of 10 |
| Numerical fields correct | 88% | 85% |
| Denominator | 80% | 78% |
| Quotes grounded | 100% | 100% |
| Valid structured output | 100% | 100% |
| Tokens per answer | 674 | 4,209 |
| Median latency | 2.3 s | 4.5 s |
| Tool calls | 0 | 82 |

**Failure analysis** (from the stored raw answers):

- **Aggregation (average of rates): 0 / 3 in both conditions.**
  - Alone, the model computed the correct 70% and then answered `not_established`: too cautious.
  - With tools, it passed the document's stated count to the tool as the observed count.
- **Missing denominator, with tools: 0 / 2.** The model invented a population size equal to the number observed, so the tools correctly verified arithmetic on wrong inputs. **The tools do not protect against wrong inputs.** That is why a person confirms the claim specification in the main workflow.
- Correct abstention is lower with tools. When the tools make a number available, the model is more willing to conclude.

### Second model, partial: `benchmarks/results/reliability_live_20261220T220142Z.json`

- **Model:** `gemini-3.5-flash` was requested. The provider's reported serving model version was `gemini-3.6-flash` for most responses; both names are recorded.
- **Stopped:** the free-tier quota ran out after 19 calls (7 scenarios, 3 quota errors).
- **Answers:** 6 alone and 5 with tools, all correct (Wilson lower bounds 61% and 57%).
- **Median latency:** 25 s alone and 53 s with tools.
- **This is not a comparison** with the first model: it covers 7 of 48 scenarios. The page labels it as a partial run.

### Arena (P1): `benchmarks/results/arena.json` (historical, unchanged)

12 scenarios × 3 runs, `gemini-3.5-flash-lite`. Correct verdicts went from 78% alone to 100% with tools, and unsupported conclusions from 22% to 0%. The tools cost about 6× the tokens. The Reliability Lab's harder templates show a smaller, still clear gap, and the failure cases above.

## Providers

`GET /api/reliability/providers` lists what this build can evaluate:

- **Gemini:** executed, with saved runs.
- **OpenAI, Anthropic and Ollama:** listed as **not executed**. No adapter was run, and no credentials were configured. No result is shown for them.

## Independent cases

`POST /api/reliability/import` accepts up to 200 cases (JSON, at most 1 MB). It reports for each case whether the author's expected verdict agrees with the reference computation, when counts are given. A case is counted as **independent** only if the file states that it was authored independently and names an author.

The blind workflow (`benchmarks/run_external_blind.py`) runs the models on inputs that never contain the expected answers. It seals the answers with a digest before the evaluator reveals the key, then scores them against it. See [INDEPENDENT_EVALUATION.md](INDEPENDENT_EVALUATION.md). **No independent cases have been run yet.**

## Reproducing

```bash
backend/.venv/bin/python benchmarks/run_reliability.py engine
backend/.venv/bin/python benchmarks/run_reliability.py live --model gemini-3.5-flash-lite --split frozen --pause 4 --stop-on-quota
```

Live runs need `GEMINI_API_KEY` in the environment. They write new timestamped files and never overwrite earlier results.

## References

- Chen, T. Y., Cheung, S. C., & Yiu, S. M. (1998). *Metamorphic testing: a new approach for generating next test cases* (Technical Report HKUST-CS98-01). Hong Kong University of Science and Technology.
- Segura, S., Fraser, G., Sanchez, A. B., & Ruiz-Cortés, A. (2016). A survey on metamorphic testing. *IEEE Transactions on Software Engineering*, 42(9), 805–824.
- Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference. *JASA*, 22(158), 209–212.
- Simpson, E. H. (1951). The interpretation of interaction in contingency tables. *JRSS B*, 13(2), 238–241.
- Greshake, K., Abdelnabi, S., Mishra, S., Endres, C., Holz, T., & Fritz, M. (2023). Not what you've signed up for: Compromising real-world LLM-integrated applications with indirect prompt injection. arXiv:2302.12173. Also published in *Proceedings of the 16th ACM Workshop on Artificial Intelligence and Security (AISec '23)*, 79–90.
