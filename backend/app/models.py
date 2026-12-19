"""Strongly typed data contracts shared by the API, engines, AI layer and reports.

Every numeric result produced by MissingWorld is computed by the deterministic
engines in ``app.engines``. AI output is only ever used to *propose* a
``ClaimSpec``; it is validated against these models and must be confirmed by a
user before verification.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

ENGINE_VERSION = "1.0.0"


# ---------------------------------------------------------------------------
# Provenance & evidence
# ---------------------------------------------------------------------------
class Provenance(str, Enum):
    ai_extracted = "ai_extracted"
    user_confirmed = "user_confirmed"
    manual = "manual"
    reference_fixture = "reference_fixture"  # developer-authored demo extraction, never AI
    deterministic = "deterministic"
    hypothetical = "hypothetical"


class EvidenceReference(BaseModel):
    document_id: Optional[str] = None
    quote: Optional[str] = Field(None, description="Exact source text supporting the field")
    char_start: Optional[int] = None
    char_end: Optional[int] = None
    inferred: bool = Field(False, description="True when the value is inferred rather than quoted")
    grounded: Optional[bool] = Field(None, description="Set by the server: quote found verbatim in source")


class Assumption(BaseModel):
    id: str
    text: str
    kind: Literal["explicit_in_source", "analytical", "missingness", "scope"] = "analytical"
    status: Literal["proposed", "confirmed", "rejected"] = "proposed"
    provenance: Provenance = Provenance.manual
    evidence: Optional[EvidenceReference] = None


# ---------------------------------------------------------------------------
# Datasets
# ---------------------------------------------------------------------------
class DatasetRole(str, Enum):
    observed = "observed"
    reference = "reference"
    dictionary = "dictionary"
    other = "other"


class DatasetColumn(BaseModel):
    name: str
    dtype: Literal["integer", "number", "boolean", "string", "date", "empty"]
    non_null: int
    missing: int
    unique: int
    invalid_numeric: int = 0
    sample_values: list[str] = []
    top_values: list[tuple[str, int]] = []
    numeric_min: Optional[float] = None
    numeric_max: Optional[float] = None


class Transformation(BaseModel):
    step: str
    detail: str
    rows_affected: int = 0


class Dataset(BaseModel):
    id: str
    label: str
    role: DatasetRole
    filename: str
    file_type: str
    sha256: str
    size_bytes: int
    row_count: int
    columns: list[DatasetColumn]
    warnings: list[str] = []
    transformations: list[Transformation] = []
    synthetic: bool = False
    source_url: Optional[str] = None
    license: Optional[str] = None
    builtin: bool = False


class Document(BaseModel):
    id: str
    label: str
    filename: str
    file_type: str
    sha256: str
    text: str
    char_count: int
    warnings: list[str] = []
    injection_flags: list[str] = []
    synthetic: bool = False
    builtin: bool = False


# ---------------------------------------------------------------------------
# Claims (restricted, typed DSL compiled into safe calculations)
# ---------------------------------------------------------------------------
class ClaimType(str, Enum):
    proportion = "proportion"
    count = "count"
    threshold_comparison = "threshold_comparison"
    group_comparison = "group_comparison"
    mean = "mean"
    unsupported = "unsupported"


class ClaimScope(str, Enum):
    respondents = "respondents"
    observed_dataset = "observed_dataset"
    reference_population = "reference_population"
    subgroup = "subgroup"
    causal = "causal"


class FilterOp(str, Enum):
    eq = "eq"
    neq = "neq"
    in_ = "in"
    gte = "gte"
    lte = "lte"


class Filter(BaseModel):
    column: str
    op: FilterOp
    value: Any


class OutcomeDefinition(BaseModel):
    column: Optional[str] = None
    positive_values: list[str] = []
    negative_values: list[str] = Field(
        default_factory=list,
        description="Values counted as negative. Empty => every non-missing, non-positive value is negative.",
    )
    # continuous outcomes
    lower_limit: Optional[float] = None
    upper_limit: Optional[float] = None


class ComparisonOp(str, Enum):
    ge = ">="
    gt = ">"
    le = "<="
    lt = "<"


class DecisionThreshold(BaseModel):
    value: float = Field(..., description="Threshold as a proportion in [0,1] (or raw mean for mean claims)")
    operator: ComparisonOp = ComparisonOp.ge
    label: str = "Decision threshold"
    evidence: Optional[EvidenceReference] = None


class Claim(BaseModel):
    id: str
    text: str
    claim_type: ClaimType
    scope: ClaimScope
    target_population: Optional[str] = None
    outcome_label: Optional[str] = None
    outcome: OutcomeDefinition = OutcomeDefinition()
    reported_value: Optional[float] = Field(None, description="Proportion in [0,1], count, or mean")
    reported_decimals: int = Field(0, ge=0, le=6, description="Decimal places of the reported percentage")
    numerator_text: Optional[str] = None
    denominator_text: Optional[str] = None
    time_period: Optional[str] = None
    filters: list[Filter] = []
    group_column: Optional[str] = None
    comparison_groups: list[str] = []
    threshold: Optional[DecisionThreshold] = None
    generalizes_to_population: bool = False
    causal_language: bool = False
    uncertainty_flags: list[str] = []
    unsupported_reason: Optional[str] = None
    assumptions: list[Assumption] = []
    evidence: Optional[EvidenceReference] = None
    field_evidence: dict[str, EvidenceReference] = {}
    provenance: Provenance = Provenance.manual
    status: Literal["proposed", "confirmed", "rejected"] = "proposed"

    @field_validator("reported_value")
    @classmethod
    def finite(cls, v):
        if v is not None and (v != v or v in (float("inf"), float("-inf"))):
            raise ValueError("reported_value must be finite")
        return v


class DataMapping(BaseModel):
    observed_dataset_id: Optional[str] = None
    observed_key: Optional[str] = None
    reference_dataset_id: Optional[str] = None
    reference_key: Optional[str] = None
    manual_population_total: Optional[int] = Field(None, ge=0)
    manual_group_totals: dict[str, int] = {}
    apply_filters_to_reference: bool = True

    @model_validator(mode="after")
    def check_totals(self):
        for g, v in self.manual_group_totals.items():
            if v < 0:
                raise ValueError(f"group total for {g} must be non-negative")
        return self


class GroupBound(BaseModel):
    group: str
    min_rate: float = Field(0.0, ge=0, le=1)
    max_rate: float = Field(1.0, ge=0, le=1)
    confirmed: bool = False

    @model_validator(mode="after")
    def ordered(self):
        if self.min_rate > self.max_rate:
            raise ValueError(f"min_rate exceeds max_rate for group {self.group}")
        return self


class AnalysisAssumptions(BaseModel):
    missing_rate_min: float = Field(0.0, ge=0, le=1, description="Lower bound on positive rate among unknown outcomes")
    missing_rate_max: float = Field(1.0, ge=0, le=1)
    assumed_missing_rate: Optional[float] = Field(None, ge=0, le=1, description="Point assumption for the Tipping Lab")
    group_bounds: list[GroupBound] = []
    treat_invalid_as_unknown: bool = True
    rounding_mode: Literal["half_up", "exact"] = "half_up"

    @model_validator(mode="after")
    def ordered(self):
        if self.missing_rate_min > self.missing_rate_max:
            raise ValueError("missing_rate_min exceeds missing_rate_max")
        return self


class AnalysisRequest(BaseModel):
    claim: Claim
    mapping: DataMapping
    assumptions: AnalysisAssumptions = AnalysisAssumptions()
    world_group: Optional[str] = Field(None, description="Restrict population mosaic to a subgroup")


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------
class VerificationStatus(str, Enum):
    observed_verified = "observed_statistic_verified"
    observed_inconsistent = "observed_statistic_inconsistent"
    observed_not_reported = "observed_statistic_not_reported"
    not_computable = "not_computable"


class PopulationStatus(str, Enum):
    established = "population_claim_established"
    not_established = "population_claim_not_established"
    contradicted = "population_claim_contradicted"
    insufficient = "insufficient_evidence"
    not_applicable = "not_applicable"


class Verdict(str, Enum):
    supported = "Supported under stated assumptions"
    contradicted = "Contradicted by supplied evidence"
    not_established = "Not established by supplied evidence"
    insufficient = "Insufficient information to calculate"
    review = "Investigation requires review"


class ExcludedRecord(BaseModel):
    row_index: int
    record_id: Optional[str]
    reason: str
    value: Optional[str] = None


class VerificationResult(BaseModel):
    status: VerificationStatus
    numerator: Optional[int] = None
    denominator: Optional[int] = None
    observed_value: Optional[float] = None
    observed_fraction: Optional[str] = None
    observed_mean: Optional[float] = None
    reported_value: Optional[float] = None
    tolerance: Optional[float] = None
    discrepancy: Optional[float] = None
    pandas_result: Optional[str] = None
    duckdb_result: Optional[str] = None
    engines_agree: Optional[bool] = None
    rows_total: int = 0
    rows_after_filters: int = 0
    excluded: list[ExcludedRecord] = []
    excluded_counts: dict[str, int] = {}
    sql: Optional[str] = None
    notes: list[str] = []
    sampling_ci: Optional[dict[str, Any]] = None


class GroupMissingness(BaseModel):
    group: str
    reference_count: Optional[int]
    observed_valid: int
    observed_positive: int
    observed_negative: int
    unknown: Optional[int]
    coverage: Optional[float]
    observed_rate: Optional[float]
    lower_bound: Optional[float]
    upper_bound: Optional[float]


class MissingnessSummary(BaseModel):
    reference_total: Optional[int]
    reference_source: Literal["dataset", "manual", "unknown"]
    observed_rows: int
    observed_unique: int
    observed_valid: int
    observed_positive: int
    observed_negative: int
    missing_outcomes_matched: int
    invalid_outcomes: int
    unobserved_reference: Optional[int]
    unmatched_observations: int
    duplicate_ids: int
    conflicting_duplicates: int
    unknown_total: Optional[int]
    coverage: Optional[float]
    groups: list[GroupMissingness] = []
    group_column: Optional[str] = None
    coverage_disparity: Optional[float] = None
    notes: list[str] = []


class IdentificationBounds(BaseModel):
    kind: Literal["binary_proportion", "count", "mean", "group_difference"]
    available: bool
    reason: Optional[str] = None
    N: Optional[int] = None
    n: Optional[int] = None
    y: Optional[int] = None
    m: Optional[int] = None
    lower: Optional[float] = None
    upper: Optional[float] = None
    lower_fraction: Optional[str] = None
    upper_fraction: Optional[str] = None
    width: Optional[float] = None
    assumption_restricted: bool = False
    restricted_lower: Optional[float] = None
    restricted_upper: Optional[float] = None
    method: str = "Worst-case (Manski) finite-population identification bounds"


class WorldGroupCount(BaseModel):
    group: str
    reference: int
    observed_positive: int
    observed_negative: int
    hypothetical_positive: int
    hypothetical_negative: int


class AlternativeWorld(BaseModel):
    id: str
    name: str
    description: str
    hypothetical_positive: int
    hypothetical_negative: int
    population_positive: int
    population_total: int
    population_rate: float
    population_fraction: str
    satisfies_threshold: Optional[bool]
    groups: list[WorldGroupCount] = []
    checks: dict[str, bool] = {}
    verified: bool = False
    solver: str = "closed_form"


class Counterexample(BaseModel):
    available: bool
    reason: Optional[str] = None
    operator: Optional[str] = None
    threshold: Optional[float] = None
    threshold_fraction: Optional[str] = None
    required_positive_missing: Optional[int] = None
    required_rate_among_missing: Optional[float] = None
    status: Literal["guaranteed", "impossible", "contingent", "no_missing", "not_available"] = "not_available"
    minimum_satisfying_world: Optional[AlternativeWorld] = None
    maximum_failing_world: Optional[AlternativeWorld] = None
    solver: str = "closed_form"
    objective: Optional[str] = None
    constraints: list[str] = []
    feasibility: Optional[str] = None
    optimality: Optional[str] = None
    execution_ms: float = 0.0
    explanation: list[str] = []


class SensitivityPoint(BaseModel):
    missing_rate: float
    population_rate: float
    satisfies: Optional[bool]


class TippingResult(BaseModel):
    available: bool
    reason: Optional[str] = None
    tipping_rate: Optional[float] = None
    tipping_count: Optional[int] = None
    assumed_missing_rate: Optional[float] = None
    assumed_population_rate: Optional[float] = None
    assumed_positive_missing: Optional[int] = None
    assumed_satisfies: Optional[bool] = None
    curve: list[SensitivityPoint] = []
    formula: Optional[str] = None


class RobustnessClass(str, Enum):
    robust_supported = "Robustly supported across the specified feasible range"
    robust_contradicted = "Robustly contradicted across the specified feasible range"
    sensitive = "Sensitive to missing outcomes"
    not_evaluable = "Not evaluable with current information"


class Scenario(BaseModel):
    name: str
    mechanism: Literal["unrestricted", "user_range", "MCAR", "MAR", "MNAR"]
    description: str
    population_rate: Optional[float]
    population_lower: Optional[float] = None
    population_upper: Optional[float] = None
    satisfies: Optional[bool]
    illustrative: bool = True


class RobustnessResult(BaseModel):
    classification: RobustnessClass
    range_lower: Optional[float] = None
    range_upper: Optional[float] = None
    assumptions_used: list[str] = []
    scenarios: list[Scenario] = []
    solver: str = "closed_form"
    feasible: bool = True
    infeasibility_reason: Optional[str] = None
    notes: list[str] = []


class GraphNode(BaseModel):
    id: str
    kind: str
    label: str
    detail: str
    status: Literal["verified", "contradicted", "unknown", "ai", "confirmed", "hypothetical", "neutral", "warning"]
    data: dict[str, Any] = {}


class GraphEdge(BaseModel):
    source: str
    target: str
    relation: Literal["extracted_from", "calculated_from", "restricted_by", "depends_on", "verified_by", "contradicted_by"]


class EvidenceGraph(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class TraceStep(BaseModel):
    step: int
    name: str
    tool: str
    inputs: dict[str, Any] = {}
    summary: str
    status: Literal["ok", "warning", "error", "skipped"] = "ok"
    duration_ms: float = 0.0
    source_refs: list[str] = []
    actor: Literal["ai_agent", "deterministic_engine", "deterministic_planner", "user"] = "deterministic_engine"


class InvestigationTrace(BaseModel):
    steps: list[TraceStep] = []


class AnalysisResult(BaseModel):
    engine_version: str = ENGINE_VERSION
    input_hash: str
    claim: Claim
    mapping: DataMapping
    assumptions: AnalysisAssumptions
    verification: VerificationResult
    missingness: MissingnessSummary
    bounds: IdentificationBounds
    counterexample: Counterexample
    worlds: list[AlternativeWorld]
    tipping: TippingResult
    robustness: RobustnessResult
    population_status: PopulationStatus
    verdict: Verdict
    verdict_reason: str
    qualified_conclusion: str
    evidence_questions: list[str]
    graph: EvidenceGraph
    trace: InvestigationTrace
    mosaic: dict[str, Any] = {}
    group_comparison: Optional[dict[str, Any]] = None
    warnings: list[str] = []


class IntegrityReport(BaseModel):
    report_id: str
    generated_at: str
    engine_version: str
    input_hash: str
    title: str
    disclaimer: str
    sections: dict[str, Any]
    ai: dict[str, Any]
