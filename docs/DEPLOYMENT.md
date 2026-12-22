# Deployment

## P3 release: deploying and verifying

Nothing about the service, plan or region changes. One new **secret** is needed.

1. **Merge.** Merge `p3` into `main` and push; CI must be green.
2. **Add the signing secret.** In the Render dashboard, open **missingworld-ai** → **Environment** → **Add Environment Variable**.
   - Key: `MW_SIGNING_KEY`.
   - Value: copy it from the `MW_SIGNING_KEY=` line in your local `MissingWorld-AI/.env`. Don't paste it anywhere else.
   - Save. It is declared in `render.yaml` with `sync: false`, so no value is committed.
3. **Deploy.** **Manual Deploy** → **Deploy latest commit**.
4. **Check:**
   - `/api/version` shows the merged commit, compiler `mc-compile/1.0`, agent `evidence-agent/1.0`, verifier `1.1.0` and `certificate_signer` `a583bf29c27deb21`.
   - `/api/certificates/signing-key` shows `"official": true`.
   - The guided Halvern investigation completes, with 8 of 8 checks and certificates showing *Signed by MissingWorld*.
   - The CSP header is present, and the browser console shows no violations.
   - No secrets in the served assets.
   - `benchmarks/perf_p3.py <url> production --gentle`: 5 sequential runs and 4 parallel, no load test.
5. **Deployxa.** Redeploy the static frontend once and check that its pages call the Render API.

## P3 production check (2026-12-22)

Deployed `8f1e592` on Render; the deploy was triggered by adding `MW_SIGNING_KEY` and took 1 min 11 s. Raw outputs from this check are summarised here. The performance numbers are in `benchmarks/results/p3_performance_production.json`.

- **Version and signing:** `/api/version` reports commit `8f1e592`, compiler `mc-compile/1.0`, extractor `mc-extract/1.0`, agent `evidence-agent/1.0`, verifier `1.1.0` and `certificate_signer` `a583bf29c27deb21`. `/api/certificates/signing-key` reports configured, valid and official.
- **Headers:** CSP (`default-src 'self'` …), `permissions-policy`, `referrer-policy: no-referrer`, `x-content-type-options: nosniff` and `x-frame-options: SAMEORIGIN`.
- **Halvern workflow through the API** (reference extraction, set aside s15): completed. The report contains 23–98%, 1,488 / 1,800, 148 and 78,100; 8 of 8 cross-engine checks pass; number tracing passes. `report.md` downloads as `text/markdown` with an attachment header, and `report` returns JSON.
- **Certificates:** all 4 verify through `/api/certificates/verify` with authenticity *official*. The standalone verifier (`docs/certificates/verify_certificate.py`) agrees: exit 0 for the corrected-model and adversarial certificates, and exit 3 (nothing failed, some parts solver-reported) for the reported-model and decision certificates. A copy with one number changed fails with exit 1 and *invalid_signature*.
- **Session isolation:** a second session gets 404 on another session's investigation, report and certificates.
- **Live Gemini:** one Halvern investigation in AI mode with consent. `gemini-3.5-flash-lite` extracted 24 statements in 4.8 s (1,196 prompt and 2,225 output tokens). The agent found the same contradiction and the call is recorded in the report.
- **AI quota exhaustion:** not triggered on production, to keep the free quota for judges. The behaviour (model fallback, then `quota_exceeded` while deterministic features keep working) is covered by the backend tests.
- **Browser tests against production:** 27 of 29 pass, including the Halvern test that clicks every certificate's Verify button and axe-core on all 24 pages. The 2 failures assert that AI buttons are disabled on a server without a key; in production they are correctly enabled.
- **Performance (`--gentle`):** median 25.1 s per full investigation, sequential (5 runs); 4 parallel runs all completed in about 97 s each with identical verdicts and 0 failed checks.

## Deployxa: static frontend calling the Render API (verified 2026-12-22)

Deployment `v7` of the existing Deployxa project. The CLI was logged in with the token from `.env` (`deployxa login --token`, never printed).

