# Datasets

## 1. Aldermoor University student satisfaction (synthetic)

**Fictional.** Aldermoor University does not exist. Every file is marked as synthetic.

| | |
|---|---|
| Generator | `scripts/generate_synthetic.py`, seed `20260101` |
| Files | `datasets/synthetic/aldermoor_reference_population.csv` (1,000 rows), `aldermoor_survey_responses.csv` (203 rows), `aldermoor_student_experience_report.txt`, `aldermoor_data_dictionary.md`, `aldermoor_ground_truth.json`, `adversarial_report.txt` |
| Reference N | 1,000 enrolled students |
| Observed | 200 unique matched respondents: 196 satisfied, 4 not satisfied |
| Data-quality traps | 2 identical duplicate rows (counted once), 1 unmatched record `STAFF-TEST-01` (excluded with a reason) |
| Subgroups | Engineering 300 / 80 respondents / 79 satisfied · Science 250 / 60 / 59 · Arts 250 / 35 / 34 · Business 200 / 25 / 24 |
| Expected results | 98.0% observed, 20% coverage, bounds 19.6%–99.6%, ≥ 80% needs 604 of 800 (75.5%) |

The report states a correct respondent statistic (98%) and then makes an unsupported population generalisation. `adversarial_report.txt` contains embedded instructions aimed at an AI. It is used to test injection isolation.

## 2. UCI Student Performance: controlled masking experiment (public)

| | |
|---|---|
| Source | Cortez, P. (2008). *Student Performance* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5TG7T |
| Page | https://archive.ics.uci.edu/dataset/320/student-performance |
| Licence | Creative Commons Attribution 4.0 International (CC BY 4.0) |
| Downloaded | 2026-12-19 |
| Raw files kept | `datasets/public/uci_student_performance/raw/student-por.csv` (SHA-256 `a7594a11…`, 649 rows), `student-mat.csv`, `student.txt` (original attribute description), `student-merge.R` |
| Related paper | Cortez, P., & Silva, A. (2008). Using data mining to predict secondary school student performance. *Proc. FUBUTEC 2008*, 5–12. |
| Transformation | `scripts/prepare_uci.py` |

**Transformation**

1. `student_id` = `POR-0001`… in row order. The original data has no identifier.
2. Binary outcome `passed` = `pass` if `G3 ≥ 10`, the usual pass mark on the 0–20 Portuguese scale. Otherwise `fail`.
3. The complete outcomes are saved as **hidden ground truth**: `benchmarks/ground_truth/uci_por_complete_outcomes.csv` and `uci_por_truth.json`. The application never uses them in analysis. They're shown only in the *controlled-experiment comparison*, after the analysis.
4. Two masks simulate non-response:

| Mask | Mechanism | Seed | Observed n | Observed pass | Observed rate |
|---|---|---|---|---|---|
| random | MCAR, response probability 0.40 | 320 | 261 | 213 | 81.6% |
| outcome-dependent | MNAR, pass 0.45 / fail 0.15 | 649 | 253 | 238 | 94.1% |

The true complete-data pass rate is 549/649 = 84.6%.

The experiment brief (`derived/uci_por_experiment_brief.txt`) contains a **fictional** claim, "at least 85% of students pass". The schools in the dataset never made this claim, and the original dataset has no missing outcomes. The masks are a controlled simulation.

**Known limitations**

- 649 students from two Portuguese schools (2005–2006 data).
- `G3 ≥ 10` is a modelling choice.
- The reference population includes only the attributes listed in `REF_COLS`.

## 3. UCI Adult (census income): controlled masking experiment (public)

| | |
|---|---|
| Source | Becker, B. & Kohavi, R. (1996). *Adult* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5XW20 |
| Page | https://archive.ics.uci.edu/dataset/2/adult |
| Licence | Creative Commons Attribution 4.0 International (CC BY 4.0), as stated on the page (checked 2026-12-20) |
| Downloaded | 2026-12-20, `https://archive.ics.uci.edu/static/public/2/adult.zip` |
| Raw file kept | `datasets/public/uci_adult/raw/adult.zip`, unmodified (SHA-256 `7537312d…21bb`, pinned in the script and checked by a test) |
| Transformation | `scripts/prepare_public_experiments.py` (standard library only, deterministic) |
| Data dictionary | `datasets/public/uci_adult/DATA_DICTIONARY.md` |

**Transformation**

1. `adult.data` and `adult.test` combined in file order: 48,842 records, the count the UCI page lists. The trailing `.` in the test-file labels is removed.
2. `record_id` = `ADULT-00001`… in that order. Binary outcome `over_50k` = `yes` if the income label is `>50K`.
3. Group column `age_band` (17-24, 25-34, 35-44, 45-54, 55-64, 65+). Sex, race and native country are deliberately **not** copied into the derived files.
4. The complete outcomes are hidden ground truth: `benchmarks/ground_truth/adult_complete_outcomes.csv` and `adult_truth.json`.
5. Two masks simulate an income follow-up survey:

| Mask | Mechanism | Seed | Observed n | Observed over $50K | Observed rate |
|---|---|---|---|---|---|
| outcome-dependent | MNAR: over $50K respond 0.15, others 0.35 | 48842 | 14,661 | 1,718 | 11.7% |
| random | MCAR, response probability 0.30 | 2 | 14,665 | 3,476 | 23.7% |

The true rate over all 48,842 records is 11,687/48,842 = 23.9%. The developer-authored claim in the brief is "**at most** 15% of all adults earn more than $50,000", an upper-limit (`<=`) claim. It is false on the complete data, but the outcome-dependent respondents (11.7%) appear to support it.

**Known limitations**

- A 1994 census extract, not a current population. The source's sampling weights (`fnlwgt`) are not used, so rates describe the 48,842 records, not the US population.
- High-earner non-response is simulated. It is not a statement about how any real survey behaved.

## 4. UCI Bank Marketing: controlled masking experiment (public)

| | |
|---|---|
| Source | Moro, S., Rita, P., & Cortez, P. (2014). *Bank Marketing* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5K306 |
| Page | https://archive.ics.uci.edu/dataset/222/bank+marketing |
| Licence | Creative Commons Attribution 4.0 International (CC BY 4.0), as stated on the page (checked 2026-12-20) |
| Downloaded | 2026-12-20, `https://archive.ics.uci.edu/static/public/222/bank+marketing.zip` |
| Raw file kept | `datasets/public/uci_bank_marketing/raw/bank+marketing.zip`, unmodified (SHA-256 `e0bf5f5d…beb4`, pinned and tested). The script reads `bank-full.csv` from the nested `bank.zip`. |
| Related paper | Moro, S., Cortez, P., & Rita, P. (2014). A data-driven approach to predict the success of bank telemarketing. *Decision Support Systems*. |
| Transformation | `scripts/prepare_public_experiments.py` |
| Data dictionary | `datasets/public/uci_bank_marketing/DATA_DICTIONARY.md` |

**Transformation**

1. `bank-full.csv`: all 45,211 contacts, the count the UCI page lists. `record_id` = `BANK-00001`… in file order.
2. Outcome `subscribed` = the source's `y` (term deposit subscribed). Group column `contact_quarter` from the last-contact month (the source has no year).
3. The complete outcomes are hidden ground truth: `benchmarks/ground_truth/bank_complete_outcomes.csv` and `bank_truth.json`.
4. Two masks simulate which campaign outcome records were returned:

| Mask | Mechanism | Seed | Observed n | Observed subscribed | Observed rate |
|---|---|---|---|---|---|
| outcome-dependent | MNAR (selective reporting): subscriptions reported 0.60, others 0.25 | 45211 | 13,094 | 3,167 | 24.2% |
| random | MCAR, report probability 0.30 | 222 | 13,519 | 1,583 | 11.7% |

The true rate is 5,289/45,211 = 11.7%. The developer-authored claim, "**at least** 20% of all contacted clients subscribed", is false on the complete data, but the selectively reported records (24.2%) appear to support it.

**Known limitations**

- One Portuguese bank's 2008–2010 telemarketing campaigns. A client can appear in several contacts, so rates describe contacts, not distinct clients.
- Selective reporting is simulated. It is not a statement about how the bank reported its campaigns.

## 5. P2 synthetic material (all fictional)

| Material | Where | How it is made |
|---|---|---|
| Multi-claim presets (employee satisfaction signature example, rounded percentages, jointly inconsistent claims, overlapping populations, …) | `backend/app/engines/multiclaim.py` (`PRESETS`) | Hand-written fictional reports; each is labelled synthetic in the API and the UI |
| Scenario Builder domains (university, employee, policy, customer, quality, research) | `backend/app/engines/scenario_builder.py` | Fictional default subgroups and rates; users edit them in the page |
| AI Reliability Lab scenarios | `backend/app/ai/reliability.py` | Generated from 16 templates by seed: development 1000–1999, frozen 2026, generated otherwise. Organisation names, counts and wording are drawn from fixed lists by a seeded generator |
| Frozen reliability split (48 scenarios) | `benchmarks/data/reliability_frozen.json` | Written once by `run_reliability.py freeze`; never regenerated; checked against regeneration (48 / 48 identical) |
| External evaluation template | `docs/evaluation/external_cases_template.json` | A format example only; it contains no evaluation cases |

None of these describes a real organisation, person or event. The reliability scenarios were written by the project developer and are not an independent benchmark.

## Evaluation on the additional datasets

`benchmarks/run_masking_public.py` repeats the UCI masking evaluation on both datasets: 4 mechanisms × 250 replications each, 2,000 in total. Results are in `benchmarks/results/masking_public.json` and `docs/BENCHMARK_REPORT.md`. The end-to-end demos are tested in `backend/tests/test_public_experiments.py`.

## What these experiments are not

The masked records are artificial. Neither the census, the bank, nor the schools published the claims used here, and no real survey or report is accused of anything. The experiments test one property: when part of a population is hidden by a mechanism we control, does MissingWorld's conclusion stay correct where a naive one fails?

## Redistribution

Redistributing UCI data requires attribution under CC BY 4.0, and the changes made must be indicated. Both are in `THIRD_PARTY_NOTICES.md`, in this file, and in each dataset's `DATA_DICTIONARY.md`.
