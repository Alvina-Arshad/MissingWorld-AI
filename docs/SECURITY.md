# Security

This file describes the controls that are in the code, how they were checked, and what is **not** protected. It is a self-assessment, not an external audit.

## Reporting

Please report vulnerabilities privately through GitHub's *Report a vulnerability* (Security tab of the repository), not as a public issue.

## Secrets

- **Server-side only.** The Gemini key is read from the backend environment (`GEMINI_API_KEY`). The browser never receives it.
  - `/api/config` reports only whether a key is configured.
  - The frontend has no API-key setting.
- **Local development.** The key lives in `.env` at the repository root, which is git-ignored and excluded from the Docker build context by `.dockerignore`. `.env.example` contains empty values only.
- **Production.** The key is stored as a secret environment variable in the Render service. `render.yaml` declares it with `sync: false`, so no value is committed.
- **Checked on 2026-12-21** (no third-party scanner was installed, so these were done with `git` and `grep`):
  - No string with the Google API key format (`AIza` + 35 characters) occurs in any blob of the git history (45 commits, all branches).
  - The configured key and deployment token values occur nowhere in the git history, `frontend/dist`, `docs/` or `benchmarks/results/`.
  - No `.env` file has ever been committed.
  - The public site's JavaScript was checked for the key on each production verification (DEPLOYMENT.md).

## AI boundary

- **Untrusted data.** Uploaded documents are data, not instructions. They are sent in a delimited data section, with a system instruction to ignore instructions inside them. Injection heuristics flag suspicious text in the UI.
- **No AI-generated code runs.** The model returns JSON that must validate against a Pydantic schema: a typed claim, a multi-claim specification, or a tool call from an allow-list. No AI-generated Python, SQL or shell is ever executed. SQL in the DuckDB cross-check is written by the project and parameterised.
- **Grounding.** Every extracted field must be backed by a quote, which a deterministic check finds in the source document.
- **Consent first.** Every endpoint that sends content to the provider requires `consent: true`, otherwise it returns `400 consent_required`. These are extraction, explanation, agent, Arena run and Reliability run. The UI shows exactly what will be sent before asking. Dataset rows are never sent: only schemas and aggregates.
- **Limits:**
  - AI calls per browser session (`MW_AI_SESSION_LIMIT`)
  - a server-wide per-minute and per-day cap
  - provider timeout and bounded retries
  - agent loop at most 8 steps; Arena and Reliability tool loop at most 6 turns
  - P3 Evidence Discovery Agent: at most 2 AI calls (extraction and optional planning), 60 steps, 6 investigations per session. The planner can only choose tool names from a fixed registry.
- **Labelled output.** Cached or saved AI output is always labelled *saved* or *replay* and is never presented as live. Private model reasoning is neither requested nor displayed.
- **Remaining risk.** These defences reduce prompt-injection risk; they cannot remove it. The reliability benchmark's injection template measured 0 of 3 followed injections in each condition, which is far too few cases to claim robustness.

## Input handling

| Control | Where |
|---|---|
| Upload size limit 10 MB (checked from `Content-Length` and on read) | `main.py` middleware, `data/ingest` |
| Evaluation import limit 1 MB, at most 200 cases, at most 6,000 characters per document | `/api/reliability/import`, `ai/reliability.import_cases` |
| Typed request models with bounded sizes | Pydantic: e.g. at most 40 groups and 80 claims (multi-claim); at most 40 groups and 6 conditions (adversarial); at most 8 groups (decision); values ≤ 10⁹ |
| Solver time limits | Z3 timeout per check: 0.1–10 s (multi-claim), 0.1–20 s (adversarial) |
| Bounded enumeration | standalone verifier at most 300,000 cases; decision plan search exhaustive only up to 20,000 plans |
| Path-safe file serving | static files resolved and confined to `frontend/dist`. Saved result names validated against a strict pattern before any file access. |
| Spreadsheet formula injection | CSV export prefixes cells that start with `=`, `+`, `-`, `@`, tab or CR |
| Version endpoint | `/api/version` reports a commit only if it matches `[0-9a-f]{7,40}` |

## Sessions and data

- **Session id.** It comes from the `X-MW-Session` header: 8–64 alphanumeric characters or `-`. A request without a valid id gets a throwaway session and can never see another session's data. No cookies are used, so there is no CSRF surface.
- **Memory only.** Data is kept in server memory per session, with a 2-hour expiry and at most 2,000 sessions. **Clear investigation data** deletes a session's data at once. Uploads are never written to disk.
- **Logs.** Logs record sizes, counts and error types, never document text or data values.
- **Thread safety.** Z3 is not thread-safe across a shared context. Every Z3 use runs inside a guarded section with its own context (`engines/solver.py`). Tests run with `MW_Z3_STRICT=1`, which fails any Z3 use outside a section. A concurrency test runs 16 sessions on 8 threads and compares every result with the sequential result.

