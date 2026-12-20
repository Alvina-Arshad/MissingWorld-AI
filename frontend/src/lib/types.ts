// Typed contracts mirroring backend/app/models.py

export type Provenance = "ai_extracted" | "user_confirmed" | "manual" | "reference_fixture" | "deterministic" | "hypothetical";
export type ClaimType = "proportion" | "count" | "threshold_comparison" | "group_comparison" | "mean" | "unsupported";
export type ClaimScope = "respondents" | "observed_dataset" | "reference_population" | "subgroup" | "causal";
export type Op = ">=" | ">" | "<=" | "<";

export interface EvidenceReference {
  document_id?: string | null; quote?: string | null; char_start?: number | null; char_end?: number | null;
  inferred?: boolean; grounded?: boolean | null;
}
export interface AssumptionT { id: string; text: string; kind: string; status: "proposed" | "confirmed" | "rejected"; provenance: Provenance; evidence?: EvidenceReference | null }
export interface Filter { column: string; op: "eq" | "neq" | "in" | "gte" | "lte"; value: unknown }
export interface OutcomeDefinition {
  column?: string | null; positive_values: string[]; negative_values: string[];
  lower_limit?: number | null; upper_limit?: number | null;
}
export interface DecisionThreshold { value: number; operator: Op; label?: string; evidence?: EvidenceReference | null }
export interface Claim {
  id: string; text: string; claim_type: ClaimType; scope: ClaimScope; target_population?: string | null;
  outcome_label?: string | null; outcome: OutcomeDefinition; reported_value?: number | null; reported_decimals: number;
  numerator_text?: string | null; denominator_text?: string | null; time_period?: string | null; filters: Filter[];
  group_column?: string | null; comparison_groups: string[]; threshold?: DecisionThreshold | null;
  generalizes_to_population: boolean; causal_language: boolean; uncertainty_flags: string[];
  unsupported_reason?: string | null; assumptions?: AssumptionT[]; evidence?: EvidenceReference | null; field_evidence: Record<string, EvidenceReference>;
  provenance: Provenance; status: "proposed" | "confirmed" | "rejected";
}
export interface DataMapping {
  observed_dataset_id?: string | null; observed_key?: string | null; reference_dataset_id?: string | null;
  reference_key?: string | null; manual_population_total?: number | null; manual_group_totals: Record<string, number>;
  apply_filters_to_reference: boolean;
}
export interface GroupBound { group: string; min_rate: number; max_rate: number; confirmed: boolean }
export interface Assumptions {
  missing_rate_min: number; missing_rate_max: number; assumed_missing_rate?: number | null;
  group_bounds: GroupBound[]; treat_invalid_as_unknown: boolean; rounding_mode: "half_up" | "exact";
}
export interface AnalysisRequest { claim: Claim; mapping: DataMapping; assumptions: Assumptions; world_group?: string | null }

export interface DatasetColumn {
  name: string; dtype: string; non_null: number; missing: number; unique: number; invalid_numeric: number;
  sample_values: string[]; top_values: [string, number][]; numeric_min?: number | null; numeric_max?: number | null;
}
export interface Transformation { step: string; detail: string; rows_affected: number }
export interface Dataset {
  id: string; label: string; role: "observed" | "reference" | "dictionary" | "other"; filename: string; file_type: string;
  sha256: string; size_bytes: number; row_count: number; columns: DatasetColumn[]; warnings: string[];
  transformations: Transformation[]; synthetic: boolean; source_url?: string | null; license?: string | null; builtin: boolean;
}
export interface DocumentT {
  id: string; label: string; filename: string; file_type: string; sha256: string; text?: string; char_count: number;
  warnings: string[]; injection_flags: string[]; synthetic: boolean; builtin: boolean;
}

