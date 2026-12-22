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
- **Simple constraints in the main analysis.** The single-claim analysis uses boxes per group plus one global threshold. Cross-group relations (partitions, subsets, unions) are handled by the separate Multi-Claim Reality Engine, which works on stated counts and rates rather than on uploaded records.
- **Group comparisons** report bounds on the difference. Threshold decisions on differences aren't supported.
- **One outcome per investigation.** The Multi-Claim Reality Engine checks several claims about one binary outcome across groups; claims about different outcomes are not linked.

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
- **Gemini is the only provider that was executed.** OpenAI, Anthropic and Ollama appear in the Reliability Lab's provider list as *not executed*: no adapter was run and no credentials were configured, so no result exists for them.
- **Injection defences reduce risk but can't remove it.** They are prompt isolation, schema-only output, quote grounding, heuristics, and a model that can't act. A model can still extract a claim wrongly.
- **The agent loop is bounded** to 8 steps (the Arena to 6 turns). The deterministic planner covers the same tools without AI.

## P2 engines

- **Multi-Claim Reality Engine.** On this page, specifications come from presets, the editor or the Scenario Builder. Since P3, the Autonomous Investigation page extracts them from documents (see below). Linear claims are decided exactly; comparisons of two rates with variable group sizes are non-linear and may return `unknown` (reported, never treated as a conflict). The minimum-cardinality conflict search stops after 400 subset checks and says so. Inconsistent 8-group reports took about 0.55 s locally; larger reports take longer, and each check has a timeout.
- **Adversarial Evidence Engine.** "Fewest changes" is measured against a reference world, which is an assumption (by default: unknowns follow each group's observed rate, labelled as a modelling choice). A counterexample is hypothetical.
- **Decision Strategy Optimizer.** The plan search is exhaustive only up to 20,000 plans; larger problems (including Aldermoor) search a documented candidate set and the result is labelled approximate. The benchmark (8,456 / 8,456) covers only problems small enough for exhaustive search. Losses are the user's; the tool does not choose them. Collection is assumed to succeed (no follow-up non-response).
- **Sensitivity Laboratory.** MNAR models are illustrations of chosen mechanisms; the data cannot tell MCAR, MAR and MNAR apart. The γ tipping point is found by bisection to relative width 10⁻⁶ (the bracket is checked exactly); δ is exact.
- **Proof certificates.** Signed (Ed25519) only when `MW_SIGNING_KEY` is configured; otherwise the SHA-256 digest is integrity only, not a signature. A signature says who issued a certificate, not that its inputs describe the world. Some results (minimum cardinality, optimality of repairs and of some objectives, integrality-only conflicts) are solver-only and the verifier reports them as not independently checked (exit code 3). 2 of 1,378 resealed edits in the benchmark were not detected, because the edited witness world still satisfied every constraint.
- **Evidence Dependency Graph.** Built only from steps the server recorded in this browser session; it does not see work done in another session, and a restart clears it.
- **Scenario Builder.** Fictional presets only; at most 8 subgroups; contradictions are introduced by shifting one stated rate by whole percentage points (up to 50) and reported as not found otherwise.
- **Throughput.** Z3 work is serialised for correctness, so concurrent sessions do not run solver work in parallel (11.7–16.7 sessions/s locally at 1–16 workers; the free host is slower).

## Autonomous Investigation (P3)

- **Extraction schema scope.** Six quantity types of one binary outcome per report: sizes, known-outcome counts, positive counts and rates, for everyone or for known outcomes only. Means, medians, multi-category outcomes and cross-group comparisons in prose are kept as notes, not compiled.
- **Decisions only on whole groups.** "60% of inspected parts" cannot be placed on the inspected subset. When Gemini models the inspected parts as a sample of a larger, unknown population, the honest verdict for that model is *not established*. This caused 5 of the 7 live benchmark errors.
- **Scope defaults are conservative.** When a scope question is open, the default reading is limited to known outcomes. A report that really meant "everyone" is therefore under-claimed until the user confirms the wider reading.
- **Denominator safeguard heuristics.** Wording such as "all", "every", "entire", "whole", "total", or the group's size in the quote, counts as covering everyone. Other phrasings that mean the same thing still trigger the question.
- **Not blind.** The safeguard and the conservative AI-scope default were added after live failures. The second has not been re-measured live.
- **AI accuracy.** On 36 live scenarios the pipeline (29/36) and Gemini alone (28/36) were about equally accurate. The pipeline's advantages are traceability, contradiction detection (6/6 vs 2/4), certificates and quota resilience, not raw accuracy.
- **Limits.** 12 groups and 60 statements per extraction, 10 clarification dimensions, 4 conditional scenarios, 60 agent steps and 6 investigations per session. Investigations live in memory for 2 hours.
- **Throughput.** About 25 complete investigations a minute on a laptop, and far fewer on the free host. Whole-run API requests are shed with 503 under heavy parallel load (4 of 32 at 16 clients locally).
- **Cross-engine checks** compare engines that share the compiled model. They cannot detect an extraction that is wrong in the same way for every engine.

## Deferred

- **Further AI providers.** Not executed (see AI above).
- **Persistent, shareable investigations** and accounts.
- **Re-measuring the live benchmark** after the conservative scope default (to save free-tier quota for judges).

## AI Reliability Laboratory

- **Developer-written templates.** All 16 templates and the frozen split were written by the developer. This is not independent evaluation, and no independent cases have been run yet.
- **Small live samples.** The full live run has 46 and 45 answered runs; the second model's run stopped after 7 scenarios (free-tier quota) and cannot be compared. Wilson intervals assume independent runs and are optimistic.
- **Tools verify arithmetic, not inputs.** With tools, the model failed both missing-denominator cases by inventing a population size; the tools then verified the wrong numbers. Aggregation cases failed in both conditions.
- **Cost.** With tools, about 6× the tokens and 2× the median latency of the model alone.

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
  - Deployxa hosts only the static frontend (its builds ignore the Dockerfile), and that frontend calls the Render API. Deployxa's static hosting sends no Content-Security-Policy header; the Render site and API do. See DEPLOYMENT.md.
  - On the free host, a full investigation takes about 25 s (about 2.4 s locally).
- **No accounts, persistence or sharing.** This is deliberate: there's no fake authentication.
- **Not formally audited.** Accessibility is tested with axe-core and keyboard checks on all 24 pages, but isn't formally audited. Screen readers haven't been tested.
- **Small screens.** On phones, long preset titles in drop-down menus are truncated by the browser, and wide tables scroll sideways inside their card.
- **Security self-assessment only.** CSP, rate limits and an in-flight cap are in place (P3), but they are in-process and were reviewed only by the developer. Rate limits are per session and per proxy address on Render (the client address is not trusted). See SECURITY.md.
- **Not a certification.** The Integrity Report and replay bundles are reproducibility artifacts, not statistical, legal or scientific certifications.
