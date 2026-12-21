# Autonomous Investigation (Evidence Discovery Agent)

Page: **Autonomous Investigation** (`/investigate`). API: `/api/investigations/*`.
Source: [`backend/app/investigation/`](../backend/app/investigation/) (agent version `evidence-agent/1.0`).

You give it a report. It extracts the claims and compiles them into constraints. It asks only
the questions whose answer would change the result. Then it runs the relevant mathematical
engines, checks the engines against each other, and returns a traced report with signed,
independently verifiable certificates.

## Design in one paragraph

The agent is a **bounded state machine, not a free-running LLM loop**. The AI is used at most
twice, both times through validated JSON schemas:

1. extraction: a typed claim model with verbatim quotes;
2. planning, optional: choosing tool **names** from a fixed registry.

Everything after that is deterministic code that the AI cannot change:

- compilation, solving, bounds, worlds and decisions;
- the cross-engine checks;
- report wording and certificates.

The agent pauses for a human at two points:

- confirming the constraint model when a material question exists;
- accepting a **hypothetical** correction when the report contradicts itself.

## States

```
initialized → ingested → claims_extracted → relationships_identified → ambiguities_identified
  → constraints_proposed → [awaiting_confirmation] → compiled → plan_created → executing_tools
  → [awaiting_repair_confirmation] → independently_checked → contradictions_analyzed → worlds_generated
  → decision_analyzed → evidence_recommended → certificate_generated → completed
```

**Terminal states:**

- `completed`, `partial`, `insufficient_evidence`, `invalid_input`, `unsupported`
- `solver_timeout`, `solver_unknown`
- `quota_exhausted` and `provider_failure`. Both are recoverable with **Retry**.
- `cancelled`, `internal_error`

**Limits:**

- 60 steps per investigation;
- 6 investigations per session;
- runs are kept for 2 hours;
- one step runs per `/advance` call, so the UI shows each step as it happens.

## Tools (29, in [`tools.py`](../backend/app/investigation/tools.py))

Each tool has typed inputs (Pydantic) and declared prerequisites. It records SHA-256 hashes
of its input and output.

| Stage | Tools |
|---|---|
| Ingest | `inspect_document`, `profile_dataset` |
| Claims | `extract_claims`, `identify_population`, `inspect_denominator`, `resolve_source_reference`, `detect_missing_evidence`, `compile_constraints` |
| Consistency | `verify_statistical_claim`, `solve_multi_claim_consistency`, `identify_conflicting_constraints`, `compute_minimum_repair`, `test_report_conclusions` |
| Population | `calculate_identification_bounds`, `generate_feasible_world`, `generate_adversarial_counterexample`, `calculate_tipping_point`, `evaluate_sensitivity` |
| Decision | `optimize_evidence_collection`, `compare_decision_strategies`, `calculate_worst_case_loss`, `calculate_minimax_regret`, `identify_decision_conditions` |
| Trust | `verify_world_assignment`, `build_dependency_graph`, `generate_certificate`, `verify_certificate`, `generate_integrity_report`, `validate_numerical_summary` |

**Planning.**

- *Deterministic planner (default):* runs every tool whose inputs exist. For example, no
  decision threshold means no decision tools, and it says so.
- *AI planner (opt-in):* sees a structured summary only, no document text, and returns tool
  names with reasons. Unknown names are dropped. Mandatory consistency tools are always added,
  and the order is canonical so prerequisites come first.

## Cross-engine consistency (8 checks, [`consistency.py`](../backend/app/engines/consistency.py))

1. Single-claim arithmetic agrees with the multi-claim engine.
2. The closed-form bounds equal the claim-model range, and generated worlds lie inside the bounds.
3. Adversarial worlds satisfy the constraints and sit on the stated side of the threshold.
4. The tipping point meets the threshold, one fewer does not, and it equals the decision engine's boundary.
5. The sensitivity worst case agrees with the assumption-free result.
6. Collection-plan costs, recomputed from the stated per-outcome costs, match and stay within budget.
7. The decision engine uses the same feasible totals as the bounds.
8. Certificates verify with the standalone verifier, and their results match what is shown.

A failed check is shown as an engine disagreement in the report; it is never hidden.

## Report

- Each finding cites the tools and statements it came from.
- Every number in the summary is traced back to a tool output (`validate_numbers`). Quotes are
  excluded from this check.
- The verdict code is one of: `contradiction`, `consistent`, the decision verdict (`established`,
  `not_established`, `refuted`), `insufficient_evidence` or `inconclusive`.
- The report also lists what it is conditional on, its assumptions (default, user or document)
  and its limitations.
- Downloads: JSON (sealed with SHA-256) and Markdown.

## Certificates

Each run issues up to four certificates:

- the reported model;
- the hypothetical corrected model;
- the adversarial worlds;
- the decision.

Each is checked by the **standalone** verifier
([`verify_certificate.py`](certificates/verify_certificate.py), standard library only):

- exact arithmetic;
- Farkas proofs of infeasibility;
- exhaustive checks;
- an **Ed25519 signature**, when the server has a signing key.

The verifier lists the official public key (id `a583bf29c27deb21`). "Authenticity: official"
therefore means the certificate came from this deployment and has not changed since.

## Safety

- **Documents are untrusted data.** They are passed to the model inside
  `<untrusted_document>` tags. The model must report embedded instructions
  (`document_contains_instructions`), and the UI shows that flag.
- **Before any AI call**, the UI states exactly what will be sent. Nothing is sent without consent.
- **AI output is never executed.** Every value goes through the schema and then the compiler.
  Unknown tools are dropped.
- **Quota or provider failures** stop only the AI step, and Retry resumes from there. Built-in
  cases with saved reference extractions run with no AI at all.
- **Sessions are isolated.** Investigations belong to the session that created them, and logs
  record step names and hashes, not content.

## How to run it

- UI: **Start guided investigation**, the Halvern case: 600 survey responses out of 2,400 students.
  - The report's figures and the survey data cannot all be true, and the agent proves the minimal conflicting set (s2, s15 and the dataset count).
  - After you accept the hypothetical correction, the decision is *not established*.
  - Collecting more evidence costs less than approving or rejecting blind.
- Your own report: **Investigate my own evidence**. Upload a file, read what will be sent to
  Gemini, consent, then review the constraints.
- API:
  ```
  POST /api/investigations {"preset_id": "halvern", "mode": "reference"}     (header X-MW-Session)
  POST /api/investigations/{id}/run                                         (runs until it pauses)
  POST /api/investigations/{id}/repair {"option": {"type": "minimum_correction", "index": 0}}
  POST /api/investigations/{id}/run
  GET  /api/investigations/{id}/report
  ```
