"""Provider-agnostic AI interface with a Gemini implementation (REST, no SDK).

Secrets are read only from backend environment variables and never returned to
clients. All provider failures are mapped to ``ProviderError`` with a safe,
user-displayable message.
"""
from __future__ import annotations

import json
import os
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"


class ProviderError(Exception):
    def __init__(self, kind: str, message: str, status: int = 502):
        super().__init__(message)
        self.kind = kind  # missing_credentials | timeout | rate_limited | invalid_response | provider_error | quota_exceeded | consent_required
        self.message = message
        self.status = status


@dataclass
class AIResponse:
    data: Any
    raw_text: str
    model: str
    usage: dict[str, int] = field(default_factory=dict)
    latency_ms: float = 0.0


class AIProvider(ABC):
    name: str = "none"

    @property
    @abstractmethod
    def configured(self) -> bool: ...

    @property
    @abstractmethod
    def model(self) -> str: ...

    @abstractmethod
    def generate_json(self, system: str, user: str, schema: dict, model: Optional[str] = None) -> AIResponse: ...

    @abstractmethod
    def chat_with_tools(self, system: str, contents: list[dict], tools: list[dict], model: Optional[str] = None) -> AIResponse: ...

    @abstractmethod
    def check(self) -> dict: ...


class _RateLimiter:
    """Global limiter protecting the shared public API quota: a sliding one-minute
    window plus an optional rolling 24-hour cap (MW_AI_GLOBAL_PER_DAY, 0 = off)."""

    def __init__(self, per_minute: int, per_day: int = 0):
        self.per_minute = per_minute
        self.per_day = per_day
        self.calls: list[float] = []
        self.day_calls: list[float] = []
        self.lock = threading.Lock()
        self.last_refusal: str = ""

    def acquire(self) -> bool:
        with self.lock:
            now = time.time()
            self.calls = [t for t in self.calls if now - t < 60]
            if len(self.calls) >= self.per_minute:
                self.last_refusal = "minute"
                return False
            if self.per_day > 0:
                self.day_calls = [t for t in self.day_calls if now - t < 86400]
                if len(self.day_calls) >= self.per_day:
                    self.last_refusal = "day"
                    return False
                self.day_calls.append(now)
            self.calls.append(now)
            return True


