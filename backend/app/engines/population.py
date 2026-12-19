"""Resolve a typed claim against observed and reference data.

Produces the exact counts used by every downstream engine:
    N (reference population), n (unique matched individuals with valid outcomes),
    y (positives among them), and the same per subgroup.

Nothing is removed silently: every excluded, deduplicated or reclassified record
is listed with a reason. Missing *values* (record present, outcome blank) are
kept distinct from missing *records* (in the reference population, never observed).
"""
from __future__ import annotations

import math
from collections import Counter, OrderedDict
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from ..models import Claim, ClaimType, DataMapping, ExcludedRecord, Filter, FilterOp, Transformation

MAX_LISTED_EXCLUSIONS = 200


class AnalysisError(ValueError):
    """User-facing problem with the claim specification or mapping."""


@dataclass
class RecordOutcome:
    key: Optional[str]
    row_index: int
    cls: str  # pos | neg | missing | invalid | conflict
    value: Optional[str]
    numeric: Optional[float] = None
    group: Optional[str] = None


@dataclass
class GroupCounts:
    name: str
    reference: Optional[int]
    valid: int = 0
    pos: int = 0
    neg: int = 0
    unknown_keys: list[str] = field(default_factory=list)
    observed_sum: float = 0.0

    @property
    def m(self) -> Optional[int]:
        return None if self.reference is None else self.reference - self.valid


@dataclass
class PopulationData:
    rows_total: int
    rows_after_filters: int
    N: Optional[int]
    reference_source: str
    n: int
    y: int
    observed_sum: float
    observed_unique: int
    missing_matched: int
    invalid: int
    conflicting: int
    duplicate_ids: int
    unmatched: int
    unobserved_reference: Optional[int]
    groups: "OrderedDict[str, GroupCounts]"
    group_column: Optional[str]
    excluded: list[ExcludedRecord]
    excluded_counts: Counter
    transformations: list[Transformation]
    notes: list[str]
    records: list[RecordOutcome]
    reference_keys: Optional[list[str]]
    unknown_keys: list[str]
    observed_outcome_by_key: dict[str, str]
    positive_keys: list[str]
    negative_keys: list[str]


def _norm(v) -> str:
    return str(v).strip().lower()


def _num(v) -> Optional[float]:
    try:
        f = float(str(v).strip())
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _require_column(df: pd.DataFrame, col: Optional[str], what: str, dataset: str) -> str:
    if not col:
        raise AnalysisError(f"No {what} column is mapped.")
    if col not in df.columns:
        raise AnalysisError(f"Column '{col}' ({what}) does not exist in the {dataset} dataset. Available: {', '.join(map(str, df.columns[:30]))}.")
    return col


def filter_mask(df: pd.DataFrame, f: Filter) -> pd.Series:
    col = df[f.column]
    if f.op == FilterOp.eq:
        return col.map(_norm) == _norm(f.value)
    if f.op == FilterOp.neq:
        return col.map(_norm) != _norm(f.value)
    if f.op == FilterOp.in_:
        vals = f.value if isinstance(f.value, list) else [f.value]
        allowed = {_norm(v) for v in vals}
        return col.map(_norm).isin(allowed)
    target = _num(f.value)
    if target is None:
        raise AnalysisError(f"Filter on '{f.column}' needs a numeric value for '{f.op.value}'.")
    nums = col.map(_num)
    if f.op == FilterOp.gte:
        return nums.map(lambda x: x is not None and x >= target)
    return nums.map(lambda x: x is not None and x <= target)


def classify_value(v: str, claim: Claim) -> tuple[str, Optional[float]]:
    if v == "" or v is None:
        return "missing", None
    if claim.claim_type == ClaimType.mean:
        x = _num(v)
        lo, hi = claim.outcome.lower_limit, claim.outcome.upper_limit
        if x is None:
            return "invalid", None
        if (lo is not None and x < lo) or (hi is not None and x > hi):
            return "invalid", x
        return "pos", x  # 'pos' == valid for numeric outcomes
    pos = {_norm(p) for p in claim.outcome.positive_values}
    neg = {_norm(p) for p in claim.outcome.negative_values}
    nv = _norm(v)
    if nv in pos:
        return "pos", None
    if neg:
        return ("neg", None) if nv in neg else ("invalid", None)
    return "neg", None


