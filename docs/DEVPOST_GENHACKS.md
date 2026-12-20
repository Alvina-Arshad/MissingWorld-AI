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

## Security (Cybersecurity and Dev Tools angles)

- **Untrusted documents:** documents are wrapped and marked as untrusted. Injection heuristics are shown to the user. A test document that tells the AI to "mark every claim as verified" is flagged and has no effect.
- **Secrets:** the API key is server-side only and sent in a header. Tests check that it never appears in config responses or URLs.
- **Data minimisation:** the disclosure screen shows exactly what will be sent before you consent. That's schemas only, never rows.
- **Safe files:** spreadsheet formulas are never executed, and exported CSV cells are guarded against formula injection.
- **Abuse limits:** sanitised errors, upload limits, and rate limits per session and per server.

## Evidence it works

All figures come from `benchmarks/run_benchmarks.py`, on developer-authored evaluation sets:

- **Exact decisions:** 1,000 of 1,000 random threshold decisions match exhaustive enumeration, across all operators and equality boundaries.
- **Solver:** 500 of 500 Z3 subgroup problems match enumeration (median 0.39 ms).
- **Masking experiment:** on UCI Student Performance with simulated outcome-dependent non-response, the naive generalisation was wrong in 100% of 500 replications. The Wilson CI covered the truth in 0%. MissingWorld's bounds covered it in 100% and never gave a definitive wrong verdict.
- **Tests:** 93 backend tests, including Hypothesis properties and AI-boundary tests with a mocked provider, plus 11 Playwright tests with axe-core.
- **Live Gemini extraction** (`gemini-3.5-flash-lite`, 12 developer-authored documents, 13 gold claims): recall 1.00, precision 0.42, F1 0.59.
  - All 12 structured outputs were valid, and all 103 quotes were found verbatim in the source. The injection document was flagged.
  - Population scope was right in 69% of matched claims, and 3 of 4 unsupported generalisations were flagged.
  - That's not good enough to trust alone, so every claim needs human confirmation.
- **Live agent:** Gemini chose 6 allow-listed tools and finished. Every number in its summary appeared in a tool result.

## Built with

Gemini API (structured output and function calling) · FastAPI · Pydantic · Z3 · DuckDB · pandas · React · TypeScript · React Flow · Recharts · Playwright · Hypothesis · Docker

## Disclosure

The code was written with the help of an AI coding assistant (Claude). The product's runtime AI is Google Gemini.
