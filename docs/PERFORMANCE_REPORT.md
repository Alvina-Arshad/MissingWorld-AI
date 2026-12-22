# Performance report

All numbers are measured. Each section names its source.

## How it was measured

`benchmarks/run_performance.py` → `benchmarks/results/performance.json`, run 2026-12-21 13:47 UTC.

- **Machine:** Apple silicon laptop, 8 CPUs, macOS, Python 3.13.7.
- **In-process:** FastAPI `TestClient`, so there is no network or TLS.
- **No AI:** AI is switched off (`GEMINI_API_KEY=""`).
- **Statistics:** medians and 95th percentiles over repeated calls on the same input.

The production service is a free Render instance with less CPU, so expect it to be slower. The first request after 15 idle minutes also waits about a minute while the instance starts.

## Endpoint latency (Aldermoor demo, 1,000 people, 4 faculties)

| Endpoint | Reps | Median | p95 |
|---|---|---|---|
| `GET /api/health` | 50 | 1.0 ms | 1.4 ms |
| `POST /api/analysis` (verification, bounds, worlds, robustness; pandas + DuckDB) | 20 | 33.5 ms | 41.7 ms |
| `POST /api/adversarial/plan` (minimum counterexample) | 10 | 36.9 ms | 37.6 ms |
| `POST /api/decision/plan` (strategies, frontier, sensitivity of the recommendation) | 5 | 57.4 ms | 59.4 ms |
| `POST /api/sensitivity/plan` (all assumptions, tipping points, heat map, surface) | 5 | 33.7 ms | 38.8 ms |
| `POST /api/certificates/adversarial` (issue) | 10 | 9.9 ms | 11.3 ms |
| `POST /api/certificates/verify` | 10 | 1.5 ms | 1.9 ms |
| `GET /api/lineage` (dependency graph of the session) | 20 | 2.1 ms | 2.3 ms |
| `POST /api/reliability/generate` (16 scenarios with variants and reference answers) | 10 | 31.6 ms | 32.4 ms |

## Multi-claim problem size

The cases are inconsistent reports: subgroups plus an overall rate 1 point off the implied rate. Each solve therefore includes the conflict search, minimality check and minimum-correction search. This is the most expensive path.

| Problem | Median | p95 |
|---|---|---|
| 2 groups | 86 ms | 87 ms |
| 4 groups | 208 ms | 214 ms |
| 8 groups | 555 ms | 556 ms |
| Employee preset (signature example) | 208 ms | 337 ms |

The time grows with the number of claims. The engine accepts at most 40 groups and 80 claims, and each solver check is capped by a timeout. A timeout is reported as `unknown`, never as a conflict.

## Concurrent sessions

Each session runs a verified analysis and a minimum-counterexample search in its own thread.

| Workers | Sessions | Time | Sessions/s | All results identical to sequential |
|---|---|---|---|---|
| 1 | 2 | 0.14 s | 14.2 | yes |
| 4 | 8 | 0.48 s | 16.7 | yes |
| 8 | 16 | 1.16 s | 13.8 | yes |
| 16 | 32 | 2.73 s | 11.7 | yes |

**Throughput does not grow with workers, by design.** Z3 work is serialised behind one lock, and each guarded section gets its own Z3 context. This replaced a shared global context that, under concurrent sessions, crashed the process or hung it at exit. Correctness under concurrency comes first. It is also tested by `backend/tests/test_p2_concurrency.py` (16 sessions, 8 threads).

## Engine benchmarks (solve time only)

From the benchmark result files, measured on small random problems:

| Engine | Median | p95 | Source |
|---|---|---|---|
| Multi-claim | 37.9 ms | 81.2 ms | `multiclaim.json` |
| Adversarial | 2.6 ms | 9.0 ms | `adversarial.json` |
| Decision | 0.1 ms | 3.0 ms | `decision.json` |
| Sensitivity | 1.5 ms | 3.7 ms | `sensitivity.json` |

**Certificates:** issuing 700 took 13.5 s in total. Verifying them took 87.9 s, which includes the exhaustive checks (`certificates.json`).

## Frontend bundle (`npm run build`, 2026-12-21)

