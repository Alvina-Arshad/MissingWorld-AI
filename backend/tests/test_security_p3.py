"""P3 hardening: CSP, rate limiting, in-flight cap, client identity, malformed headers."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import LIMITS, Limits, is_heavy

client = TestClient(app)


def test_csp_and_headers_on_api_and_spa():
    for path in ("/api/health", "/"):
        r = client.get(path)
        csp = r.headers["content-security-policy"]
        assert "default-src 'self'" in csp and "script-src 'self'" in csp and "frame-ancestors 'self'" in csp
        assert "unsafe-eval" not in csp and "object-src 'none'" in csp
        assert r.headers["x-content-type-options"] == "nosniff"
        assert "permissions-policy" in r.headers


def test_docs_get_their_own_policy():
    r = client.get("/api/docs")
    assert "cdn.jsdelivr.net" in r.headers["content-security-policy"]
    assert "cdn.jsdelivr.net" not in client.get("/api/health").headers["content-security-policy"]


def test_malformed_content_length_rejected():
    r = client.post("/api/analysis", content=b"{}", headers={"content-length": "abc", "content-type": "application/json"})
    assert r.status_code == 400


def test_heavy_classification():
    assert is_heavy("POST", "/api/investigations/abc/advance")
    assert is_heavy("POST", "/api/multiclaim/solve")
    assert not is_heavy("GET", "/api/investigations/presets")
    assert not is_heavy("POST", "/api/health")


def test_rate_limit_per_session_returns_429(monkeypatch):
    monkeypatch.setattr(LIMITS, "per_minute", 3)
    monkeypatch.setattr(LIMITS, "_hits", {})
    h = {"X-MW-Session": "ratelimit-test-0001"}
    codes = [client.post("/api/compiler/compile", json={}, headers=h).status_code for _ in range(5)]
    assert codes[:3].count(429) == 0 and codes[3] == 429 and codes[4] == 429
    r = client.post("/api/compiler/compile", json={}, headers=h)
    assert int(r.headers["retry-after"]) >= 1 and r.json()["error"] == "rate_limited"
    # another session is unaffected
    assert client.post("/api/compiler/compile", json={}, headers={"X-MW-Session": "ratelimit-test-0002"}).status_code != 429


def test_inflight_cap_returns_503(monkeypatch):
    monkeypatch.setattr(LIMITS, "max_inflight", 1)
    monkeypatch.setattr(LIMITS, "inflight", 1)          # simulate one request already running
    monkeypatch.setattr(LIMITS, "queue_seconds", 0.2)
    r = client.post("/api/compiler/compile", json={}, headers={"X-MW-Session": "inflight-test-0001"})
    assert r.status_code == 503 and r.json()["error"] == "server_busy"
    monkeypatch.setattr(LIMITS, "inflight", 0)
    assert client.post("/api/compiler/compile", json={}, headers={"X-MW-Session": "inflight-test-0001"}).status_code != 503


def test_inflight_released_after_errors():
    before = LIMITS.inflight
    for _ in range(5):
        client.post("/api/compiler/compile", json={"bad": True})
    assert LIMITS.inflight == before


class _H(dict):
    def get(self, k, d=None):
        return super().get(k.lower(), d)


def test_forwarded_for_ignored_unless_trusted():
    lim = Limits()
    lim.trust_proxy = False
    keys = lim.client_keys(_H({"x-forwarded-for": "1.2.3.4"}), "10.0.0.1")
    assert keys == ["ip:10.0.0.1"]
    lim.trust_proxy = True
    # left-most entries are client-supplied; only the proxy-appended right-most one is used
    assert lim.client_keys(_H({"x-forwarded-for": "6.6.6.6, 203.0.113.9"}), "10.0.0.1") == ["ip:203.0.113.9"]


def test_invalid_session_header_not_used_as_key():
    lim = Limits()
    assert lim.client_keys(_H({"x-mw-session": "../../etc"}), "10.0.0.1") == ["ip:10.0.0.1"]
    assert lim.client_keys(_H({"x-mw-session": "x" * 200}), None) == []


def test_requests_queue_for_a_slot_instead_of_failing(monkeypatch):
    import threading, time
    monkeypatch.setattr(LIMITS, "max_inflight", 1)
    monkeypatch.setattr(LIMITS, "inflight", 1)
    threading.Timer(0.3, LIMITS.leave).start()          # the running request finishes shortly
    t = time.monotonic()
    r = client.post("/api/compiler/compile", json={}, headers={"X-MW-Session": "queue-test-00001"})
    assert r.status_code != 503 and time.monotonic() - t >= 0.25


@pytest.mark.skipif(not __import__("app.main", fromlist=["STATIC"]).STATIC.exists(), reason="frontend not built")
def test_index_html_is_revalidated_so_redeploys_are_picked_up():
    for path in ("/", "/investigate", "/index.html"):
        r = client.get(path)
        assert r.status_code == 200 and "text/html" in r.headers["content-type"]
        assert r.headers.get("cache-control") == "no-cache", path
