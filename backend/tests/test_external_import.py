"""Externally supplied evaluation cases: validation, reference comparison, honest labelling."""
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.ai import reliability as R
from app.main import app

client = TestClient(app)
TEMPLATE = Path(__file__).resolve().parents[2] / "docs" / "evaluation" / "external_cases_template.json"


def test_template_imports_and_is_not_called_independent():
    r = R.import_cases(json.loads(TEMPLATE.read_text()))
    assert r["independent"] is False and "not independent" in r["label"]
    assert r["cases"][0]["reference_verdict"] == "not_established" and r["cases"][0]["author_agrees_with_reference"]


def test_disagreement_is_reported_not_overwritten():
    d = {"author": "Reviewer A", "authored_independently": True, "cases": [
        {"id": "x", "document": "All 100 voted; 80 in favour.", "N": 100, "n": 100, "y": 80, "operator": ">", "threshold": 0.8,
         "expected_verdict": "established_met"}]}
    r = R.import_cases(d)
    c = r["cases"][0]
    assert r["independent"] is True and "Reviewer A" in r["label"]
    assert c["expected_verdict"] == "established_met" and c["reference_verdict"] == "established_not_met"
    assert c["author_agrees_with_reference"] is False and r["summary"]["author_agrees_with_reference"] == 0


def test_validation_errors():
    bad = [{"cases": []}, {"cases": [{"document": "x", "threshold": 2, "expected_verdict": "not_established"}]},
           {"cases": [{"document": "x", "threshold": 0.5, "expected_verdict": "maybe"}]},
           {"cases": [{"document": "x", "threshold": 0.5, "N": 10, "expected_verdict": "not_established"}]},
           {"cases": [{"document": "x", "threshold": 0.5, "N": 10, "n": 20, "y": 1, "expected_verdict": "not_established"}]},
           {"cases": [{"id": "a", "document": "x", "threshold": 0.5, "expected_verdict": "not_established"}] * 2}]
    for b in bad:
        r = client.post("/api/reliability/import", content=json.dumps(b))
        assert r.status_code == 422, (b, r.text)
    assert client.post("/api/reliability/import", content="not json").status_code == 422
    assert client.post("/api/reliability/import", content=b"x" * 1_000_001).status_code == 413


def test_counts_omitted_means_insufficient_information():
    r = client.post("/api/reliability/import", content=json.dumps({"cases": [
        {"document": "90% of respondents agreed.", "threshold": 0.6, "expected_verdict": "insufficient_information"}]})).json()
    assert r["cases"][0]["reference_verdict"] == "insufficient_information" and r["summary"]["engine_agrees_with_reference"] == 1


def test_blind_inputs_refuse_expected_answers_and_counts():
    import pytest
    with pytest.raises(ValueError, match="must not include"):
        R.blind_inputs({"cases": [{"id": "a", "document": "d", "criterion": "c", "expected_verdict": "not_established"}]})
    with pytest.raises(ValueError, match="must not include"):
        R.blind_inputs({"cases": [{"id": "a", "document": "d", "criterion": "c", "N": 5}]})
    assert R.blind_inputs({"cases": [{"id": "a", "document": "d", "criterion": "c"}]})[0]["id"] == "a"


def test_seal_detects_tampering_and_scoring_lists_every_case():
    import pytest
    inputs = [{"id": "a", "document": "All 100 voted; 80 in favour.", "criterion": "more than 80% in favour"},
              {"id": "b", "document": "90% of respondents agreed.", "criterion": "at least 60% of residents agree"}]
    # shape of a sealed run (test data, not a result): one right and one wrong answer per condition
    answers = [{"id": "a", "unassisted": {"model": "m", "verdict": "established_met"}, "assisted": {"model": "m", "verdict": "established_not_met"}},
               {"id": "b", "unassisted": {"model": "m", "verdict": "insufficient_information"}, "assisted": {"model": "m", "verdict": None, "provider_error": "rate_limited"}}]
    sealed = R.seal(answers, {"commit": "abc1234"}, inputs)
    expected = {"author": "Reviewer", "authored_independently": True, "cases": [
        {"id": "a", "document": inputs[0]["document"], "N": 100, "n": 100, "y": 80, "operator": ">", "threshold": 0.8, "expected_verdict": "established_not_met"},
        {"id": "b", "document": inputs[1]["document"], "threshold": 0.6, "expected_verdict": "insufficient_information"}]}
    rep = R.score_blind(sealed, expected)
    assert rep["conditions"]["unassisted"] == {"answered": 2, "correct": 1, "unsupported_conclusions": 1, "accuracy": 0.5,
                                               "wilson95": R.wilson(1, 2), "lost_to_provider_errors": 0}
    assert rep["conditions"]["assisted"]["answered"] == 1 and rep["conditions"]["assisted"]["lost_to_provider_errors"] == 1
    assert len(rep["rows"]) == 4
    sealed["answers"][0]["unassisted"]["verdict"] = "established_not_met"
    with pytest.raises(ValueError, match="modified after sealing"):
        R.score_blind(sealed, expected)
