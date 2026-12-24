# Final UI polish report

Date: 2026-12-24. Branch `ui-polish`, merged into `main`. This was a UI and workflow pass only: no engine, benchmark or ground-truth file changed. The backend's 492 tests pass unchanged.

## Problems found

| # | Problem | Cause |
|---|---|---|
| 1 | The Autonomous Investigation was lost after visiting another page or refreshing. | The run was held only in the page's own React state. |
| 2 | Analysis pages showed the same large "No investigation loaded" card everywhere, even right after the guided investigation. | One generic empty state. The guided investigation runs in the multi-claim engine, while those pages work on one claim checked against row-level data. Nothing explained the difference. |
| 3 | "Run with live AI extraction" was greyed out while the header said "AI on". | The button needed the consent box in a different card ("Investigate my own evidence"). The only explanation was a hover tooltip. "AI on" read as if live extraction was running. |
| 4 | Top-bar dropdown and chips looked mismatched. | The browser's native arrow sat against the border, chips were 28 px tall against 32 px controls, and three selects used the text-input style. |
| 5 | The sidebar showed 24 links at once, and Settings and Help sat under "Verify & export". | Flat list. |
| 6 | Header showed "No dataset", "No data" and the selector placeholder at the same time. | Overlapping indicators. |

## Changes

| Area | Change | Files |
|---|---|---|
| Continuity | The active autonomous investigation is remembered (`mw.autoInv`) and restored on return or refresh. A run that was still going resumes. Leaving the page stops the step loop after its current request, and a step still finishing on the server is waited for, so steps never run twice. A run the server no longer holds (two-hour retention, or a restart) shows a clear notice and the start panel, never a blank page or a different case. "New investigation" forgets it. The Overview offers **Resume investigation**. | `src/state/Investigation.tsx`, `src/pages/Investigate.tsx`, `src/pages/Overview.tsx` |
| Live AI button | The Halvern card has its own consent box ("Send this synthetic report's text to … for live claim extraction"). A line under the buttons always says why live AI is unavailable, waiting for consent, or ready, and that a new extraction is not the saved reference. The own-evidence button says what is missing (a report, or consent). Consent rules are unchanged. | `src/pages/Investigate.tsx` |
| Progress | A seven-phase strip (Evidence, Claims, Confirm, Analysis, Contradictions & uncertainty, Decision, Verify & export) built from the server's real states. Screen readers hear done / in progress / stopped. | `src/pages/Investigate.tsx` |
| Sidebar | Seven collapsible groups: Workspace, Investigate, Analyze, Decide, Research, Verify & export, Support. Workspace is open by default. The current page's group opens automatically, and choices are remembered (`mw.navGroups`). A dot marks a closed group that holds the current page. Icon-only mode keeps names (screen-reader text plus tooltip). The mobile drawer uses the same groups. The footer box shows the dataset investigation and links to the autonomous one. | `src/components/Layout.tsx` |
| Header | One status chip for the dataset investigation: No investigation, Loading…, Claim to review, Ready or Unavailable (the tooltip gives the reason). "AI on" became **AI configured** / **AI offline**; its tooltip says AI is used only after consent and that every result shows its source. All controls are 32 px. The data chip shows only when data is loaded. The selector is disabled while switching. | `src/components/Layout.tsx`, `src/state/Investigation.tsx` |
| Dropdowns | All 38 native selects share one style: one 16 px chevron, 32 px right padding, truncation, and hover and disabled states. Native selects keep native keyboard and screen-reader behaviour. | `src/index.css`, `LineagePanel.tsx`, `Investigate.tsx`, `Reliability.tsx` |
| Empty states | Each analysis page now says what it does and what it needs, and shows only valid actions: **Load demo investigation** and **Import my own evidence**, or **Review claim** once a claim is loaded. If the server lost the data, it shows the reason and offers **Reload this investigation**. With an autonomous investigation open, the empty state says its results are in its own report. | `src/components/ui.tsx` |
| Overview | An eyebrow line "MissingWorld AI", then three primary actions (**Start guided investigation**, **Investigate my own evidence**, **Explore focused scenarios**), the Resume card, and the five-step workflow strip. "Interactive tour" moved to the header's **Guided demo**. "Load Public Dataset" stays as the Student performance button. | `src/pages/Overview.tsx` |