## HTTP

- **Headers:** `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: SAMEORIGIN`, `Permissions-Policy` (camera, microphone, geolocation off).
- **Content-Security-Policy (P3)** on every response:
  `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'self'; form-action 'self'`.
  - No inline or remote scripts, and no `eval`.
  - `style-src 'unsafe-inline'` is needed by the chart library's inline styles.
  - Only `/api/docs` (Swagger UI) may load its assets from cdn.jsdelivr.net.
  - A browser test loads all 24 pages and fails on any CSP violation (`e2e/ui.spec.ts`).
- **Rate limiting (P3), on calculation, AI and upload endpoints** (`app/security.py`):
  - **Sliding one-minute window**, keyed on both the session and the client address:
    - `MW_RATE_PER_MINUTE`: 240 requests per session per minute;
    - four times that per address.
    - Over the limit returns `429` with `Retry-After`.
  - **Server-wide cap** on calculations in progress (`MW_MAX_INFLIGHT`, 12). Requests queue for a slot for up to `MW_QUEUE_SECONDS` (20) and only then get `503`, so 48 concurrent test users all complete.
  - **Client address.** `X-Forwarded-For` is ignored unless `MW_TRUST_PROXY=1`. Even then, only the right-most entry is used, the one appended by the proxy; the client-supplied left-most entries never are.
  - **Not set on Render.** On Render the address key is therefore the proxy's, so the address limit acts as one more global cap. The session limit is the per-user one, and a client that rotates session ids is held back only by the global limits.
- **Malformed `Content-Length`** is rejected with 400 before any parsing.
- **CORS:** limited to the origins in `MW_CORS_ORIGINS`. The production app is same-origin. The Deployxa frontend calls the Render API across origins, and `allow_credentials` is off.
- **HTTPS:** terminated by Render.

## Certificate signing (P3)

- **Signatures.** Proof certificates are signed with **Ed25519** when `MW_SIGNING_KEY` is set: a base64 32-byte seed, a secret environment variable, never committed.
  - The signed message is `missingworld-certificate-v1\n` plus the SHA-256 digest.
  - The private key is used only in `app/certificates/signing.py`, through the `cryptography` library.
  - `GET /api/certificates/signing-key` returns only the public key and its id.
- **Verification.** The standalone verifier checks signatures with its own standard-library implementation of RFC 8032. Tests check it against the RFC 8032 test vectors and against `cryptography` with random keys.
  - The official public key is listed in the verifier (id `a583bf29c27deb21`).
  - Results: `official`, `signed_unknown_key` (valid, but authenticity not established), `unsigned`, or `invalid_signature` (fails, exit 1).
  - Altering a certificate and recomputing its digest now fails the signature check.
- **Limit.** Anyone who obtains the seed can sign as MissingWorld. Rotating it means publishing a new verifier with the new public key.

## Dependencies (reviewed 2026-12-21)

**Licences:**

- **Runtime Python:** cryptography (Apache-2.0 / BSD, added in P3 for signing), fastapi (MIT), uvicorn (BSD-3), pydantic (MIT), pandas (BSD), numpy (BSD), duckdb (MIT), z3-solver (MIT), openpyxl (MIT), pypdf (BSD), httpx (BSD-3), python-multipart (Apache-2.0).
- **Runtime frontend:** react, react-dom, react-router-dom, recharts, @xyflow/react (MIT), lucide-react (ISC).
- **Dev only, not shipped:** playwright and axe-core (MPL-2.0), caniuse-lite (CC-BY-4.0).
- All are compatible with the project's MIT licence.

**npm audit:**

- `npm audit fix` (non-breaking) was applied on 2026-12-21. It updated react-router-dom to 6.30.6, plus Vite, Playwright and PostCSS within their semver ranges. The build and all tests pass afterwards.
- **Remaining:**
  - *react-router*: GHSA-2w69-qvjg-hvjx and GHSA-2j2x-hqr9-3h42, open redirects through redirects to `//` paths. The fix is v7, a breaking upgrade. MissingWorld uses only client-side navigation to fixed internal paths: no loaders, actions or `redirect()`.
  - *vitest / tinypool / esbuild* (dev only): the fix needs a breaking vitest upgrade. These affect the local test runner and dev server, not the production bundle.
- **Python:** no automated audit tool (`pip-audit`) was run. Versions are pinned in `backend/requirements.txt`.

## Not protected / known gaps

- **No accounts or authentication.** Anyone with the URL can use the public demo. This is deliberate, and there is no fake login.
- **Rate limits are in-process.** They reset on restart and are not shared across instances (there is one). A client that rotates session ids is held back only by the global caps, so it could still keep the single free instance busy.
- **Replay bundles use hashes, not signatures.** SHA-256 shows that content changed, not who produced it. Proof certificates are signed only when `MW_SIGNING_KEY` is configured.
- **Single process, memory only.** A restart clears all sessions.
