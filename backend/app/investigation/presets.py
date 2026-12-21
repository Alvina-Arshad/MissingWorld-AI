"""Synthetic investigation presets (built by scripts/build_investigation_presets.py)."""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Optional

from ..ai.extract_mc import Extraction
from ..data.ingest import build_dataset, build_document, load_document, load_table
from ..data.store import STORE, StoredDataset
from ..models import DatasetRole

DIR_NAME = ("datasets", "synthetic", "investigations")


def _dir():
    from ..demos import ROOT
    return ROOT.joinpath(*DIR_NAME)


@lru_cache(maxsize=1)
def index() -> list[dict]:
    p = _dir() / "index.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def get(pid: str) -> Optional[dict]:
    return next((p for p in index() if p["id"] == pid), None)


def doc_id(pid: str) -> str:
    return f"inv-doc-{pid}"


def dataset_id(pid: str) -> str:
    return f"inv-data-{pid}"


def reference_extraction(pid: str) -> Optional[Extraction]:
    p = get(pid)
    if p is None:
        return None
    ext = Extraction.model_validate(json.loads((_dir() / p["reference"]).read_text(encoding="utf-8")))
    for s in ext.statements:
        s.origin = "reference"
    return ext


def load() -> None:
    """Register preset documents and datasets as read-only built-ins."""
    for p in index():
        path = _dir() / p["document"]
        data = path.read_bytes()
        text, w = load_document(path.name, data)
        STORE.builtin_documents[doc_id(p["id"])] = build_document(id=doc_id(p["id"]), label=p["title"], filename=path.name, data=data, text=text,
                                                                  warnings=w, synthetic=True, builtin=True)
        if p.get("dataset"):
            dp = _dir() / p["dataset"]
            raw = dp.read_bytes()
            t = load_table(dp.name, raw)
            meta = build_dataset(id=dataset_id(p["id"]), label=f"{p['title']}: survey responses", role=DatasetRole.observed, filename=dp.name,
                                 data=raw, table=t, synthetic=True, builtin=True)
            STORE.builtin_datasets[dataset_id(p["id"])] = StoredDataset(meta, t.df)
