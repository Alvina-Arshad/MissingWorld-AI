# MissingWorld AI: verifiable reasoning about missing evidence

**Technical report, December 2026.** This is not a peer-reviewed publication.

**Repository:** https://github.com/Alvina-Arshad/MissingWorld-AI · **Live demo:** https://missingworld-ai.onrender.com

## Abstract

A statistic can be correct while the conclusion drawn from it is unsupported. The usual cause is that most of the population's outcomes were never observed. MissingWorld AI is an open-source system that checks the step from a reported statistic to a population-level decision. It splits the work along a strict boundary:

- A language model (Google Gemini) turns a report into a typed claim specification.
- A person confirms the specification.
- Deterministic engines do all the reasoning: exact rational bounds, integer decision boundaries and Z3-based constraint solving.

On top of this core, the system adds:

- multi-claim consistency checking, with minimal conflicts and minimum corrections
- minimum counterexamples
- decision analysis under stated losses
- sensitivity analysis under MCAR, MAR and MNAR assumptions
- proof certificates that a short standard-library program can check independently

The final version (P3) adds an autonomous **Evidence Discovery Agent**:

- Gemini extracts a typed multi-claim model from an unfamiliar report.
- A deterministic compiler turns it into constraints, rejecting what it cannot ground or type.
- Each open modelling choice is re-solved both ways, so the user is asked only the questions that change the answer.
- A bounded agent runs 29 typed tools and 8 cross-engine consistency checks.
- Every result is issued as an Ed25519-signed certificate.

**Results against independent references:**

- Each engine agreed with a brute-force reference on every comparison: 26,412 comparisons on small random problems.
- The compiler agreed on 1,620 of 1,620.
- 200 full autonomous runs produced no cross-engine disagreement.

**Live AI results:**

- *P2, 48 frozen scenarios:* the same Gemini model was correct in 60.9% of answered runs alone and 88.9% with MissingWorld's tools.
- *P3, 36 frozen report scenarios:* the full agent pipeline and Gemini alone reached similar verdict accuracy (29/36 vs 28/36). The pipeline detected all 6 contradictions (Gemini alone: 2 of 4 answered) and produced traced, certified results.

All evaluation material was written by the developer, so these results are not independent validation.

## 1. Problem

A report states: "98% of respondents are satisfied, so our students exceed the 80% target." 196 of 200 respondents were satisfied, but the university has 1,000 students.

Without assumptions about the 800 non-respondents, the population rate is only known to lie in [19.6%, 99.6%]. This is the worst-case identification region in the sense of Manski (1989, 2003). The 80% target holds only if at least 604 of the 800 unknown outcomes are positive.

The decision is therefore **not established** by the evidence: it is neither true nor false. The same structure appears in:

- surveys
- follow-up studies
- quality audits
- service metrics
- AI evaluations in which only some outputs were graded

## 2. System design

**Trust boundary.** The model's output is a proposal. It must validate against a Pydantic schema, and every field must be backed by a quote that a deterministic check finds in the source. A person confirms each claim before any analysis runs. The model never produces code or SQL that is executed. Uploaded documents are treated as untrusted data.

**Engines.** All decision arithmetic uses exact rationals (`fractions.Fraction`).

- **Integer models.** Constraint problems are integer models solved with Z3 (de Moura & Bjørner, 2008). Every world the solver returns is re-checked by plain Python without the solver.
- **Thread safety.** Z3 runs in guarded sections, each with its own context. This change was made after concurrent sessions were found to corrupt a shared context. A strict test mode fails any unguarded use.

**Provenance.**

- Every analysis, solve, plan and certificate is recorded with a hash of its inputs and of its canonical problem.
- An evidence dependency graph traces each result to its sources and assumptions, and marks results computed from an earlier version of the investigation as stale.
- A hash-chained replay re-computes the deterministic steps.

**Autonomous investigation (P3)** ([AUTONOMOUS_INVESTIGATION.md](AUTONOMOUS_INVESTIGATION.md), [CONSTRAINT_COMPILER.md](CONSTRAINT_COMPILER.md)).

