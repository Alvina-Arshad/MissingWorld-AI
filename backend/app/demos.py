"""Built-in demonstration investigations (read-only, shared by all sessions).

The reference claim specifications below are DEVELOPER-AUTHORED fixtures
(provenance ``reference_fixture``). They are never presented as AI output; the
UI labels them as saved reference extractions so the demo works without an API key.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from .data.ingest import build_dataset, build_document, load_document, load_table
from .data.store import STORE, StoredDataset
from .models import (
    Assumption, Claim, ClaimScope, ClaimType, ComparisonOp, DataMapping, DatasetRole, DecisionThreshold, EvidenceReference,
    OutcomeDefinition, Provenance,
)

ROOT = Path(os.environ.get("MW_DATA_ROOT", Path(__file__).resolve().parents[2]))
SYN = ROOT / "datasets" / "synthetic"
UCI = ROOT / "datasets" / "public" / "uci_student_performance" / "derived"
UCI_SRC = "https://archive.ics.uci.edu/dataset/320/student-performance"
ADULT = ROOT / "datasets" / "public" / "uci_adult" / "derived"
ADULT_SRC = "https://archive.ics.uci.edu/dataset/2/adult"
BANK = ROOT / "datasets" / "public" / "uci_bank_marketing" / "derived"
BANK_SRC = "https://archive.ics.uci.edu/dataset/222/bank+marketing"
GT = ROOT / "benchmarks" / "ground_truth"


def _ds(id_, label, role, path: Path, synthetic, source=None, lic=None):
    data = path.read_bytes()
    t = load_table(path.name, data)
    meta = build_dataset(id=id_, label=label, role=role, filename=path.name, data=data, table=t, synthetic=synthetic,
                         source_url=source, license=lic, builtin=True)
    STORE.builtin_datasets[id_] = StoredDataset(meta, t.df)


def _doc(id_, label, path: Path, synthetic=True):
    data = path.read_bytes()
    text, w = load_document(path.name, data)
    STORE.builtin_documents[id_] = build_document(id=id_, label=label, filename=path.name, data=data, text=text,
                                                  warnings=w, synthetic=synthetic, builtin=True)


def ground(doc_id: str, quote: str) -> EvidenceReference:
    doc = STORE.builtin_documents.get(doc_id)
    i = -1 if doc is None else doc.text.find(quote)
    return EvidenceReference(document_id=doc_id, quote=quote, char_start=None if i < 0 else i,
                             char_end=None if i < 0 else i + len(quote), grounded=i >= 0)


def load_builtins() -> None:
    if STORE.builtin_datasets:
        return
    _ds("demo-aldermoor-survey", "Aldermoor survey responses", DatasetRole.observed, SYN / "aldermoor_survey_responses.csv", True)
    _ds("demo-aldermoor-population", "Aldermoor enrolled students", DatasetRole.reference, SYN / "aldermoor_reference_population.csv", True)
    _doc("doc-aldermoor-report", "Aldermoor 2026 Student Experience Report", SYN / "aldermoor_student_experience_report.txt")
    _doc("doc-aldermoor-dictionary", "Aldermoor data dictionary", SYN / "aldermoor_data_dictionary.md")
    _doc("doc-adversarial", "Service review (prompt-injection test)", SYN / "adversarial_report.txt")
    lic = "CC BY 4.0 — Cortez, P. (2008). Student Performance. UCI ML Repository. doi:10.24432/C5TG7T"
    _ds("uci-por-reference", "UCI Portuguese course — enrolled students", DatasetRole.reference, UCI / "uci_por_reference.csv", False, UCI_SRC, lic)
    _ds("uci-por-observed-mnar", "UCI masked responses (outcome-dependent)", DatasetRole.observed, UCI / "uci_por_observed_mnar.csv", False, UCI_SRC, lic + " · masked by MissingWorld (seed 649)")
    _ds("uci-por-observed-random", "UCI masked responses (random)", DatasetRole.observed, UCI / "uci_por_observed_random.csv", False, UCI_SRC, lic + " · masked by MissingWorld (seed 320)")
    _doc("doc-uci-brief", "UCI controlled-experiment brief", UCI / "uci_por_experiment_brief.txt", synthetic=True)
    # Two more controlled experiments on complete public data (scripts/prepare_public_experiments.py)
    lic = "CC BY 4.0 — Becker, B. & Kohavi, R. (1996). Adult. UCI ML Repository. doi:10.24432/C5XW20"
    _ds("adult-reference", "UCI Adult — all 48,842 records", DatasetRole.reference, ADULT / "adult_reference.csv", False, ADULT_SRC, lic)
    _ds("adult-observed-mnar", "UCI Adult masked responses (outcome-dependent)", DatasetRole.observed, ADULT / "adult_observed_mnar.csv", False,
        ADULT_SRC, lic + " · masked by MissingWorld (seed 48842)")
    _ds("adult-observed-random", "UCI Adult masked responses (random)", DatasetRole.observed, ADULT / "adult_observed_random.csv", False,
        ADULT_SRC, lic + " · masked by MissingWorld (seed 2)")
    _doc("doc-adult-brief", "UCI Adult controlled-experiment brief", ADULT / "adult_experiment_brief.txt", synthetic=True)
    _doc("doc-adult-brief-random", "UCI Adult controlled-experiment brief (random mask)", ADULT / "adult_experiment_brief_random.txt", synthetic=True)
    lic = "CC BY 4.0 — Moro, S., Rita, P., & Cortez, P. (2014). Bank Marketing. UCI ML Repository. doi:10.24432/C5K306"
    _ds("bank-reference", "UCI Bank Marketing — all 45,211 contacts", DatasetRole.reference, BANK / "bank_reference.csv", False, BANK_SRC, lic)
    _ds("bank-observed-mnar", "UCI Bank returned records (outcome-dependent)", DatasetRole.observed, BANK / "bank_observed_mnar.csv", False,
        BANK_SRC, lic + " · masked by MissingWorld (seed 45211)")
    _ds("bank-observed-random", "UCI Bank returned records (random)", DatasetRole.observed, BANK / "bank_observed_random.csv", False,
        BANK_SRC, lic + " · masked by MissingWorld (seed 222)")
    _doc("doc-bank-brief", "UCI Bank Marketing controlled-experiment brief", BANK / "bank_experiment_brief.txt", synthetic=True)
    _doc("doc-bank-brief-random", "UCI Bank Marketing controlled-experiment brief (random mask)", BANK / "bank_experiment_brief_random.txt", synthetic=True)
    from .investigation import presets as inv_presets
    inv_presets.load()


def aldermoor_claim() -> Claim:
    d = "doc-aldermoor-report"
    return Claim(
        id="claim-aldermoor-1",
        text="98% of respondents reported being satisfied … the overwhelming majority of Aldermoor students are satisfied, comfortably exceeding the Board's target of at least 80% student satisfaction.",
        claim_type=ClaimType.threshold_comparison, scope=ClaimScope.reference_population,
        target_population="All 1,000 enrolled Aldermoor students", outcome_label="satisfied",
        outcome=OutcomeDefinition(column="satisfied", positive_values=["Yes"], negative_values=["No"]),
        reported_value=0.98, reported_decimals=0, numerator_text="respondents reporting satisfaction",
        denominator_text="200 students who completed the survey", time_period="2–27 March 2026",
        group_column="faculty",
        threshold=DecisionThreshold(value=0.8, operator=ComparisonOp.ge, label="Board target",
                                    evidence=ground(d, "the Board's target of at least 80% student satisfaction")),
        generalizes_to_population=True,
        uncertainty_flags=["Respondent statistic generalised to all enrolled students",
                           "Voluntary survey; non-respondents were not followed up"],
        evidence=ground(d, "98% of respondents reported being satisfied with their overall university experience."),
        assumptions=[
            Assumption(id="a1", text="Survey respondents are representative of all enrolled students.", kind="scope", provenance=Provenance.reference_fixture),
            Assumption(id="a2", text="Participation was voluntary and non-respondents were not followed up.", kind="explicit_in_source",
                       provenance=Provenance.reference_fixture, evidence=ground(d, "Students who did not respond were not contacted again.")),
        ],
        field_evidence={
            "reported_value": ground(d, "98% of respondents"),
            "target_population": ground(d, "the overwhelming majority of Aldermoor students are satisfied"),
            "denominator_text": ground(d, "A total of 200 students completed the survey."),
            "time_period": ground(d, "2 March to 27 March 2026"),
            "reference_population": ground(d, "open to all 1,000 enrolled students"),
        },
        provenance=Provenance.reference_fixture, status="proposed",
    )


def uci_claim() -> Claim:
    d = "doc-uci-brief"
    return Claim(
        id="claim-uci-1",
        text="At least 85% of all enrolled students passed the course this year.",
        claim_type=ClaimType.threshold_comparison, scope=ClaimScope.reference_population,
        target_population="All 649 students enrolled in the Portuguese course", outcome_label="passed",
        outcome=OutcomeDefinition(column="passed", positive_values=["pass"], negative_values=["fail"]),
        reported_value=0.941, reported_decimals=1, numerator_text="respondents who passed",
        denominator_text="253 survey respondents", group_column="school",
        threshold=DecisionThreshold(value=0.85, operator=ComparisonOp.ge, label="Coordinator conclusion",
                                    evidence=ground(d, "at least 85% of all enrolled students passed")),
        generalizes_to_population=True,
        uncertainty_flags=["Respondent pass rate generalised to all enrolled students"],
        evidence=ground(d, "at least 85% of all enrolled students passed the course this year."),
        provenance=Provenance.reference_fixture, status="proposed",
    )


def _truth(name: str) -> dict:
    import json

    return json.loads((GT / f"{name}_truth.json").read_text())


def adult_claim(mask: str = "mnar") -> Claim:
    d = "doc-adult-brief" if mask == "mnar" else "doc-adult-brief-random"
    m = _truth("adult")["masks"][mask]
    return Claim(
        id=f"claim-adult-{mask}",
        text="At most 15% of all adults in the extract earn more than $50,000 a year.",
        claim_type=ClaimType.threshold_comparison, scope=ClaimScope.reference_population,
        target_population="All 48,842 adults in the census extract", outcome_label="income over $50K",
        outcome=OutcomeDefinition(column="over_50k", positive_values=["yes"], negative_values=["no"]),
        reported_value=round(m["observed_rate"], 3), reported_decimals=1, numerator_text="respondents reporting an income above $50,000",
        denominator_text=f"{m['observed_n']:,} survey respondents", group_column="age_band",
        threshold=DecisionThreshold(value=0.15, operator=ComparisonOp.le, label="Report conclusion",
                                    evidence=ground(d, "at most 15% of all adults in the extract earn more than $50,000")),
        generalizes_to_population=True,
        uncertainty_flags=["Respondent income share generalised to all adults in the extract"],
        evidence=ground(d, "at most 15% of all adults in the extract earn more than $50,000 a year."),
        provenance=Provenance.reference_fixture, status="proposed",
    )


def bank_claim(mask: str = "mnar") -> Claim:
    d = "doc-bank-brief" if mask == "mnar" else "doc-bank-brief-random"
    m = _truth("bank")["masks"][mask]
    return Claim(
        id=f"claim-bank-{mask}",
        text="At least 20% of all contacted clients subscribed.",
        claim_type=ClaimType.threshold_comparison, scope=ClaimScope.reference_population,
        target_population="All 45,211 client contacts in the campaigns", outcome_label="subscribed",
        outcome=OutcomeDefinition(column="subscribed", positive_values=["yes"], negative_values=["no"]),
        reported_value=round(m["observed_rate"], 3), reported_decimals=1, numerator_text="returned records with a subscription",
        denominator_text=f"{m['observed_n']:,} returned campaign records", group_column="contact_quarter",
        threshold=DecisionThreshold(value=0.20, operator=ComparisonOp.ge, label="Campaign team conclusion",
                                    evidence=ground(d, "at least 20% of all contacted clients subscribed")),
        generalizes_to_population=True,
        uncertainty_flags=["Subscription rate of returned records generalised to all contacts"],
        evidence=ground(d, "at least 20% of all contacted clients subscribed."),
        provenance=Provenance.reference_fixture, status="proposed",
    )


DEMOS = {
    "aldermoor": {
        "id": "aldermoor", "title": "Aldermoor University satisfaction (synthetic)", "synthetic": True,
        "summary": "A fictional university reports 98% satisfaction from 200 of 1,000 students and concludes it exceeds an 80% target.",
        "document_id": "doc-aldermoor-report", "dictionary_id": "doc-aldermoor-dictionary",
        "claim": aldermoor_claim,
        "mapping": DataMapping(observed_dataset_id="demo-aldermoor-survey", observed_key="student_id",
                               reference_dataset_id="demo-aldermoor-population", reference_key="student_id"),
        "ground_truth": None,
    },
    "uci-mnar": {
        "id": "uci-mnar", "title": "UCI Student Performance — controlled masking (outcome-dependent)", "synthetic": False,
        "summary": "Real public data (CC BY 4.0) with reproducible outcome-dependent masking; hidden ground truth available for comparison.",
        "document_id": "doc-uci-brief", "dictionary_id": None, "claim": uci_claim,
        "mapping": DataMapping(observed_dataset_id="uci-por-observed-mnar", observed_key="student_id",
                               reference_dataset_id="uci-por-reference", reference_key="student_id"),
        "ground_truth": "mnar",
    },
    "uci-random": {
        "id": "uci-random", "title": "UCI Student Performance — controlled masking (random)", "synthetic": False,
        "summary": "Same population with random (MCAR) masking for comparison.",
        "document_id": "doc-uci-brief", "dictionary_id": None,
        "claim": lambda: uci_claim().model_copy(update={"reported_value": 0.816, "denominator_text": "261 survey respondents"}),
        "mapping": DataMapping(observed_dataset_id="uci-por-observed-random", observed_key="student_id",
                               reference_dataset_id="uci-por-reference", reference_key="student_id"),
        "ground_truth": "random",
    },
    "adult-mnar": {
        "id": "adult-mnar", "title": "UCI Adult income — controlled masking (outcome-dependent)", "synthetic": False,
        "summary": "48,842 census records (CC BY 4.0); high earners respond less often. Hidden ground truth available for comparison.",
        "document_id": "doc-adult-brief", "dictionary_id": None, "claim": lambda: adult_claim("mnar"),
        "mapping": DataMapping(observed_dataset_id="adult-observed-mnar", observed_key="record_id",
                               reference_dataset_id="adult-reference", reference_key="record_id"),
        "ground_truth": "mnar", "truth": "adult",
    },
    "adult-random": {
        "id": "adult-random", "title": "UCI Adult income — controlled masking (random)", "synthetic": False,
        "summary": "Same 48,842 records with random (MCAR) masking for comparison.",
        "document_id": "doc-adult-brief-random", "dictionary_id": None, "claim": lambda: adult_claim("random"),
        "mapping": DataMapping(observed_dataset_id="adult-observed-random", observed_key="record_id",
                               reference_dataset_id="adult-reference", reference_key="record_id"),
        "ground_truth": "random", "truth": "adult",
    },
    "bank-mnar": {
        "id": "bank-mnar", "title": "UCI Bank Marketing — controlled masking (selective reporting)", "synthetic": False,
        "summary": "45,211 telemarketing contacts (CC BY 4.0); successful contacts are reported more often. Hidden ground truth available.",
        "document_id": "doc-bank-brief", "dictionary_id": None, "claim": lambda: bank_claim("mnar"),
        "mapping": DataMapping(observed_dataset_id="bank-observed-mnar", observed_key="record_id",
                               reference_dataset_id="bank-reference", reference_key="record_id"),
        "ground_truth": "mnar", "truth": "bank",
    },
    "bank-random": {
        "id": "bank-random", "title": "UCI Bank Marketing — controlled masking (random)", "synthetic": False,
        "summary": "Same 45,211 contacts with random (MCAR) masking for comparison.",
        "document_id": "doc-bank-brief-random", "dictionary_id": None, "claim": lambda: bank_claim("random"),
        "mapping": DataMapping(observed_dataset_id="bank-observed-random", observed_key="record_id",
                               reference_dataset_id="bank-reference", reference_key="record_id"),
        "ground_truth": "random", "truth": "bank",
    },
}


def demo_truth(demo_id: str) -> Optional[dict]:
    """Hidden evaluation ground truth for a controlled-masking demo, in one shape for every dataset."""
    d = DEMOS.get(demo_id)
    if not d or not d["ground_truth"]:
        return None
    if d.get("truth") is None:
        t = uci_truth()
        if t is None:
            return None
        return {"N": t["N"], "true_positive": t["true_pass"], "true_rate": t["true_rate"], "mask": d["ground_truth"],
                "mask_details": t["masks"][d["ground_truth"]], "outcome_definition": t["outcome_definition"], "seeds": t["seeds"]}
    p = GT / f"{d['truth']}_truth.json"
    if not p.exists():
        return None
    t = _truth(d["truth"])
    m = t["masks"][d["ground_truth"]]
    return {"N": t["N"], "true_positive": t["true_positive"], "true_rate": t["true_rate"], "mask": d["ground_truth"],
            "mask_details": {k: m[k] for k in ("observed_n", "observed_positive", "observed_rate", "p_positive", "p_negative")},
            "mechanism": m["mechanism"], "outcome_definition": t["outcome_definition"],
            "seeds": {k: v["seed"] for k, v in t["masks"].items()}}


def uci_truth() -> Optional[dict]:
    import json

    p = ROOT / "benchmarks" / "ground_truth" / "uci_por_truth.json"
    return json.loads(p.read_text()) if p.exists() else None
