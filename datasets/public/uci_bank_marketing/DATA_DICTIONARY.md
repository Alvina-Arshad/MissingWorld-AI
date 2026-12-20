# UCI Bank Marketing — data dictionary (MissingWorld controlled experiment)

Source: Moro, S., Rita, P., & Cortez, P. (2014). Bank Marketing [Dataset]. UCI Machine Learning Repository.
https://doi.org/10.24432/C5K306. Licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/).
Changes made by MissingWorld: bank-full.csv (45,211 contacts) used, identifiers added, contact month grouped
into quarters, outcome renamed, columns reduced, outcomes masked. See scripts/prepare_public_experiments.py.

| File | Column | Meaning |
|---|---|---|
| derived/bank_reference.csv | record_id | `BANK-00001`… in file order. Added by MissingWorld. |
| | contact_quarter | Quarter of the last contact month (`month` in the source): Q1 (Jan-Mar) … Q4 (Oct-Dec). The source has no year. |
| | job | Type of job, as in the source. |
| | contact | Contact communication type (cellular, telephone, unknown), as in the source. |
| derived/bank_observed_mnar.csv, bank_observed_random.csv | record_id, contact_quarter | As above, for the contacts whose outcome is observed after masking. |
| | subscribed | `yes` if the client subscribed a term deposit (source `y`), else `no`. |
| ../../benchmarks/ground_truth/bank_complete_outcomes.csv | record_id, contact_quarter, subscribed | Complete outcomes for every contact. Hidden ground truth for evaluation only. |

Masks (probability that a contact's outcome is observed):
- `mnar` (seed 45211): contacts that led to a subscription 0.60, all others 0.25. Simulates selective reporting of successes.
- `random` (seed 222): every contact 0.30.

Limitations: one Portuguese bank's 2008-2010 telemarketing campaigns; a client can appear in several contacts,
so rates describe contacts, not distinct clients. Masking is simulated: it is not evidence of how the bank
reported its campaigns.