class GeminiProvider(AIProvider):
    name = "gemini"

    def __init__(self) -> None:
        self._key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        self._model = os.environ.get("MW_GEMINI_MODEL", "gemini-3.8-flash")
        self.allowed_models = [m.strip() for m in os.environ.get(
            "MW_ALLOWED_MODELS", "gemini-3.8-flash,gemini-3.5-flash-lite,gemini-3.5-flash").split(",") if m.strip()]
        if self._model not in self.allowed_models:
            self.allowed_models.insert(0, self._model)
        self.timeout = float(os.environ.get("MW_AI_TIMEOUT_SECONDS", "90"))
        self.max_retries = int(os.environ.get("MW_AI_MAX_RETRIES", "2"))
        self.fallback = os.environ.get("MW_AI_MODEL_FALLBACK", "1") != "0"
        self.limiter = _RateLimiter(int(os.environ.get("MW_AI_GLOBAL_PER_MINUTE", "30")),
                                    int(os.environ.get("MW_AI_GLOBAL_PER_DAY", "0")))
        t = os.environ.get("MW_AI_TEMPERATURE", "").strip()
        self.temperature: Optional[float] = float(t) if t else None  # None = provider default
        self._client: Optional[httpx.Client] = None

    @property
    def configured(self) -> bool:
        return bool(self._key)

    @property
    def model(self) -> str:
        return self._model

    def _resolve_model(self, model: Optional[str]) -> str:
        m = model or self._model
        if m not in self.allowed_models:
            raise ProviderError("provider_error", f"Model '{m}' is not enabled on this server.", 400)
        return m

    def _http(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self.timeout)
        return self._client

    def _post(self, model: str, body: dict) -> tuple[dict, float]:
        """Call the requested model; if its quota is exhausted or it is unavailable to this key,
        try the other allowed models in order. The response's modelVersion records which model
        actually answered, and that is what the UI and reports show."""
        candidates = [model] + ([m for m in self.allowed_models if m != model] if self.fallback else [])
        last: Optional[ProviderError] = None
        for m in candidates:
            try:
                return self._post_one(m, body)
            except ProviderError as e:
                if e.kind not in ("quota_exceeded", "model_unavailable"):
                    raise
                last = e
        assert last is not None
        raise ProviderError("quota_exceeded", "The AI provider's free-tier quota is used up for every allowed model. "
                            "Deterministic verification, bounds and worlds still work; AI features will return later.", 429)

    def _post_one(self, model: str, body: dict) -> tuple[dict, float]:
        if not self.configured:
            raise ProviderError("missing_credentials", "No AI provider key is configured on the server (GEMINI_API_KEY).", 503)
        if not self.limiter.acquire():
            if self.limiter.last_refusal == "day":
                raise ProviderError("quota_exceeded", "This server's daily AI request cap is used up. Deterministic verification, bounds and worlds still work; saved AI results remain available.", 429)
            raise ProviderError("rate_limited", "The shared AI request limit was reached. Please retry in a minute.", 429)
        url = f"{GEMINI_BASE}/models/{model}:generateContent"
        last: Optional[ProviderError] = None
        for attempt in range(self.max_retries + 1):
            start = time.perf_counter()
            try:
                r = self._http().post(url, json=body, headers={"x-goog-api-key": self._key, "content-type": "application/json"})
            except httpx.TimeoutException:
                last = ProviderError("timeout", f"The AI provider did not respond within {self.timeout:.0f} seconds.", 504)
                continue
            except httpx.HTTPError:
                last = ProviderError("provider_error", "Could not reach the AI provider.", 502)
                continue
            elapsed = (time.perf_counter() - start) * 1000
            if r.status_code == 200:
                try:
                    return r.json(), elapsed
                except ValueError:
                    raise ProviderError("invalid_response", "The AI provider returned a non-JSON response.") from None
            if r.status_code == 429 and ("per day" in r.text.lower() or "perday" in r.text.lower()):
                raise ProviderError("quota_exceeded", f"Daily AI quota reached for {model}.", 429)
            if r.status_code == 429:
                last = ProviderError("rate_limited", "The AI provider rate limit or quota was reached. Please retry shortly.", 429)
                time.sleep(min(8.0, 1.5 * (2 ** attempt)))
                continue
            if r.status_code in (500, 502, 503, 504):
                last = ProviderError("provider_error", f"The AI provider is temporarily unavailable (HTTP {r.status_code}).", 502)
                time.sleep(1.0 * (attempt + 1))
                continue
            if r.status_code in (401, 403):
                raise ProviderError("missing_credentials", "The AI provider rejected the server's credentials.", 503)
            if r.status_code == 404:
                raise ProviderError("model_unavailable", f"Model '{model}' is not available to this API key.", 400)
            raise ProviderError("provider_error", f"The AI provider returned HTTP {r.status_code}.", 502)
        assert last is not None
        raise last

    @staticmethod
    def _usage(resp: dict) -> dict[str, int]:
        u = resp.get("usageMetadata") or {}
        return {"prompt_tokens": int(u.get("promptTokenCount", 0)), "output_tokens": int(u.get("candidatesTokenCount", 0)),
                "thinking_tokens": int(u.get("thoughtsTokenCount", 0)), "total_tokens": int(u.get("totalTokenCount", 0))}

    @staticmethod
    def _candidate(resp: dict) -> dict:
        cands = resp.get("candidates") or []
        if not cands:
            fb = (resp.get("promptFeedback") or {}).get("blockReason")
            raise ProviderError("invalid_response", f"The AI provider returned no answer{f' (blocked: {fb})' if fb else ''}.")
        return cands[0]

    def generate_json(self, system: str, user: str, schema: dict, model: Optional[str] = None) -> AIResponse:
        m = self._resolve_model(model)
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {**self._temp(), "responseMimeType": "application/json", "responseSchema": schema},
        }
        resp, ms = self._post(m, body)
        cand = self._candidate(resp)
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            raise ProviderError("invalid_response", "The AI provider returned malformed JSON.") from None
        return AIResponse(data=data, raw_text=text, model=resp.get("modelVersion", m), usage=self._usage(resp), latency_ms=ms)

    def chat_with_tools(self, system: str, contents: list[dict], tools: list[dict], model: Optional[str] = None) -> AIResponse:
        m = self._resolve_model(model)
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": contents,
            "tools": [{"functionDeclarations": tools}],
            "toolConfig": {"functionCallingConfig": {"mode": "ANY"}},
            "generationConfig": self._temp(),
        }
        resp, ms = self._post(m, body)
        cand = self._candidate(resp)
        return AIResponse(data=cand.get("content") or {}, raw_text="", model=resp.get("modelVersion", m), usage=self._usage(resp), latency_ms=ms)

    def _temp(self) -> dict:
        return {} if self.temperature is None else {"temperature": self.temperature}

    def check(self) -> dict:
        """List models, then make one tiny real generation call on the configured model.

        Listing alone is not enough: some listed models reject generation for new API keys."""
        if not self.configured:
            return {"ok": False, "kind": "missing_credentials", "message": "GEMINI_API_KEY is not set on the server."}
        try:
            r = self._http().get(f"{GEMINI_BASE}/models", headers={"x-goog-api-key": self._key}, params={"pageSize": 200})
        except httpx.HTTPError:
            return {"ok": False, "kind": "provider_error", "message": "Could not reach the AI provider."}
        if r.status_code != 200:
            return {"ok": False, "kind": "provider_error", "message": f"Provider returned HTTP {r.status_code}."}
        names = [md.get("name", "").removeprefix("models/") for md in r.json().get("models", [])
                 if "generateContent" in md.get("supportedGenerationMethods", [])]
        listed = [n for n in names if n in self.allowed_models]
        try:
            probe = self.generate_json("Reply with the requested JSON only.", "Return ok = true.",
                                       {"type": "OBJECT", "properties": {"ok": {"type": "BOOLEAN"}}, "required": ["ok"]})
        except ProviderError as e:
            return {"ok": False, "kind": e.kind, "message": e.message, "available_models": listed}
        return {"ok": True, "available_models": listed or names[:10], "configured_model_available": True,
                "model": probe.model, "latency_ms": round(probe.latency_ms, 1)}


_provider: Optional[AIProvider] = None


def get_provider() -> AIProvider:
    global _provider
    if _provider is None:
        _provider = GeminiProvider()
    return _provider


def set_provider(p: Optional[AIProvider]) -> None:
    """Test hook."""
    global _provider
    _provider = p
