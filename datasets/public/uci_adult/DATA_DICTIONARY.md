# UCI Adult — data dictionary (MissingWorld controlled experiment)

Source: Becker, B. & Kohavi, R. (1996). Adult [Dataset]. UCI Machine Learning Repository.
https://doi.org/10.24432/C5XW20. Licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/).
Changes made by MissingWorld: records from adult.data and adult.test combined (48,842), identifiers added,
age banded, outcome recoded, columns reduced, outcomes masked. See scripts/prepare_public_experiments.py.

| File | Column | Meaning |
|---|---|---|
| derived/adult_reference.csv | record_id | `ADULT-00001`… in file order (adult.data, then adult.test). Added by MissingWorld. |
| | age_band | Age grouped as 17-24, 25-34, 35-44, 45-54, 55-64, 65+ (from `age`). |
| | education | Highest education level, as in the source. |
| | hours_per_week | Usual hours worked per week, as in the source. |
| derived/adult_observed_mnar.csv, adult_observed_random.csv | record_id, age_band | As above, for the people whose outcome is observed after masking. |
| | over_50k | `yes` if the source income label is `>50K`, `no` if `<=50K` (the trailing `.` in adult.test labels removed). |
| ../../benchmarks/ground_truth/adult_complete_outcomes.csv | record_id, age_band, over_50k | Complete outcomes for every record. Hidden ground truth for evaluation only. |

Masks (probability that a person's outcome is observed):
- `mnar` (seed 48842): people earning over $50K 0.15, everyone else 0.35. Under-represents high earners.
- `random` (seed 2): everyone 0.30.

Limitations: 1994 census extract, not a current population; the source's own sampling weights (`fnlwgt`) are
not used, so rates describe the 48,842 records, not the US population. Sensitive attributes in the source
(sex, race, native country) are deliberately not copied. Masking is simulated: it is not evidence of how any
real survey behaved.
