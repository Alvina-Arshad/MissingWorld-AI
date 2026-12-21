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

## Reproduce

```bash
backend/.venv/bin/python benchmarks/run_performance.py
```

This writes a new `benchmarks/results/performance.json`. The numbers describe the machine they were measured on.