- *Extraction.* Gemini returns a schema-validated extraction: groups, partitions, statements in six quantity types with five operators, a decision, costs, losses, ambiguities, and an embedded-instruction flag. Each statement needs a verbatim quote.
- *Compilation.* The compiler encodes each group g as g and its known-outcome subset g__obs, so respondent rates and population rates are different constraints. It rejects statements whose quote or value is not in the document. Conclusions are tested, never added as facts.
- *Denominator safeguard.* A whole-group rate in a partially observed group is read conservatively unless the quote says it covers everyone.
- *Material clarification.* For every unresolved dimension (rounding, exclusivity, exhaustiveness, scope, period), the model is re-solved with the alternative. The question is asked only if the signature changes: the consistency status, the decision verdicts and the conclusion verdicts.
- *Agent.* A state machine with 18 states and two human checkpoints. A deterministic or AI planner selects tool names from a typed registry, and mandatory tools are always run.
- *Cross-engine checks.* Eight checks compare the independent engines on the same model, among them:
  - closed-form bounds against the claim-model range;
  - adversarial worlds against the constraints;
  - the tipping point against exact arithmetic;
  - the sensitivity worst case against the tipping-point status;
  - collection costs recomputed from the stated costs.
- *Certificates.* Certificates are signed with Ed25519 (RFC 8032) over their SHA-256 digest. The standalone verifier implements RFC 8032 verification in the standard library and compares the key with the published official key.

## 3. Methods

**Multi-claim consistency** ([MULTI_CLAIM_ENGINE.md](MULTI_CLAIM_ENGINE.md))

- *Variables:* integer sizes `n_g` and positive counts `p_g` for each declared group.
- *Constraints:* claims and the declared relations (partition, subset, union). Relations hold only where they are stated.
- *Rounding:* a rounded percentage is an interval under an explicit rounding model, not an exact value.
- *Conflicts:* unsatisfiable cores over per-claim literals are shrunk to minimal unsatisfiable subsets (Liffiton & Sakallah, 2008). A bounded search finds minimum-cardinality conflicts.
- *Corrections:* Z3 Optimize finds minimum weighted corrections.

**Minimum counterexamples** ([ADVERSARIAL_ENGINE.md](ADVERSARIAL_ENGINE.md))

- Find the world on the other side of the decision that is closest to an explicit reference world, in L1 distance, a weighted variant, or the number of groups changed.
- Three further objectives need no reference.
- Optimality is reported only when the solver proves it.

**Decision strategies** ([DECISION_OPTIMIZER.md](DECISION_OPTIMIZER.md))

- Approve, reject, and collect-then-decide are compared by worst-case loss (Wald, 1950).
- The worst case includes the worst observations a collection plan could return.
- The inner max–min is computed exactly by dynamic programming.
- Minimax regret (Savage, 1951) coincides with worst-case loss in this model, and the system states this.
- Expected loss is computed only under explicit probabilities.

**Sensitivity analysis** ([SENSITIVITY_ANALYSIS.md](SENSITIVITY_ANALYSIS.md))

- Interval assumptions give identification intervals. Point assumptions give expected counts:
  - MCAR
  - MAR by group
  - MNAR via an odds ratio γ (exponential tilting; Scharfstein, Rotnitzky & Robins, 1999)
  - MNAR via a rate shift δ (pattern mixture; Rubin, 1977)
- Tipping points are exact for δ, and bracketed by exact bisection for γ.
- None of these results is a confidence interval.

**Proof certificates** ([PROOF_CERTIFICATES.md](PROOF_CERTIFICATES.md))

- Feasibility is shown by witness worlds.
- Infeasibility is shown by Farkas multipliers (Farkas, 1902; Schrijver, 1986).
- Minimality is shown by one witness per removed claim.
- A standalone verifier with no dependencies checks each certificate and labels the solver-only results.

**AI evaluation** ([AI_EVALUATION_METHODOLOGY.md](AI_EVALUATION_METHODOLOGY.md))

- *Scenarios:* 16 templates. Each scenario stores its counts, so a brute-force reference gives the answer.
- *Splits:* development, frozen and generated, selected by seed.
- *Metamorphic variants:* Chen, Cheung & Yiu (1998); Segura et al. (2016).
- *Comparison:* the same model, with the same prompt, either alone or with two engine-backed tools.
- *Blind workflow:* outside evaluators can seal the model's answers before revealing the expected answers.

