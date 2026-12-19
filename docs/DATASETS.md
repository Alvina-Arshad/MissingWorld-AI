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

## Redistribution

Redistributing UCI data requires attribution under CC BY 4.0. That attribution is in `THIRD_PARTY_NOTICES.md` and in this file. No other public dataset is included. Additional datasets (service outcomes, AI evaluation) are P1.
