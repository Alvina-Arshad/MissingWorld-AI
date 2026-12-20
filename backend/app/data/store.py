"""In-memory, session-scoped storage for uploaded datasets and documents.

Uploaded content never touches disk. Each browser session (random id sent in the
``X-MW-Session`` header) sees only its own uploads plus the read-only built-in
demonstration datasets. Sessions expire after ``SESSION_TTL_SECONDS`` of
inactivity and can be cleared explicitly via ``DELETE /api/session``.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from ..models import Dataset, Document

SESSION_TTL_SECONDS = 2 * 60 * 60
MAX_ITEMS_PER_SESSION = 20
MAX_SESSIONS = 2000
MAX_EVENTS_PER_SESSION = 400  # oldest idle sessions are evicted beyond this (memory guard for a public server)


@dataclass
class StoredDataset:
    meta: Dataset
    df: pd.DataFrame


@dataclass
class Session:
    datasets: dict[str, StoredDataset] = field(default_factory=dict)
    documents: dict[str, Document] = field(default_factory=dict)
    touched: float = field(default_factory=time.time)
    ai_calls: int = 0
    events: list[dict] = field(default_factory=list)
    event_seq: int = 0


class Store:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, Session] = {}
        self.builtin_datasets: dict[str, StoredDataset] = {}
        self.builtin_documents: dict[str, Document] = {}

    def _session(self, sid: str) -> Session:
        now = time.time()
        if sid.startswith("ephemeral-"):
            return Session()  # header-less request: never stored, never shared
        expired = [k for k, s in self._sessions.items() if now - s.touched > SESSION_TTL_SECONDS]
        for k in expired:
            del self._sessions[k]
        if sid not in self._sessions and len(self._sessions) >= MAX_SESSIONS:
            oldest = min(self._sessions, key=lambda k: self._sessions[k].touched)
            del self._sessions[oldest]
        s = self._sessions.setdefault(sid, Session())
        s.touched = now
        return s

    def session_count(self) -> int:
        with self._lock:
            return len(self._sessions)

    def session(self, sid: str) -> Session:
        with self._lock:
            return self._session(sid)

    # datasets -------------------------------------------------------------
    def add_dataset(self, sid: str, ds: StoredDataset) -> None:
        with self._lock:
            s = self._session(sid)
            if len(s.datasets) + len(s.documents) >= MAX_ITEMS_PER_SESSION:
                raise ValueError(f"Session limit of {MAX_ITEMS_PER_SESSION} uploaded items reached. Remove some first.")
            s.datasets[ds.meta.id] = ds

    def get_dataset(self, sid: str, did: str) -> Optional[StoredDataset]:
        if did in self.builtin_datasets:
            return self.builtin_datasets[did]
        with self._lock:
            return self._session(sid).datasets.get(did)

    def list_datasets(self, sid: str) -> list[Dataset]:
        with self._lock:
            own = [d.meta for d in self._session(sid).datasets.values()]
        return [d.meta for d in self.builtin_datasets.values()] + own

    def update_label(self, sid: str, did: str, label: str) -> Optional[Dataset]:
        with self._lock:
            d = self._session(sid).datasets.get(did)
            if d is None:
                return None
            d.meta = d.meta.model_copy(update={"label": label})
            return d.meta

    def remove_dataset(self, sid: str, did: str) -> bool:
        with self._lock:
            return self._session(sid).datasets.pop(did, None) is not None

    # documents ------------------------------------------------------------
    def add_document(self, sid: str, doc: Document) -> None:
        with self._lock:
            s = self._session(sid)
            if len(s.datasets) + len(s.documents) >= MAX_ITEMS_PER_SESSION:
                raise ValueError(f"Session limit of {MAX_ITEMS_PER_SESSION} uploaded items reached. Remove some first.")
            s.documents[doc.id] = doc

    def get_document(self, sid: str, doc_id: str) -> Optional[Document]:
        if doc_id in self.builtin_documents:
            return self.builtin_documents[doc_id]
        with self._lock:
            return self._session(sid).documents.get(doc_id)

    def list_documents(self, sid: str) -> list[Document]:
        with self._lock:
            own = list(self._session(sid).documents.values())
        return list(self.builtin_documents.values()) + own

    def remove_document(self, sid: str, doc_id: str) -> bool:
        with self._lock:
            return self._session(sid).documents.pop(doc_id, None) is not None

    def clear(self, sid: str) -> int:
        with self._lock:
            s = self._sessions.pop(sid, None)
            return 0 if s is None else len(s.datasets) + len(s.documents)

    # investigation timeline (replay) ---------------------------------------
    def record_event(self, sid: str, kind: str, payload: dict) -> None:
        if sid.startswith("ephemeral-"):
            return
        with self._lock:
            s = self._session(sid)
            if kind == "analysis_run" and s.events and s.events[-1]["kind"] == "analysis_run" \
                    and s.events[-1]["payload"].get("input_hash") == payload.get("input_hash"):
                return  # identical re-computation (e.g. a re-render): not a new step
            s.event_seq += 1
            s.events.append({"seq": s.event_seq, "kind": kind, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                             "payload": payload})
            if len(s.events) > MAX_EVENTS_PER_SESSION:
                del s.events[: len(s.events) - MAX_EVENTS_PER_SESSION]

    def events(self, sid: str) -> list[dict]:
        with self._lock:
            return list(self._session(sid).events)

    def count_ai_call(self, sid: str, limit: int) -> bool:
        with self._lock:
            s = self._session(sid)
            if s.ai_calls >= limit:
                return False
            s.ai_calls += 1
            return True


STORE = Store()
