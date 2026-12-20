# Known limitations

## Statistical scope

- **Claim types** that can be verified numerically:
  - binary proportions
  - counts
  - threshold comparisons on proportions
  - two-group proportion comparisons
  - means, but only when finite outcome limits are supplied

  Regression coefficients, medians, correlations, time trends, forecasts and causal effects are labelled *unsupported*. They get no numerical verdict.
- **A reference population is required.** That can be a reference list or a known total N. MissingWorld can't find people who are entirely absent from both. Without N, it reports *Insufficient information*.
- **Unrestricted bounds are wide by design.** They narrow only with assumptions you confirm (rate ranges, group bounds). MissingWorld doesn't estimate how plausible any assumption is. On heavily masked data, the honest answer is usually *not established*: in the 2,000 Adult and Bank replications, every decision was contingent, with bounds 67–90 points wide (BENCHMARK_REPORT §10).
- **No probability model in the analysis.** Worlds aren't given probabilities. MCAR, MAR and MNAR scenarios are labelled illustrations, not estimates.
- **Simple constraints only.** Subgroup constraints are boxes per group plus one global threshold. More general linear constraints, such as cross-group relations, aren't exposed yet.
- **Group comparisons** report bounds on the difference. Threshold decisions on differences aren't supported.
- **One outcome per investigation.** There's no multi-claim batch verification.

## Evidence Collection Optimizer

- **Worst-case only, by default.** Plans maximise the *guaranteed* reduction in uncertainty. They say nothing about which outcomes will be found. "A decision could become established" never means it will be.
- **The illustrative probabilities rest on an assumption the evidence doesn't support:** unknown outcomes resemble each group's respondents (missing at random within group, uniform prior). If non-respondents differ, those probabilities are wrong. They're opt-in, labelled, and offered only without rate assumptions. See MATHEMATICAL_METHODOLOGY §10.
- **Groups, not people.** Plans say how many outcomes to collect per group, not which individuals to contact. Collection is assumed to succeed. Follow-up non-response isn't modelled.
- **Integer costs per group.** One cost per observation in each group, with no fixed set-up costs or discounts.
- **Exactness is proven only on small problems.** 900 of 900 match enumeration. Larger problems rely on the Z3 optimum, and every plan is re-checked arithmetically. Solve time grows with the number of groups. On the built-in investigations (2–6 groups), the plan solves in 5–16 ms. A full request, which includes the analysis and the 17-point budget curve, takes 0.2–1.0 s locally.

## AI

- **Live quality was measured on small, developer-authored sets:** 27 documents and 30 gold claims for extraction, 12 scenarios for the Arena. One answer moves recall by about 0.06. The held-out extraction set met the development targets in one run (P 1.00, R 0.94, F1 0.97, scope 0.93). That isn't independent validation, and another run or model can score differently.
- **Remaining extraction failures:**
  - v2 missed one of two primary claims in a document.
  - It added an extra group comparison in another.
  - It asked for clarification on 5 of 14 clear claims, which adds review work.

  That's why a person confirms every claim.
- **The Arena compares one model.** `gemini-3.5-flash-lite`, 3 runs per scenario. The tool-assisted condition used about 6× the tokens and 2× the latency. A stronger model, or another prompt, could narrow the gap.
- **Free-tier quota.** The public demo defaults to `gemini-3.5-flash-lite` (the benchmark model), falling back to `gemini-3.5-flash` and `gemini-3.8-flash` (about 20 requests a day). On a public deployment with several judges, the daily quota can run out. AI features then report `quota_exceeded`, and everything else keeps working.
- **Gemini is the only implemented provider.** The interface allows others.
- **Injection defences reduce risk but can't remove it.** They are prompt isolation, schema-only output, quote grounding, heuristics, and a model that can't act. A model can still extract a claim wrongly.
- **The agent loop is bounded** to 8 steps (the Arena to 6 turns). The deterministic planner covers the same tools without AI.

## Data handling

- **Memory-only sessions.** Restarting the server deletes all uploads and timelines. On a free host that sleeps when idle, a cold start also clears them. Multiple server instances would need sticky sessions or a shared store, which isn't implemented.
- **Replay bundles** reference built-in data by hash. Uploaded data is embedded only if the user ticks the box, so otherwise those steps can be verified only by hash, not re-computed elsewhere.
- **Files:**
  - PDFs need a text layer, because there's no OCR.
  - XLSX reads the first sheet's cached values, and formulas aren't recalculated.
  - The upload limit is 10 MB.
- **Re-identification risk.** Small subgroups are shown as aggregates, but small-cell suppression isn't automatic. Users are responsible for uploading only data they're allowed to analyse.

## Evaluation

- **All benchmark and evaluation sets are developer-authored.** No independent real-world validation has taken place.
- **The public-data experiments use simulated non-response** on complete datasets: UCI Student Performance, Adult and Bank Marketing. The masks aren't evidence about how any real survey, report or organisation behaved. The Student Performance threshold sits close to the true rate by design.
- **The Arena scenarios are synthetic.** The ground truth is exact, but the documents are short and the traps are known in advance.

## Product

- **Free hosting.** The public demo (https://missingworld-ai.onrender.com) is a free Render instance.
  - It sleeps after 15 idle minutes; the next request takes about a minute.
  - Sessions live in memory, so a restart or redeploy clears investigations in progress.
  - The Deployxa project still serves only the static frontend (its builds ignore the Dockerfile). See DEPLOYMENT.md.
- **No accounts, persistence or sharing.** This is deliberate: there's no fake authentication.
- **Not formally audited.** Accessibility is tested with axe-core and keyboard checks, including on the P1 pages, but isn't formally audited. Screen readers haven't been tested.
- **Not a certification.** The Integrity Report and replay bundles are reproducibility artifacts, not statistical, legal or scientific certifications.
