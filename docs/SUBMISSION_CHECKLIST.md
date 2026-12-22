# Submission checklist

## P3 (final release) status, 2026-12-22

- [x] **Autonomous Investigation, the 24th page.**
  - Multi-claim AI extraction and the typed constraint compiler.
  - Material-only clarification and conditional results.
  - The bounded Evidence Discovery Agent: 29 tools, an optional AI planner, 8 cross-engine checks, a traced report and signed certificates.
  - The Halvern guided case and 5 focused presets with ground truth.
  - Overview entry points: **Start guided investigation** and **Investigate my own evidence**.
- [x] **Security.** CSP, Permissions-Policy, rate limits, the in-flight cap, malformed-header rejection, Ed25519 signing (secret from the environment only) and run-error guards.
- [x] **Tests (re-run 2026-12-22).**
  - 491 backend tests pass (the signing test runs because the key is set locally).
  - 4 unit tests.
  - 29 browser tests, including axe-core and CSP checks on all 24 pages.
  - UI audit at 7 sizes.
- [x] **Benchmarks.**
  - Compiler 1,620 / 1,620; consistency 1,398 pass / 0 fail; D 36 / 36.
  - Live C 29/36 vs A 28/36. Every earlier run file is kept (BENCHMARK_REPORT §20–23).
- [x] **Docs.** AUTONOMOUS_INVESTIGATION and CONSTRAINT_COMPILER are new. README, ARCHITECTURE, BENCHMARK_REPORT, TEST_REPORT, SECURITY, PERFORMANCE_REPORT, KNOWN_LIMITATIONS, DEPLOYMENT, both Devpost drafts, the DEMO_SCRIPT and the TECHNICAL_REPORT (md and pdf) are updated.
- [x] **Assets.**
  - `docs/screenshots/final/` (10 screenshots) and `docs/architecture-final.svg` / `.png`.
  - **Devpost gallery:** `docs/devpost/gallery/`, 15 images at 1800 × 1200 with captions in its README, captured from production.
  - **Judges' PDF:** `docs/devpost/MissingWorld_AI_Alvina_SLAY_HACKS_2026.pdf` (12 pages, about 4.7 MB).
- [x] **Release.**
  - Merged to `main`, CI green.
  - `MW_SIGNING_KEY` added on Render; `8f1e592` deployed and verified in production (DEPLOYMENT.md, P3 production check).
  - Deployxa redeployed (v7) and verified against the Render API.
  - Tag `v1.0.0-competition` on the deployed commit `8f1e592`.

**Owner actions for submission:**

- [ ] **Confirm the deadlines.** Devpost pages returned 403 to automated checks, so the deadlines could not be confirmed. One secondary source dates SLAY HACKS' deadline to December 7. Check both pages yourself.
- [ ] Record the video, then submit both entries yourself (see "Needs the owner" below).


## Done (verified in this repository, 2026-12-21)

- [x] **P0 and P1.** All 12 P0 modules and the 4 P1 modules, unchanged.
- [x] **P2 modules, as full pages:**
  - Multi-Claim Reality Engine
  - Adversarial Evidence
  - Decision Strategy
  - Sensitivity Laboratory
  - Proof Certificates (with a standalone verifier)
  - Evidence Dependency Graph
  - AI Reliability Lab (with cross-model registry, external import and blind workflow)
  - Scenario Builder
  - 8-step guided demo
  - `/api/version`
- [x] **Tests pass:**
  - 379 backend tests (strict Z3 mode)
  - 4 Vitest tests
  - 25 Playwright tests, including axe-core on all 23 pages
  - Type check and build are clean
- [x] **Benchmarks.** Every P2 engine agrees with its independent reference (BENCHMARK_REPORT §13–19). Live reliability runs are saved with their raw output. Earlier result files are not overwritten.
- [x] **Security:**
  - Git-history secret scan: clean.
  - `.env` never committed.
  - Dependency licences reviewed.
  - `npm audit fix` applied; the remaining advisories are documented in SECURITY.md.
- [x] **Docs.** README, ARCHITECTURE, MATHEMATICAL_METHODOLOGY, MULTI_CLAIM_ENGINE, ADVERSARIAL_ENGINE, DECISION_OPTIMIZER, SENSITIVITY_ANALYSIS, PROOF_CERTIFICATES, AI_EVALUATION_METHODOLOGY, INDEPENDENT_EVALUATION, BENCHMARK_REPORT, TEST_REPORT, SECURITY, PERFORMANCE_REPORT, DATASETS, DEPLOYMENT, KNOWN_LIMITATIONS, DEVPOST_SLAYHACKS, DEVPOST_GENHACKS, DEMO_SCRIPT, TECHNICAL_REPORT (Markdown and PDF).
- [x] **Screenshots and diagrams.** 19 P2 screenshots with captions and a suggested order (`docs/screenshots/p2/README.md`). Architecture diagram (`docs/architecture-p2.svg`). Measured reliability chart (`docs/reliability-p2.svg`).

## Merge, deploy, release

- [x] `p2` merged into `main` (`7036704`), CI green on `main` (backend, frontend, docker).
- [x] Render redeployed; `/api/version` shows `7036704`; P2 pages, live Gemini and 23/25 browser tests verified in production (DEPLOYMENT.md).
- [x] Release tag `v2.0.0` on `7036704`.

## Needs the owner

- [ ] **Video.** Record about 2:45 following `docs/DEMO_SCRIPT.md`, and upload it to YouTube or Vimeo.
- [ ] **Devpost.** Fill in both entries from `docs/DEVPOST_SLAYHACKS.md` and `docs/DEVPOST_GENHACKS.md`. Upload the 15 gallery images from `docs/devpost/gallery/` in order, with the captions from its README; `01-cover.png` is the cover. Attach the judges' PDF if the form allows files, otherwise link to it on GitHub. Add the video link. Submit them yourself.
- [ ] **Hackathon rules.** Confirm the deadlines, team details, eligibility and track choice on both Devpost pages.
- [ ] **Deployxa prize (optional).** Read the prize rules. Eligibility isn't claimed. Deployxa now serves the frontend, which calls the Render API (verified); the API itself does not run on Deployxa.
- [ ] **Licence.** Confirm that MIT is the licence you want.
- [ ] **Gemini quota (your decision).** The free tier can run out during judging. A paid tier would need your approval; it hasn't been enabled.
- [ ] **Independent evaluation (optional).** Ask someone else to write cases following `docs/INDEPENDENT_EVALUATION.md`.
