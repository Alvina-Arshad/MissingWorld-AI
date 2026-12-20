"""Controlled missing-data experiments on two more public datasets (UCI Adult, UCI Bank Marketing).

Both datasets are complete: every record's outcome is known. MissingWorld hides part of the
outcomes with a reproducible mask that simulates non-response or selective reporting, keeps the
complete outcomes as HIDDEN ground truth (benchmarks/ground_truth/, never given to the analysis),
and writes a developer-authored claim brief. The organisations behind the data never published
these claims; the masked records are not evidence of any real-world reporting behaviour.

Sources (both licensed CC BY 4.0, https://creativecommons.org/licenses/by/4.0/):
  * Becker, B. & Kohavi, R. (1996). Adult [Dataset]. UCI Machine Learning Repository.
    https://doi.org/10.24432/C5XW20 — archive https://archive.ics.uci.edu/static/public/2/adult.zip
  * Moro, S., Rita, P., & Cortez, P. (2014). Bank Marketing [Dataset]. UCI Machine Learning Repository.
    https://doi.org/10.24432/C5K306 — archive https://archive.ics.uci.edu/static/public/222/bank+marketing.zip
Archives downloaded 2026-12-20; their SHA-256 is pinned below and checked before use.

Run:  python3 -I scripts/prepare_public_experiments.py
Only the Python standard library is used. Output is deterministic (fixed seeds, file order).
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import random
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUB = ROOT / "datasets" / "public"
GT = ROOT / "benchmarks" / "ground_truth"

ADULT_ZIP = PUB / "uci_adult" / "raw" / "adult.zip"
ADULT_SHA = "7537312dd56c2b98035880805ce99e68183a30ee468aa5329d6df0fbb3cc21bb"
BANK_ZIP = PUB / "uci_bank_marketing" / "raw" / "bank+marketing.zip"
BANK_SHA = "e0bf5f5de5b846e2f18e9d90606637267d46dfa260e0f17bb12e605db5efbeb4"

ADULT_COLS = ["age", "workclass", "fnlwgt", "education", "education_num", "marital_status", "occupation",
              "relationship", "race", "sex", "capital_gain", "capital_loss", "hours_per_week", "native_country", "income"]

# Masking mechanisms: probability that a record's outcome is observed.
ADULT_MASKS = {"mnar": {"seed": 48842, "p_positive": 0.15, "p_negative": 0.35,
                        "description": "outcome-dependent: people earning over $50K respond with probability 0.15, others 0.35"},
               "random": {"seed": 2, "p_positive": 0.30, "p_negative": 0.30,
                          "description": "random (MCAR): every person responds with probability 0.30"}}
BANK_MASKS = {"mnar": {"seed": 45211, "p_positive": 0.60, "p_negative": 0.25,
                       "description": "outcome-dependent (selective reporting): contacts that led to a subscription are reported "
                                      "with probability 0.60, others 0.25"},
              "random": {"seed": 222, "p_positive": 0.30, "p_negative": 0.30,
                         "description": "random (MCAR): every contact is reported with probability 0.30"}}

ADULT_THRESHOLD = {"operator": "<=", "value": 0.15}
BANK_THRESHOLD = {"operator": ">=", "value": 0.20}


def _checked_zip(path: Path, sha: str) -> zipfile.ZipFile:
    data = path.read_bytes()
    got = hashlib.sha256(data).hexdigest()
    if got != sha:
        raise SystemExit(f"{path.name}: SHA-256 {got} does not match the pinned {sha}. Re-download the official archive.")
    return zipfile.ZipFile(io.BytesIO(data))


def age_band(age: int) -> str:
    for lo, hi in ((17, 24), (25, 34), (35, 44), (45, 54), (55, 64)):
        if lo <= age <= hi:
            return f"{lo}-{hi}"
    return "65+" if age >= 65 else "under 17"


QUARTER = {m: q for q, months in {"Q1 (Jan-Mar)": ("jan", "feb", "mar"), "Q2 (Apr-Jun)": ("apr", "may", "jun"),
                                  "Q3 (Jul-Sep)": ("jul", "aug", "sep"), "Q4 (Oct-Dec)": ("oct", "nov", "dec")}.items()
           for m in months}


def load_adult() -> list[dict]:
    z = _checked_zip(ADULT_ZIP, ADULT_SHA)
    rows = []
    for member in ("adult.data", "adult.test"):
        for line in z.read(member).decode("utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("|"):
                continue  # blank lines and the "|1x3 Cross validator" header of adult.test
            vals = [v.strip() for v in line.split(",")]
            if len(vals) != len(ADULT_COLS):
                raise SystemExit(f"Unexpected row in {member}: {line[:80]}")
            r = dict(zip(ADULT_COLS, vals))
            r["income"] = r["income"].rstrip(".")          # adult.test labels end with "."
            if r["income"] not in ("<=50K", ">50K"):
                raise SystemExit(f"Unexpected income label {r['income']!r}")
            r["source_file"] = member
            rows.append(r)
    for i, r in enumerate(rows):
        r["record_id"] = f"ADULT-{i + 1:05d}"
        r["age_band"] = age_band(int(r["age"]))
        r["over_50k"] = "yes" if r["income"] == ">50K" else "no"
        r["positive"] = r["over_50k"] == "yes"
    return rows


def load_bank() -> list[dict]:
    outer = _checked_zip(BANK_ZIP, BANK_SHA)
    inner = zipfile.ZipFile(io.BytesIO(outer.read("bank.zip")))
    text = inner.read("bank-full.csv").decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(text), delimiter=";"))
    for i, r in enumerate(rows):
        if r["y"] not in ("yes", "no"):
            raise SystemExit(f"Unexpected outcome {r['y']!r}")
        r["record_id"] = f"BANK-{i + 1:05d}"
        r["contact_quarter"] = QUARTER[r["month"]]
        r["subscribed"] = r["y"]
        r["positive"] = r["y"] == "yes"
    return rows


def mask(rows: list[dict], spec: dict) -> list[dict]:
    rng = random.Random(spec["seed"])
    return [r for r in rows if rng.random() < (spec["p_positive"] if r["positive"] else spec["p_negative"])]


def write(path: Path, rows: list[dict], cols: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def summarise(rows, masks, group_col, outcome_col):
    N, pos = len(rows), sum(r["positive"] for r in rows)
    groups = {}
    for r in rows:
        g = groups.setdefault(r[group_col], {"N": 0, "positive": 0})
        g["N"] += 1
        g["positive"] += r["positive"]
    out = {"N": N, "true_positive": pos, "true_rate": pos / N, "groups": dict(sorted(groups.items())), "masks": {}}
    for name, (spec, obs) in masks.items():
        y = sum(r["positive"] for r in obs)
        per = {}
        for r in obs:
            g = per.setdefault(r[group_col], {"observed_n": 0, "observed_positive": 0})
            g["observed_n"] += 1
            g["observed_positive"] += r["positive"]
        out["masks"][name] = {"observed_n": len(obs), "observed_positive": y, "observed_rate": y / len(obs),
                              "seed": spec["seed"], "p_positive": spec["p_positive"], "p_negative": spec["p_negative"],
                              "mechanism": spec["description"], "groups": dict(sorted(per.items()))}
    return out


def adult() -> dict:
    rows = load_adult()
    out = PUB / "uci_adult" / "derived"
    masks = {k: (spec, mask(rows, spec)) for k, spec in ADULT_MASKS.items()}
    write(out / "adult_reference.csv", rows, ["record_id", "age_band", "education", "hours_per_week"])
    for k, (_, obs) in masks.items():
        write(out / f"adult_observed_{k}.csv", obs, ["record_id", "age_band", "over_50k"])
    write(GT / "adult_complete_outcomes.csv", rows, ["record_id", "age_band", "over_50k"])
    t = summarise(rows, masks, "age_band", "over_50k")
    t.update({"dataset": "UCI Adult (adult.data + adult.test), CC BY 4.0", "doi": "10.24432/C5XW20",
              "outcome_definition": "over_50k = yes when the income label is >50K", "group_column": "age_band",
              "threshold": ADULT_THRESHOLD, "true_decision": t["true_rate"] <= ADULT_THRESHOLD["value"],
              "archive_sha256": ADULT_SHA})
    for k, suffix in (("mnar", ""), ("random", "_random")):
        m = t["masks"][k]
        (out / f"adult_experiment_brief{suffix}.txt").write_text(
            "CONTROLLED EXPERIMENT BRIEF — UCI Adult (1994 US Census extract)\n"
            "[Developer-authored claim for a controlled missing-data experiment. The census and the dataset's creators did not publish this claim.]\n\n"
            f"An income follow-up survey reached {m['observed_n']:,} of the 48,842 adults in the census extract.\n"
            f"Of those who responded, {m['observed_rate'] * 100:.1f}% reported an annual income above $50,000.\n\n"
            "The report concludes that at most 15% of all adults in the extract earn more than $50,000 a year.\n")
    (out.parent / "DATA_DICTIONARY.md").write_text(ADULT_DICT)
    return t


def bank() -> dict:
    rows = load_bank()
    out = PUB / "uci_bank_marketing" / "derived"
    masks = {k: (spec, mask(rows, spec)) for k, spec in BANK_MASKS.items()}
    write(out / "bank_reference.csv", rows, ["record_id", "contact_quarter", "job", "contact"])
    for k, (_, obs) in masks.items():
        write(out / f"bank_observed_{k}.csv", obs, ["record_id", "contact_quarter", "subscribed"])
    write(GT / "bank_complete_outcomes.csv", rows, ["record_id", "contact_quarter", "subscribed"])
    t = summarise(rows, masks, "contact_quarter", "subscribed")
    t.update({"dataset": "UCI Bank Marketing (bank-full.csv), CC BY 4.0", "doi": "10.24432/C5K306",
              "outcome_definition": "subscribed = yes when the client subscribed a term deposit (y = yes)",
              "group_column": "contact_quarter", "threshold": BANK_THRESHOLD,
              "true_decision": t["true_rate"] >= BANK_THRESHOLD["value"], "archive_sha256": BANK_SHA})
    for k, suffix in (("mnar", ""), ("random", "_random")):
        m = t["masks"][k]
        (out / f"bank_experiment_brief{suffix}.txt").write_text(
            "CONTROLLED EXPERIMENT BRIEF — UCI Bank Marketing (Portuguese bank telemarketing, 2008-2010)\n"
            "[Developer-authored claim for a controlled missing-data experiment. The bank and the dataset's creators did not publish this claim.]\n\n"
            f"Campaign outcome records were returned for {m['observed_n']:,} of the 45,211 client contacts.\n"
            f"Among the returned records, {m['observed_rate'] * 100:.1f}% of clients subscribed to a term deposit.\n\n"
            "The campaign team concludes that at least 20% of all contacted clients subscribed.\n")
    (out.parent / "DATA_DICTIONARY.md").write_text(BANK_DICT)
    return t


ADULT_DICT = """# UCI Adult — data dictionary (MissingWorld controlled experiment)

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
"""

BANK_DICT = """# UCI Bank Marketing — data dictionary (MissingWorld controlled experiment)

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
"""


def main():
    GT.mkdir(parents=True, exist_ok=True)
    truths = {"adult": adult(), "bank": bank()}
    for name, t in truths.items():
        (GT / f"{name}_truth.json").write_text(json.dumps(t, indent=2) + "\n")
        print(name, json.dumps({k: t[k] for k in ("N", "true_positive", "true_rate", "true_decision")}),
              {k: (v["observed_n"], v["observed_positive"], round(v["observed_rate"], 4)) for k, v in t["masks"].items()})


if __name__ == "__main__":
    main()
