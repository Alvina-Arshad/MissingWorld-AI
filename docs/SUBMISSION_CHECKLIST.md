# Submission checklist

## Done (verified in this repository)

- [x] All 12 P0 modules implemented, with no placeholder pages
- [x] Main synthetic demo reproduces the specification exactly (98%, 20%, 19.6–99.6%, 604/800, 75.5%)
- [x] Public dataset experiment (UCI, CC BY 4.0) with hidden ground truth
- [x] 93 backend tests, 4 Vitest tests and 11 Playwright tests passing, including axe on all pages
- [x] Benchmarks run, with results in `benchmarks/results/latest.json`
- [x] 22 final P0 screenshots (1440×960 plus mobile) in `docs/screenshots/p0/`
- [x] Dockerfile, docker-compose and CI workflow
- [x] Documentation set, licence and third-party notices

## Needs the owner

- [x] **Gemini API key.** It's in the local `.env` (git-ignored) and stored as a secret in the Deployxa project.
- [x] **Live AI check.** The live benchmark ran, and its numbers are in BENCHMARK_REPORT.md §6. Live extraction and the live agent were run in the app.
- [x] **GitHub.** https://github.com/Alvina-Arshad/MissingWorld-AI is public, and CI is green.
- [ ] **Deployment.** Deployxa builds only the static frontend. Fix the builder setting in the Deployxa dashboard, or ask support (see `docs/DEPLOYMENT.md`). Then run the production check and add the URL to the README and Devpost.
- [ ] **Deployxa prize.** Read the prize rules on Devpost. They couldn't be fetched automatically.
- [ ] **Video.** Record the demo video (`docs/DEMO_SCRIPT.md`, about 2:30) and upload it to YouTube or Vimeo.
- [ ] **Devpost.** Fill in both entries from `docs/DEVPOST_SLAYHACKS.md` and `docs/DEVPOST_GENHACKS.md`, attaching screenshots and the thumbnail.
- [ ] **Hackathon rules.** Confirm the deadlines, team details and eligibility on both Devpost pages.
- [ ] **Licence.** Confirm that MIT is the licence you want for the code.