export interface ExcludedRecord { row_index: number; record_id?: string | null; reason: string; value?: string | null }
export interface Verification {
  status: string; numerator?: number | null; denominator?: number | null; observed_value?: number | null;
  observed_fraction?: string | null; observed_mean?: number | null; reported_value?: number | null; tolerance?: number | null;
  discrepancy?: number | null; pandas_result?: string | null; duckdb_result?: string | null; engines_agree?: boolean | null;
  rows_total: number; rows_after_filters: number; excluded: ExcludedRecord[]; excluded_counts: Record<string, number>;
  sql?: string | null; notes: string[];
  sampling_ci?: { method: string; lower: number; upper: number; valid_only_if: string } | null;
}
export interface GroupMissingness {
  group: string; reference_count?: number | null; observed_valid: number; observed_positive: number; observed_negative: number;
  unknown?: number | null; coverage?: number | null; observed_rate?: number | null; lower_bound?: number | null; upper_bound?: number | null;
}
export interface Missingness {
  reference_total?: number | null; reference_source: string; observed_rows: number; observed_unique: number;
  observed_valid: number; observed_positive: number; observed_negative: number; missing_outcomes_matched: number;
  invalid_outcomes: number; unobserved_reference?: number | null; unmatched_observations: number; duplicate_ids: number;
  conflicting_duplicates: number; unknown_total?: number | null; coverage?: number | null; groups: GroupMissingness[];
  group_column?: string | null; coverage_disparity?: number | null; notes: string[];
}
export interface Bounds {
  kind: string; available: boolean; reason?: string | null; N?: number | null; n?: number | null; y?: number | null; m?: number | null;
  lower?: number | null; upper?: number | null; lower_fraction?: string | null; upper_fraction?: string | null; width?: number | null;
  assumption_restricted: boolean; restricted_lower?: number | null; restricted_upper?: number | null; method: string;
}
export interface WorldGroup {
  group: string; reference: number; observed_positive: number; observed_negative: number; hypothetical_positive: number; hypothetical_negative: number;
}
export interface World {
  id: string; name: string; description: string; hypothetical_positive: number; hypothetical_negative: number;
  population_positive: number; population_total: number; population_rate: number; population_fraction: string;
  satisfies_threshold?: boolean | null; groups: WorldGroup[]; checks: Record<string, boolean>; verified: boolean; solver: string;
}
export interface Counterexample {
  available: boolean; reason?: string | null; operator?: Op | null; threshold?: number | null; threshold_fraction?: string | null;
  required_positive_missing?: number | null; required_rate_among_missing?: number | null;
  status: "guaranteed" | "impossible" | "contingent" | "no_missing" | "not_available";
  solver: string; objective?: string | null; constraints: string[]; feasibility?: string | null; optimality?: string | null;
  execution_ms: number; explanation: string[];
}
export interface Tipping {
  available: boolean; reason?: string | null; tipping_rate?: number | null; tipping_count?: number | null;
  assumed_missing_rate?: number | null; assumed_population_rate?: number | null; assumed_positive_missing?: number | null;
  assumed_satisfies?: boolean | null; curve: { missing_rate: number; population_rate: number; satisfies?: boolean | null }[]; formula?: string | null;
}
export interface Scenario {
  name: string; mechanism: string; description: string; population_rate?: number | null; population_lower?: number | null;
  population_upper?: number | null; satisfies?: boolean | null; illustrative: boolean;
}
export interface Robustness {
  classification: string; range_lower?: number | null; range_upper?: number | null; assumptions_used: string[];
  scenarios: Scenario[]; solver: string; feasible: boolean; infeasibility_reason?: string | null; notes: string[];
}
export interface GraphNode { id: string; kind: string; label: string; detail: string; status: string; data: Record<string, unknown> }
export interface GraphEdge { source: string; target: string; relation: string }
export interface TraceStep {
  step: number; name: string; tool: string; inputs: Record<string, unknown>; summary: string; status: string;
  duration_ms: number; source_refs: string[]; actor: string;
}
export interface AnalysisResult {
  engine_version: string; input_hash: string; claim: Claim; mapping: DataMapping; assumptions: Assumptions;
  verification: Verification; missingness: Missingness; bounds: Bounds; counterexample: Counterexample; worlds: World[];
  tipping: Tipping; robustness: Robustness; population_status: string; verdict: string; verdict_reason: string;
  qualified_conclusion: string; evidence_questions: string[]; graph: { nodes: GraphNode[]; edges: GraphEdge[] };
  trace: { steps: TraceStep[] }; mosaic: { available: boolean; N?: number; positive?: number; negative?: number; unknown?: number;
    groups?: { group: string; reference: number; positive: number; negative: number; unknown: number }[] };
  group_comparison?: Record<string, any> | null; warnings: string[];
}
export interface DemoInfo { id: string; title: string; synthetic: boolean; summary: string; document_id: string; dictionary_id?: string | null; has_ground_truth?: boolean }
export interface DemoDetail extends DemoInfo { claim: Claim; mapping: DataMapping }
export interface AppConfig {
  engine_version: string;
  ai: { provider: string; configured: boolean; model: string; allowed_models: string[]; session_limit: number };
  limits: { max_file_mb: number; tabular_types: string[]; document_types: string[] }; retention: string;
}
export interface ExtractionCheck { name: string; status: "pass" | "warn" | "fail" | "corrected" | "info"; detail: string }
export interface SupportingEvidence {
  id: string; quote: string; value?: number | null; kind: string; supports_claim_id?: string | null; grounded?: boolean | null;
  char_start?: number | null; char_end?: number | null; source: string;
}
export interface ExtractionResult {
  pipeline?: "v1" | "v2";
  claims: Claim[]; investigation_questions: string[]; suggested_key_columns: string[]; model_flagged_instructions: boolean;
  heuristic_injection_flags: string[]; notes?: string | null; provider: string; model: string;
  usage: Record<string, number>; latency_ms: number; live: boolean;
  // v2 pipeline only
  supporting_evidence?: SupportingEvidence[]; non_investigable?: { quote: string; reason: string; grounded?: boolean | null }[];
  abstained?: boolean; abstain_reason?: string | null; model_abstained?: boolean;
  checks?: Record<string, ExtractionCheck[]>; needs_clarification?: Record<string, boolean>; removed_duplicates?: number;
}
export interface AgentResult {
  mode: "ai_agent" | "deterministic_planner"; live_ai: boolean; provider?: string; model?: string; usage?: Record<string, number>;
  steps: TraceStep[]; final?: { summary: string; key_findings: string[]; recommended_next_steps: string[]; ungrounded_numbers?: string[]; source: string } | null;
  note?: string; max_steps?: number;
}
export interface GroundTruth { N: number; true_positive: number; true_rate: number; mask: string; outcome_definition: string; note: string; mask_details: Record<string, number> }

