# Mathematical methodology

MissingWorld uses established methods. It didn't invent partial identification, worst-case bounds, sensitivity analysis or tipping-point analysis. What it adds is putting them into one investigation workflow, with exact arithmetic and solutions that are checked independently.

All decision arithmetic uses Python `fractions.Fraction`, so it's exact. Floating-point numbers appear only in the display layer and the charts. Implementation: `backend/app/engines/core.py`, `solver.py`, `analysis.py`.

## 1. Notation

| Symbol | Meaning |
|---|---|
| N | Size of the known reference population (from a reference list or a manually supplied total) |
| n | Unique matched individuals with a valid observed binary outcome |
| y | Observed positive outcomes among those n |
| m = N − n | Members of the population whose outcome is unknown. This includes non-respondents, matched respondents whose outcome is missing or invalid, and respondents whose duplicate records conflict |
| k | Number of unknown outcomes that are positive in a hypothetical completion, 0 ≤ k ≤ m |

**Record resolution** (`engines/population.py`) comes before any statistic:

- Rows that don't match the reference list are excluded from the denominator and listed with a reason.
- Identical duplicate rows count once.
- Duplicates that conflict become *unknown*.
- Values outside the declared positive and negative codes become *invalid*, which also counts as unknown.

Nothing is dropped silently. The Statistical Verification screen lists every excluded or reclassified record.

## 2. Observed statistic and verification

p_obs = y / n and coverage = n / N.

The reported value matches if |p_obs − reported| ≤ ½ × 10^−d, where d is the number of decimals in the reported percentage.

The statistic is computed twice, with **pandas** and with **DuckDB**. The DuckDB query uses parameterised SQL over validated, quoted identifiers. The two results must agree exactly. If they don't, the verdict becomes *Investigation requires review*.

Verifying the observed statistic is a separate question from establishing a population claim. The two statuses are reported separately.

## 3. Worst-case identification bounds

With no assumption about the unknown outcomes, the population rate P = (y + k)/N is only known to lie in

  **lower = y / N, upper = (y + m) / N**.

These are the finite-population form of the worst-case bounds of Manski (1989, 2003). They are *exact*: both endpoints are reached by real completions (k = 0 and k = m), and every value in between is reached by some k.

- **They are not confidence intervals.** They don't quantify sampling error. They show what the data can't tell apart.
- If N is unknown, no finite-population bounds are reported.
- If n = 0, the bounds are [0, 1] and the observed rate is marked as not calculable.

**Restricted bounds.** If the user confirms k/m ∈ [r_lo, r_hi], then k ∈ [⌈r_lo·m⌉, ⌊r_hi·m⌋]. The bounds narrow to match, and they're labelled *assumption-restricted*.

**Means.** For a numeric outcome with supplied finite limits [a, b], the bounds are (S + m·a)/N and (S + m·b)/N, where S is the observed sum (as in Manski, 1989). Without limits, no assumption-free mean bounds exist, so none are reported.

## 4. Decision boundary (minimum counterexample)

The decision is P op t, where op is one of ≥, >, ≤, <. The threshold t is a rational number; for example, 0.8 is parsed as 4/5. The set of k that satisfy the decision is an integer interval:

| op | satisfying k |
|---|---|
| ≥ | k ≥ ⌈tN − y⌉ |
| > | k ≥ ⌊tN − y⌋ + 1 |
| ≤ | k ≤ ⌊tN − y⌋ |
| < | k ≤ ⌈tN − y⌉ − 1 |

That interval is intersected with the feasible range [k_min, k_max] (0..m, or the assumption-restricted range). The result is one of four statuses:

- **guaranteed:** every feasible k satisfies the decision
- **impossible:** no feasible k satisfies it. The value is never clamped and called feasible.
- **contingent:** some feasible k satisfy it and others don't
- **no missing:** m = 0

The engine also reports the *minimum satisfying world* and the *closest failing world*, which are the satisfying and failing k next to the boundary.

