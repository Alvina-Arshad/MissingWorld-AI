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

These scenarios are *hypothetical*. MissingWorld assigns no probability to any world, because it has no probability model.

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
