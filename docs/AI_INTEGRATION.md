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