**Aldermoor:** ⌈0.8·1000 − 196⌉ = 604. So 604 of 800 unknowns must be positive, which is 75.5%. With k = 604 the rate is 800/1000 = 80.0% and the decision holds. With k = 603 it's 79.9% and the decision fails.

**Distance metric.** The baseline is the *pessimistic* completion for ≥ / > (every unknown negative) or the *optimistic* one for ≤ / <. The distance is the number of unknown outcomes that change value (Hamming distance on the unknown records). The minimum counterexample is the smallest such change that flips the decision.

## 5. Subgroup constraints (Z3)

Each group g has m_g unknowns and an integer variable x_g. A confirmed group bound restricts x_g ∈ [⌈min_g·m_g⌉, ⌊max_g·m_g⌋]. The global decision adds one linear constraint on y + Σx_g.

`solve_boundary` uses Z3's `Optimize` (de Moura & Bjørner, 2008) to find the satisfying world closest to the boundary (minimise Σx for ≥) and the failing world closest to it (maximise Σx).

- **Optimality.** The solution is reported as *optimal* only when Z3's objective bound equals the model's value.
- **Infeasibility.** Empty integer boxes are caught before solving. The engine states why the constraints can't be met.
- **Re-checking.** Every solution is checked again with integer arithmetic. The engine confirms the boxes, the population total and the threshold, and that observed outcomes are unchanged.
- **Cross-check.** For this constraint family (independent boxes plus one sum), the closed form is also exact. Tests and benchmarks compare the two methods.
- **Allocation.** To spread a total k across groups for display, `allocate_total` minimises L1 distance to the proportional allocation (largest-remainder) inside the boxes.

## 6. Tipping point and sensitivity curve

Tipping rate = required k / m. For Aldermoor, 604/800 = 75.5%.

The sensitivity curve plots P(r) = (y + r·m)/N for r ∈ [0, 1], using 101 points. This is a continuous relaxation, used only for display; decisions always use the integer k. At an assumed rate r, the engine uses k = ⌊r·m + ½⌋.

## 7. Decision robustness

The conclusion is checked across the full feasible set allowed by the stated assumptions (global range plus confirmed group bounds). It's classified as one of:

- **Robustly supported across the specified feasible range:** every feasible world satisfies the decision
- **Robustly contradicted across the specified feasible range:** no feasible world satisfies it
- **Sensitive to missing outcomes:** both kinds of world exist
- **Not evaluable with current information:** for example, N is unknown

"Robust" always means *within the stated range*, never in general.

The robustness page also shows illustrative scenarios with explicit labels:

- **MCAR:** unknowns follow the observed rate
- **MAR within group:** unknowns follow each group's observed rate
- **MNAR δ-adjusted:** unknowns are positive at the observed rate minus δ (10 or 30 percentage points). This is a pattern-mixture sensitivity analysis in the spirit of Rubin (1977) and Little & Rubin (2019).

These scenarios are *hypothetical*. MissingWorld assigns no probability to any world, because its analysis has no probability model. The only probabilities anywhere in the app come from the Evidence Optimizer's opt-in illustrative model (§10), which is labelled as an assumption.

## 8. Sampling uncertainty (reported separately)

A Wilson score interval with finite-population correction is shown for the respondent rate, labelled *sampling interval, assumes random response*. It isn't an identification bound. The masking benchmark shows that under outcome-dependent non-response it can miss the truth completely.

## 9. Verdict rules

These are applied in order, in `engines/analysis.py::_verdict`:

1. Claim not user-confirmed → *Investigation requires review*
2. pandas and DuckDB disagree → *Investigation requires review*
3. Causal claim → *Investigation requires review* (causation isn't inferred from association)
4. Observed statistic inconsistent with the report → *Contradicted by supplied evidence*
5. Claim about respondents only, and verified → *Supported under stated assumptions*
6. Population threshold claim → from robustness: guaranteed → *Supported under stated assumptions*; impossible → *Contradicted by supplied evidence*; contingent → *Not established by supplied evidence*
7. N unknown, or a needed quantity unavailable → *Insufficient information to calculate*

Missing information alone never makes a claim *false*.

## 10. Evidence Collection Optimizer (`engines/optimizer.py`)

The question: **which unknown outcomes should be collected next, under a budget?** The default model assumes nothing about what the collected outcomes will show.

### Setting

- N records, y observed positives. In group g, m_g outcomes are unknown.
- Collecting one unknown outcome in group g costs c_g (an integer). At most cap_g can be collected, and at least min_g must be (an evidence priority). A priority weight w_g scales the group's value.
- Optionally the user confirms that the positive *rate* among group g's unknown outcomes lies in [lo_g, hi_g]. In counts, the group's unknown positives x_g then lie in [L_g, U_g] = [⌈lo_g·m_g⌉, ⌊hi_g·m_g⌋]. Without that assumption, L_g = 0 and U_g = m_g.

### Worst-case (guaranteed) model

The identification interval for the population positive count has width Σ_g (U_g − L_g) records. After collecting n_g outcomes in group g, **whatever they turn out to be** (any outcome consistent with the confirmed range), the group's remaining width is at most

    W_g(n_g) = min(m_g − n_g, U_g − L_g)

and some outcome attains it. So the guaranteed reduction is r_g(n_g) = max(0, n_g − s_g), with slack s_g = m_g − (U_g − L_g).

- Without assumptions, s_g = 0, and every collected outcome removes exactly one record of uncertainty. Cheapest-first is then optimal.
- With a confirmed range, the first s_g collections in a group buy **no** guaranteed reduction. Greedy rules can then be far from optimal (see BENCHMARK_REPORT §8).

### Objectives (exact integer optimisation with Z3 `Optimize`)

| Objective | Constraint | Optimised, in order |
|---|---|---|
| `max_width_reduction` | min_g ≤ n_g ≤ cap_g, Σ c_g·n_g ≤ budget | maximise Σ w_g·r_g(n_g), then minimise cost |
| `min_cost_target_width` | the same, plus Σ W_g(n_g) ≤ target | minimise cost |
| `min_cost_decision_reachable` | min_g ≤ n_g ≤ cap_g, and the chosen decision side becomes *reachable* (below). The budget isn't imposed; the result says whether the plan fits it | minimise cost, then maximise value |

Ties are broken twice:

1. **Cover groups evenly.** Maximise the smallest share of any group's collectable unknowns that is collected, in 0.1% units, which keeps the program linear.
2. **A canonical plan.** Among plans still equal, collect as many as possible in the first group of the table, then the second, and so on. This fixes every variable, so the same inputs always give the same plan. Investigation Replay relies on that.

Every plan is re-checked with plain integer arithmetic (feasibility, cost, value, and target or reachability) before it's shown. Small problems are validated against enumeration of every integer plan: 900 of 900 agree (BENCHMARK_REPORT §8).

### Decision reachability: "could", never "will"

After collecting n_g outcomes, of which z_g turn out positive, the population positive count lies in

    [ y + Σ_g max(z_g, L_g),  y + Σ_g min(z_g + m_g − n_g, U_g) ].

A decision *can* become established only if some outcome makes the whole interval satisfy (or fail) the threshold. The extremes are "every collected outcome positive" and "every collected outcome negative", within the confirmed ranges. MissingWorld reports whether each side is reachable and, without assumptions, the exact count rule (for example *met if at least 604 of the collected outcomes are positive*). **It never says a decision will be reached.** Reaching it depends on outcomes nobody has observed.

The UI's uncertainty corridor shows the interval now, the guaranteed width after the plan, and where the remaining interval lands in the two extreme outcomes. Every other outcome lands between them.

### Marginal value and budget curve

- **Marginal value:** the weighted guaranteed reduction from one more observation in each group, its cost, and how many observations are still needed before any guaranteed gain (max(0, s_g − n_g)).
- **Budget curve:** the optimal guaranteed width at 17 budgets from 0 to "collect everything", next to cheapest-first and proportional allocation at the same budgets.

### Baseline strategies (for comparison only)

- **Cheapest first:** required minimums, then the cheapest groups until the budget runs out.
- **Proportional:** required minimums, then the largest allocation proportional to each group's collectable unknowns that fits the budget. It rounds down per group (largest-remainder rounding isn't monotone, by the Alabama paradox).
- **Random:** unknown records drawn uniformly without replacement, skipping any the remaining budget can't pay for, averaged over random orders.

