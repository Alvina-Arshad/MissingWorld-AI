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
}


def uci_truth() -> Optional[dict]:
    import json

    p = ROOT / "benchmarks" / "ground_truth" / "uci_por_truth.json"
    return json.loads(p.read_text()) if p.exists() else None