- **Upload:** a `.tar.gz` built with the CLI's own exclusion rules (`.env`, `.env.*`, `.git`, `node_modules`, `.deployxa` and everything in `.gitignore`). Before upload it was checked: 382 files, no `.env`, and none of the three secrets or any `AIza…` pattern in any file. The CLI crashed while tracking the build (`Cannot read properties of undefined (reading 'id')`), but `deployxa deployments` showed v7 go through BUILDING and DEPLOYING to SUCCESS in about 4 minutes.
- **Bundle:** the served JS contains the Render API origin (the hostname mapping in `frontend/src/lib/api.ts`) and no secrets.
- **CORS:** a preflight from `https://missingworld-ai.deployxa.online` gets 200 with that exact origin allowed. A preflight from a foreign origin gets 400 with no `Access-Control-Allow-Origin`.
- **Deep links** such as `/reality`, `/investigate` and `/certificates` return the app.
- **Browser tests against the Deployxa URL:** 26 of 29 pass, including the full Halvern investigation with certificate verification, all P2 and P3 tests, and axe-core on all 24 pages. Failures: the 2 tests that expect a server without an AI key, and the CSP test. **Deployxa's static hosting sends no Content-Security-Policy header** (it is served through Cloudflare). The API on Render keeps all its headers.
- **Sponsor prize eligibility isn't claimed.** The prize rules couldn't be read, and hosting a frontend doesn't by itself establish eligibility.


## P2 production check (2026-12-21)

Deployed `7036704` (merge of P2, tag `v2.0.0`) with Manual Deploy; build and start took 1 min 22 s.

- `/api/version` returns commit `7036704f9f4f…` from `RENDER_GIT_COMMIT` and every engine version; `/api/health` is JSON; unknown `/api/*` paths return JSON 404.
- `/api/config`: AI configured, model `gemini-3.5-flash-lite`. Reliability overview lists both saved runs and the engine benchmark (2,448 scenarios); the frozen split loads from the image; providers: Gemini executed, OpenAI/Anthropic/Ollama not executed.
- **Live Gemini through production:** one AI Reliability Lab scenario (frozen seed, nonresponse) answered in both conditions by `gemini-3.5-flash-lite`, both correct (`not_established`), 1.2 s alone and 7.8 s with tools.
- **No secrets:** the key, the Deployxa token and any `AIza…` pattern searched for in `index.html` and all 37 served JS/CSS assets: 0 matches.
- **Browser tests against the public URL:** 23 of 25 pass, including all 8 P2 tests, the 8-step guided demo and axe-core on all 23 pages. The 2 that fail assert that AI buttons are disabled on a server without a key; in production they are correctly enabled.

## Earlier status (checked 2026-12-20)

**Live: https://missingworld-ai.onrender.com** (Render free Docker web service, Blueprint-managed, region Oregon).

| Host | State | Evidence |
|---|---|---|
| **Render** (free Docker web service) | **Live.** Created from `render.yaml`; deploys `main` (latest verified deploy: `a5c1132`). | `/api/health` returns `{"status":"ok",...}` as `application/json`; unknown `/api/*` paths return JSON 404, not the SPA |
| **Deployxa** (`missingworld-ai.deployxa.online`) | Serves the static frontend only. The API isn't running there. | `/api/health` returns the SPA's `index.html` (`text/html`), not JSON |

### Production verification (2026-12-20, against the public URL)

