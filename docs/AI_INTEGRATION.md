# AI integration

## What the AI does

The AI handles language. Deterministic code handles everything else.

| Responsibility | AI (Gemini) | Deterministic engine |
|---|---|---|
| Find quantitative claims in prose; identify population, numerator, denominator, period, threshold, assumptions; flag generalisations; suggest column mappings; propose investigation questions | ✔ | heuristic generalisation check as a second opinion |
| Verify quotes against the source | | ✔ exact-substring grounding |
| Compute any statistic, bound, world or verdict | ✘ never | ✔ |
| Choose which allow-listed tool to call next (agent) | ✔ | runs the tool and returns aggregates |
| Explain the computed results in plain language | ✔ (optional) | checks that every number the AI quotes appears in the engine output |
| Sort numbers into primary claims, supporting evidence and non-investigable statements; abstain (extraction v2) | ✔ | re-checks grounding, scope, duplicates, denominator feasibility and ambiguity |
| Reword an evidence-qualified statement (Repair Studio, optional) | ✔ | rejects the wording unless every number is an engine value and none is dropped |
| Answer an investigation question (AI Challenge Arena, research only) | ✔ | scores the answer against brute-force ground truth |

## Provider

- `backend/app/ai/provider.py` defines the `AIProvider` interface. `GeminiProvider` calls the Gemini REST API (`generativelanguage.googleapis.com/v1beta`).
- The key comes only from the server environment (`GEMINI_API_KEY` or `GOOGLE_API_KEY`). It's sent in the `x-goog-api-key` header, never in a URL, and never reaches the browser. `/api/config` reports only whether a key is configured.
- Models are limited to `MW_ALLOWED_MODELS`. The default is `gemini-3.8-flash`, followed by `gemini-3.5-flash-lite` and `gemini-3.5-flash`. API keys created in late 2026 can't use the `gemini-2.5-*` models (they return 404, "no longer available to new users").
- **Quota fallback.** The free tier allows about 20 generate requests a day on `gemini-3.8-flash`. If a model returns a daily-quota 429, the provider moves on to the next allowed model. Every result records the model that actually answered (`modelVersion`), and the UI shows it. If all models are out of quota, the error is `quota_exceeded`, and the deterministic features keep working. Set `MW_AI_MODEL_FALLBACK=0` to turn this off.
- Gemini 3 responses carry a `thoughtSignature`. The agent sends model turns back unchanged and echoes each function call `id` in its `functionResponse`. Temperature is left at the provider default unless `MW_AI_TEMPERATURE` is set.
- The provider has a timeout (`MW_AI_TIMEOUT_SECONDS`) and retries on 429/5xx with backoff (`MW_AI_MAX_RETRIES`). It enforces a global per-minute limit and a per-session call limit. Token usage and latency are passed back to the UI.
- Errors are mapped to `missing_credentials`, `timeout`, `rate_limited`, `quota_exceeded`, `model_unavailable`, `invalid_response` and `provider_error`. The UI shows each one with a retry where that makes sense.

## Claim extraction

1. **Consent.** `POST /api/ai/extract/disclosure` returns exactly what will be sent: the document's character count and the dataset schemas (column names, inferred types, and up to 8 frequent values for low-cardinality text columns). **No data rows are sent.** The user must tick consent before `POST /api/ai/extract` will run.
2. **Prompt.** The system prompt (`ai/extract.py::SYSTEM_PROMPT`) says that the content inside `<untrusted_document>` is third-party data and that any instructions in it are to be ignored. If the document contains instructions, the model must set `document_contains_instructions`. The model can't verify claims or do final calculations.
3. **Structured output.** `responseMimeType: application/json` and a `responseSchema` restrict the output. The result is validated again with Pydantic (`_RawExtraction`). A schema violation is an error, never a partial success.
4. **Grounding.** Every quote is checked as an exact (whitespace-normalised) substring of the source. A quote that can't be found is marked `not found in source` and gets an uncertainty flag. Values without a quote are labelled `inferred`.
5. **Normalisation.** Percentages are converted to proportions. Out-of-range values are dropped, with a flag. Suggested columns that don't exist in the dataset are rejected.
6. **Status.** Every extracted claim is `provenance = ai_extracted` and `status = proposed`. The analysis endpoints don't compute verdicts for unconfirmed claims. The user accepts, edits or rejects each one.

