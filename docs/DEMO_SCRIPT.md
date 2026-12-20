# Demo script (about 2:30)

Record at 1440×960 in Chrome. Before you start, run Settings → Reset demonstration. Every number on screen comes from the running engines.

| Time | Screen | Action | Narration |
|---|---|---|---|
| 0:00 | Overview | Hold on the headline | "What if everything your data tells you is correct, but your conclusion is still unsupported? MissingWorld investigates the evidence you *don't* have." |
| 0:12 | Overview | Click **Open the Aldermoor investigation** | "A fictional university reports that 98% of students are satisfied, well above its 80% target." |
| 0:22 | AI Claim Investigator | Show the highlighted source and the claim fields | "The AI turns the report into a structured claim. Every field is tied to an exact quote. Here it caught the jump from respondents to *all students*. It proposes; a person confirms." Click **Confirm specification**. *(If a key is configured, run **Extract claims with AI** first. Otherwise point to the 'Saved reference extraction (not AI)' badge.)* |
| 0:40 | Statistical Verification | Point to 196/200 and the 'pandas = DuckDB' check | "Two independent engines reproduce the 98%. The statistic is correct. Duplicate rows and a staff test record were handled, and every change is listed." |
| 0:52 | Population Explorer | Point to the 20% coverage and the Business row | "But only 200 of 1,000 students answered. 800 outcomes are unknown, and coverage is uneven across faculties." |
| 1:02 | **Reality Split** | Click **Generate worlds** and let the mosaic animate | "Two worlds, one dataset. Both keep every observed answer and all 1,000 students. In one, satisfaction is 99.6%. In the other, it's 19.6%. Both are verified as consistent with the evidence." |
| 1:25 | Reality Split | Switch to **Decision boundary** | "Where does the decision flip? 604 positive unknowns gives exactly 80%. 603 gives 79.9%. Z3 finds the boundary, and it's checked independently." |
| 1:40 | Tipping Point Lab | Drag the assumed rate past 75.5% | "To meet the target, 75.5% of non-respondents must be satisfied. Nothing in the data shows that." |
| 1:55 | Decision Robustness | Show 'Sensitive to missing outcomes' | "So the conclusion is *not established*. It isn't false, and it isn't true. It depends on data nobody has." |
| 2:05 | Overview selector | Switch to **UCI · outcome-dependent mask** | "On real public data with simulated non-response, the respondent rate of 94% suggests a pass. The hidden truth is 84.6%. It falls inside our bounds, and the naive conclusion is wrong." |
| 2:20 | Integrity Reports | Click **Markdown** or **Print / PDF** | "Everything is exported as a reproducible report, with input hashes and every assumption, plus the questions you'd need to answer to settle it." |
| 2:30 | Close | | "MissingWorld AI. See what your data doesn't show." |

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

## Thumbnail

Use the Reality Split at the moment both worlds are shown: 99.6% (green) beside 19.6% (red), titled "Two worlds. One dataset.", with the MissingWorld mark in the corner. Source: `docs/screenshots/p0/07-reality-split.png`, cropped to 16:9 around the two world cards.

## Technical report outline

1. Problem: correct statistics, unsupported generalisations
2. Related methods: partial identification, sensitivity analysis, tipping points
3. System design: AI → typed claim → human review → exact engines → verified worlds → report
4. Exact finite-population mathematics and integer decision boundaries
5. Subgroup constraints with Z3, and independent verification
6. AI safety boundary: untrusted documents, schema-only output, grounding, bounded agent
7. Evaluation: brute-force agreement, solver agreement, masking experiment, end-to-end
8. Limitations and future work
