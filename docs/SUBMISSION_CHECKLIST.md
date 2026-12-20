# Submission checklist

## Done (verified in this repository)

- [x] All 12 P0 modules implemented, with no placeholder pages
- [x] P1 modules implemented as full pages: Evidence Collection Optimizer, Evidence Repair Studio, Investigation Replay, AI Challenge Arena
- [x] Claim extraction v2, evaluated live on the frozen set and a new held-out set (BENCHMARK_REPORT §7)
- [x] Main synthetic demo reproduces the specification exactly (98%, 20%, 19.6–99.6%, 604/800, 75.5%)
- [x] Three public datasets (UCI Student Performance, Adult, Bank Marketing; all CC BY 4.0) as controlled masking experiments with hidden ground truth
- [x] 185 backend tests, 4 Vitest tests and 17 Playwright tests passing, including axe on all 16 pages; CI green
- [x] Benchmarks run, with results in `benchmarks/results/`; P0 suites re-run on the final P1 code with identical results
- [x] Screenshots: 22 P0 in `docs/screenshots/p0/`, 11 P1 (1440×960 plus mobile) in `docs/screenshots/p1/`, all inspected
- [x] Dockerfile, docker-compose, Render Blueprint (`render.yaml`) and CI workflow
- [x] Documentation set, licence and third-party notices

## Needs the owner

- [x] **Gemini API key.** It's in the local `.env` (git-ignored) and stored as a secret in the Deployxa project.
- [x] **Live AI check.** P0 and P1 live benchmarks ran (BENCHMARK_REPORT §6, §7, §9). Live extraction and the live agent were run in the app.
- [x] **GitHub.** https://github.com/Alvina-Arshad/MissingWorld-AI is public, and CI is green.
- [ ] **Deployment.** Create the free Render service from `render.yaml` (steps in `docs/DEPLOYMENT.md`, Option A) and send the URL. Then the production check runs, and the URL goes in the README and on Devpost.
- [ ] **Deployxa (optional).** Its builds ignore the Dockerfile. Ask in the dashboard or support (DEPLOYMENT.md, Option B). Split hosting with a Render backend is possible (Option C).
- [ ] **Deployxa prize.** Read the prize rules on Devpost. They couldn't be fetched automatically, and eligibility isn't claimed.
- [ ] **Video.** Record the demo video (`docs/DEMO_SCRIPT.md`, about 2:30) and upload it to YouTube or Vimeo.
- [ ] **Devpost.** Fill in both entries from `docs/DEVPOST_SLAYHACKS.md` and `docs/DEVPOST_GENHACKS.md`, attaching screenshots and the thumbnail.
- [ ] **Hackathon rules.** Confirm the deadlines, team details and eligibility on both Devpost pages.
- [ ] **Licence.** Confirm that MIT is the licence you want for the code.
- [ ] **Gemini quota (decision).** The free tier allows about 20 requests a day on the default model. A paid tier would protect judging, but needs your approval.