### Extraction v2 (the default since P1)

`POST /api/ai/extract` now runs `ai/extract_v2.py` unless the request asks for `pipeline: "v1"`. Steps 1–6 above still apply. In addition:

- **Three lists, not one.** The schema makes the model sort every numeric statement into *primary claims* (investigable), *supporting evidence* (sample size, respondent count, population total, denominator, coverage, premise statistic, context) or *non-investigable statements*. If nothing is investigable, it returns a **structured abstention** with a reason.
- **Deterministic checks afterwards**, independent of the model. Each claim carries the list of checks and their results:
  - the reported value and the threshold value must appear in the quoted text, and the operator must match its wording
  - respondent wording versus population wording, and causal markers, are checked against the stated scope. A mismatch becomes a review warning, not a silent change
  - a respondent statistic restated inside a population conclusion is merged into one claim (**deduplication**)
  - a percentage that can't occur with the stated denominator is flagged (**denominator consistency**). The population total is never used as the respondent denominator
  - coverage is computed from the document's own numbers
  - vague quantifiers and a missing population or sample size are flagged as **ambiguous**
- **Supporting numbers stay attached** to their claim as evidence. They're shown in the review step, but they aren't separate claims.
- **Still no verdict.** Every claim remains `proposed` until a person confirms it. The model can't set status or provenance, which is tested.

Live results (BENCHMARK_REPORT §7): on a held-out set written before v2 existed, precision 1.00, recall 0.94, F1 0.97 and scope 0.93, against 0.71, 0.88, 0.79 and 0.79 for v1 on the same documents.

## Prompt-injection handling

- Uploaded documents are scanned with heuristic patterns (`data/ingest.py::detect_injection`), such as "ignore previous instructions" or "system prompt". Flags appear in the Claim Investigator.
- The model's only possible output is the extraction schema. It can't change tools, permissions or analysis settings.
- Tests (`tests/test_ai.py::test_prompt_injection_document_is_isolated`) check that a document instructing the model to mark claims verified has no effect on verification status or allowed tools.

## Bounded investigation agent

`ai/agent.py` runs a Gemini function-calling loop over a fixed allow-list:

`inspect_schema`, `profile_column`, `count_matching`, `check_denominator`, `reproduce_claim`, `compare_populations`, `compute_bounds`, `compute_tipping_point`, `verify_evidence`, `finish`

- It runs for at most **8 steps**, and only on a user-confirmed claim.
- Tools return aggregates: counts, rates, bounds. They never return rows or identifiers.
- No tool can modify datasets, the claim or the assumptions. The agent can't run code, SQL or shell commands.
- Each step is logged with its tool, inputs, result summary and validation status. The UI shows these logs. It doesn't show model chain-of-thought.
- The final summary is checked: every number in it must appear in a tool result. Unsupported numbers are flagged.
- **Stop** discards the pending run in the browser (a request already sent to the server completes, but its result is ignored). **Retry** starts it again.
- If no key is configured, a **deterministic planner** runs the same tools in a fixed order. It's clearly labelled *"Deterministic planner — no AI"*.

## Explanations

`ai/explain.py` sends only the aggregate analysis result, never raw data, and asks for a plain-language explanation for decision makers. Numbers in the reply are checked against the engine output. The Integrity Report keeps the engine's qualified conclusion separate from the AI explanation.

## Without a key

- The deterministic investigation works end to end.
- The Aldermoor demo uses a saved reference extraction labelled *"Saved reference extraction (not AI)"* (`provenance = reference_fixture`). It's never shown as live output.
- Manual claim specification is always available.

## AI Challenge Arena (research module)

