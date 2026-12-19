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
- Models are limited to `MW_ALLOWED_MODELS`. The default is `gemini-2.5-flash`.
- The provider has a timeout (`MW_AI_TIMEOUT_SECONDS`) and retries on 429/5xx with backoff (`MW_AI_MAX_RETRIES`). It enforces a global per-minute limit and a per-session call limit. Token usage and latency are passed back to the UI.
- Errors are mapped to `missing_credentials`, `timeout`, `rate_limited`, `invalid_response` and `provider_error`. The UI shows each one with a retry where that makes sense.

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

## Live testing status

No Gemini API key was available in the development environment. The provider, schema handling, retries and error paths are tested against a mocked HTTP transport. **The quality of live model extraction hasn't been measured.** To measure it:

```bash
export GEMINI_API_KEY=...        # do not commit
backend/.venv/bin/python benchmarks/run_benchmarks.py --ai
```