## Verified scenario values (checked against the repository's data files, through the API)

| Scenario | Where | Result |
|---|---|---|
| A Halvern | Autonomous Investigation, guided | 2,400 students, 600 responses, 94% reported, 92% calculated, s15 set aside as hypothetical, 23%–98%, threshold 85%, 1,488 of 1,800. All match. |
| B Employee | **Multi-Claim Reality Engine** (signature example), not the Autonomous Investigation | 1,000 employees; Engineering 600 at 90%, Operations 400 at 50%; implied 740/1,000 = 74% against the reported 85%; status `unsat`; conflict {eng_n, eng_rate, ops_rate, overall}; minimum repair 110. **Discrepancy noted:** the Autonomous Investigation's "Employee engagement" case is a different scenario (1,200 Northwind Freight employees, consistent, 80.5%–81.5%). Nothing was changed to make it match. |
| C Graduates | Autonomous Investigation, focused case | 400 of 1,000 answered; 34%–94%; threshold 70% not established; 360 of 600 needed. |
| D Customers | Autonomous Investigation, focused case "87% of whom?" | Asks one material question (1,000 respondents or 5,000 customers). With the default answer: 17.3%–97.5%, not established. |
| E Custom | Scenario Builder | Covered by the existing browser test (employee contradiction, implied rate, edit confirmed by the solver). |
| F Certificates | Proof Certificates, plus the standalone verifier | Genuine certificate: exit 3 ("nothing failed; some results are reported by the solver", the Z3 optimum). Altered without resealing: exit 1. Altered and resealed: exit 1. A hash is never presented as a signature: the signature badge appears only when an Ed25519 signature verifies. |

## Tests (run 2026-12-24 on the local build)

| Suite | Result |
|---|---|
| Backend (pytest) | 492 passed |
| Frontend unit (Vitest) | 4 passed |
| TypeScript | clean |
| Production build | OK |
| Browser (Playwright) | 40 passed: the 30 existing tests plus 10 new ones in `e2e/polish.spec.ts` |

The new tests cover:
- sidebar groups, persistence, auto-open and reachability of every route;
- icon-only names and tooltips;
- continuity across navigation, refresh and Resume, and New investigation forgetting the run;
- the expired-run notice;
- page-specific empty states and their valid actions;
- header status and the AI chip wording, with equal heights;
- live-AI consent and the reason line, with and without an AI key;
- dropdown chevron, padding, height, overflow and keyboard use on 8 pages;
- no page-level horizontal overflow on all 24 pages at 1152, 1024, 768, 720 and 390 px. 1152 and 720 px correspond to a 1440 px window at 125% and 200% zoom.

The existing axe accessibility check on all 24 pages still passes. No WCAG compliance is claimed.

Three existing tests were adjusted to the new structure without weakening any assertion:
- The `nav` helper opens a closed group before clicking.
- The certificate test looks for its **Verify** buttons inside the page content, because the sidebar's "Verify & export" group header is also a button.
- The mobile test opens the **Analyze** group in the drawer before choosing Reality Split.

## Screenshots

`docs/screenshots/ui-polish/` holds 17 files at 1920×1080. The mobile shots are 390×844 at 2× pixel density. They were taken on the local build without an AI key, so the header shows **AI offline**; production shows **AI configured**. See the README in that folder.

## Remaining limitations

- The guided Halvern run doesn't feed the single-claim pages (Population Explorer, Reality Split and so on). Those need row-level data with one claim. Halvern's worlds, decision and certificates are in its own report. The empty state now says so instead of showing an unexplained "No investigation loaded".
- Investigations live in server memory for two hours. A Render restart clears them. The UI now explains this and offers a restart.
- The selects are native, so the open list is drawn by the browser and can't be themed. Custom menus were avoided on purpose to keep native accessibility.
- Production deployment: see `docs/DEPLOYMENT.md`. The live Render site updates only after a Manual Deploy.
