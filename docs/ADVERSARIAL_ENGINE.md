# Adversarial Evidence Engine

`backend/app/engines/adversarial.py` (engine id `adversarial/1.0`) · page: **Adversarial Evidence** (`/adversarial`) · API: `POST /api/adversarial/plan` (from the current investigation), `POST /api/adversarial/solve` (from a problem)

Bounds say the truth lies somewhere in a range. A decision maker usually wants something sharper: **what is the closest world, consistent with every observation, in which this decision is wrong?** This engine constructs that world and proves no closer one exists.

## Model

It uses the same population model as the rest of MissingWorld:

- `N` people in the reference population, `y` observed positives.
- Subgroup `g` has `observed_n` observed outcomes, of which `observed_y` are positive. Observed outcomes are **immutable**.
- Subgroup `g` also has `m_g` unknown outcomes. `x_g` is the number of positives among them.
- Confirmed assumptions restrict `x_g` to `[⌈min_rate·m_g⌉, ⌊max_rate·m_g⌋]`.
  - A *locked* group keeps its reference value.
  - An optional range limits the total number of unknown positives.
- A world is an integer vector `x`.
- A decision is a conjunction of up to 6 threshold conditions, on the whole population or on chosen subgroups. A group's rate is over all its members, observed plus unknown.

## Objectives

| Objective | Needs a reference world? | Finds |
|---|---|---|
| `min_changes` | yes | the world on the other side of the decision with the fewest flipped unknown outcomes, `Σ |x_g − r_g|` |
| `min_weighted_change` | yes | the same, with a cost per flipped outcome in each group |
| `min_groups_affected` | yes | the fewest groups changed, then the fewest flips |
| `max_deterioration` | no | the feasible worlds least and most favourable to the primary condition |
| `min_threshold_violation` | no | the failing world that misses the threshold by the least, and the passing world that clears it by the least |
| `max_world_difference` | no | a passing and a failing world as far apart as possible (L1) |

**A reference world is never invented.** Objectives that measure "change" need one. In the app it is either:

- supplied by the user, or
- the explicitly labelled assumption that each group's unknowns follow that group's observed rate. The page displays: *"This is a modelling choice, not a finding."*

Objectives without a reference make no claim about change.

**Verdicts:**

- `contested`: worlds exist on both sides
- `always_passes` / `always_fails`: only one side exists
- `infeasible`: the constraints have no world at all
- `settled`: used for `max_world_difference` when no passing–failing pair exists

## Method

- **Solver.** Z3 `Optimize` solves each problem exactly in linear integer arithmetic. Absolute values and "group changed" indicators are linearised.
- **Ties.** They are broken lexicographically, so identical inputs give identical worlds.
- **Optimality.** "Optimal" is reported only when Z3 proves it. A timeout is reported as such.
- **Re-check.** Every returned world is re-checked by plain integer and `Fraction` arithmetic, covering observed counts, ranges, locks, the total range and every condition.
- **Reference.** `enumerate_problem` is an exhaustive reference for small problems, used by the tests and the benchmark.

## Aldermoor (synthetic demo)

Reference: each faculty's unknown outcomes follow its observed rate. That gives 97.7% overall, which passes the 80% target.

| Output | Value |
|---|---|
| Verdict | `contested` |
| Minimum counterexample | **178** unknown outcomes flipped, all in Engineering (217 → 39 positives among its 220 unknowns) |
| Optimality | proven by Z3. No world with fewer flips fails the target. |

A certificate for this result can be issued and checked with the standalone verifier: see [PROOF_CERTIFICATES.md](PROOF_CERTIFICATES.md).

## Limits

- Up to 40 groups and 6 conditions; timeout 0.1–20 s (default 5 s).
- Measured: Aldermoor `min_changes`, median 36.9 ms (in-process), as reported in [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md).
- A counterexample is a **hypothetical** world. It shows what the evidence cannot rule out, not what happened.
- The closeness of the counterexample depends on the reference world, and that reference is an assumption.

## Validation

`benchmarks/run_adversarial_benchmark.py` → `benchmarks/results/adversarial.json`. 300 random small problems per objective (seed 20261222) were compared with exhaustive enumeration.

**3,300 of 3,300 agreed**, with 0 solver `unknown`. Solve time: median 2.6 ms, p95 9.0 ms. Tests: `backend/tests/test_adversarial.py`.
