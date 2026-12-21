# Document-to-constraint compiler

Source: [`backend/app/engines/compiler.py`](../backend/app/engines/compiler.py) (version `mc-compile/1.0`).
Extraction schema: [`backend/app/ai/extract_mc.py`](../backend/app/ai/extract_mc.py) (version `mc-extract/1.0`).

The compiler is the only place where text becomes mathematics. The AI proposes a typed
extraction: groups, numeric statements and quotes. The compiler validates it and turns it into
constraints for the Multi-Claim Reality Engine (Z3, exact rationals). **The AI never writes Python,
SQL, shell commands or solver expressions**, and nothing it returns is executed.

## Pipeline

```
document ──► extraction (AI, saved reference, dataset profile or user)
               │  Pydantic schema: ids [a-z][a-z0-9_]{0,31}, 6 quantities, 5 operators, ≤12 groups, ≤60 statements
               ▼
           compile_extraction()
               │  grounding: quote found verbatim in the document, value found in the quote
               │  typing: rates are % or proportions in [0,1]; counts are whole numbers
               │  structure: unknown parents, duplicate ids and cycles are rejected
               ▼
           clarify()  ── flips each unresolved choice, re-solves, asks only if the answer changes
               ▼
           MCSpec (facts) + conclusions (tested, never added as facts) + assumptions + rejected statements
```

## What it supports

| Construct | Encoding |
|---|---|
| Group of size N | integer `n(g) = N` |
| Known outcomes (respondents, inspected units) | separate group `g__obs` ⊆ `g` |
| Positive count among known or all | integer `p(g__obs)` or `p(g)` |
| Rate among known or all | exact rational on `p/n`; `=` with "92%" means [91.5%, 92.5%] by default (rounding) |
| `=`, `>=`, `<=`, `>`, `<` | equality, non-strict and strict inequalities |
| Subgroups | subset relations; **exclusive** / **exhaustive** only when stated or confirmed |
| Single-child parent | subset relation (never an equality) |
| Decision threshold | a decision on one group, op and threshold, evaluated over all feasible worlds |
| Report conclusions | separate test claims: supported / contradicted / not established |
| Several reporting periods | most common period is main; others excluded unless the user includes them |
| Dataset evidence | observed counts per group from a mapped column (origin `dataset`, hard) |
| Costs and losses | money strings parsed strictly ("€250,000", "40 EUR"); negatives and decimals rejected |

## What it rejects (never approximated)

- a quote that is not in the document, or a value that is not in its quote;
- a rate above 100% or a count that isn't a whole number;
- an unknown group, a duplicate id, a cyclic hierarchy;
- a decision on an unknown group;
- anything outside the six quantities. Medians, averages and free-text claims stay as notes.

Rejected statements are listed with their reason in the preview. A report with no compilable
statements ends as `insufficient_evidence`, never as a verdict.

## Clarification only when it matters

Unresolved choices ("dimensions") are listed below. The compiler re-solves with each alternative
and compares a signature made of consistency status, decision verdict and conclusion verdicts.
**Only material choices are asked.** The others are recorded as assumptions with their default.

| Dimension | Default | Why the default |
|---|---|---|
| `rounding` | nearest unit written | the conventional reading of "92%" |
| `exclusive:<parent>` | not assumed | overlap is possible unless stated |
| `exhaustive:<parent>` | not assumed | subgroups may not cover everyone |
| `scope:<statement>` (flagged by the AI) | as extracted | the extractor read the sentence |
| `scope:<statement>` (**denominator safeguard**) | known outcomes only | conservative, see below |
| `period:<period>` | excluded | figures from different periods are not assumed comparable |

If the user leaves questions open, the run continues as a **conditional investigation**: up to
four combinations of the material choices are solved and reported side by side.

### Denominator safeguard

Added on 2026-12-21 after the first live P3 benchmark run. Gemini read "90% of customers are
satisfied" as a population-wide rate, although only 1,000 of 4,000 customers had responded.
It also raised no ambiguity, so all five ambiguous-denominator scenarios came back
`established` instead of `not_established`.

The rule does not rely on the AI. Take a statement extracted from a document that gives a rate
or count for a whole group in which only part of the outcomes are known. If its quote doesn't
say it covers everyone ("all", "every", "entire", "whole", "total", or the group's size), it is
read as describing only the known outcomes. The user is asked if that reading changes the answer.
User-entered and dataset statements are never reinterpreted.

**Note for the benchmark:** this rule was added after seeing those five failures. Results
for that scenario family afterwards are therefore not blind (see
[BENCHMARK_REPORT.md](BENCHMARK_REPORT.md)).

## Meaning of a contradiction

A contradiction is valid **only relative to the compiled model**: the statements that were
grounded and compiled, plus the recorded assumptions. The report lists both. A corrected model
(set a claim aside, or apply the minimum correction) is always labelled **HYPOTHETICAL** and
needs the user's confirmation.

## Validation

- `benchmarks/run_p3_benchmarks.py`, part 1: 540 generated extractions (360 single-group, 180
  partitions). Each is compiled and solved, and compared with brute-force enumeration over
  every integer world (1,620 comparisons). Results: `benchmarks/results/p3_benchmarks.json`.
- `backend/tests/test_investigation.py`: grounding, rejection, partitions, periods, rounding,
  material and immaterial questions, the safeguard and API isolation.
