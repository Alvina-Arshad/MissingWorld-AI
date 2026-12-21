# P2 screenshots

**How they were taken:** captured on 2026-12-21 from the local production build, at 1440×960 (and 390×844 for mobile), in one browser session after loading the Aldermoor demo.

**What they show:**

- AI is off, so the pages show *AI offline* and saved results only.
- Every number is computed by the running engines; nothing is mocked.
- Every page was checked for horizontal overflow (0 px) and console errors (none).

## Suggested order for Devpost (with captions)

| # | File | Caption |
|---|---|---|
| 1 | `01-overview-1440.png` | The claim says 98% satisfied; the evidence says *not established*: the rate for all 1,000 students lies between 19.6% and 99.6%. |
| 2 | `03-multi-claim-engine-1440.png` | Multi-Claim Reality Engine: 600 engineers at 90%, 400 operations staff at 50% and "85% overall" cannot all be true. Z3 derives 74%. |
| 3 | `04-contradiction-analysis-1440.png` | The four claims that conflict, why, and the smallest correction. Every repair is labelled hypothetical. |
| 4 | `05-adversarial-evidence-1440.png` | The closest counterexample: 178 changed unknown answers in Engineering flip the verdict, and no smaller change does. |
| 5 | `07-decision-strategy-1440.png` | Approve, reject or collect first, compared by worst-case loss under stated costs. The approximate search is labelled. |
| 6 | `08-sensitivity-laboratory-1440.png` | The verdict under each missing-data assumption, with exact tipping points. Identification intervals are not confidence intervals. |
| 7 | `12-proof-certificates-1440.png` | A certificate checked by a standalone verifier. Solver-only results are labelled, not hidden. |
| 8 | `10-ai-reliability-lab-1440.png` | Same Gemini model on 48 frozen scenarios: 61% correct alone, 89% with MissingWorld's tools; unsupported conclusions 14 → 2. |
| 9 | `11b-evidence-lineage-1440.png` | Evidence Dependency Graph: every source, assumption, calculation, result and certificate recorded in the session. |
| 10 | `14-scenario-builder-1440.png` | Scenario Builder: a fictional report from subgroup numbers, and the decision checked across every consistent world. |
| 11 | `15-guided-demo-1440.png` | The guided demo, step 5 of 8, running on live application state. |
| 12 | `17-mobile-multi-claim-390.png` | The same engines on a phone. |

**Also included:**

| File | Shows |
|---|---|
| `02-ai-claim-investigator-1440.png` | AI Claim Investigator with the saved reference extraction (labelled *not AI*) |
| `06-reality-split-1440.png` | Reality Split |
| `09-ai-challenge-arena-1440.png` | AI Challenge Arena (P1, saved run) |
| `11-evidence-graph-1440.png` | Evidence graph |
| `13-integrity-report-1440.png` | Integrity Report |
| `16-mobile-overview-390.png` | Overview, mobile |
| `18-mobile-reliability-390.png` | AI Reliability Lab, mobile |

## Thumbnail concept

The left half shows the headline "98% satisfied" in large type. A crack runs through it, and behind it are 800 grey, unanswered silhouettes. On the right sit two small worlds from the Reality Split, one at 99.6% (green) and one at 19.6% (red), with the tagline *See what your data doesn't show.*

Use real numbers from the demo only, and no logos of real organisations.

## Diagrams

- `../../architecture-p2.svg`: architecture and trust boundary
- `../../reliability-p2.svg`: measured live reliability result, drawn from `benchmarks/results/reliability_live_20261220T214728Z.json`
