# Deployment

## Current status (checked 2026-12-20)

**Not working yet. There's no usable public deployment.**

A Deployxa project exists: `MissingWorld-AI`, free plan, URL `https://missingworld-ai.deployxa.online`. HTTPS works, and the page loads the frontend. **But the backend isn't running there.** `GET /api/health` returns the SPA's `index.html` instead of JSON. Investigations, uploads, AI and reports don't work on that URL.

What was tried (five deployments, v1 to v5; all reported "SUCCESS"):

- `deployxa deploy` uploads, and git-based deployments of commit `773b98a`.
- Project settings `buildStrategy=dockerfile`, `dockerfilePath=Dockerfile`, `healthCheckPath=/api/health`, and service internal port 8000.

What Deployxa actually did:

- Every build took about 30 s and produced a static frontend image of about 0.1 MB. It used Node 20, internal port 80 ("Selected internal port 80 from image-expose").
- Our Dockerfile needs Python 3.12, Node 22, `EXPOSE 8000` and several minutes of pip/npm install. It clearly wasn't used.
- The health check passed only because the static server answers `/api/health` with `index.html`.
- The CLI (v1.0.8) has no project config file that could force the Dockerfile builder.

Environment variables are already set in the Deployxa project:

- `GEMINI_API_KEY`, as a secret.
- `MW_GEMINI_MODEL=gemini-3.8-flash`
- `MW_ALLOWED_MODELS=gemini-3.8-flash,gemini-3.5-flash-lite,gemini-3.5-flash`
- `MW_AI_SESSION_LIMIT=15`, `MW_AI_GLOBAL_PER_MINUTE=20` and `MW_AI_TIMEOUT_SECONDS=60`.

The Dockerfile itself is proven. The GitHub Actions `docker` job builds the image and smoke-tests `/api/health` in the container.

No billing was enabled.

## What's ready

- A `Dockerfile` builds a single image. It builds the frontend with Node 22, installs it into a Python 3.12 slim runtime, and runs as a non-root user. It listens on `$PORT` (default 8000) and has a health check on `GET /api/health`.
- `docker-compose.yml` is set up for local container runs.
- GitHub Actions CI covers pytest, benchmarks, tsc, Vitest, the build, Playwright, and a docker build with a container smoke test.
- The production configuration comes entirely from environment variables (see the README table):
  - `GEMINI_API_KEY` must be set as a **secret** in the hosting dashboard and never committed.
  - `MW_CORS_ORIGINS` only matters if the frontend is hosted on a different origin. In the single-container setup, the SPA and API share one origin.
- Built-in hardening: upload limits (10 MB, 250k rows, 500 cols), per-session and global AI rate limits, sanitized errors, security headers (`X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`), and in-memory sessions with a 2-hour TTL.

The image is built and smoke-tested by the CI `docker` job on every push (green). It hasn't been built locally, because the local Docker daemon wasn't running.

**Memory:** the app holds uploaded data in memory, and Z3 and DuckDB are native libraries. Plan for at least about 512 MB of RAM. Usage at that limit hasn't been measured.

## Option A: Deployxa (sponsor track)

The owner needs to do this, because the build mode is decided on Deployxa's servers:

1. Open the Deployxa dashboard, then the project **MissingWorld-AI** (id `bde20350-c377-4dfe-ad32-85a62b8eced2`), then its build settings. Choose the **Dockerfile** builder with path `Dockerfile` and root `/`. Turn off framework or static auto-detection if there's an option for it. Set the port to **8000**.
2. If there's no such option, ask Deployxa support. Tell them: "the project has `buildStrategy=dockerfile`, but builds produce a 0.1 MB static image on port 80, and the Dockerfile (python:3.12-slim, EXPOSE 8000) is ignored." Also ask whether the free plan supports Dockerfile builds. **Don't upgrade the plan without deciding to.**
3. Redeploy. Then `https://missingworld-ai.deployxa.online/api/health` must return JSON `{"status":"ok",...}`, not HTML.
4. After that, a production check is needed (see below), before the URL goes in the README or on Devpost.

The prize rules couldn't be read (the Devpost page returned 403), so sponsor-prize eligibility isn't claimed.

## Option B: Fallback (any Docker host)

The same image runs on any container host that sets `PORT`, such as Render, Fly.io, Railway or Google Cloud Run. Generic steps:

```bash
docker build -t missingworld-ai .
docker run -p 8000:8000 -e GEMINI_API_KEY=... missingworld-ai
```

On a managed host, point it at the GitHub repository and the Dockerfile, set `GEMINI_API_KEY` as a secret, and use `/api/health` as the health check. Don't choose paid plans without approving the cost first.

## Separate static frontend (optional)

To serve the frontend from a CDN:

1. Build it with `VITE_API_BASE=https://api.example` (`npm run build`).
2. Set `MW_CORS_ORIGINS=https://frontend.example` on the backend.

## Production check still to do (once the backend is live)

- `/api/health` returns JSON, and `/api/config` shows `ai_configured: true` but no key.
- Run the Aldermoor and UCI workflows in the browser, including a live extraction and agent run through the deployed backend.
- Search the built JS and network responses for the key (expect 0 hits).
- Check that the JSON, Markdown and CSV exports download, and that there are no console errors.
- Check that two browsers get separate sessions.

## Judges and AI quota

If the deployment has a server-side key, judges can use live AI without supplying their own key. Each browser session is capped at `MW_AI_SESSION_LIMIT` calls, and the whole server at `MW_AI_GLOBAL_PER_MINUTE`. When a limit is reached, the UI says so, and the deterministic features keep working.

The Gemini **free tier** is small: about 20 requests a day on `gemini-3.8-flash`. After that, the provider falls back to `gemini-3.5-flash-lite`, then `gemini-3.5-flash`. With several judges, the daily quota can run out. Then AI features report `quota_exceeded`, and everything else still works. A paid Gemini tier would fix this, but only with the owner's approval.
