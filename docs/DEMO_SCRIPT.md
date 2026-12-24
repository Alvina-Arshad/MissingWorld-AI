# Demo script (about 2:45)

**What you need:** the public site https://missingworld-ai.onrender.com and a browser at 1440×900 or larger.

The video uses the **Halvern guided investigation**. It runs on a saved reference extraction, so it needs no AI quota and gives the same result every time.

## Before recording (5 minutes)

1. **Wake the server.** Open https://missingworld-ai.onrender.com/api/health and wait until it shows `"status":"ok"`. The free instance can take about a minute after it has been idle.
2. **Start clean.** Open the site in a fresh window: a private window, or **Settings → Clear investigation data**.
3. **Rehearse once.** Run the guided investigation from start to finish without recording, so the steps feel familiar.
4. **Set up the screen:**
   - Close other tabs and notifications (**Focus → Do Not Disturb**).
   - Set browser zoom to 100%.
   - Hide the bookmarks bar (**⇧⌘B**).

## Recording on a Mac

1. Press **⇧⌘5**.
2. Choose **Record Selected Portion** and drag over the browser window.
3. Under **Options**, choose your microphone and turn **Show Mouse Clicks** on.
4. Click **Record**.
5. To stop, click the stop button in the menu bar, or press **⌃⌘Esc**.
6. The video is saved to the Desktop as a `.mov`.
7. Trim the start and end in QuickTime (**Edit → Trim**, **⌘T**).
8. Upload to YouTube as **Unlisted** and paste the link into Devpost.

**Tips:**

- Speak slowly. Pause for one second after each click so the screen settles.
- If a step takes longer on the free server, keep talking. You can cut the gap later in iMovie.

## Scenes

Every label and number below was checked on the production site on 2026-12-22 (commit `8f1e592`). Bold text is the exact button or heading on screen.

| # | Time | Do exactly this | You should see | Say |
|---|---|---|---|---|
| 1 | 0:00–0:15 | Start on the **Overview** page. Don't click anything. | Heading **See what your data doesn't show.** and the button **Start guided investigation**. | "Reports often get the arithmetic right and the conclusion wrong. MissingWorld investigates the evidence a report *doesn't* have, autonomously, and proves what it finds." |
| 2 | 0:15–0:30 | Click **Start guided investigation**. | The **Autonomous Investigation** page. Agent progress ticks through 4 steps, then **Review before the analysis runs** appears with **Constraints (24)**. The status bar says **Waiting for your confirmation** and **Saved reference extraction (not AI)**. | "Here's a university satisfaction report. It looks convincing: 92% satisfied, comfortably above a target. The agent reads it, extracts every numeric claim with its quote, and compiles them into exact constraints." |
| 3 | 0:30–0:50 | Scroll slowly through the constraint list until **s16** with the badge **tested, not assumed**, then click **Confirm and run the analysis**. | The subtitle **No open question changes the answer.** On the right, **Assumptions recorded** and **Decision tested: satisfied rate in all of Halvern students >= 85%**. | "The AI never writes code. Every statement is grounded in a verbatim quote and becomes a typed constraint. The report's own conclusion is tested, not assumed. It asks me only questions that would change the answer, and here there are none." |
| 4 | 0:50–1:15 | Wait while the steps tick. **Check consistency of all figures** takes about 12 s on the free host, so keep talking. Point at the three red claims, then click **Set aside s15 (94%) and explore the rest**. | **The report contradicts itself**, with three red cards: **s2** (600 responded), **s15** (94% of respondents satisfied) and **d_students_y** (552 satisfied, counted from the attached data). Below them, **Use minimum correction 1: s15 → 92%**, both set-aside options and **Continue without a correction**. | "Before anything else, the solver proves the figures can't all be true. Three figures conflict, one of them the survey data itself, and it names that minimal set. The smallest correction is 94% to 92%. It stops and asks me, because any correction is hypothetical." |
| 5 | 1:15–1:50 | Wait until the status says **Completed** (about 28 steps). Point at each number in the **Verdict** card. | **The report's figures contradict each other. The decision threshold is not established (under a hypothetical correction).** Then **23% – 98%**, **1,488 / 1,800** (82.7%), **148**, and **Collect evidence, then decide** (78,100). | "Under that hypothetical correction: only 600 of 2,400 students answered, so the true rate lies anywhere from 23% to 98%. The 85% target needs 1,488 of the 1,800 unknown students to be satisfied. Changing 148 unknown answers flips the decision. So: not established. And with the stated costs, collecting evidence first has the lowest worst-case loss." |
| 6 | 1:50–2:15 | Scroll slowly through **Findings**, then to **Cross-engine checks**. | **Every number below was traced to the tool result it cites (all traced).** Then **Cross-engine checks: 8 passed · 0 failed · 0 not applicable**. | "Every number in this report is traced to the tool that produced it. Then the engines check each other: bounds, worlds, adversarial search, tipping point, sensitivity and the decision engine all agree. Eight of eight." |
| 7 | 2:15–2:35 | Under **Proof certificates**, click **Verify** on **hypothetical corrected model**. | The badges **Every claimed result verified** and **Signed by MissingWorld a583bf29**. | "Each result ships as a certificate. A standalone verifier, using only the Python standard library, re-checks the mathematics with exact arithmetic, including Farkas proofs for the contradiction, and checks MissingWorld's Ed25519 signature. Anyone can run it." |
| 8 | 2:35–2:45 | Scroll back to the top of the page. | The **Verdict** card again. | "MissingWorld AI: from an unfamiliar report to a verified, signed conclusion, and an honest *not established* when the evidence can't support more." |

**If you click Verify on reported model or decision:** they show **Nothing failed; some parts solver-reported** in amber. That is correct, not an error: some of those results, such as minimality, are reported by the solver and can't be re-checked by plain arithmetic. For the video, use **hypothetical corrected model** or **adversarial**, which show green.

## If something goes wrong

- **The server is slow to wake:** keep the first clip on the Overview while it wakes, then cut.
- **The agent is still running:** the steps appear one at a time. Wait, and they will finish.
- **Optional live AI scene (adds about 20 s):** on the Halvern card, tick **Send this synthetic report's text to gemini (…) for live claim extraction**, then click **Run with live AI extraction**. On production, Gemini (gemini-3.5-flash-lite) extracted 24 statements in about 5 s and the agent found the same contradiction. The free-tier Gemini quota can run out, so record this scene separately and drop it if it fails. Don't fake it.

## Numbers used (from the live app; verify them on screen while recording)

| Item | Value |
|---|---|
| Survey responses | 600 of 2,400 students |
| Minimal conflict shown in the app (report + survey data) | s2, s15 and d_students_y (552 satisfied, counted from the attached data) |
| Minimum correction | s15: 94% → 92% |
| Bounds (hypothetical corrected model) | 23%–98% |
| Tipping point | 1,488 of 1,800 (82.7%) |
| Adversarial flips | 148 |
| Sensitivity | threshold met under 4 of 6 named assumptions |
| Collect-first worst-case loss | 78,100, against 250,000 (approve) and 80,000 (reject) |
| Cross-engine checks | 8 of 8 passed |
