# Multi-Claim Reality Engine

`backend/app/engines/multiclaim.py` (engine id `multiclaim/1.0`) · page: **Multi-Claim Reality Engine** (`/multiclaim`) · API: `POST /api/multiclaim/solve`, `GET /api/multiclaim/presets[/{id}]`

A report rarely makes one claim. It gives a total, some subgroup sizes, some subgroup rates and an overall rate, and each one can look plausible on its own. This engine asks whether **one population exists in which all of them are true at the same time**. If not, it names the smallest set of claims that conflict and the smallest correction that would make the report consistent.

## Model

A *reality* is an integer assignment, for every declared group `g`, of

- `n_g`: the number of members
- `p_g`: the number of members with the positive outcome, with `0 ≤ p_g ≤ n_g`

A specification is typed JSON, never code. It comes from a preset, the page's editor or the Scenario Builder. The format is designed so that an AI could propose it for a person to review, but **AI extraction into this format is not implemented yet**. It has three parts:

| Part | Kinds | Meaning |
|---|---|---|
| Relations | `partition` (with optional `exclusive`, `exhaustive`), `subset`, `union` (with an explicit intersection group) | How groups relate. **Nothing is assumed.** Groups are disjoint or cover the whole only when a relation says so. |
| Claims | `size`, `count`, `rate`, `compare` | Statements about `n_g`, `p_g`, `p_g / n_g`, or a comparison of two groups' rates, with an operator (`=`, `≤`, `≥`, `<`, `>`). |
| Decisions | threshold on one group's rate | Evaluated over every consistent reality (below). |

A partition always means *every part lies inside the whole*, for positives and negatives alike, even when it is neither exclusive nor exhaustive.

### Rounding is a model, not an equality

"85%" in a report usually means a rounded number. Each rate claim carries a rounding model:

- `exact`: the rate is exactly the stated value
- `nearest`: the rate lies in `[v − h/2, v + h/2]`, closed at both ends so that round-half-up and round-half-even are both covered
- `truncate`: the rate lies in `[v, v + h)`

Here `h` is the resolution: given explicitly, or taken from the digits written (`85%` → 1%, `85.0%` → 0.1%, `0.85` → 0.01). The preset *Rounded percentages that look inconsistent but are feasible* shows why this matters. Read as exact, 33% of 3 people is 0.99 people. Under nearest-percent rounding, 1/3, 2/3 and 4/9 fit every figure.

## What the engine computes

1. **Consistency.** Z3 (de Moura & Bjørner, 2008) decides feasibility over the integers. Result: `sat`, `unsat` or `unknown`. A timeout or `unknown` is reported as such and **never treated as a contradiction**.
2. **Conflicting claims.** Each claim is guarded by its own Boolean literal, so the unsatisfiable core names claims, not solver internals. The core is shrunk by deletion to an **inclusion-minimal** conflicting set (a minimal unsatisfiable subset, MUS; Liffiton & Sakallah, 2008). Removing any one claim from it restores consistency, and the engine checks this.
3. **Smallest conflict.** A separate bounded search (at most 400 subset checks) looks for a **minimum-cardinality** conflicting set. When the budget runs out, the result says so.
4. **Why they conflict.** For each claim in the conflict, the engine computes the exact range the *other* claims force on its quantity. Example: "The other claims require the size of Engineering to be at least 940; this claim states = 600."
5. **Integrality.** The engine checks whether the conflict survives when counts may be fractional. If not, the conflict exists only because people come in whole numbers, and the page says so.
6. **Minimum correction.** Z3 `Optimize` minimises `Σ weight_c · s_c + Σ removal_cost_c · r_c`. Here `s_c ≥ 0` is a per-claim adjustment in people or outcomes, and `r_c` drops a claim marked removable. Claims marked `hard` never change. Up to 4 alternative repairs of equal or near cost are listed. Each repair includes a concrete world.
7. **Ranges.** The exact minimum and maximum of each group's size and positive count over all consistent worlds, where the problem is linear.
8. **Decisions.** For each decision, the engine searches for a consistent world where it holds and one where it fails:
   - pass world only → **established** (met in every consistent world)
   - fail world only → **refuted** (not met in any consistent world)
   - both → **not established**
   - solver `unknown` → **unknown**
   - every consistent world has an empty group → **undefined**

**Independent re-check.** Every world Z3 returns is checked again by `check_world`, which is plain Python with exact `Fraction` arithmetic and no solver. A world that fails the re-check is never shown as valid.

**Non-linear claims.** A rate comparison between two groups whose sizes are not fixed is non-linear (`p_a · n_b` vs `p_b · n_a`). Z3 may return `unknown` for these, and the range computation is skipped and reported as not computed.

## Signature example (synthetic)

Preset *Employee satisfaction report*. 600 engineers at exactly 90% satisfied, 400 operations staff at exactly 50%, the two groups an exclusive and exhaustive split of the 1,000 staff, and "85% satisfied overall".

| Output | Value |
|---|---|
| Status | `unsat`: the claims cannot all be true |
| Minimal conflict (also minimum cardinality) | 4 claims: Engineering size, Engineering rate, Operations rate, overall rate |
| Implied overall rate | (540 + 200) / 1,000 = 74% |
| Cheapest correction (unit weights) | change the overall rate from 85% to 74% (110 outcomes) |

## Limits

- Up to 40 groups, 80 claims, 10 decisions; values up to 10⁹; solver timeout 0.1–10 s per check (default 3 s).
- Measured solve times: see [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md). An inconsistent 8-group report took a median 555 ms locally, including the conflict and repair search.
- Means, medians and other non-count statistics are out of scope.
- The minimum-cardinality conflict and the optimality of a repair are **solver results**. The proof certificate marks them as *not independently checked* (see [PROOF_CERTIFICATES.md](PROOF_CERTIFICATES.md)).

## Validation

`benchmarks/run_multiclaim_benchmark.py` → `benchmarks/results/multiclaim.json`. 600 random small specifications (seed 20261220) were compared with an independent brute-force enumerator, `engines/mc_reference.py`, which enumerates every integer world (68,452 worlds in total). The checks compared status, inclusion-minimality of every MUS, minimum cardinality, ranges, repair optimum, alternative repairs and decisions.

**4,006 of 4,006 comparisons agreed**, with 0 solver `unknown`. 292 range computations were skipped because they were non-linear, and they are reported as such. Tests: `backend/tests/test_multiclaim*.py`.

## References

- de Moura, L., & Bjørner, N. (2008). Z3: An efficient SMT solver. *TACAS 2008*, LNCS 4963, 337–340.
- Liffiton, M. H., & Sakallah, K. A. (2008). Algorithms for computing minimal unsatisfiable subsets of constraints. *Journal of Automated Reasoning*, 40(1), 1–33.
