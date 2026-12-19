# Submission checklist

## Done (verified in this repository)

- [x] All 12 P0 modules implemented, with no placeholder pages
- [x] Main synthetic demo reproduces the specification exactly (98%, 20%, 19.6–99.6%, 604/800, 75.5%)
- [x] Public dataset experiment (UCI, CC BY 4.0) with hidden ground truth
- [x] 89 backend tests, 4 Vitest tests and 11 Playwright tests passing, including axe on all pages
- [x] Benchmarks run, with results in `benchmarks/results/latest.json`
- [x] 12 screenshots at 1440×960 plus 2 mobile screenshots in `docs/screenshots/`
- [x] Dockerfile, docker-compose and CI workflow
- [x] Documentation set, licence and third-party notices

## Needs the owner

- [ ] **Gemini API key.** Get one at https://aistudio.google.com/apikey and put it in `.env` locally and in the hosting secrets. Never commit it.
- [ ] **Live AI check.** With the key set:
  - run `backend/.venv/bin/python benchmarks/run_benchmarks.py --ai`
  - copy the real extraction numbers into `docs/BENCHMARK_REPORT.md`
  - click **Extract claims with AI** and **Run AI agent** in the app
- [ ] **GitHub.** Create and push the public repository `MissingWorld-AI`, then confirm CI is green.
- [ ] **Deployment.** Deploy (see `docs/DEPLOYMENT.md`), then add the live URL to the README and Devpost.
- [ ] **Deployxa prize.** Read the prize rules on Devpost. They couldn't be fetched automatically.
- [ ] **Video.** Record the demo video (`docs/DEMO_SCRIPT.md`, about 2:30) and upload it to YouTube or Vimeo.
- [ ] **Devpost.** Fill in both entries from `docs/DEVPOST_SLAYHACKS.md` and `docs/DEVPOST_GENHACKS.md`, attaching screenshots and the thumbnail.
- [ ] **Hackathon rules.** Confirm the deadlines, team details and eligibility on both Devpost pages.
- [ ] **Licence.** Confirm that MIT is the licence you want for the code.
