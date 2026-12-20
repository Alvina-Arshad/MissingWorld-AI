# Demo script (about 2:55)

Record at 1440×960 in Chrome. Before you start, run Settings → Reset demonstration. Every number on screen comes from the running engines. If a hackathon's video limit is shorter, drop the rows marked *(optional)*.

| Time | Screen | Action | Narration |
|---|---|---|---|
| 0:00 | Overview | Hold on the headline | "What if everything your data tells you is correct, but your conclusion is still unsupported? MissingWorld investigates the evidence you *don't* have." |
| 0:10 | Overview | Click **Open the Aldermoor investigation** | "A fictional university reports that 98% of students are satisfied, well above its 80% target." |
| 0:18 | AI Claim Investigator | Show the highlighted source and the claim fields | "The AI turns the report into a structured claim. Every field is tied to an exact quote. Here it caught the jump from respondents to *all students*. It proposes; a person confirms." Click **Confirm specification**. *(If a key is configured, run **Extract claims with AI** first. Otherwise point to the 'Saved reference extraction (not AI)' badge.)* |
| 0:34 | Statistical Verification | Point to 196/200 and the 'pandas = DuckDB' check | "Two independent engines reproduce the 98%. The statistic is correct." |
| 0:44 | Population Explorer | Point to the 20% coverage and the Business row | "But only 200 of 1,000 students answered. 800 outcomes are unknown, and coverage is uneven across faculties." |
| 0:54 | **Reality Split** | Click **Generate worlds** and let the mosaic animate | "Two worlds, one dataset. Both keep every observed answer and all 1,000 students. In one, satisfaction is 99.6%. In the other, it's 19.6%. Both are verified as consistent with the evidence." |
| 1:14 | Reality Split | Switch to **Decision boundary** | "Where does the decision flip? 604 positive unknowns gives exactly 80%. 603 gives 79.9%. Z3 finds the boundary, and it's checked independently." |
| 1:28 | Tipping Point Lab | Drag the assumed rate past 75.5% | "To meet the target, 75.5% of non-respondents must be satisfied. Nothing in the data shows that. So the conclusion is *not established*: not false, not true." |
| 1:45 | **Evidence Optimizer** | Move the budget slider to 200; point to the corridor | "So what should we collect next? With 200 follow-ups, the guaranteed uncertainty drops from 80 to 60 points, whatever they show. And no plan with fewer than 604 follow-ups could establish the target. More data makes a decision *possible*, never guaranteed." |
| 2:05 | **AI Challenge Arena** | Hold on the scoreboard, then open one scenario | "Does verified math change what an AI concludes? The same Gemini model, the same evidence. Alone, it got the verdict right 78% of the time, and 22% of its answers claimed more than the evidence supports. With MissingWorld's tools: 100% and 0%. Saved live results, on a small benchmark we wrote ourselves." |
| 2:25 | Overview selector *(optional)* | Switch to **Adult · outcome-dependent** | "On real public census data with simulated non-response, the respondent rate says under 15%. The hidden truth is 23.9%. It sits inside our bounds, and the naive conclusion is wrong." |
| 2:38 | Investigation Replay | Click **Re-verify now** | "Every step is recorded in a hash-chained replay that anyone can verify. Deterministic steps are re-computed. AI answers are replays, never re-run." |
| 2:50 | Close | | "MissingWorld AI. See what your data doesn't show." |

Optional 20-second insert for the GenHacks agentic track: on the Claim Investigator, run **Run AI agent** (or **Run deterministic plan** without a key). Show the step log (tool, inputs, result, validation), the 8-step limit and the grounding check on the summary.

## Captions (under 140 characters)

1. Every number in this report is correct, and the conclusion still isn't supported.
2. AI extracts the claim and quotes its source. A human confirms. Exact engines do the math.
3. 196 of 200 satisfied is verified twice: pandas and DuckDB agree.
4. Only 20% of students answered. 800 outcomes are unknown.
5. Two worlds, one dataset: 99.6% or 19.6%. Both fit every observation.
6. The decision flips between 603 and 604 unknown positives. Found by Z3, re-verified.
7. Real public data: the hidden truth sits inside the bounds, and the naive answer is wrong.
8. A reproducible Integrity Report, not a chatbot transcript.
9. 200 follow-ups cut the guaranteed uncertainty from 80 to 60 points, whatever they show.
10. Same AI, same evidence. Correct verdicts: 78% alone, 100% with verified tools.

## Thumbnail

Use the Reality Split at the moment both worlds are shown: 99.6% (green) beside 19.6% (red), titled "Two worlds. One dataset.", with the MissingWorld mark in the corner. Source: `docs/screenshots/p0/07-reality-split.png`, cropped to 16:9 around the two world cards.

## Technical report outline

1. Problem: correct statistics, unsupported generalisations
2. Related methods: partial identification, sensitivity analysis, tipping points
3. System design: AI → typed claim → human review → exact engines → verified worlds → report
4. Exact finite-population mathematics and integer decision boundaries
5. Subgroup constraints with Z3, and independent verification
6. AI safety boundary: untrusted documents, schema-only output, grounding, bounded agent
7. Evidence Collection Optimizer: the guaranteed-reduction model, exact plans and strategy comparison
8. Repair, replay and the AI Challenge Arena: keeping AI output accountable
9. Evaluation: brute-force agreement, solver and optimizer agreement, masking on three public datasets, live extraction, the Arena
10. Limitations and future work
