# Demo script (about 2:45)

This follows the in-app **Guided demo** (8 steps), with one extra stop at the AI Reliability Lab.

**Setup:**

- Record at 1440×960 in Chrome on https://missingworld-ai.onrender.com.
- Open the site a minute before recording, because the free instance sleeps.
- Run **Settings → Reset demonstration**, then click **Guided demo** (top right). Use **Next** in the panel to move between steps.

Every number below is what the running engines show for the bundled synthetic examples. If something on screen differs, say what is on screen.

| Time | Screen | Action | Narration |
|---|---|---|---|
| 0:00 | Overview | Hold on the headline | "What if every number in a report is correct, and the conclusion is still unsupported? MissingWorld investigates the evidence you *don't* have." |
| 0:08 | **1 · AI Claim Investigator** | Point to the highlighted quote | "A fictional university reports 98% satisfaction, then concludes that *all* its students beat the 80% target." |
| 0:18 | **2 · AI reads the evidence** | Press **Extract claims with AI** and consent. If the quota is out, point to the *Saved reference extraction (not AI)* badge instead. | "Gemini turns the prose into a typed claim, with every field tied to an exact quote. It proposes; a person confirms. The AI never does the maths." |
| 0:32 | **3 · Statistical Verification** | Point to 196 / 200 | "Two independent engines reproduce the 98%. The statistic is right. But those 200 respondents are only 20% of the 1,000 students." |
| 0:42 | **4 · Reality Split** | Let the two worlds render | "Two worlds that both keep every observed answer. In one, satisfaction is 99.6%; in the other, 19.6%. The target holds only if at least 604 of the 800 silent students are satisfied. Verdict: not established." |
| 0:58 | **5 · Multi-Claim Reality Engine** | Point to the conflict and the smallest correction | "Reports make several claims at once. 600 engineers at 90%, 400 operations staff at 50%, and 85% overall. Z3 proves they can't all be true: the groups imply 74%. It names the four claims that conflict and the smallest correction." |
| 1:18 | **6 · Adversarial Evidence** | Point to 178 changes, all in Engineering | "Back to the university. What's the closest world, consistent with every answer, where the conclusion is wrong? Changing 178 unknown answers in Engineering is enough, and the solver proves nothing smaller works. The reference world it starts from is an assumption, and the page says so." |
| 1:36 | **7 · Decision Strategy** | Point to the comparison table | "So what should the board do? With these example costs, approving now risks 5,000 and rejecting risks 2,000 in the worst case. Collecting the missing answers first costs 1,050 and leaves nothing at risk. It never assumes how the missing answers came out. The costs are the user's; change them and the grid shows where the advice changes." |
| 1:56 | **8 · Proof Certificates** | Press **Issue and verify**, then **Alter and recompute digest** | "Any result can be exported as a certificate. A standalone script that uses only the Python standard library re-checks it with exact arithmetic, and labels what only the solver established. Change one number and verification fails, even with the hash recomputed." |
| 2:16 | **AI Reliability Lab** | Exit the tour, open *AI Reliability Lab*, hold on the table | "Do verified tools make an AI more reliable? Same model, same 48 frozen scenarios. Alone: 61% correct, and 14 conclusions the evidence didn't support. With MissingWorld's tools: 89%, and 2. The tools fail too when the model feeds them wrong numbers, and we show those failures. It's a small benchmark we wrote ourselves, shown from saved live results." |
| 2:38 | Close | | "MissingWorld AI. See what your data doesn't show." |

**If time is short:** drop step 3 and shorten step 7.

**Avoid saying:**

- that the counterexample is what happened
- that a certificate is a signature
- that the benchmarks are independent