- **API and routing:** health check is JSON; page routes such as `/tipping-point` serve the app; `/api/config` reports AI configured with default model `gemini-3.5-flash-lite`.
- **Live Gemini through the deployed backend:** `POST /api/ai/extract` on the Aldermoor report returned HTTP 200 in about 4.5 s from `gemini-3.5-flash-lite` (3,144 tokens). It found the primary claim (98% satisfied vs the "at least 80%" target) with a grounded source quote. That run also returned one extra claim (the bare "80" with no threshold), the same kind of precision error the benchmarks count; people confirm claims before analysis.
- **Guards:** AI requests without a session header return `session_required`; without consent, `consent_required`.
- **No secrets exposed:** the Gemini key, the Deployxa token and any `AIza…` pattern were searched for in `index.html`, every served JS/CSS asset and the AI response: 0 matches.
- **Browser tests against the public URL:** 15 of 17 pass, covering the full workflow, guided demo, report exports, Optimizer, Replay (hash chain and tamper detection), public experiments and accessibility checks. The 2 that fail are written for a server *without* an AI key and assert that the AI buttons are disabled; in production they are correctly enabled.
- **Found and fixed during verification (`a5c1132`):**
  - At 768px the top-bar badge "AI on · gemini-3.8-flash" (shown only when a key is configured) pushed the help link 46px off-screen. The model name now shows from the `xl` breakpoint; the mobile test now simulates a configured server and fails without the fix.
  - `gemini-3.8-flash` returned HTTP 503 ("temporarily unavailable") from production, so the default became `gemini-3.5-flash-lite`, the model behind every published live benchmark. Applied with a Blueprint manual sync (only `MW_GEMINI_MODEL` and `MW_ALLOWED_MODELS` changed).
- **Render note:** pushes to `main` did not trigger a deploy automatically here; deploys were started with *Manual Deploy → Deploy latest commit*, and `render.yaml` env changes need *Blueprint → Manual sync*.

No billing has been enabled anywhere.

## P2 release: deploying and verifying

The P2 code is deployed the same way as before; nothing about the service, plan or region changes.

1. Merge `p2` into `main` and push (CI must be green).
2. In the Render dashboard, open the **missingworld-ai** service → **Manual Deploy** → **Deploy latest commit**. (Pushes did not trigger deploys automatically for this service.) No Blueprint sync is needed: `render.yaml` is unchanged for P2.
3. Wait for *Live*, then check:
   - `GET /api/version` → `commit` equals the merged `main` commit (Render provides `RENDER_GIT_COMMIT`), and lists every engine version (`multiclaim/1.0`, `adversarial/1.0`, `decision/1.0`, `sensitivity/1.0`, reliability `1.0`, the Arena version, certificate schema `missingworld.certificate/1`, verifier `1.0.0`).
   - `GET /api/health` is JSON; `/api/reliability/overview` lists the saved runs; the Multi-Claim, Adversarial, Decision Strategy, Sensitivity, Certificates, AI Reliability Lab and Scenario Builder pages load; the guided demo runs its 8 steps; no key in the served assets.

The Docker image now also copies `benchmarks/data` (the frozen reliability split) so the Reliability Lab can show it in production.

## The image

- **`Dockerfile`** is multi-stage. It builds the frontend with Node 22, then installs it into a Python 3.12 slim runtime, which runs as a non-root user. Uvicorn binds `0.0.0.0` on `$PORT` (default 8000) behind `--proxy-headers`. A container health check calls `GET /api/health`.
- **Proven in CI.** The GitHub Actions `docker` job builds the image and smoke-tests `/api/health` in the container on every push. It's green on the latest commit.
- **Configuration** comes entirely from environment variables (see the README table). `GEMINI_API_KEY` is set as a **secret** in the host's dashboard. It's never committed, and the browser never receives it.
- **Saved evaluation results ship in the image** (`benchmarks/results`), so the AI Challenge Arena's saved-results mode works without a key.
- **Built-in hardening:**
  - upload limits (10 MB, 250k rows, 500 columns)
  - per-session, per-minute and per-day AI limits
  - sanitised errors and security headers (`X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`)
  - sessions keyed by a random per-browser header, with no cookies

## Option A: Render free Docker hosting (recommended)

The Blueprint `render.yaml` defines one free web service, `missingworld-ai`: Docker runtime, `./Dockerfile`, health check `/api/health`, and auto-deploy on push. It also sets these public-demo limits:

| Variable | Value | Why |
|---|---|---|
| `GEMINI_API_KEY` | prompted once (`sync: false`) | stored by Render as a secret, never in the repository |
| `MW_GEMINI_MODEL` | `gemini-3.8-flash` | default model |
| `MW_ALLOWED_MODELS` | `gemini-3.8-flash,gemini-3.5-flash-lite,gemini-3.5-flash` | allowed models, and the quota fallback order |
| `MW_AI_SESSION_LIMIT` | `15` | AI calls per browser session |
| `MW_AI_GLOBAL_PER_MINUTE` / `MW_AI_GLOBAL_PER_DAY` | `20` / `200` | protect the shared free-tier Gemini quota |
| `MW_AI_TIMEOUT_SECONDS` | `60` | provider timeout |
| `MW_CORS_ORIGINS` | `https://missingworld-ai.deployxa.online` | only used if the Deployxa frontend calls this API (Option C) |