### Optional illustrative probability model (opt-in, labelled)

The optimizer can also show *P(decision becomes established)* for a plan. **This is an assumption, not evidence**, and the UI labels it that way. It rests on these assumptions:

1. **Missing at random within each group.** Unknown outcomes are exchangeable with that group's observed outcomes. If non-respondents differ from respondents, which is exactly the situation MissingWorld exists to expose, these probabilities are wrong.
2. **Prior.** A uniform Beta(1, 1) prior on each group's positive rate, updated by the group's observed positives and negatives.
3. **Collection.** The collected outcomes are a uniformly random draw from the group's unknowns.
4. **Model.** The number of positives found in group g is then Beta-Binomial(n_g, 1 + y_g, 1 + n_obs,g − y_g). Groups are independent, and the total is the convolution across groups.
5. **Scope.** It's offered only when no rate ranges are confirmed, because the count rules then depend only on the total number of positives found.

The output is P(established as met), P(established as not met) and P(still undetermined), next to a warning. The worst-case plan and every guaranteed number above **don't** use this model.

## 11. Multi-claim consistency (`engines/multiclaim.py`)

Several claims about related groups are encoded over integer unknowns `n_g` (members) and `p_g` (positives), with `0 ≤ p_g ≤ n_g`. Relations (partition, subset, union with an explicit intersection) are added only when stated. A rate claim `p/n = v` is linearised as `p = v·n` (exact) or, under a rounding model with resolution `h`, as `(v − h/2)·n ≤ p ≤ (v + h/2)·n` (nearest) or `v·n ≤ p < (v + h)·n` (truncate). Z3 decides satisfiability; an unsatisfiable core over per-claim guard literals is shrunk by deletion to a minimal unsatisfiable subset (Liffiton & Sakallah, 2008); a bounded search finds a minimum-cardinality conflict; Z3 Optimize finds the minimum weighted correction. Every world is re-checked with exact rationals. Comparisons of two rates with variable denominators are non-linear and may be `unknown`. Full description: [MULTI_CLAIM_ENGINE.md](MULTI_CLAIM_ENGINE.md).

## 12. Minimum counterexamples (`engines/adversarial.py`)

Over the unknown-outcome vector `x` (observed outcomes fixed, `x_g` within confirmed bounds), Z3 Optimize finds the world on the other side of the decision that minimises `Σ|x_g − r_g|`, a weighted version, or the number of groups changed, relative to an **explicit** reference world `r`; three further objectives need no reference. Absolute values and change indicators are linearised. Optimality is reported only when proven. [ADVERSARIAL_ENGINE.md](ADVERSARIAL_ENGINE.md).

## 13. Decisions under partial identification (`engines/decision.py`)

With losses stated by the user, approve/reject/collect are compared by worst-case total loss over every feasible world, including the worst observations a collection plan could return (Wald, 1950). The inner max–min is computed exactly by dynamic programming over groups. Minimax regret (Savage, 1951) coincides with worst-case loss in this model because one immediate action is always loss-free in hindsight; the engine states this. Expected loss is computed only under explicit, user-supplied independent probabilities. [DECISION_OPTIMIZER.md](DECISION_OPTIMIZER.md).

## 14. Sensitivity analysis (`engines/sensitivity.py`)

