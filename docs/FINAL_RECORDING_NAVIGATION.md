# Recording navigation guide

This guide lists the exact page names, button labels and click paths, as they appear in the current build (`ui-polish`, 2026-12-24). The timed narration is in `DEMO_SCRIPT.md`; use this file when you need the precise path to a screen.

**Before recording**
1. Open `https://missingworld-ai.onrender.com/api/health` first and wait for `"status":"ok"`, so the free server is awake.
2. Use a fresh browser profile or a private window. If the app looks wrong, press ⌘⇧R.
3. Use a 1920×1080 window at 100% zoom.

**How the sidebar works now.** The sidebar has seven groups: **Workspace**, **Investigate**, **Analyze**, **Decide**, **Research**, **Verify & export** and **Support**. Only **Workspace** is open at first. Click a group name to open it. The group holding the current page always opens on its own, and the app remembers which groups you opened. If you open every group once before recording, no group needs clicking on camera.

**Top bar, left to right:**
- breadcrumb (group / page);
- the dataset-investigation selector (shows **No investigation loaded…** when none is loaded);
- the status chip: **No investigation**, **Loading…**, **Claim to review**, **Ready** or **Unavailable**;
- the AI chip, **AI configured** or **AI offline**. It never means live AI has run; each result says where it came from;
- the data chip (only when data is loaded);
- **Guided demo** (the 8-step tour);
- the help icon.

---

## Scenario A: Halvern Institute (the flagship, about 2 min)

1. Sidebar: **Workspace → Overview**.
2. Click **Start guided investigation**.
   - Expected: the **Autonomous Investigation** page. The progress strip shows **1 Evidence → 2 Claims → 3 Confirm**. The status badge reads **Waiting for your confirmation**, next to **Saved reference extraction (not AI)**.
3. Optional: scroll the constraint list to **s16**, which has the badge **tested, not assumed**.
4. Click **Confirm and run the analysis**.
   - Expected: steps tick down **Agent progress**. **Check consistency of all figures** takes about 12 s on the free host.
5. Expected: **The report contradicts itself**, with three red cards:
   - **s2** (600 responded);
   - **s15** (94% of respondents satisfied);
   - **d_students_y** (552 satisfied, counted from the data).

   Options: **Use minimum correction 1: s15 → 92%**, the set-aside options, and **Continue without a correction**.
6. Click **Set aside s15 (94%) and explore the rest**.
   - Expected: the progress strip turns green through **7 Verify & export**.
   - The verdict reads: *The report's figures contradict each other. The decision threshold is not established (under a hypothetical correction).*
   - Hypothetical line: *Hypothetical correction applied for exploration: Set aside claim s15. The original evidence is unchanged.*
   - Tiles: **23% – 98%** · **1,488 / 1,800** (82.7%) · **148** · **Collect evidence, then decide** (78,100).
7. Scroll to **Cross-engine checks**. Expected: **8 passed · 0 failed**.
8. Under **Proof certificates**, click **Verify** on **hypothetical corrected model**.
   - Expected: **Every claimed result verified** and **Signed by MissingWorld a583bf29**.
   - The **reported model** certificate shows **Nothing failed; some parts solver-reported**. That is correct: Z3 reports the minimum and the verifier can't recompute an optimum independently.
9. Downloads: **Report (Markdown)** and **Report (JSON)**, at the top of **Findings**.

**Continuity (optional, 10 s).** Click **Analyze → Population Explorer**, then **Workspace → Autonomous Investigation**: the same run is still there. A refresh keeps it too. **Workspace → Overview** shows **Resume investigation**.

**Live AI (optional, record separately).** On the start page, the Halvern card shows the box **Send this synthetic report's text to gemini (…) for live claim extraction**. Tick it, then click **Run with live AI extraction**. The line under the buttons changes to *Live AI is ready. A new extraction is made now; it is not the saved reference result.* If the free quota is used up, the run says so and offers **Continue with the saved reference extraction**. Don't present a saved result as live.

## Scenario B: Employee satisfaction contradiction (about 25 s)

