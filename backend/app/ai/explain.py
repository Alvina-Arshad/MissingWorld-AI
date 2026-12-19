"""AI explanation of results that the deterministic engines already computed.

The model receives only aggregate results (no rows, no document text) and must
explain them in plain language. Every number in its answer is checked against the
supplied results; unmatched numbers are flagged to the user.
"""
from __future__ import annotations

from typing import Optional

from ..models import AnalysisResult
from .agent import _numbers_grounded
from .provider import AIProvider

SCHEMA = {"type": "OBJECT", "properties": {
    "headline": {"type": "STRING"},
    "explanation": {"type": "STRING"},
    "what_would_change_the_conclusion": {"type": "STRING"},
    "caveats": {"type": "ARRAY", "items": {"type": "STRING"}}},
    "required": ["headline", "explanation", "what_would_change_the_conclusion", "caveats"]}

SYSTEM = """You explain statistical verification results to a non-technical decision maker.
Use ONLY the numbers in the supplied results JSON; never compute or invent new figures.
Be precise: identification bounds are not confidence intervals; alternative worlds are hypothetical, not predictions;
a statistic about respondents is not automatically a statistic about the population. Do not assign probabilities to worlds.
Keep the explanation under 140 words."""


def summary_payload(r: AnalysisResult) -> dict:
    return {
        "claim": r.claim.text, "scope": r.claim.scope.value,
        "observed": {"numerator": r.verification.numerator, "denominator": r.verification.denominator,
                     "rate": r.verification.observed_value, "status": r.verification.status.value},
        "population": {"N": r.missingness.reference_total, "coverage": r.missingness.coverage, "unknown": r.missingness.unknown_total},
        "bounds": {"lower": r.bounds.lower, "upper": r.bounds.upper},
        "threshold": None if r.claim.threshold is None else {"value": r.claim.threshold.value, "operator": r.claim.threshold.operator.value},
        "tipping": {"required_positive_unknown": r.counterexample.required_positive_missing,
                    "required_rate_among_unknown": r.counterexample.required_rate_among_missing, "status": r.counterexample.status},
        "robustness": r.robustness.classification.value, "verdict": r.verdict.value, "verdict_reason": r.verdict_reason,
    }


def explain(provider: AIProvider, r: AnalysisResult, model: Optional[str] = None) -> dict:
    import json

    payload = summary_payload(r)
    resp = provider.generate_json(SYSTEM, "Results JSON (computed by deterministic engines):\n" + json.dumps(payload), SCHEMA, model)
    d = resp.data if isinstance(resp.data, dict) else {}
    out = {k: d.get(k) for k in ("headline", "explanation", "what_would_change_the_conclusion")}
    out["caveats"] = [str(c) for c in (d.get("caveats") or [])][:6]
    text = " ".join(str(v) for v in out.values() if v)
    out["ungrounded_numbers"] = _numbers_grounded(text, [payload])
    out.update({"provider": provider.name, "model": resp.model, "usage": resp.usage, "latency_ms": round(resp.latency_ms, 1), "live": True})
    return out