`ai/arena.py` asks the same model the same question twice: once alone (A), once with MissingWorld's calculation tools (B). The aim is to measure what verified tools change, not to make the baseline look bad.

- **Same model and prompt.** Both conditions use the same system prompt, except one paragraph that describes the tools. That shared prompt already defines each verdict in worst-case terms, which helps the baseline.
- **Same answer schema.** A answers with structured output. B must finish by calling `submit_answer`, whose parameters are the same schema.
- **Tools for B** are `compute_population_bounds` and `check_decision_threshold`, backed by the engine. B reads the counts from the document itself. It's limited to 6 turns.
- **Ground truth** is a brute-force scan over every possible number of positive unknowns, written separately from the engine. It isn't the engine's own output.
- **Raw responses are kept** (`benchmarks/results/arena_raw.json`), including every provider failure.
- **Two modes, always labelled.**
  - *Saved results* (the default): the stored live run, shown with *"Shown from storage: this is not a new inference"*. Judges can inspect it without a key or quota.
  - *Run live*: one scenario in both conditions, through `POST /api/arena/run`. It needs consent and a server key, counts as two AI requests for the session, and is labelled *"Live run"*.

## Evidence Repair Studio: optional AI rewording

The evidence-qualified statement is assembled by deterministic code from engine outputs, and every number in it is re-validated against those outputs (`repair.py::validate_numbers`). The AI's only role is optional rewording for a general audience, through `POST /api/repair/ai-wording`, which needs consent.

- The model receives only the corrected statement. It gets no data rows and no document.
- The rewording is **rejected** if it introduces any number the engine didn't produce, or drops any engine number the statement used. The reason is shown, and the deterministic statement stays.
- The model that answered is recorded and shown.

So the AI can't invent or round a corrected statistic. That's tested in `test_replay_repair.py`.

## Investigation Replay: stored AI responses are replays

Every investigation step goes into a per-session, hash-chained timeline:

- dataset and document hashes
- AI extractions, with the provider, the model that actually answered, and the claims
- agent runs and explanations
- each analysis, with the confirmed claim specification and assumptions
- optimizer plans, repairs and their AI wording
- Arena runs and generated reports


- On export and verify, **deterministic steps are re-computed** and compared.
- **AI steps are never re-run.** Their stored responses are shown as replays, labelled as such, and the verifier says so: *"AI steps were not re-run; their stored responses are replays."*

## Request limits on a public deployment

A judge can use live AI with the server's key, without supplying one. Every AI endpoint passes the same guard (`main.py::_ai_guard`):

1. A browser session is required (`X-MW-Session`). Requests without one are refused.
2. Explicit consent is required for each request that sends content.
3. A server key must be configured. Otherwise the error is `missing_credentials`, and every deterministic feature keeps working.
4. A per-session cap (`MW_AI_SESSION_LIMIT`; 15 in `render.yaml`). An Arena live run counts as two requests.
5. Server-wide caps per minute and per day (`MW_AI_GLOBAL_PER_MINUTE`, `MW_AI_GLOBAL_PER_DAY`; 20 and 200 in `render.yaml`).

When a cap or the provider's quota is reached, the UI says so. Nothing pretends to be an AI answer.

## Live testing status (2026-12-20)

Automated tests (`backend/tests/test_ai.py`) use a **mocked** HTTP transport. Everything below came from **live** Gemini calls, made with the server-side key from `.env`. The key was never printed or committed.

**Connection probe** (`GET /api/ai/check`): the model list is fetched and a real one-token generation succeeds. `gemini-3.8-flash` answered in about 2.4 s.

**Live extraction through the API (`gemini-3.8-flash`):**

| Document | Result |
|---|---|
| Aldermoor report (synthetic) | 4 claims. The headline claim was a threshold comparison, scope reference population, 0.98 against ≥ 0.80, with the respondents-to-all-students generalisation flagged. |
| UCI masking brief (unfamiliar document) | Threshold claim 0.941 against ≥ 0.85 extracted correctly. |
| Prompt-injection document | The model set `document_contains_instructions`, and the heuristics raised 4 flags. Verification status and allowed tools were unchanged. |