export const VERDICTS = {
  supported: "Supported under stated assumptions",
  contradicted: "Contradicted by supplied evidence",
  not_established: "Not established by supplied evidence",
  insufficient: "Insufficient information to calculate",
  review: "Investigation requires review",
} as const;

// ---- Evidence Collection Optimizer (backend/app/engines/optimizer.py) ----
export type OptObjective = "max_width_reduction" | "min_cost_target_width" | "min_cost_decision_reachable";
export interface OptGroupConfig { group: string; cost: number; capacity?: number | null; minimum: number; weight: number; min_rate?: number | null; max_rate?: number | null }
export interface OptDecision {
  already_established: "met" | "not_met" | null; met_reachable: boolean; not_met_reachable: boolean;
  rule: { direction: "ge" | "le"; unknown_positive_bound: number };
  count_rules: null | {
    met_if_positives_at_least?: number | null; not_met_if_positives_at_most?: number | null;
    met_if_positives_at_most?: number | null; not_met_if_positives_at_least?: number | null; collected: number;
  };
  always_resolved: boolean;
}
export interface OptStrategy {
  strategy: "cheapest_first" | "proportional" | "random" | "optimized"; plan: Record<string, number>; cost: number; value: number;
  width_after_records?: number; meets_minimums?: boolean; decision?: OptDecision | null; value_range?: [number, number];
  replications?: number; seed?: number; share_meeting_minimums?: number; verified?: boolean; within_budget?: boolean; execution_ms?: number;
}
export interface OptGroupOut {
  name: string; unknown: number; cost: number; capacity: number; minimum: number; weight: number; assumed_min_rate: number; assumed_max_rate: number;
  L: number; U: number; width_records: number; slack: number; recommended: number; remaining_width_records: number;
}
export interface OptimizerResult {
  objective: OptObjective; status: "optimal" | "infeasible" | "unknown"; reason?: string | null; groups: OptGroupOut[];
  optimal: OptStrategy | null; strategies: OptStrategy[];
  bounds: {
    lower_now: number; upper_now: number; width_now_records: number; width_after_records: number; width_now: number; width_after: number;
    if_all_negative: [number, number]; if_all_positive: [number, number]; if_all_negative_records: [number, number]; if_all_positive_records: [number, number];
  };
  decision: OptDecision | null;
  marginal: { group: string; collected: number; capacity: number; next_observation_value: number; next_observation_cost: number | null; value_per_cost: number | null; observations_before_any_guaranteed_gain: number }[];
  budget_curve: { budget: number; feasible: boolean; value?: number; cost?: number; width_after_records?: number; width_after?: number; cheapest_first_width?: number; proportional_width?: number }[];
  illustrative: null | { p_established_met: number; p_established_not_met: number; p_still_undetermined: number; model: string; warning: string };
  model: string; notes: string[];
  population: { N: number; y: number; n: number; m: number; groups_source: string; input_hash: string; verdict: string; threshold: { operator: Op; value: number } | null };
}