Interval assumptions (worst case, confirmed ranges, user rate ranges) give identification intervals; point assumptions (MCAR, MAR by group, MNAR via an odds ratio γ in the exponential-tilting family of Scharfstein, Rotnitzky & Robins, 1999, or via a rate difference δ, a pattern-mixture shift) give expected counts. Tipping points: exact for δ (the expected rate is linear in δ); bisection on exact rationals for γ (monotone). No result is a confidence interval. [SENSITIVITY_ANALYSIS.md](SENSITIVITY_ANALYSIS.md).

## 15. Proof certificates

Feasibility is certified by a witness world; infeasibility of a linear conflict by Farkas multipliers (non-negative rationals combining the constraints into `0 ≥ c > 0`; Farkas, 1902; Schrijver, 1986); inclusion-minimality by one witness world per removed claim. Results only the solver establishes (minimum cardinality, optimality) are labelled as not independently checked. [PROOF_CERTIFICATES.md](PROOF_CERTIFICATES.md).

## 16. AI evaluation

Scenarios carry their parameters, so reference answers are computed by brute force, not read from text. Metamorphic relations (Chen, Cheung & Yiu, 1998; Segura et al., 2016) test invariance to renaming, reordering, irrelevant text, wording of the threshold and scaling of counts. Wilson intervals are reported and are optimistic because runs are not independent. [AI_EVALUATION_METHODOLOGY.md](AI_EVALUATION_METHODOLOGY.md).

## References

- Manski, C. F. (1989). Anatomy of the selection problem. *Journal of Human Resources*, 24(3), 343–360.
- Manski, C. F. (2003). *Partial Identification of Probability Distributions*. Springer.
- Horowitz, J. L., & Manski, C. F. (2000). Nonparametric analysis of randomized experiments with missing covariate and outcome data. *JASA*, 95(449), 77–84.
- Rubin, D. B. (1976). Inference and missing data. *Biometrika*, 63(3), 581–592.
- Rubin, D. B. (1977). Formalizing subjective notions about the effect of nonrespondents in sample surveys. *JASA*, 72(359), 538–543.
- Little, R. J. A., & Rubin, D. B. (2019). *Statistical Analysis with Missing Data* (3rd ed.). Wiley.
- Rosenbaum, P. R. (2002). *Observational Studies* (2nd ed.), ch. 4 (sensitivity analysis). Springer.
- Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference. *JASA*, 22(158), 209–212.
- de Moura, L., & Bjørner, N. (2008). Z3: An efficient SMT solver. *TACAS 2008*, LNCS 4963, 337–340.
- Chen, T. Y., Cheung, S. C., & Yiu, S. M. (1998). *Metamorphic testing: a new approach for generating next test cases* (Technical Report HKUST-CS98-01). Hong Kong University of Science and Technology.
- Daniels, M. J., & Hogan, J. W. (2008). *Missing Data in Longitudinal Studies*. Chapman & Hall/CRC.
- Farkas, J. (1902). Theorie der einfachen Ungleichungen. *Journal für die reine und angewandte Mathematik*, 124, 1–27.
- Liffiton, M. H., & Sakallah, K. A. (2008). Algorithms for computing minimal unsatisfiable subsets of constraints. *Journal of Automated Reasoning*, 40(1), 1–33.
- Savage, L. J. (1951). The theory of statistical decision. *JASA*, 46(253), 55–67.
- Scharfstein, D. O., Rotnitzky, A., & Robins, J. M. (1999). Adjusting for nonignorable drop-out using semiparametric nonresponse models. *JASA*, 94(448), 1096–1120.
- Schrijver, A. (1986). *Theory of Linear and Integer Programming*. Wiley.
- Segura, S., Fraser, G., Sanchez, A. B., & Ruiz-Cortés, A. (2016). A survey on metamorphic testing. *IEEE Transactions on Software Engineering*, 42(9), 805–824.
- Wald, A. (1950). *Statistical Decision Functions*. Wiley.
