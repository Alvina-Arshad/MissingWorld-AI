# Independent evaluation

Every evaluation case bundled with MissingWorld AI was written by the project's developer, including the arena scenarios, the reliability templates and the frozen split. That is a research limitation: it measures the system against the author's own idea of the problem. This document describes how someone outside the project can evaluate it instead.

No externally authored cases have been run yet. Until they have, no result in this repository should be described as independent evaluation.

## What a case contains

Use [evaluation/external_cases_template.json](evaluation/external_cases_template.json). Each case has:

| Field | Meaning |
|---|---|
| `id`, `title`, `category` | Identification. Ids must be unique. |
| `document` | The evidence, exactly as the model should see it (up to 6,000 characters). |
| `criterion` | The investigation question, for example "at least 80% of the 1,000 members are satisfied". |
| `N`, `n`, `y` | The expected mathematical reading: population size, observed outcomes, positive observed outcomes. Give all three or none. With none, the expected reading is that the document does not supply the counts. |
| `operator`, `threshold` | The decision threshold, for example `>=` and `0.8`. |
| `expected_verdict` | One of `established_met`, `established_not_met`, `not_established`, `insufficient_information`. |
| `accepted_alternatives` | Other verdicts the rubric accepts, for example when the population is genuinely ambiguous. |
| `assumptions` | Assumptions the expected answer needs. |
| `rubric` | How a human should judge an answer. |

Set `"authored_independently": true` and name the `author` only when the cases were written by someone not involved in building MissingWorld AI. Only then does the application label the results as external.

When cases are imported, the application computes the reference verdict from the counts by brute force over every possible number of positive unknown outcomes. Any case where the author's expected verdict differs from that reference is listed as a disagreement. It is never overwritten: either the counts do not capture the document, or the expected verdict needs a second look. The evaluator decides which.

## The blind workflow

1. **Prepare cases.** The evaluator writes the cases in the template format and keeps the file private.
2. **Submit inputs without expected answers.** The evaluator shares a copy with only `id`, `document` and `criterion` for each case. The runner refuses any input that contains an expected verdict, accepted alternatives, a rubric or counts, so they cannot leak into the pipeline.
3. **Freeze the application version.** Record the commit (`git rev-parse HEAD` locally, or `/api/version` on a deployment) and the model name. The runner writes both into the sealed file.
4. **Execute investigations.** Run every case in both conditions: the model alone, and the same model with MissingWorld's verified tools. Use one model, with fallback disabled:

   ```
   MW_AI_MODEL_FALLBACK=0 backend/.venv/bin/python benchmarks/run_external_blind.py run inputs.json sealed.json --model gemini-3.5-flash-lite
   ```

   Every answer is written to `sealed.json` under one SHA-256 digest, together with a hash of the inputs, including failed requests.
5. **Reveal expected answers.** Only now does the evaluator release the full case file.
6. **Score results.**

   ```
   backend/.venv/bin/python benchmarks/run_external_blind.py score sealed.json expected.json report.json
   ```

   Scoring refuses a sealed file whose digest no longer matches. It reports, per condition, the cases answered, correct verdicts with a Wilson 95% interval, unsupported conclusions (a conclusive verdict the rubric does not accept), and runs lost to provider errors. Those runs are excluded from the rates and counted separately.
7. **Publish successes and failures.** Publish `report.json` in full, including every incorrect answer, every provider failure and every disagreement between the author and the reference. Do not drop cases after scoring.

## Without AI

The Reliability Laboratory page also takes an unblinded case file (Import external cases). It shows the author's expected verdict, the reference verdict computed from the counts, and the deterministic engine's verdict for each case. This checks the cases and the arithmetic, not the model, and needs no API key.

## What this does not establish

- Agreement with an evaluator's cases shows how the system behaves on those cases only.
- A small number of cases gives wide intervals. Report the interval, not only the rate.
- The tools check the arithmetic of the counts the model passes to them. They cannot detect a count the model misread or invented. The project's own live runs show this happening, for example a population size set equal to the number of respondents.