- Every page is a lazy-loaded chunk. The entry chunk is 236 kB (74 kB gzip), plus 37 kB of CSS (7.8 kB gzip).
- The largest shared chunks load only on pages that need them:
  - charting library: 383 kB (103 kB gzip)
  - graph view: 174 kB (55 kB gzip)
- Total `dist/`: 1.3 MB, 40 asset files.

## Live AI latency

AI latency is set by the provider, not by MissingWorld.

| Run | Alone (median) | With tools (median) | Source |
|---|---|---|---|
| `gemini-3.5-flash-lite`, 48 frozen scenarios | 2.3 s | 4.5 s | `reliability_live_20261220T214728Z.json` |
| Partial run on `gemini-3.5-flash` (served as `gemini-3.6-flash`) | 25 s | 53 s | `reliability_live_20261220T220142Z.json` |

## P3: autonomous investigations (2026-12-22)

`benchmarks/perf_p3.py`, raw output in `benchmarks/results/p3_performance_<label>.json`.

**What one run covers:** a full Halvern investigation through the HTTP API, with the reference extraction, no AI, and the minimum correction accepted. That is 27 agent steps, 8 cross-engine checks and 4 certificates.

**Where it ran:** locally on an Apple M1 (8 cores), one uvicorn process. A network-bound live AI benchmark was running at the same time.

| Load | Runs | Median | p95 | Completed | Throughput |
|---|---|---|---|---|---|
| sequential | 20 | 2.40 s | 2.99 s | 20 / 20 | about 25 / min |
| 4 parallel clients | 8 | 9.1 s | 9.6 s | 8 / 8 | 26.3 / min |
| 8 parallel clients | 16 | 20.4 s | 20.4 s | 16 / 16 | 24.0 / min |
| 16 parallel clients | 32 | 34.2 s | 44.6 s | **28 / 32**: 4 got `503 server_busy` after queueing 20 s | 25.8 / min |

**Reading:**

- **Throughput is flat at about 25 investigations a minute.** Z3 work is serialised, because Z3 is not thread-safe across contexts. Extra clients therefore queue rather than speed anything up.
- **Every completed run had the same verdict and 0 failed checks,** so concurrency never changed a result.
- **`/run` holds one slot for the whole investigation.** The browser instead calls `/advance` once per step (each well under a second), so interactive users queue per step and are far less affected than this whole-run test suggests.
- **The 503s are deliberate.** They are the in-flight cap (`MW_MAX_INFLIGHT` 12, `MW_QUEUE_SECONDS` 20) doing its job: shedding load rather than letting requests pile up without limit.

### Production (Render free tier), measured 2026-12-22

`--gentle` run against `https://missingworld-ai.onrender.com` on commit `8f1e592`, raw output in `benchmarks/results/p3_performance_production.json`. The run is the same as the local one: Halvern, reference extraction, no AI, minimum correction accepted. The service was already awake, so no cold start is included.

| Load | Runs | Median | p95 | Completed | Throughput |
|---|---|---|---|---|---|
| warm-up | 1 | 25.3 s | — | 1 / 1, 0 failed checks | — |
| sequential | 5 | 25.1 s | 25.5 s | 5 / 5, 0 failed checks | about 2.4 / min |
| 4 parallel clients | 4 | 96.7 s | 98.2 s | 4 / 4, 0 failed checks, identical verdicts | 2.4 / min |
| `GET /api/health` | 3 | 246 ms | 251 ms | — | — |

**Reading:**

- **A full investigation takes about 25 s on production,** against 2.4 s locally. That is roughly 10 times slower, which is what the free instance's CPU share predicts. Throughput is still flat, because Z3 work is serialised.
- **Under load, results stay correct.** Four simultaneous investigations queued and all completed, with the same verdict and 0 failed checks.
- **This is a whole-run test.** In the browser, each agent step is its own request, so the page shows progress step by step instead of waiting 25 s in silence.
- **Not measured on production:** a load test, or anything that would exhaust the free AI quota.

## Reproduce

```bash
backend/.venv/bin/python benchmarks/run_performance.py
```

This writes a new `benchmarks/results/performance.json`. The numbers describe the machine they were measured on.
