# Decision Strategy Optimizer

`backend/app/engines/decision.py` (engine id `decision/1.0`) · reference: `engines/decision_reference.py` · page: **Decision Strategy** (`/decision`) · API: `POST /api/decision/plan`, `POST /api/decision/solve`

Knowing that a conclusion is *not established* is only half an answer. The person responsible still has to choose: **approve now, reject now, or pay to collect more evidence first**. This engine compares those strategies under losses the user states. It never assumes how the missing outcomes turned out.

It is related to the P1 **Evidence Collection Optimizer** (`engines/optimizer.py`). That module maximises the *guaranteed reduction in uncertainty* for a budget. This one minimises the *worst-case loss of the decision*, collection cost included.

## Model

All quantities are integers. "Loss units" are whatever the user's costs mean.

- `N` people and `y` observed positives. Group `g` has `m_g` unknown outcomes, with positives `x_g ∈ [L_g, U_g]` (confirmed bounds). The true total is `T = y + Σ x_g`.
- The decision condition "rate op t" holds exactly when `T` lies on the right side of an integer boundary `b`. `dist(T)` is how many outcomes `T` is from meeting it. `excess(T)` is how far past `b` it is.
- **Approving** when the condition is not met costs `F_A + a·dist(T)`.
- **Rejecting** when it is met costs `F_R + r·excess(T)`.
- Correct actions cost 0.
- A **collection plan** `k` (`k_g ≤ capacity_g`) costs `Σ c_g k_g + D` (delay). It reveals `s_g` positives among the `k_g` collected outcomes, after which the decision maker chooses again.

### Robust (worst-case) value of a plan

Nature chooses the observations that leave the decision maker worst off. It knows the decision maker will then take the better action against the remaining worst case:

```
V(k) = max_s  min( approve_loss(Tmin(s)), reject_loss(Tmax(s)) )
Tmin(s) = y + Σ max(L_g, s_g)
Tmax(s) = y + Σ min(U_g, s_g + m_g − k_g)
total(k) = cost(k) + D + V(k)
```

`V` is computed exactly by dynamic programming over groups: for every reachable `Tmin`, the best `Tmax`. `brute_value` enumerates every observation vector as a check.

### Minimax regret

In every world, one of approve/reject has zero loss, so the hindsight-optimal loss is 0 and **regret equals loss** in this model. The engine reports both, and states that they coincide, instead of presenting them as two different analyses (Savage, 1951).

### Expected loss: only with explicit probabilities

Expected loss is available only when the user supplies a probability `p_g` for every group: each unknown outcome in `g` is positive independently with probability `p_g`. Under that model, collected outcomes carry no information about uncollected ones, so collection only resolves the collected part. Values are:

- exact rational arithmetic when there are at most 60 unknowns in total
- floating-point convolution above that, which is reported

### Plan search

- **Exhaustive** when at most 20,000 plans fit the budget and capacities.
- **Larger problems** search a documented candidate set: cheapest-first, proportional and single-group allocations at 5% budget steps. These results are labelled *approximate*. The page shows the note *"The plan may not be optimal."*

### Also reported

- The Pareto frontier of collection cost against residual worst-case loss.
- Whether either immediate action dominates.
- A frontier of the best total loss by budget.
- The sensitivity of the recommendation to the stated losses.

## Aldermoor on the Decision Strategy page (synthetic)

The page starts with these example losses, which the user is expected to change: a wrong approval costs 5,000, a wrong rejection 2,000, a delay 250, and each collected outcome 1.

| Strategy | Spent | Still at risk (worst case) | Total |
|---|---|---|---|
| Approve now | 0 | 5,000 | 5,000 |
| Reject now | 0 | 2,000 | 2,000 |
| **Collect evidence, then decide** (220 Engineering, 190 Science, 215 Arts, 175 Business) | 1,050 (800 + 250 delay) | 0 | **1,050** |

Recommendation: collect, then decide. The badges *Candidate plan search* and *Conditional on your costs* are shown with it. More than 20,000 plans fit, so the documented candidate set was searched.

With the bare API defaults (100 for either error, no delay), approving and rejecting tie at 100, and no partial collection beats them. The recommendation depends on the losses, and the page's decision-region grid shows where it changes as the two error costs are scaled. **The tool reports the consequences of the user's stated losses. It does not choose the losses.**

## Validation

`benchmarks/run_decision_benchmark.py` → `benchmarks/results/decision.json`. 600 small problems (seed 20261223; at most 3 groups and 5 unknowns each; 300 worst-case and 300 expected-loss) were compared with full enumeration of every plan and every observation.

**8,456 of 8,456 checks agreed**, covering immediate approve and reject losses, residual loss of each plan, the best plan, and the recommendation. Engine time: median 0.1 ms, p95 3.0 ms.

**Scope of this check:** these problems are small enough for exhaustive plan search, so the benchmark does **not** test the candidate-plan search used for large problems. Tests: `backend/tests/test_decision.py`.

## References

- Wald, A. (1950). *Statistical Decision Functions*. Wiley.
- Savage, L. J. (1951). The theory of statistical decision. *JASA*, 46(253), 55–67.
- Manski, C. F. (2003). *Partial Identification of Probability Distributions*. Springer. (Decisions under partial identification.)