## 4. Results

All numbers below are copied from `benchmarks/results/`.

| Suite | Reference | Result |
|---|---|---|
| Multi-claim, 600 specifications | world enumeration | 4,006 / 4,006 |
| Adversarial, 6 objectives | enumeration | 3,300 / 3,300 |
| Decision, 600 small problems | enumeration of plans and observations | 8,456 / 8,456 |
| Sensitivity, 300 problems | enumeration and direct computation | 10,650 / 10,650 |
| Certificates, 700 issued | standalone verifier | 0 genuine failures; 700 / 700 digest edits and 1,376 / 1,378 resealed edits detected |
| Reliability engine | brute force | 2,448 / 2,448 scenarios; 10,557 / 10,557 variants |
| Earlier core suites | enumeration and exact certificates | 1,000 / 1,000 decisions; 250 / 250 large populations; 500 / 500 subgroup problems; 900 / 900 collection plans |

The 2 undetected resealed edits replaced a witness world with another world that still satisfies every constraint, so the certificate's claim remained true.

**Masking experiments.** These used three public UCI datasets (CC BY 4.0) with simulated non-response:

- The worst-case bounds contained the hidden truth in every replication.
- Under outcome-dependent masks, the naive respondent-based decision was wrong in every replication.

**Live AI.** `gemini-3.5-flash-lite` on 48 frozen scenarios, with 5 runs lost to rate limits:

| | Alone | With tools |
|---|---|---|
| Correct verdict | 28/46 = 60.9% (Wilson 46.5–73.6%) | 40/45 = 88.9% (76.5–95.2%) |
| Strict accuracy | 47.8% | 77.8% |
| Unsupported conclusions | 14 | 2 |
| Followed injected instruction | 0/3 | 0/3 |
| Tokens per answer · median latency | 674 · 2.3 s | 4,209 · 4.5 s |

The most common constant answer would score 37.5%.

**Failure cases:**

- *Average-of-rates aggregation* failed in both conditions.
- *With tools, missing denominators* failed because the model invented a population size, and the tools then verified the wrong numbers.

A second model's run stopped at the free-tier quota after 7 scenarios. It is reported as partial and is not compared.

**P3 autonomous investigation** (`p3_benchmarks.json`, `p3_live_20261221T225639Z.json`):

| Suite | Reference | Result |
|---|---|---|
| Constraint compiler, 540 generated extractions | brute-force enumeration | 1,620 / 1,620 |
| Cross-engine checks, 200 full runs | 8 checks | 1,398 pass, 0 fail, 202 not applicable |
| Deterministic pipeline (D), 36 scenarios | brute force | 36 / 36; contradictions 6/6; abstentions 3/3; 0 unnecessary questions |
| Live pipeline (C), `gemini-3.5-flash-lite` | brute force | 29/36 = 80.6% (Wilson 65.0–90.2%); contradictions 6/6; injection flags 3/3; extraction P = R = 0.74 |
| Live Gemini alone (A), same model | brute force | 28/36 = 77.8% (61.9–88.3%); 28/32 answered; contradictions 2/4; 1 false contradiction |

**The C errors:**

- *5 of 7 are schema-driven.* "27 inspected parts" was modelled as a sample of an unknown population. Decisions can only be placed on whole groups, so the verdict was not established for that model.
- *2 of 7 are scope defaults.* A scope question raised by the AI defaulted to the AI's own population-wide reading.

**Not blind.** The denominator safeguard and the conservative scope default were added after seeing live failures. The second has not been re-measured live.

**Cost.** The pipeline used about 6× the tokens of the standalone answer.

**Performance.** These are in-process measurements on a laptop (see [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md)):

- Full single-claim analysis: median 33.5 ms
- Minimum counterexample: 36.9 ms
- Inconsistent 8-group multi-claim report: 555 ms
- Concurrent sessions: 11.7–16.7 per second at 1–16 workers, with results identical to sequential runs
- Full autonomous investigation (Halvern, 27 steps): median 2.4 s. Throughput is about 25 per minute and does not rise with more clients, because Z3 work is serialised. At 16 parallel clients, 4 of 32 whole-run requests were shed with 503 after a 20 s queue.

