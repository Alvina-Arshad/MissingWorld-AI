# Devpost gallery (15 images)

Every image is **1800 × 1200 (3:2)** PNG and under 1 MB, well below Devpost's 5 MB limit. Upload them in this order and paste each caption into the image's caption field.

**Where they come from:**

- The 11 app screenshots (02–06, 09–14) and the three phone screens in 15 were captured on **2026-12-22 from the live production site** (`https://missingworld-ai.onrender.com`, commit `8f1e592`) by `frontend/scripts/gallery-capture.mjs`. They aren't edited; pop-up notifications were dismissed before each capture. The unedited captures are in `raw/`.
- 01, 07, 08 and 15 are composed by `frontend/scripts/gallery-compose.mjs`. The cover uses the real verdict screenshot. The results image reads every number from `benchmarks/results/` when it runs; nothing in it is typed by hand. The architecture image is `docs/architecture-final.svg`.

Reproduce: `cd frontend && node scripts/gallery-capture.mjs https://missingworld-ai.onrender.com ../docs/devpost/gallery/raw && node scripts/gallery-compose.mjs`. The capture script's waits are tuned for a local server; the production run used longer timeouts, because a full investigation takes about 25 s there.

| # | File | Caption |
|---|---|---|
| 1 | `01-cover.png` | MissingWorld AI: an AI agent that finds what a report's numbers cannot support, and proves it with signed, independently verifiable certificates. |
| 2 | `02-verdict.png` | One autonomous investigation, start to finish: a 28-step agent run ends with a traced verdict. The true rate is 23–98%, 1,488 of 1,800 unknown outcomes are needed, and 148 flips reverse the decision. |
| 3 | `03-contradiction.png` | The agent proves the report contradicts itself: three figures can't all be true. It then stops and asks how to continue. Every correction is labelled hypothetical. |
| 4 | `04-constraints.png` | Before anything is computed, you review the constraint model. Every statement is tied to a verbatim quote, and assumptions are listed rather than hidden. |
| 5 | `05-material-question.png` | The agent asks only when the answer changes. Here, "87% of customers" could mean respondents or everyone. The instruction-like text in the document was flagged and ignored. |
| 6 | `06-checks-certificates.png` | 8 cross-engine checks passed, 0 failed. All 4 proof certificates verified and were signed by the official MissingWorld key (Ed25519). |
| 7 | `07-results.png` | Measured, not claimed: same model with and without MissingWorld on 36 frozen scenarios, plus deterministic and historical results. The scenarios are written by the developer, so this is not an independent evaluation. |
| 8 | `08-architecture.png` | Architecture: the AI proposes, a typed compiler validates, exact engines prove and check each other, a person decides, and certificates let anyone check the result. |
| 9 | `09-multiclaim.png` | Multi-Claim Reality Engine: exact integer constraints solved with Z3 show that the reported 85% is impossible. The subgroups imply 74%. |
| 10 | `10-adversarial.png` | Adversarial Evidence: the smallest change to unknown outcomes that reverses the decision is 178 flips, proven optimal. Nothing observed is altered. |
| 11 | `11-decision.png` | Decision Strategy: approving now, rejecting now and collecting evidence first are compared by worst-case loss under the costs you enter. |
| 12 | `12-sensitivity.png` | Sensitivity Laboratory: how the verdict depends on what you assume about missing outcomes, computed exactly with no illustrative data. |
| 13 | `13-certificates-tamper.png` | Tamper test: change one number and recompute the hash as a forger could. The signature and the maths still reject the copy. |
| 14 | `14-reliability.png` | AI Reliability Lab (historical, earlier version, 2026-12-20): on 48 developer-authored scenarios, correct verdicts went from 28/46 to 40/45 with tools. Shown from a saved run, not a new inference. |
| 15 | `15-mobile.png` | The same production build on a 390 px phone: start screen, verdict, cross-engine checks and signed certificates. |

**Accuracy notes for captions:**

- 2 and 3 use a **saved reference extraction** of the synthetic Halvern report, so no AI call is involved. The screenshot says so.
- 7 keeps the measurements separate: live AI (2026-12-21), deterministic, and historical (2026-12-20). The live run found overall accuracy about equal: pipeline 29/36, Gemini alone 28/36 with 4 unanswered. The difference is in contradictions found: 6/6 against 2/6.
- 14 shows historical results from the earlier version, not the P3 pipeline.
