# Proof certificates

Code: `backend/app/certificates/issue.py` (issuer) and `backend/app/certificates/verify_certificate.py` (standalone verifier, version 1.0.0)
Page: **Proof Certificates** (`/certificates`)
API: `POST /api/certificates/{multiclaim|adversarial|decision}`, `POST /api/certificates/verify`, `POST /api/certificates/tamper`, `POST /api/certificates/package`, `GET /api/certificates/verifier.py`, `GET /api/certificates/examples`

A certificate lets someone who does not trust MissingWorld check a result without running MissingWorld. It restates the problem and the claimed result, and adds **proof objects** that a short, independent program can check with exact arithmetic.

## What a certificate contains

- **`schema`**: `missingworld.certificate/1`, plus `kind` (`multiclaim`, `adversarial`, `decision`), engine id and creation time.
- **`problem`**: the canonical problem. Its SHA-256 (sorted-key JSON, compact separators), truncated to 16 hex characters, is the `investigation_id`. The Evidence Dependency Graph uses the same hash to link certificates to the analyses they certify.
- **`result`**: the claimed outcome.
- **Proof objects:**
  - **Witness worlds:** concrete integer worlds that satisfy every constraint. They prove *feasibility*.
  - **Farkas multipliers:** non-negative rational multipliers that combine the conflicting linear constraints into `0 ≥ c` with `c > 0` (Farkas, 1902; Schrijver, 1986). They prove *infeasibility* for conflicts that hold even when counts may be fractional.
  - **Minimality witnesses:** for each claim in a conflict, a world satisfying all the others. This proves the conflict is *inclusion-minimal*.
  - **Lower-bound witnesses:** for objectives where a proven lower bound is met by a supplied world.
- **`assumptions`** and **`limitations`**, stated in the certificate itself.
- **`integrity`**: SHA-256 over the canonical JSON of everything except this field.

## The verifier

```bash
python verify_certificate.py certificate.json [--json] [--reproduce]
```

- **Standard library only.** It does not import MissingWorld or Z3. `--reproduce` re-solves with Z3 if it is installed.
- **Exact arithmetic.** Every number is checked with `fractions.Fraction`, using the verifier's own implementation of the model's semantics.
- **Download:** `/api/certificates/verifier.py`, or `docs/certificates/verify_certificate.py` in the repository.

| Exit code | Meaning |
|---|---|
| 0 | every claimed result was verified at the level reported |
| 1 | a check failed: the certificate was altered or a claimed result is wrong |
| 2 | not a readable certificate of a supported schema |
| 3 | nothing failed, but at least one claimed result could not be checked independently |

### Verification levels

| Level | Meaning |
|---|---|
| `verified_arithmetic` | recomputed exactly from the stated inputs |
| `verified_feasibility` | a supplied world was checked against every constraint |
| `independently_checked_proof` | a supplied proof object (Farkas multipliers, or a witness meeting a proven lower bound) was checked |
| `exhaustively_checked` | every possibility was enumerated by the verifier (up to 300,000 cases) |
| `reproduced_solver_result` | re-solved with Z3 by the verifier (`--reproduce`) |
| `not_independently_checked` | reported by the engine's solver only |
| `failed` | the check did not pass |

**What is not independently checked, and is labelled so:**

- minimum-cardinality conflicts
- optimality of a multi-claim repair
- optimality of some adversarial objectives
- conflicts that exist only because of integrality, where there is no Farkas proof
- optimality of a decision plan search

A certificate with such parts exits with code 3, not 0.

## What a hash does and does not do

The integrity digest shows whether content changed. **It is not a digital signature:** anyone can recompute it, so it does not show who produced the certificate. That is why the mathematical checks never rely on it. The tamper benchmark below edits values *and recomputes the digest*, and it is the mathematics that catches the edit.

## Measured results

`benchmarks/run_certificate_benchmark.py` → `benchmarks/results/certificates.json`, seed 20261224, re-run on 2026-12-21.

| | Multi-claim | Adversarial | Decision | Total |
|---|---|---|---|---|
| Issued | 200 | 300 | 200 | **700** |
| Exit 0 (all verified) | 62 | 267 | 200 | 529 |
| Exit 3 (some parts solver-only) | 138 | 33 | 0 | 171 |
| Exit 1 on a genuine certificate | 0 | 0 | 0 | **0** |

**Digest-only tampering** (one value changed, digest not recomputed): **700 / 700** detected.

**Semantic tampering** (one value changed, digest recomputed): **1,376 / 1,378** detected.

| Edit | Detected |
|---|---|
| adversarial: fail-world value | 211 / 211 |
| adversarial: pass-world value | 153 / 153 |
| adversarial: flip count | 41 / 41 |
| adversarial: verdict | 98 / 98 |
| decision: identification bounds | 200 / 200 |
| decision: loss total | 200 / 200 |
| decision: recommendation | 200 / 200 |
| multi-claim: decision world | 28 / 28 |
| multi-claim: Farkas multiplier | 85 / 85 |
| multi-claim: repair objective | 100 / 100 |
| multi-claim: witness value | **60 / 62** |

The 2 undetected edits changed a value in a multi-claim witness world, and the edited world **still satisfied every constraint**. The certificate still proves what it claims, so the verifier correctly reports it as verified. These cases are reported in the results file, not hidden.

Checks performed across the 700 certificates, by level:

| Level | Checks |
|---|---|
| `verified_arithmetic` | 2,833 |
| `verified_feasibility` | 920 |
| `exhaustively_checked` | 291 |
| `not_independently_checked` | 247 |
| `independently_checked_proof` | 184 |

## Examples

`docs/certificates/examples/` contains:

- valid certificates for a consistent report, an adversarial minimum-change result, and a small decision problem
- the employee-contradiction certificate in three forms: valid, altered (digest mismatch), and altered and resealed (caught by the mathematics)

Regenerate them with `benchmarks/make_certificate_examples.py`.

## Limits

- A certificate checks the **mathematics of the stated model**. It does not check that the model's inputs describe the real world.
- A feasible witness alone establishes neither optimality nor unsatisfiability.
- There is no public-key signature and no timestamping authority.

## References

- Farkas, J. (1902). Theorie der einfachen Ungleichungen. *Journal für die reine und angewandte Mathematik*, 124, 1–27.
- Schrijver, A. (1986). *Theory of Linear and Integer Programming*. Wiley.
