# MissingWorld AI: GenHacks 2026 submission (AI / Agentic Systems track)

**Tagline:** An AI investigator that can't fake the math.

## The problem

Language models are good at reading reports and bad at being trusted with conclusions.

Ask a chatbot whether "98% of respondents are satisfied, so most of our 1,000 students are" holds up. You'll get a fluent answer that nobody can verify. The real answer needs exact arithmetic over what *wasn't* observed: 800 unknown outcomes. With that, the true rate could be 19.6% or 99.6%.

## Our approach: AI proposes, engines verify, a person confirms

MissingWorld AI splits the job along a strict trust boundary:

| Layer | Does | Can't |
|---|---|---|
| **Gemini extraction** | Turn prose into a typed claim specification (scope, population, numerator, denominator, threshold, assumptions), with an exact source quote for every field | Write code, SQL or numbers that reach a verdict |
| **Bounded agent** | Pick tools from a fixed allow-list (inspect schema, count records, check denominator, reproduce claim, compute bounds and tipping point, verify evidence) for up to 8 steps | See rows, change data or assumptions, run code |
| **Deterministic engines** | Exact rational bounds, integer decision boundaries, Z3 subgroup optimisation, record-level alternative worlds, independent pandas/DuckDB reproduction | Be overridden by the AI |
| **Human review** | Confirm or edit each claim and assumption before anything is verified | |

Every model output is checked by validation:

- Responses must fit a schema.
- Quotes must appear verbatim in the source, or they're flagged.
- Suggested columns must exist in the dataset.
- Any number the agent puts in its final summary must appear in a tool result.

## Agentic features

- **Real function calling** over a fixed tool allow-list. Each step is logged with the tool used, its inputs, a result summary and a validation status. The UI shows those logs, not hidden reasoning.
- **Stop and Retry** controls, and an iteration limit.
- **A deterministic planner** runs the same tools without AI. It's clearly labelled, so the system still works, and stays honest, without a key.
- **Extraction v2** makes the model sort every number into primary claims, supporting evidence or non-investigable statements, and lets it **abstain**. Deterministic checks then verify quotes, values, thresholds, scope, duplicates and denominator feasibility. The model can't set a claim's status.
- **The AI can't invent statistics.** In the Evidence Repair Studio, the corrected statement is assembled from engine outputs. An AI rewording is accepted only if every number in it is an engine value and none is dropped.
- **Replays aren't inferences.** Investigation Replay re-computes deterministic steps and shows stored AI responses as replays. It never re-runs them, and never presents them as live output.

## Does the tool boundary actually help? The AI Challenge Arena

We measured it, rather than asserting it. The same model (`gemini-3.5-flash-lite`) got the same 12 scenarios, 3 times each, in two conditions:

- **A:** the model alone.
- **B:** the model plus two engine-backed tools, finishing with a `submit_answer` call that uses the same schema as A.

The prompts are identical except for one paragraph describing the tools, and that shared prompt already explains the verdicts in worst-case terms, which helps A. Ground truth is a brute-force scan over every possible outcome. Raw responses are kept, and provider failures were re-run once, never cherry-picked.

| | A · model alone | B · model + tools |
|---|---|---|
| Correct verdict | 78% (28/36) | **100% (36/36)** |
| Unsupported conclusions | 22% (8/36) | **0%** |
| Boundary count correct | 81% | **100%** |
| Population scope / threshold | **100% / 100%** | 97% / 97% |
| Median latency · tokens per answer | **1.2 s · 670** | 2.6 s · 4,285 |

All 8 of A's errors were confident *established as met* answers on nonresponse, survivorship and wrong-denominator traps. B's single slip was leaving three fields empty in an ambiguous case, with the right verdict. The scenarios are synthetic and developer-written, and 36 answers per condition is a small sample.

## Security (Cybersecurity and Dev Tools angles)

- **Untrusted documents:** documents are wrapped and marked as untrusted. Injection heuristics are shown to the user. A test document that tells the AI to "mark every claim as verified" is flagged and has no effect.
- **Secrets:** the API key is server-side only and sent in a header. Tests check that it never appears in config responses or URLs.
- **Data minimisation:** the disclosure screen shows exactly what will be sent before you consent. That's schemas only, never rows.
- **Safe files:** spreadsheet formulas are never executed, and exported CSV cells are guarded against formula injection.
- **Abuse limits:** sanitised errors, upload limits, and rate limits per session and per server.

## Evidence it works

All figures come from the scripts in `benchmarks/` (results in `benchmarks/results/`), on developer-authored evaluation sets:

- **Exact decisions:** 1,000 of 1,000 random threshold decisions match exhaustive enumeration, across all operators and equality boundaries.
- **Solver:** 500 of 500 Z3 subgroup problems match enumeration (median 0.39 ms).
- **Masking experiment:** on UCI Student Performance with simulated outcome-dependent non-response, the naive generalisation was wrong in 100% of 500 replications. The Wilson CI covered the truth in 0%. MissingWorld's bounds covered it in 100% and never gave a definitive wrong verdict.
- **Evidence Optimizer:** 900 of 900 evidence-collection plans match exhaustive enumeration, across all three objectives.
- **Tests:** 185 backend tests and 17 Playwright tests. The backend tests include Hypothesis properties, AI-boundary tests with a mocked provider, cross-session isolation, and 48 concurrent users. The Playwright tests include axe-core on all 16 pages.
- **Live Gemini extraction** (`gemini-3.5-flash-lite`, developer-authored documents):
  - v1 (P0), 12 documents and 13 gold claims: recall 1.00, but precision 0.42, because supporting counts were extracted as claims.
  - v2, on a held-out set written before v2 existed (15 documents, 17 claims): precision 1.00, recall 0.94, F1 0.97, scope 0.93. All 15 outputs were valid and all 77 quotes were grounded. The abstention case, the ambiguous claim, the impossible denominator and the injection document were each caught.
  - v2 still missed one of two claims in a document, and over-requests clarification, so every claim is still confirmed by a person.
- **Live agent:** Gemini chose 6 allow-listed tools and finished. Every number in its summary appeared in a tool result.

## Built with

Gemini API (structured output and function calling) · FastAPI · Pydantic · Z3 · DuckDB · pandas · React · TypeScript · React Flow · Recharts · Playwright · axe-core · Hypothesis · Docker

## Honest status

- **Live demo:** https://missingworld-ai.onrender.com (free Render instance; the first request after idle time can take about a minute). Source: https://github.com/Alvina-Arshad/MissingWorld-AI
- **Every evaluation set is developer-authored.** These are small, non-independent benchmarks.
- **Free-tier Gemini quota** applies to the public demo (default `gemini-3.5-flash-lite`). The deterministic features and saved Arena results work without it.

## Disclosure

The code was written with the help of an AI coding assistant (Claude). The product's runtime AI is Google Gemini.
