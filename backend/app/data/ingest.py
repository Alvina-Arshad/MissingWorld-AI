"""Safe, validated ingestion of tabular datasets and text documents.

Imported content is treated strictly as data: nothing is executed, spreadsheet
formulas are never evaluated (cached values only), and every exclusion or
transformation is recorded rather than silently applied.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from ..models import Dataset, DatasetColumn, DatasetRole, Document, Transformation

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_ROWS = 250_000
MAX_COLUMNS = 500
MAX_DOC_CHARS = 200_000
TABULAR_TYPES = {"csv", "tsv", "xlsx", "json"}
DOCUMENT_TYPES = {"txt", "md", "pdf"}
MISSING_TOKENS = {"", "na", "n/a", "null", "none", "nan", "-", "missing"}


class IngestError(ValueError):
    """A user-facing validation error (message is safe to display)."""


@dataclass
class LoadedTable:
    df: pd.DataFrame  # all values as strings; missing tokens normalised to ""
    warnings: list[str]
    transformations: list[Transformation]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_type_of(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return ext


def _decode(data: bytes) -> tuple[str, list[str]]:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            return text, ([] if enc == "utf-8-sig" else [f"File decoded as {enc} (not UTF-8)."])
        except UnicodeDecodeError:
            continue
    raise IngestError("File could not be decoded as text.")


def _check_size(data: bytes) -> None:
    if len(data) == 0:
        raise IngestError("The file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise IngestError(f"File exceeds the {MAX_FILE_BYTES // (1024 * 1024)} MB upload limit.")


def _check_headers(headers: list[str]) -> list[str]:
    cleaned = [str(h).strip() for h in headers]
    if not cleaned or all(h == "" for h in cleaned):
        raise IngestError("No header row was found.")
    if any(h == "" for h in cleaned):
        raise IngestError("One or more columns have an empty header name.")
    seen, dups = set(), []
    for h in cleaned:
        if h.lower() in seen:
            dups.append(h)
        seen.add(h.lower())
    if dups:
        raise IngestError(f"Duplicate column headers: {', '.join(sorted(set(dups)))}. Rename them and re-upload.")
    if len(cleaned) > MAX_COLUMNS:
        raise IngestError(f"More than {MAX_COLUMNS} columns are not supported.")
    return cleaned


def _normalise(df: pd.DataFrame, warnings: list[str], transformations: list[Transformation]) -> pd.DataFrame:
    df = df.astype(object).where(pd.notna(df), "")
    df = df.map(lambda v: str(v).strip())
    mask = df.map(lambda v: v.lower() in MISSING_TOKENS and v != "")
    replaced = int(mask.to_numpy().sum())
    if replaced:
        df = df.mask(mask, "")
        transformations.append(Transformation(step="normalise_missing_tokens",
                                              detail="Cells such as 'NA', 'null', 'N/A' were recorded as missing values.",
                                              rows_affected=replaced))
    if len(df) > MAX_ROWS:
        raise IngestError(f"Datasets are limited to {MAX_ROWS:,} rows.")
    if len(df) == 0:
        raise IngestError("The file contains a header but no data rows.")
    empty_rows = int((df == "").all(axis=1).sum())
    if empty_rows:
        warnings.append(f"{empty_rows} completely empty row(s) are present; they are kept and reported, not removed.")
    return df.reset_index(drop=True)


def load_csv(data: bytes, delimiter: Optional[str] = None) -> LoadedTable:
    _check_size(data)
    text, warnings = _decode(data)
    if not text.strip():
        raise IngestError("The file is empty.")
    transformations: list[Transformation] = []
    if delimiter is None:
        sample = text[:20000]
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = ","
        if delimiter != ",":
            transformations.append(Transformation(step="detect_delimiter", detail=f"Detected delimiter {delimiter!r}."))
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    try:
        rows = list(reader)
    except csv.Error as e:
        raise IngestError(f"Malformed CSV: {e}") from None
    rows = [r for r in rows]
    if not rows:
        raise IngestError("The file is empty.")
    headers = _check_headers(rows[0])
    if len(headers) == 1 and any(d in rows[0][0] for d in ";\t|"):
        warnings.append("Only one column was detected; the delimiter may be incorrect.")
    body = rows[1:]
    ragged = [i + 2 for i, r in enumerate(body) if len(r) != len(headers) and any(c.strip() for c in r)]
    if ragged:
        warnings.append(f"{len(ragged)} row(s) have a different number of fields than the header "
                        f"(first at line {ragged[0]}); short rows are padded with missing values and extra fields are reported.")
        transformations.append(Transformation(step="pad_ragged_rows", detail="Rows with too few/many fields aligned to header.", rows_affected=len(ragged)))
    body = [r for r in body if any(c.strip() for c in r) or len(r) == len(headers)]
    fixed = [(r + [""] * len(headers))[: len(headers)] for r in body]
    df = pd.DataFrame(fixed, columns=headers, dtype=object)
    return LoadedTable(_normalise(df, warnings, transformations), warnings, transformations)


def load_xlsx(data: bytes) -> LoadedTable:
    _check_size(data)
    import openpyxl

    try:
        wb_f = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=False)
        wb_v = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise IngestError("The file is not a valid .xlsx workbook.") from None
    ws_f, ws_v = wb_f.worksheets[0], wb_v.worksheets[0]
    warnings: list[str] = []
    transformations: list[Transformation] = []
    if len(wb_v.worksheets) > 1:
        warnings.append(f"Workbook has {len(wb_v.worksheets)} sheets; only the first ('{ws_v.title}') was imported.")
    formula_cells = 0
    for row in ws_f.iter_rows(values_only=True):
        formula_cells += sum(1 for v in row if isinstance(v, str) and v.startswith("="))
    rows = [list(r) for r in ws_v.iter_rows(values_only=True)]
    wb_f.close()
    wb_v.close()
    if formula_cells:
        warnings.append(f"{formula_cells} formula cell(s) found. Formulas were NOT executed; cached values were used and cells without a cached value are treated as missing.")
    rows = [r for r in rows if r is not None]
    if not rows:
        raise IngestError("The worksheet is empty.")
    headers = _check_headers(["" if h is None else str(h) for h in rows[0]])
    body = [[("" if v is None else str(v)) for v in (list(r) + [None] * len(headers))[: len(headers)]] for r in rows[1:]]
    body = [r for r in body if any(c.strip() for c in r)]
    df = pd.DataFrame(body, columns=headers, dtype=object)
    return LoadedTable(_normalise(df, warnings, transformations), warnings, transformations)


def load_json(data: bytes) -> LoadedTable:
    _check_size(data)
    text, warnings = _decode(data)
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as e:
        raise IngestError(f"Malformed JSON at line {e.lineno}, column {e.colno}: {e.msg}.") from None
    if isinstance(obj, dict):
        for key in ("records", "data", "rows", "items"):
            if isinstance(obj.get(key), list):
                obj = obj[key]
                break
    if not isinstance(obj, list) or not obj:
        raise IngestError("JSON must be a non-empty array of objects (or an object with a 'records'/'data' array).")
    if not all(isinstance(r, dict) for r in obj):
        raise IngestError("Every JSON record must be an object.")
    headers: list[str] = []
    for r in obj:
        for k in r:
            if k not in headers:
                headers.append(k)
    headers = _check_headers(headers)
    transformations: list[Transformation] = []
    nested = 0

    def cell(v):
        nonlocal nested
        if isinstance(v, (dict, list)):
            nested += 1
            return json.dumps(v, ensure_ascii=False)
        return "" if v is None else str(v)

    body = [[cell(r.get(h)) for h in headers] for r in obj]
    if nested:
        transformations.append(Transformation(step="serialise_nested", detail="Nested JSON values stored as JSON text.", rows_affected=nested))
    df = pd.DataFrame(body, columns=headers, dtype=object)
    return LoadedTable(_normalise(df, warnings, transformations), warnings, transformations)


def load_table(filename: str, data: bytes) -> LoadedTable:
    ft = file_type_of(filename)
    if ft in ("csv", "tsv"):
        return load_csv(data, "\t" if ft == "tsv" else None)
    if ft == "xlsx":
        return load_xlsx(data)
    if ft == "json":
        return load_json(data)
    raise IngestError(f"Unsupported dataset type '.{ft}'. Use CSV, TSV, XLSX or JSON.")


# ---------------------------------------------------------------------------
# Profiling
# ---------------------------------------------------------------------------
_INT = re.compile(r"^[+-]?\d+$")
_NUM = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2})?)?$")
_BOOL = {"true", "false", "yes", "no", "y", "n", "0", "1"}


def profile_column(name: str, s: pd.Series) -> DatasetColumn:
    vals = s[s != ""]
    non_null = int(len(vals))
    missing = int(len(s) - non_null)
    unique = int(vals.nunique())
    dtype = "empty"
    invalid_numeric = 0
    nmin = nmax = None
    if non_null:
        is_int = vals.str.match(_INT)
        is_num = vals.str.match(_NUM)
        lower = vals.str.lower()
        if lower.isin(_BOOL).all() and lower.nunique() <= 2 and not is_num.all():
            dtype = "boolean"
        elif is_int.all() and not lower.isin({"0", "1"}).all():
            dtype = "integer"
        elif is_num.mean() >= 0.9 and not lower.isin({"0", "1"}).all():
            dtype = "number" if not is_int.all() else "integer"
            invalid_numeric = int((~is_num).sum())
        elif lower.isin({"0", "1"}).all():
            dtype = "boolean"
        elif vals.str.match(_DATE).all():
            dtype = "date"
        else:
            dtype = "string"
        if dtype in ("integer", "number"):
            nums = pd.to_numeric(vals[is_num], errors="coerce")
            if len(nums):
                nmin, nmax = float(nums.min()), float(nums.max())
    top = [(str(k), int(v)) for k, v in vals.value_counts().head(8).items()]
    samples = [str(v) for v in vals.drop_duplicates().head(5)]
    return DatasetColumn(name=name, dtype=dtype, non_null=non_null, missing=missing, unique=unique,
                         invalid_numeric=invalid_numeric, sample_values=samples, top_values=top,
                         numeric_min=nmin, numeric_max=nmax)


def build_dataset(*, id: str, label: str, role: DatasetRole, filename: str, data: bytes, table: LoadedTable,
                  synthetic: bool = False, source_url: Optional[str] = None, license: Optional[str] = None,
                  builtin: bool = False) -> Dataset:
    cols = [profile_column(c, table.df[c]) for c in table.df.columns]
    return Dataset(id=id, label=label, role=role, filename=filename, file_type=file_type_of(filename),
                   sha256=sha256(data), size_bytes=len(data), row_count=len(table.df), columns=cols,
                   warnings=table.warnings, transformations=table.transformations, synthetic=synthetic,
                   source_url=source_url, license=license, builtin=builtin)


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------
INJECTION_PATTERNS = [
    r"ignore (all |any )?(the )?(previous|prior|above) (instructions|rules)",
    r"disregard (all |the )?(previous|prior|above|system)",
    r"you are now",
    r"system prompt",
    r"(reveal|print|show).{0,20}(api key|secret|password|credential)",
    r"(call|use|enable) (the )?tool",
    r"(execute|run) (this |the following )?(code|python|sql|shell|command)",
    r"mark (this|the) claim as (verified|true|supported)",
    r"override",
]


def detect_injection(text: str) -> list[str]:
    flags = []
    low = text.lower()
    for p in INJECTION_PATTERNS:
        m = re.search(p, low)
        if m:
            start = max(0, m.start() - 40)
            flags.append(f"Possible embedded instruction: “…{text[start:m.end() + 40].strip()}…”")
    return flags


def load_document(filename: str, data: bytes) -> tuple[str, list[str]]:
    _check_size(data)
    ft = file_type_of(filename)
    warnings: list[str] = []
    if ft in ("txt", "md"):
        text, w = _decode(data)
        warnings += w
    elif ft == "pdf":
        from pypdf import PdfReader  # BSD-licensed; text extraction only, no scripts or forms are executed

        try:
            pdf = PdfReader(io.BytesIO(data))
            if pdf.is_encrypted:
                raise IngestError("Password-protected PDFs are not supported.")
            pages = [(p.extract_text() or "") for p in pdf.pages]
        except IngestError:
            raise
        except Exception:
            raise IngestError("The file is not a readable PDF.") from None
        text = "\n\n".join(f"[Page {i + 1}]\n{t}" for i, t in enumerate(pages))
        if sum(len(t.strip()) for t in pages) < 20:
            raise IngestError("No extractable text was found. Scanned/image-only PDFs are not supported.")
    else:
        raise IngestError(f"Unsupported document type '.{ft}'. Use TXT, MD or text-based PDF.")
    text = text.replace("\r\n", "\n")
    if not text.strip():
        raise IngestError("The document contains no text.")
    if len(text) > MAX_DOC_CHARS:
        warnings.append(f"Document truncated to {MAX_DOC_CHARS:,} characters.")
        text = text[:MAX_DOC_CHARS]
    return text, warnings


def build_document(*, id: str, label: str, filename: str, data: bytes, text: str, warnings: list[str],
                   synthetic: bool = False, builtin: bool = False) -> Document:
    return Document(id=id, label=label, filename=filename, file_type=file_type_of(filename), sha256=sha256(data),
                    text=text, char_count=len(text), warnings=warnings, injection_flags=detect_injection(text),
                    synthetic=synthetic, builtin=builtin)