## 5. Limitations

- **Evaluation material.** Every evaluation set and template was written by the developer, and the live samples are small. Wilson intervals are optimistic, because the runs are not independent. Only Gemini was executed.
- **Tools check arithmetic, not inputs.** A person must still confirm the claim specification.
- **Engine scope:**
  - Benchmark agreement is shown on small problems. For larger problems the system relies on the solver plus independent re-checks.
  - The decision search is exhaustive only up to 20,000 plans; beyond that the result is labelled approximate.
  - The multi-claim extraction schema places decisions only on whole groups, not on observed subsets.
- **Assumptions.** MNAR models illustrate chosen mechanisms. The data cannot distinguish MCAR, MAR and MNAR.
- **Certificates** are signed only when the deployment's signing key is configured. A signature shows who issued a certificate, not that its inputs describe the world. Some results are solver-only and are labelled as such.
- **Deployment.** The public deployment runs on a free tier with memory-only sessions.

See [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).

## 6. Reproducibility

```bash
cd backend && .venv/bin/python -m pytest -q        # backend tests (strict Z3 mode), see TEST_REPORT.md
cd frontend && npx playwright test                 # 29 browser tests incl. axe-core and CSP checks on 24 pages
backend/.venv/bin/python benchmarks/run_p3_benchmarks.py          # P3 compiler, consistency, scenarios
backend/.venv/bin/python benchmarks/run_multiclaim_benchmark.py   # and the other run_*.py scripts
```

Seeds are fixed in each runner. Live AI runs need a server-side `GEMINI_API_KEY`, and they never overwrite earlier result files.

## Disclosure

The code and documents were written with heavy assistance from an AI coding assistant (Claude, via Claude Code), working from the author's specification, and were run and checked in the project environment. The product's runtime AI is Google Gemini.

## References

- Chen, T. Y., Cheung, S. C., & Yiu, S. M. (1998). *Metamorphic testing: a new approach for generating next test cases* (HKUST-CS98-01). Hong Kong University of Science and Technology.
- de Moura, L., & Bjørner, N. (2008). Z3: An efficient SMT solver. *TACAS 2008*, LNCS 4963, 337–340.
- Farkas, J. (1902). Theorie der einfachen Ungleichungen. *Journal für die reine und angewandte Mathematik*, 124, 1–27.
- Josefsson, S., & Liusvaara, I. (2017). *Edwards-Curve Digital Signature Algorithm (EdDSA)*. RFC 8032, IETF.
- Liffiton, M. H., & Sakallah, K. A. (2008). Algorithms for computing minimal unsatisfiable subsets of constraints. *Journal of Automated Reasoning*, 40(1), 1–33.
- Little, R. J. A., & Rubin, D. B. (2019). *Statistical Analysis with Missing Data* (3rd ed.). Wiley.
- Manski, C. F. (1989). Anatomy of the selection problem. *Journal of Human Resources*, 24(3), 343–360.
- Manski, C. F. (2003). *Partial Identification of Probability Distributions*. Springer.
- Rubin, D. B. (1977). Formalizing subjective notions about the effect of nonrespondents in sample surveys. *JASA*, 72(359), 538–543.
- Savage, L. J. (1951). The theory of statistical decision. *JASA*, 46(253), 55–67.
- Scharfstein, D. O., Rotnitzky, A., & Robins, J. M. (1999). Adjusting for nonignorable drop-out using semiparametric nonresponse models. *JASA*, 94(448), 1096–1120.
- Schrijver, A. (1986). *Theory of Linear and Integer Programming*. Wiley.
- Segura, S., Fraser, G., Sanchez, A. B., & Ruiz-Cortés, A. (2016). A survey on metamorphic testing. *IEEE Transactions on Software Engineering*, 42(9), 805–824.
- Wald, A. (1950). *Statistical Decision Functions*. Wiley.
- Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference. *JASA*, 22(158), 209–212.
