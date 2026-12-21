# Submission checklist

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

## Done after merging and redeploying

- [ ] `p2` merged into `main`, CI green on `main`.
- [ ] Render redeployed. `/api/version` shows the merged commit, and the P2 pages work in production.
- [ ] Release tag created after the production check.

## Needs the owner

- [ ] **Render redeploy.** Dashboard → *missingworld-ai* → **Manual Deploy → Deploy latest commit** (DEPLOYMENT.md, "P2 release").
- [ ] **Video.** Record about 2:45 following `docs/DEMO_SCRIPT.md`, and upload it to YouTube or Vimeo.
- [ ] **Devpost.** Fill in both entries from `docs/DEVPOST_SLAYHACKS.md` and `docs/DEVPOST_GENHACKS.md`. Add the video link, screenshots (in the suggested order) and a thumbnail. Submit them yourself.
- [ ] **Hackathon rules.** Confirm the deadlines, team details, eligibility and track choice on both Devpost pages.
- [ ] **Deployxa prize (optional).** Read the prize rules. Eligibility isn't claimed, and the Deployxa project still serves only the static frontend.
- [ ] **Licence.** Confirm that MIT is the licence you want.
- [ ] **Gemini quota (your decision).** The free tier can run out during judging. A paid tier would need your approval; it hasn't been enabled.
- [ ] **Independent evaluation (optional).** Ask someone else to write cases following `docs/INDEPENDENT_EVALUATION.md`.
