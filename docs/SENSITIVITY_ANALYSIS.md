# Statistical Sensitivity Laboratory

`backend/app/engines/sensitivity.py` (engine id `sensitivity/1.0`) · page: **Sensitivity Laboratory** (`/sensitivity`) · API: `POST /api/sensitivity/plan`, `POST /api/sensitivity/solve`

Whether a conclusion holds usually depends on what one assumes about the people whose outcomes are missing. The laboratory makes that dependence explicit. For each assumption it shows the verdict, how far the assumption would have to move to change it, and which groups matter most. **Choosing an assumption does not make it true:** the observed data cannot tell MCAR, MAR and MNAR apart (Rubin, 1976; Little & Rubin, 2019).

## Notation

- `N` people and `y` observed positives.
- Group `g` has `n_g` respondents (`y_g` positive) and `m_g` non-respondents.
- Confirmed bounds `L_g ≤ x_g ≤ U_g` limit how many non-respondents in `g` are positive.
- The overall rate is `(y + Σ x_g) / N`. The condition is "rate op t".

## Assumptions

| Assumption | Kind | Definition |
|---|---|---|
| Worst case | interval | `x_g ∈ [0, m_g]`: Manski-style identification bounds (Manski, 1989, 2003) |
| Confirmed ranges | interval | `x_g ∈ [L_g, U_g]` |
| User rate ranges | interval | non-respondent rate in `g` within `[a_g, b_g]`, intersected with the confirmed bounds. An empty intersection is **reported, never clamped**. |
| MCAR | point | non-respondents positive at the overall respondent rate |
| MAR by group | point | non-respondents in `g` positive at `g`'s respondent rate |
| MNAR, odds ratio γ | point | odds(positive \| non-respondent in g) = γ · odds(positive \| respondent in g). This is the exponential-tilting family used in selection-model sensitivity analysis (Scharfstein, Rotnitzky & Robins, 1999). γ = 1 is MAR. |
| MNAR, difference δ | point | rate(non-respondent in g) = rate(respondent in g) + δ, a pattern-mixture shift (Rubin, 1977; Daniels & Hogan, 2008). It is defined only while every resulting rate stays in [0, 1]; **values are never clamped**. |

- **Interval assumptions** give *identification intervals*: every whole-number world the assumption allows.
- **Point assumptions** give the *expected* count under the assumption, as an exact rational.
- **Neither is a confidence interval.** No sampling model is involved. The page shows the respondents' Wilson 95% interval (Wilson, 1927) separately and labels it as a different quantity: sampling uncertainty of the respondents' rate under random sampling. It says nothing about non-respondents.

## Outputs

- **Bounds and verdict under each assumption**, including the user's own ranges.
- **Tipping points:**
  - *Odds ratio:* the γ at which the expected-rate verdict flips. The expected rate is monotone in γ, so the flip is unique. It is found by bisection on exact rationals to relative width 10⁻⁶, and the bracket is re-checked exactly on both sides.
  - *Difference:* the expected rate is linear in δ, so the boundary `δ* = (tN − base) / Σ m_g` is computed exactly. It is reported as non-existent when it falls outside the model's valid range.
- **Subgroup sensitivity:**
  - Each group varies over its confirmed range while the others stay at MAR.
  - Output: the swing in percentage points, whether it can change the verdict, and the group's own γ tipping point.
- **Verdict matrix and heat map** over γ ∈ {1/8, 1/4, 1/3, 1/2, 2/3, 1, 3/2, 2, 3, 4, 8} × thresholds.
- **Two-way tipping surface** over two chosen groups' odds ratios, others at MAR. Each cell shows the expected rate minus the threshold, in percentage points.
- **Feasible region** for the pair's non-respondent rates, with the boundary line.

All rates are exact fractions. Floats are added only for display.

## Aldermoor (synthetic demo, as shown on the page)

| Assumption | Rate | Verdict at ≥ 80% |
|---|---|---|
| Worst case | 19.6%–99.6% | depends |
| MCAR | 98.0% | met |
| MAR by group | 97.7% | met |
| MNAR, γ = 1/2 | 95.9% | met |
| MNAR, γ = 2 | 98.6% | met |

- **Odds-ratio tipping point:** the MAR verdict reverses only if, in every group, non-respondents' odds of being satisfied are below 0.0718 times respondents' odds (about 1/14).
- **Difference tipping point:** −22.1 percentage points from respondents' rates in every group.
- **Engineering alone** can move the overall rate across 76.0%–98.0% with the other groups at MAR, which crosses the threshold.

## Validation

`benchmarks/run_sensitivity_benchmark.py` → `benchmarks/results/sensitivity.json`. 300 small problems (seed 20261225; at most 3 groups, at most 6 unknowns each) were compared with enumeration and direct computation.

**10,650 of 10,650 checks agreed.** They cover worst-case, confirmed and user bounds and verdicts; MCAR, MAR and MNAR rates and verdicts; every interval cell of the verdict matrix; exact δ tipping points; γ tipping brackets; and infeasible user ranges. Heat-map rates are compared in floating point (tolerance 10⁻⁹); everything else exactly. Engine time: median 1.5 ms, p95 3.7 ms. Tests: `backend/tests/test_sensitivity.py`.

## References

- Daniels, M. J., & Hogan, J. W. (2008). *Missing Data in Longitudinal Studies: Strategies for Bayesian Modeling and Sensitivity Analysis*. Chapman & Hall/CRC.
- Little, R. J. A., & Rubin, D. B. (2019). *Statistical Analysis with Missing Data* (3rd ed.). Wiley.
- Manski, C. F. (1989). Anatomy of the selection problem. *Journal of Human Resources*, 24(3), 343–360.
- Manski, C. F. (2003). *Partial Identification of Probability Distributions*. Springer.
- Rubin, D. B. (1976). Inference and missing data. *Biometrika*, 63(3), 581–592.
- Rubin, D. B. (1977). Formalizing subjective notions about the effect of nonrespondents in sample surveys. *JASA*, 72(359), 538–543.
- Scharfstein, D. O., Rotnitzky, A., & Robins, J. M. (1999). Adjusting for nonignorable drop-out using semiparametric nonresponse models. *JASA*, 94(448), 1096–1120.
- Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference. *JASA*, 22(158), 209–212.