### Steps for the owner (about 10 minutes, mostly waiting for the build)

1. Go to **https://dashboard.render.com** and sign in with **GitHub**, as the account that owns `Alvina-Arshad/MissingWorld-AI`.
   - **If Render asks for a credit card or a paid plan at any point, stop** and tell me. Don't enter payment details. The Blueprint only uses `plan: free`.
2. Click **New +**, then **Blueprint**.
3. Connect GitHub if asked, and give Render access to **`Alvina-Arshad/MissingWorld-AI`** only. Select that repository and branch **`main`**.
4. Render reads `render.yaml` and shows one web service, **`missingworld-ai`**, on the **Free** plan. Enter a Blueprint name, such as `missingworld-ai`.
5. When it asks for **`GEMINI_API_KEY`**, paste the key from your `MissingWorld-AI/.env` file into Render's field. Don't paste it anywhere else, including this chat.
6. Click **Deploy Blueprint**. The first Docker build takes several minutes. Wait until the service shows **Live**.
7. Copy the service URL from the top of the service page. It's usually `https://missingworld-ai.onrender.com`, and Render adds a suffix if the name is taken. **Send me the URL.**

If the Blueprint shows a validation error, send me the error text.

After that, I'll run the production checks below and report each result before calling the deployment done.

### Free-tier behaviour judges will notice