def resolve(claim: Claim, mapping: DataMapping, obs_df: pd.DataFrame, ref_df: Optional[pd.DataFrame]) -> PopulationData:
    if claim.claim_type == ClaimType.unsupported:
        raise AnalysisError("Unsupported claim types cannot be resolved numerically.")
    if claim.claim_type != ClaimType.mean and not claim.outcome.positive_values:
        raise AnalysisError("Select at least one value that defines a positive outcome.")
    if claim.claim_type == ClaimType.mean and claim.outcome.positive_values:
        pass
    notes: list[str] = []
    transformations: list[Transformation] = []
    excluded: list[ExcludedRecord] = []
    exc_counts: Counter = Counter()

    def exclude(idx: int, key, reason: str, value=None):
        exc_counts[reason] += 1
        if len(excluded) < MAX_LISTED_EXCLUSIONS:
            excluded.append(ExcludedRecord(row_index=int(idx), record_id=None if key is None else str(key), reason=reason,
                                           value=None if value is None else str(value)[:80]))

    out_col = _require_column(obs_df, claim.outcome.column, "outcome", "observed")
    key_col = mapping.observed_key
    if key_col:
        _require_column(obs_df, key_col, "identifier", "observed")
    group_col = claim.group_column
    if group_col:
        _require_column(obs_df, group_col, "group", "observed")
    for f in claim.filters:
        _require_column(obs_df, f.column, "filter", "observed")

    rows_total = len(obs_df)
    mask = pd.Series(True, index=obs_df.index)
    for f in claim.filters:
        mask &= filter_mask(obs_df, f)
    filtered = obs_df[mask]
    if (~mask).sum():
        transformations.append(Transformation(step="apply_claim_filters",
                                              detail="; ".join(f"{f.column} {f.op.value} {f.value}" for f in claim.filters),
                                              rows_affected=int((~mask).sum())))

    # ---- reference population -------------------------------------------
    ref_keys: Optional[list[str]] = None
    ref_group_of: dict[str, str] = {}
    N: Optional[int] = None
    reference_source = "unknown"
    group_reference: "OrderedDict[str, int]" = OrderedDict()
    if ref_df is not None:
        rk = _require_column(ref_df, mapping.reference_key, "reference identifier", "reference")
        rdf = ref_df
        if mapping.apply_filters_to_reference and claim.filters:
            rmask = pd.Series(True, index=rdf.index)
            for f in claim.filters:
                if f.column in rdf.columns:
                    rmask &= filter_mask(rdf, f)
                else:
                    notes.append(f"Filter column '{f.column}' is not in the reference dataset; the reference population was not restricted by it.")
            rdf = rdf[rmask]
        keys = rdf[rk].astype(str).str.strip()
        blank = int((keys == "").sum())
        if blank:
            notes.append(f"{blank} reference record(s) have no identifier and are counted in N but cannot be matched.")
        dup_ref = keys[keys != ""].duplicated().sum()
        if dup_ref:
            raise AnalysisError(f"The reference population has {int(dup_ref)} duplicate identifier(s); N cannot be determined unambiguously.")
        ref_keys = keys.tolist()
        N = len(rdf)
        reference_source = "dataset"
        if group_col:
            if group_col in rdf.columns:
                for k, g in zip(keys, rdf[group_col].astype(str).str.strip()):
                    ref_group_of[k] = g if g else "(unspecified)"
                    group_reference[ref_group_of[k]] = group_reference.get(ref_group_of[k], 0) + 1
            else:
                notes.append(f"Group column '{group_col}' is not in the reference dataset; subgroup population totals are unknown.")
    elif mapping.manual_population_total is not None:
        N = int(mapping.manual_population_total)
        reference_source = "manual"
        if group_col and mapping.manual_group_totals:
            group_reference = OrderedDict((str(k), int(v)) for k, v in mapping.manual_group_totals.items())
            if sum(group_reference.values()) != N:
                raise AnalysisError(f"Manual subgroup totals sum to {sum(group_reference.values())}, which does not equal the population total {N}.")
    if mapping.manual_population_total is not None and ref_df is not None and mapping.manual_population_total != N:
        notes.append(f"A manual population total ({mapping.manual_population_total}) was supplied but the reference dataset defines N = {N}; the reference dataset was used.")
    ref_set = None if ref_keys is None else set(k for k in ref_keys if k)

    # ---- classify each observed record -----------------------------------
    records: list[RecordOutcome] = []
    by_key: "OrderedDict[str, list[RecordOutcome]]" = OrderedDict()
    unmatched = 0
    for idx, row in filtered.iterrows():
        key = str(row[key_col]).strip() if key_col else None
        if key_col and key == "":
            exclude(idx, None, "missing identifier")
            continue
        cls, num = classify_value(row[out_col], claim)
        grp = None
        if group_col:
            grp = str(row[group_col]).strip() or "(unspecified)"
        rec = RecordOutcome(key=key, row_index=int(idx), cls=cls, value=row[out_col], numeric=num, group=grp)
        if ref_set is not None and key_col and key not in ref_set:
            unmatched += 1
            exclude(idx, key, "not in reference population (unmatched observation)", row[out_col])
            continue
        records.append(rec)
        by_key.setdefault(key if key_col else f"__row{idx}", []).append(rec)
    if ref_df is not None and not key_col:
        notes.append("No identifier column is mapped for the observed dataset; observations were assumed to belong to the reference population without matching.")

    # ---- duplicates --------------------------------------------------------
    duplicate_ids = 0
    conflicting = 0
    unique: list[RecordOutcome] = []
    deduped_rows = 0
    for k, recs in by_key.items():
        if len(recs) > 1:
            duplicate_ids += 1
            classes = {(r.cls, r.numeric if claim.claim_type == ClaimType.mean else None) for r in recs}
            if len(classes) == 1:
                deduped_rows += len(recs) - 1
                for r in recs[1:]:
                    exclude(r.row_index, r.key, "duplicate submission (identical outcome; first kept)", r.value)
                unique.append(recs[0])
            else:
                conflicting += 1
                first = recs[0]
                for r in recs:
                    exclude(r.row_index, r.key, "conflicting duplicate outcomes (individual treated as unknown)", r.value)
                unique.append(RecordOutcome(first.key, first.row_index, "conflict", None, None, first.group))
        else:
            unique.append(recs[0])
    if deduped_rows:
        transformations.append(Transformation(step="deduplicate_identical", detail="Identical duplicate submissions collapsed to one record per identifier.", rows_affected=deduped_rows))
    if conflicting:
        transformations.append(Transformation(step="conflicting_duplicates", detail="Identifiers with contradictory outcomes treated as unknown outcomes.", rows_affected=conflicting))

    # ---- group conflicts (reference attribute is authoritative) -----------
    if group_col and ref_group_of:
        changed = 0
        for r in unique:
            if r.key in ref_group_of and ref_group_of[r.key] != r.group:
                changed += 1
                r.group = ref_group_of[r.key]
        if changed:
            transformations.append(Transformation(step="reconcile_group", detail=f"{changed} observed record(s) disagreed with the reference group attribute; the reference value was used.", rows_affected=changed))

    missing_matched = sum(1 for r in unique if r.cls == "missing")
    invalid = sum(1 for r in unique if r.cls == "invalid")
    for r in unique:
        if r.cls == "missing":
            exc_counts["outcome value missing (record present)"] += 1
        elif r.cls == "invalid":
            exclude(r.row_index, r.key, "invalid outcome value (treated as unknown)", r.value)
    valid = [r for r in unique if r.cls in ("pos", "neg")]
    n = len(valid)
    if claim.claim_type == ClaimType.mean:
        y = 0
        observed_sum = float(sum(r.numeric for r in valid))
    else:
        y = sum(1 for r in valid if r.cls == "pos")
        observed_sum = float(y)
    if N is not None and n > N:
        raise AnalysisError(f"Observed valid outcomes (n = {n}) exceed the population total (N = {N}). Check the population total or the identifier mapping.")

    # ---- subgroup counts ---------------------------------------------------
    groups: "OrderedDict[str, GroupCounts]" = OrderedDict()
    if group_col:
        for g, tot in group_reference.items():
            groups[g] = GroupCounts(g, tot)
        for r in valid:
            gc = groups.setdefault(r.group, GroupCounts(r.group, None if group_reference else None))
            gc.valid += 1
            if r.cls == "pos":
                gc.pos += 1
            else:
                gc.neg += 1
            gc.observed_sum += r.numeric if r.numeric is not None else (1.0 if r.cls == "pos" else 0.0)
        if group_reference:
            for g, gc in groups.items():
                if gc.reference is None:
                    raise AnalysisError(f"Observed group '{g}' has no reference total; supply totals for every group.")
                if gc.valid > gc.reference:
                    raise AnalysisError(f"Group '{g}': observed valid outcomes ({gc.valid}) exceed its population total ({gc.reference}).")

    # ---- unknown records ---------------------------------------------------
    valid_keys = {r.key for r in valid}
    observed_outcome_by_key = {r.key: r.cls for r in valid if r.key is not None}
    unknown_keys: list[str] = []
    if ref_keys is not None:
        unknown_keys = [k for k in ref_keys if k not in valid_keys]
        if group_col:
            for k in unknown_keys:
                g = ref_group_of.get(k)
                if g is not None and g in groups:
                    groups[g].unknown_keys.append(k)
    observed_keys_matched = {r.key for r in unique}
    unobserved_reference = None if N is None else (
        sum(1 for k in ref_keys if k not in observed_keys_matched) if ref_keys is not None else N - len(unique))

    return PopulationData(
        rows_total=rows_total, rows_after_filters=int(mask.sum()), N=N, reference_source=reference_source,
        n=n, y=y, observed_sum=observed_sum, observed_unique=len(unique), missing_matched=missing_matched,
        invalid=invalid, conflicting=conflicting, duplicate_ids=duplicate_ids, unmatched=unmatched,
        unobserved_reference=unobserved_reference, groups=groups, group_column=group_col, excluded=excluded,
        excluded_counts=exc_counts, transformations=transformations, notes=notes, records=valid,
        reference_keys=ref_keys, unknown_keys=unknown_keys, observed_outcome_by_key=observed_outcome_by_key,
        positive_keys=[r.key for r in valid if r.cls == "pos" and r.key is not None],
        negative_keys=[r.key for r in valid if r.cls == "neg" and r.key is not None],
    )