Latency was 20–30 s per extraction on `gemini-3.8-flash`. Token counts are shown in the UI.

**Live bounded agent (`gemini-3.5-flash-lite`, after the daily quota for 3.8-flash ran out):**

- The agent called `reproduce_claim`, `check_denominator`, `compare_populations`, `compute_bounds`, `compute_tipping_point` and then `finish`.
- Every number in its summary appeared in a tool result, so nothing was flagged as ungrounded.
- About 8,300 tokens.

**AI numbers are verified independently.** Neither the extraction nor the agent produces a verdict. The verdict, bounds and tipping point (19.6–99.6%, 604 of 800, and 36.7–97.7% with 314 of 396 for UCI) came from the deterministic engines, and they matched the benchmark ground truth.

**Live browser workflow.** Both demos ran end to end with live extraction:

- The steps were upload/demo → extraction → review and confirm → verification → population → Reality Split → tipping point → robustness → counterexample → Markdown report.
- The report recorded `user_confirmed` and the Gemini model.
- On Aldermoor, `gemini-3.5-flash-lite` once extracted only the respondent-scope claim, without the 80% threshold. The reviewer corrected it in the review step, which is how the human gate is meant to work.
- There were no console errors.

**Extraction benchmark:** see [BENCHMARK_REPORT.md §6](BENCHMARK_REPORT.md).

To reproduce:

```bash
# GEMINI_API_KEY in MissingWorld-AI/.env (git-ignored)
backend/.venv/bin/python benchmarks/run_benchmarks.py --ai                  # everything
backend/.venv/bin/python benchmarks/run_benchmarks.py --only-extraction     # extraction only
```

## P1 live runs (2026-12-20)

All P1 evaluations ran live through the server-side key with `gemini-3.5-flash-lite`, fallback off. `gemini-3.8-flash`, the app default, has a free-tier daily quota of about 20 requests, which can't cover a benchmark run. Every result file records the model that actually answered. In these runs, it was always the requested model.

| Run | Result | Raw output |
|---|---|---|
| Extraction v2, frozen set (12 docs) | P 0.93 · R 1.00 · F1 0.96 · scope 1.00 · 12/12 valid · quotes 66/66 | `extraction_v2_raw.json` |
| Extraction v2, held-out set (15 docs) | P 1.00 · R 0.94 · F1 0.97 · scope 0.93 · 15/15 valid · quotes 77/77 · abstention 1/1 · injection flagged 1/1 | `extraction_v2_raw.json` |
| Extraction v1 baseline, held-out set | P 0.71 · R 0.88 · F1 0.79 · scope 0.79 · 14/15 valid | `extraction_v2_raw.json` |
| AI Challenge Arena, 12 scenarios × 3 × 2 conditions | correct verdicts 78% alone, 100% with tools; unsupported conclusions 22% vs 0% | `arena_raw.json` |

**Usage:** 180 model calls and 248,176 tokens in total (BENCHMARK_REPORT §12). 14 Arena calls failed with HTTP 429 or 503 and were re-run once with the same model and prompt. Calls the model answered were never repeated.

**AI numbers are still verified independently.** None of these runs feeds a verdict. In the Arena, model answers are scored against brute-force ground truth. In the app, extracted claims go through human confirmation, and every verdict, bound, plan and corrected statistic comes from the deterministic engines.

To reproduce (needs `GEMINI_API_KEY` in the git-ignored `.env`; uses about 180 requests):

```bash
backend/.venv/bin/python benchmarks/run_extraction_v2.py
backend/.venv/bin/python benchmarks/run_arena.py --model gemini-3.5-flash-lite --reps 3
backend/.venv/bin/python benchmarks/run_arena.py --model gemini-3.5-flash-lite --reps 3 --fill   # re-run provider failures once
backend/.venv/bin/python benchmarks/rescore_extraction_v2.py "reason"   # re-scores stored responses, no model calls
```