Per [Render's documentation](https://render.com/articles/do-render-apps-sleep-or-have-cold-starts), free web services **spin down after 15 minutes without traffic**, and the next request takes **about a minute** while the service wakes. Spinning down also clears everything held in memory, so any investigation in progress is lost. A workspace gets 750 free instance hours a month, which is enough for one service running all month.

## Option B: Deployxa (sponsor platform), the Dockerfile build issue

What was tried (P0, five deployments, each reported "SUCCESS"):

- `deployxa deploy` uploads, and git-based deployments.
- Project settings `buildStrategy=dockerfile`, `dockerfilePath=Dockerfile`, `healthCheckPath=/api/health`, and service internal port 8000, set through Deployxa's API.

What Deployxa actually built every time:

- a static frontend image of about 0.1 MB in about 30 s, on Node 20, internal port 80 ("Selected internal port 80 from image-expose")
- our Dockerfile needs Python 3.12, Node 22, `EXPOSE 8000` and several minutes of installs, so it clearly wasn't used
- the health check passed only because the static server answers `/api/health` with `index.html`

What the official documentation says (P1 investigation):

- The documentation links in the Deployxa CLI README (`deployxa.com/docs`, `/docs/cli`, `/docs/troubleshooting`, `/docs/api`) all returned the marketing homepage. The GitHub repository linked from the CLI package didn't resolve.
- The homepage advertises Docker support and a free plan. **No documented setting forces the Dockerfile builder.** The CLI (v1.0.8) has no project config file for it either.
- Repeated deployment attempts were stopped, as requested, since they didn't change the outcome.

The Deployxa project is kept as it is, with its secrets and environment already set. To get the API running there, the owner would need to:

1. Open the Deployxa dashboard, then project **MissingWorld-AI**, then its build settings. Choose the **Dockerfile** builder (path `Dockerfile`, root `/`, port **8000**), and turn off framework or static auto-detection if that option exists. Redeploy.
2. If there's no such option, contact Deployxa support with this: *"Project MissingWorld-AI has buildStrategy=dockerfile, but every build produces a 0.1 MB static image on port 80 and ignores the Dockerfile (python:3.12-slim, EXPOSE 8000). How do we force a Dockerfile build, and does the free plan support it?"* **Don't upgrade the plan without deciding to.**

Sponsor-prize eligibility isn't claimed. The prize rules couldn't be read (the Devpost page returned 403), and a configuration file alone doesn't establish eligibility.

## Option C: Deployxa frontend + Render backend (split hosting)

**Verified on Deployxa on 2026-12-22** (see the section near the top). The notes below are from the local check on 2026-12-20.

How it works:

- The frontend is built with `VITE_API_BASE=https://<render-url>`, so every API call goes to the Render backend.
- The backend allows only that origin (`MW_CORS_ORIGINS`, already set in `render.yaml`).
- Sessions use an `X-MW-Session` header rather than cookies, and `allow_credentials` is off. So cross-origin calls need no third-party cookies.

Local verification (2026-12-20):

- The frontend was built with `VITE_API_BASE` and served by `vite preview` on one port. The API ran on another port, with `MW_CORS_ORIGINS` set to the frontend's origin.
- These all worked, with every API call going to the API host and no console errors: the full workflow, deep links, replay export and verify, the Arena, and report downloads.
- A preflight from a foreign origin got HTTP 400 and no `Access-Control-Allow-Origin` header.

Still unconfirmed on Deployxa:

- whether its static build receives a build-time `VITE_API_BASE`. If it doesn't, the value can go in a committed `frontend/.env.production`, because it isn't a secret. The Docker build sets `VITE_API_BASE=""`, and an existing environment variable takes priority over `.env` files in Vite, so the single-container image stays same-origin.
- whether its SPA fallback serves deep links such as `/reality`

Decide this only after Option A is live. It changes nothing about the Render deployment.

## Production check (after the backend is live)

- [ ] `GET /api/health` returns **JSON** `{"status":"ok",...}` over HTTPS, not HTML. `/api/config` reports AI configured, with no key in the response.
- [ ] The Aldermoor workflow runs in the browser: demo → live Gemini extraction (with consent) → review and confirm → verification → population → Reality Split → tipping point → counterexample → Integrity Report downloads (JSON, Markdown, CSV).
- [ ] The UCI Student, Adult and Bank experiments load, with the hidden truth inside the bounds.
- [ ] P1 pages work: Optimizer plan, Repair Studio statement, Replay export and verify, Arena saved results, and **one live Arena run through the deployed backend**.
- [ ] The guided demo runs all eight steps (P2 version).
- [ ] **No secrets in public responses:** search the built JS assets and the network responses for the key (expect 0 hits).
- [ ] No browser console errors.
- [ ] Two separate browsers get separate sessions and can't see each other's uploads. **Clear investigation data** removes a session at once.

## Data isolation and cleanup

- Each browser has its own random session id, sent as a header. Uploads, timelines and AI call counts are stored per session, in server memory only.
- Sessions expire after 2 hours. **Clear investigation data** deletes one at once.
- Nothing uploaded is written to disk, and logs record sizes, counts and error types, not content.
- On Render's free tier, a spin-down or restart also clears all sessions.
- Automated tests cover isolation, requests without a session header, and 48 concurrent users (`tests/test_public.py`).

## Judges and AI quota

Judges can use live AI with the server's key, without supplying their own. Each browser session is capped at 15 AI calls, and the whole server at 20 per minute and 200 per day. When a limit is reached, the UI says so, and the deterministic features keep working.

The Gemini **free tier** is the real constraint. Production defaults to `gemini-3.5-flash-lite` (set in `render.yaml`), with fallbacks to `gemini-3.5-flash` and `gemini-3.8-flash` (about 20 requests a day), and each answer shows the model that produced it. The app also caps AI use at 15 calls per session, 20 per minute and 200 per day. With many judges, the daily quota can run out. AI features then report `quota_exceeded`. The Arena's saved results, the built-in demos and every engine feature still work. A paid Gemini tier would avoid this, but only with the owner's approval.

## Local and other Docker hosts

```bash
docker build -t missingworld-ai .
docker run -p 8000:8000 -e GEMINI_API_KEY missingworld-ai   # passes only the key from your shell; .env is never copied into the image (.dockerignore)
# or: docker compose up --build
```

The same image runs on any container host that sets `PORT`, such as Fly.io, Railway or Google Cloud Run. Don't choose a paid plan without approving the cost first.
