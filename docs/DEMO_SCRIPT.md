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

| # | Time | On screen | What to do | What to say |
|---|---|---|---|---|
| 1 | 0:00–0:15 | Overview page | Just show it | "Reports often get the arithmetic right and the conclusion wrong. MissingWorld investigates the evidence a report *doesn't* have, autonomously, and proves what it finds." |
| 2 | 0:15–0:30 | Overview → Autonomous Investigation | Click **Start guided investigation** | "Here's a university satisfaction report. It looks convincing: 92% satisfied, comfortably above a target. The agent reads it, extracts every numeric claim with its quote, and compiles them into exact constraints." |
| 3 | 0:30–0:50 | **Confirm constraints** panel | Scroll slowly through the statements, then point at "tested, not assumed" | "The AI never writes code. Every statement is grounded in a verbatim quote and becomes a typed constraint. The report's own conclusions are tested, not assumed. It asks me only questions that would change the answer, and here there are none." Click **Confirm**. |
| 4 | 0:50–1:15 | Agent progress, then **The report contradicts itself** | Let the steps tick by. Point at the conflicting claims and the minimum correction. | "Before anything else, the solver proves the figures can't all be true. Three figures conflict, one of them the survey data itself, and it names that minimal set. The smallest correction is 94% to 92%. It stops and asks me, because any correction is hypothetical." Click **Set aside s15**. |
| 5 | 1:15–1:50 | Verdict card | Point at each number in the verdict card | "Under that hypothetical correction: only 600 of 2,400 students answered, so the true rate lies anywhere from 23% to 98%. The 85% target needs 1,488 of the 1,800 unknown students to be satisfied. Changing 148 unknown answers flips the decision. So: not established. And with the stated costs, collecting evidence first has the lowest worst-case loss." |
| 6 | 1:50–2:15 | **Findings**, then **Cross-engine checks** | Scroll down slowly | "Every number in this report is traced to the tool that produced it. Then the engines check each other: bounds, worlds, adversarial search, tipping point, sensitivity and the decision engine all agree. Eight of eight." |
| 7 | 2:15–2:35 | **Proof certificates** | Click **Verify** on the corrected-model certificate | "Each result ships as a certificate. A standalone verifier, using only the Python standard library, re-checks the mathematics with exact arithmetic, including Farkas proofs for the contradiction, and checks MissingWorld's Ed25519 signature. Anyone can run it." |
| 8 | 2:35–2:45 | Scroll back to the top, or go to the Overview | Just show it | "MissingWorld AI: from an unfamiliar report to a verified, signed conclusion, and an honest *not established* when the evidence can't support more." |

## If something goes wrong

- **The server is slow to wake:** keep the first clip on the Overview while it wakes, then cut.
- **The agent is still running:** the steps appear one at a time. Wait, and they will finish.
- **Optional live AI scene (adds about 20 s):** use **Investigate my own evidence**. Upload a short text report, read the disclosure, tick consent and run. The free-tier Gemini quota can run out, so record this scene separately and drop it if it fails. Don't fake it.

## Numbers used (from the live app; verify them on screen while recording)

| Item | Value |
|---|---|
| Survey responses | 600 of 2,400 students |
| Minimal conflict shown in the app (report + survey data) | s2, s15 and the dataset's respondent count |
| Minimum correction | s15: 94% → 92% |
| Bounds (hypothetical corrected model) | 23%–98% |
| Tipping point | 1,488 of 1,800 (82.7%) |
| Adversarial flips | 148 |
| Sensitivity | threshold met under 4 of 6 named assumptions |
| Collect-first worst-case loss | 78,100, against 250,000 (approve) and 80,000 (reject) |
| Cross-engine checks | 8 of 8 passed |
