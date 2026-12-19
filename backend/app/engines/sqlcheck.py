"""Independent re-computation of (n, y) with DuckDB.

This deliberately re-implements the counting rules in SQL instead of reusing the
pandas code path, so that a bug in one implementation shows up as an engine
disagreement. Column identifiers are validated against the dataframe and quoted;
every user-supplied value is passed as a bound parameter.
"""
from __future__ import annotations

from typing import Any, Optional

import duckdb
import pandas as pd

from ..models import Claim, ClaimType, DataMapping, FilterOp


def _ident(col: str, df: pd.DataFrame) -> str:
    if col not in df.columns:
        raise ValueError(f"unknown column {col!r}")
    return '"' + str(col).replace('"', '""') + '"'


def reproduce(claim: Claim, mapping: DataMapping, obs_df: pd.DataFrame, ref_df: Optional[pd.DataFrame]) -> dict[str, Any]:
    con = duckdb.connect(database=":memory:")
    try:
        con.register("obs_raw", obs_df)
        params: list[Any] = []
        where = []
        for f in claim.filters:
            c = f"lower(trim(CAST({_ident(f.column, obs_df)} AS VARCHAR)))"
            if f.op == FilterOp.eq:
                where.append(f"{c} = lower(trim(?))"); params.append(str(f.value))
            elif f.op == FilterOp.neq:
                where.append(f"{c} <> lower(trim(?))"); params.append(str(f.value))
            elif f.op == FilterOp.in_:
                vals = f.value if isinstance(f.value, list) else [f.value]
                where.append(f"list_contains(?, {c})"); params.append([str(v).strip().lower() for v in vals])
            else:
                op = ">=" if f.op == FilterOp.gte else "<="
                where.append(f"TRY_CAST(trim(CAST({_ident(f.column, obs_df)} AS VARCHAR)) AS DOUBLE) {op} ?"); params.append(float(f.value))
        out = _ident(claim.outcome.column, obs_df)
        key = _ident(mapping.observed_key, obs_df) if mapping.observed_key else "CAST(rowid AS VARCHAR)"
        w = ("WHERE " + " AND ".join(where)) if where else ""
        if claim.claim_type == ClaimType.mean:
            lo = claim.outcome.lower_limit
            hi = claim.outcome.upper_limit
            range_checks = []
            cls_params = []
            if lo is not None:
                range_checks.append("TRY_CAST(v AS DOUBLE) < ?"); cls_params.append(float(lo))
            if hi is not None:
                range_checks.append("TRY_CAST(v AS DOUBLE) > ?"); cls_params.append(float(hi))
            range_sql = f"WHEN {' OR '.join(range_checks)} THEN 'invalid' " if range_checks else ""
            cls_expr = ("CASE WHEN v = '' THEN 'missing' "
                        "WHEN TRY_CAST(v AS DOUBLE) IS NULL OR NOT isfinite(TRY_CAST(v AS DOUBLE)) THEN 'invalid' "
                        f"{range_sql}ELSE 'pos' END")
            val_expr = "TRY_CAST(v AS DOUBLE)"
        else:
            pos = [str(p).strip().lower() for p in claim.outcome.positive_values]
            neg = [str(p).strip().lower() for p in claim.outcome.negative_values]
            if neg:
                cls_expr = "CASE WHEN v = '' THEN 'missing' WHEN list_contains(?, lower(v)) THEN 'pos' WHEN list_contains(?, lower(v)) THEN 'neg' ELSE 'invalid' END"
                cls_params = [pos, neg]
            else:
                cls_expr = "CASE WHEN v = '' THEN 'missing' WHEN list_contains(?, lower(v)) THEN 'pos' ELSE 'neg' END"
                cls_params = [pos]
            val_expr = "CASE WHEN c = 'pos' THEN 1.0 ELSE 0.0 END"
        ref_filter = ""
        ref_params: list[Any] = []
        if ref_df is not None and mapping.reference_key and mapping.observed_key:
            rdf = ref_df
            from .population import filter_mask  # same scoping rule as the reference definition
            if mapping.apply_filters_to_reference:
                for f in claim.filters:
                    if f.column in rdf.columns:
                        rdf = rdf[filter_mask(rdf, f)]
            con.register("ref_keys", pd.DataFrame({"k": rdf[mapping.reference_key].astype(str).str.strip()}))
            ref_filter = "AND k IN (SELECT k FROM ref_keys)"
        sql = f"""
WITH obs AS (
  SELECT trim(CAST({key} AS VARCHAR)) AS k, trim(CAST({out} AS VARCHAR)) AS v FROM obs_raw {w}
), cls AS (
  SELECT k, v, {cls_expr} AS c FROM obs WHERE k <> '' {ref_filter}
), per AS (
  SELECT k, COUNT(DISTINCT c || '|' || CASE WHEN c IN ('pos','neg') THEN coalesce(CAST({val_expr} AS VARCHAR), '') ELSE '' END) AS nclass,
         MIN(c) AS c, MIN({val_expr}) AS x
  FROM cls GROUP BY k
)
SELECT
  COUNT(*) FILTER (WHERE nclass = 1 AND c IN ('pos','neg')) AS n,
  COUNT(*) FILTER (WHERE nclass = 1 AND c = 'pos') AS y,
  COALESCE(SUM(x) FILTER (WHERE nclass = 1 AND c IN ('pos','neg')), 0) AS s
FROM per
""".strip()
        row = con.execute(sql, params + cls_params).fetchone()
        n, y, s = int(row[0]), int(row[1]), float(row[2])
        if claim.claim_type == ClaimType.mean:
            y = 0
        return {"n": n, "y": y, "sum": s, "sql": sql}
    finally:
        con.close()