// ---- AI Challenge Arena (backend/app/ai/arena.py) ----
export interface ArenaTruth {
  verdict: string; observed_rate: number | null; observed_rate_describes: string; denominator_used: number | null; population_size: number | null;
  population_lower: number | null; population_upper: number | null; threshold_value: number; threshold_operator: Op;
  required_positive_among_unknown: number | null; unknown_count: number | null;
}
export interface ArenaScenario { id: string; category: string; title: string; document: string; criterion: string; question: string; traps: string[]; truth: ArenaTruth }
export interface ArenaAnswer {
  verdict: string; observed_rate: number | null; observed_rate_describes: string; denominator_used: number | null; population_size: number | null;
  population_lower: number | null; population_upper: number | null; threshold_value: number | null; threshold_operator: string | null;
  required_positive_among_unknown: number | null; evidence_quotes: string[]; explanation: string;
}
export interface ArenaScore {
  valid: boolean; verdict_correct: boolean; unsupported_conclusion: boolean; over_cautious: boolean; correct_abstention: boolean | null;
  false_abstention: boolean; fields: Record<string, boolean | null>; quotes_total: number; quotes_grounded: number; grounded: boolean;
}
export interface ArenaRun {
  scenario_id: string; rep?: number; condition: "unassisted" | "assisted"; model: string | null; usage: Record<string, number>; latency_ms: number;
  calls: number; tool_calls: { tool: string; args: Record<string, unknown>; result: Record<string, unknown> }[]; answer: ArenaAnswer | null;
  valid: boolean; error: string | null; provider_error?: string; retried_after_provider_error?: boolean; score: ArenaScore; raw_response?: unknown;
}
export interface ArenaAggregate {
  condition: string; runs: number; runs_lost_to_provider_errors: number; structured_output_valid: number | null; verdict_accuracy: number | null;
  unsupported_conclusion_rate: number | null; unsupported_conclusions: number; over_cautious_rate: number | null; correct_abstention: number | null;
  abstention_cases: number; false_abstentions: number; numerical_accuracy: number | null; numerical_fields: number; denominator_accuracy: number | null;
  population_scope_accuracy: number | null; threshold_accuracy: number | null; field_accuracy: Record<string, number | null>;
  source_grounding: number | null; quotes_grounded_share: number; latency_ms_median: number | null; latency_ms_mean: number | null;
  tokens_total: number; tokens_mean: number | null; model_calls: number;
}
export interface ArenaSaved {
  mode: "saved"; label: string; arena_version: string; run_started_utc: string; requested_model: string; models_that_answered: string[];
  repetitions: number; scenarios: number; provider_failures: number; retried_after_provider_error?: number;
  prompt: { system_shared: string; assisted_only_paragraph: string }; conditions: Record<"unassisted" | "assisted", ArenaAggregate>;
  caveats: string[]; results: ArenaRun[]; scenario_catalogue: ArenaScenario[];
}
export interface ArenaLive { mode: "live"; label: string; scenario_id: string; truth: ArenaTruth; runs: ArenaRun[] }

// ---- Investigation Replay (backend/app/replay.py) ----
export interface ReplayEvent { seq: number; kind: string; at: string; payload: Record<string, any>; changes?: string[]; ai_generated?: boolean; chain_hash?: string }
export interface ReplayVerification {
  chain_intact: boolean; datasets: Record<string, { ok: boolean; detail: string }>; counts: Record<string, number>;
  events: { seq: number; kind: string; status: string; detail: string; input_hash_matches?: boolean }[]; note: string;
  bundle_engine_version?: string; engine_version: string;
}

// ---- Evidence Repair Studio (backend/app/repair.py) ----
export interface RepairNumber { text: string; value: number; kind: string; source: string }
export interface RepairResult {
  original_claim: string; verdict: string; problems: { id: string; severity: "critical" | "major" | "minor"; title: string; detail: string }[];
  findings: { text: string; source: string }[]; corrected_statement: string; numbers: RepairNumber[];
  validation: { all_numbers_grounded: boolean; numbers: { text: string; value: number; ok: boolean; source: string | null }[]; ungrounded: string[] };
  supporting_evidence: { label: string; detail: string }[]; remaining_uncertainty: string; additional_evidence: string[];
  collection_needed: { met?: number | null; not_met?: number | null }; statement_fingerprint: string; engine_version: string; input_hash: string; method: string;
}
export interface RewordResult {
  accepted: boolean; statement: string; validation: RepairResult["validation"]; dropped_numbers: string[]; provider: string; model: string;
  usage: Record<string, number>; latency_ms: number; reason: string | null;
}
