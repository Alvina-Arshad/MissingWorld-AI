# Deployment

## Current status

**Not deployed.** There's no live URL yet. Deploying needs an account login, which only the repository owner can do. Steps are below.

## What's ready

- A `Dockerfile` builds a single image. It builds the frontend with Node 22, installs it into a Python 3.12 slim runtime, and runs as a non-root user. It listens on `$PORT` (default 8000) and has a health check on `GET /api/health`.
- `docker-compose.yml` is set up for local container runs.
- GitHub Actions CI covers pytest, benchmarks, tsc, Vitest, the build, Playwright, and a docker build with a container smoke test.
- The production configuration comes entirely from environment variables (see the README table):
  - `GEMINI_API_KEY` must be set as a **secret** in the hosting dashboard and never committed.
  - `MW_CORS_ORIGINS` only matters if the frontend is hosted on a different origin. In the single-container setup, the SPA and API share one origin.
- Built-in hardening: upload limits (10 MB, 250k rows, 500 cols), per-session and global AI rate limits, sanitized errors, security headers (`X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`), and in-memory sessions with a 2-hour TTL.

Verified locally: the container's file layout (backend, datasets, ground truth and built frontend) was reproduced outside Docker and served correctly (`/api/health`, `/`, `/api/demos/uci-mnar`). The image itself **hasn't been built locally**, because the Docker daemon wasn't running in the development environment. The CI `docker` job builds and smoke-tests it.

**Memory:** the app holds uploaded data in memory, and Z3 and DuckDB are native libraries. Plan for at least about 512 MB of RAM. Usage at that limit hasn't been measured.

## Option A: Deployxa (sponsor track)

Public Deployxa documentation (checked 2026-12-19) describes:

- container and Dockerfile deployments
- Python/FastAPI support
- a CLI (`npm install -g @deployxa/cli`, `deployxa login`, `deployxa deploy`)
- a free tier with no card required

The exact project configuration format hasn't been confirmed here, so **no Deployxa config file is included**. The prize rules couldn't be read (the Devpost page returned 403), so eligibility isn't claimed.

Steps for the owner:

1. Create or sign in to a Deployxa account. Use the free tier, and don't enable billing.
2. `npm install -g @deployxa/cli && deployxa login`
3. From the repository root: `deployxa deploy`. Choose the Dockerfile build and port 8000 (or let the platform set `PORT`).
4. In the project settings, add the secret `GEMINI_API_KEY`. Optionally add `MW_AI_SESSION_LIMIT=15` and `MW_AI_GLOBAL_PER_MINUTE=20` to cap public cost.
5. Open `https://<app>/api/health`. It should return `{"status":"ok",...}`.
6. Put the URL in the README "Live demo" line and in the Devpost submission.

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

## Judges and AI quota

If the deployment has a server-side key, judges can use live AI without supplying their own key. Each browser session is capped at `MW_AI_SESSION_LIMIT` calls, and the whole server at `MW_AI_GLOBAL_PER_MINUTE`. When a limit is reached, the UI says so, and the deterministic features keep working.