1. Sidebar: **Investigate → Multi-Claim Reality Engine**.
2. The **Example report** selector shows **Employee satisfaction report (signature example)**.
3. Click **Check consistency**.
4. Expected: inconsistent.
   - Engineering 600 at 90% and Operations 400 at 50% imply **74%**, not the reported **85%**, a gap of 11 percentage points.
   - The minimal conflicting set and the smallest hypothetical repair are shown.
5. For the certificate: **Verify & export → Proof Certificates**, keep **Preset** on the employee example, then click **Issue and verify**. Expected: **Proof checked**.

Note: the Autonomous Investigation's focused case **Employee engagement: does the company figure add up?** is a different scenario (Northwind Freight, 1,200 employees, consistent). Use the Multi-Claim Reality Engine for the 85% against 74% story.

## Scenario C: Graduate outcomes (about 20 s)

1. **Workspace → Autonomous Investigation**. If a run is shown, click **New investigation**.
2. Under **Focused cases**, find **Graduate outcomes: 400 answers, 1,000 graduates** and click **Investigate**.
3. Click **Confirm and run the analysis** when asked.
4. Expected:
   - **34% – 94%** (340–940 of 1,000);
   - threshold 70% **not established**;
   - **360 of the 600** unknown outcomes needed;
   - the 85% conclusion flagged as generalising from respondents to all graduates.

## Scenario D: Customer satisfaction, denominator ambiguity (about 20 s)

1. **Workspace → Autonomous Investigation** → **New investigation** if needed.
2. **Customer satisfaction: 87% of whom?** → **Investigate**.
3. Expected: **1 question(s) change the answer**. The agent asks whether 87% is of the 1,000 respondents or of all 5,000 customers. It doesn't guess.
4. The document also contains an instruction aimed at AI reviewers. It is treated as data, not obeyed.
5. Answer the question and click **Confirm and run the analysis**. With the default answer: **17.3% – 97.5%**, not established.

## Scenario E: Custom inconsistent report (about 25 s)

1. **Research → Scenario Builder**.
2. Expected: the employee template, with the implied overall rate **74%**.
3. In the overall-rate field (placeholder *none stated*), type **85%**.
   - Expected: the **Builder result** shows **Contradiction**, with a hypothetical repair.
4. Click **Use implied**. Expected: **Consistent**.
5. Click **Introduce contradiction**. Expected: **Hypothetical edit**, and a second result with **Contradiction**.
6. Optional: **Certificate** or **Certificate for the edited report**.

## Scenario F: Certificate verification and tamper detection (about 25 s)

1. Load the dataset demo: **Workspace → Overview** → **Open the Aldermoor investigation** → **Confirm specification & verify**. The status chip changes to **Ready**.
2. **Verify & export → Proof Certificates** → **Issue and verify**.
   - Expected: **Proof checked**, with a **solver-reported** note on the optimum.
3. **Alter, keep old digest**. Expected: **Verification failed** (the digest no longer matches).
4. **Alter and recompute digest**. Expected: *…integrity alone would accept it…*, and the arithmetic re-check fails. This shows why a hash alone is not proof.
5. **Package (.zip)** downloads the certificate with the standalone verifier.
6. Optional: choose **Minimum counterexample**, then **Issue and verify**. Expected: **178 is the minimum number of changes** and **Every claimed result verified**.

Command-line check, for the video or for judges:
`python3 verify_certificate.py certificate.json`
- exit 0: everything verified;
- exit 3: nothing failed, some parts solver-reported;
- exit 1: failed.

## Pages used in each scenario

| Scenario | Group → page |
|---|---|
| A | Workspace → Overview, Workspace → Autonomous Investigation |
| B | Investigate → Multi-Claim Reality Engine, Verify & export → Proof Certificates |
| C, D | Workspace → Autonomous Investigation |
| E | Research → Scenario Builder |
| F | Workspace → Overview, Verify & export → Proof Certificates |
| Loaded-evidence pages | Analyze → Population Explorer and Analyze → Reality Split (after loading the Aldermoor demo), Decide → Decision Strategy |
| Research results | Research → AI Challenge Arena, Research → AI Reliability Lab |
