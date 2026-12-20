"""Public-deployment guarantees: session isolation, header-less requests,
concurrent users and endpoint hardening."""
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app.data.store import STORE
from app.main import app

CSV = b"id,out\n1,yes\n2,no\n3,yes\n"


def demo_request(c):
    d = c.get("/api/demos/aldermoor").json()
    return {"claim": {**d["claim"], "status": "confirmed"}, "mapping": d["mapping"]}


def _upload(c, headers):
    r = c.post("/api/datasets", files={"file": ("private.csv", CSV, "text/csv")}, data={"role": "observed"}, headers=headers)
    assert r.status_code == 200
    return r.json()["id"]


def test_sessions_never_see_each_others_uploads():
    a, b = {"X-MW-Session": "session-alpha-0001"}, {"X-MW-Session": "session-bravo-0002"}
    with TestClient(app) as c:
        did = _upload(c, a)
        doc = c.post("/api/documents/text", json={"text": "A private note.", "label": "note"}, headers=a).json()["id"]
        assert did in [d["id"] for d in c.get("/api/datasets", headers=a).json()]
        assert did not in [d["id"] for d in c.get("/api/datasets", headers=b).json()]
        assert doc not in [d["id"] for d in c.get("/api/documents", headers=b).json()]
        for path in (f"/api/datasets/{did}", f"/api/documents/{doc}"):
            assert c.get(path, headers=b).status_code == 404
        assert c.delete(f"/api/datasets/{did}", headers=b).status_code == 404
        assert c.patch(f"/api/datasets/{did}", json={"label": "x"}, headers=b).status_code == 404
        # analysis in session B cannot use A's dataset
        req = demo_request(c)
        req["mapping"] = {**req["mapping"], "observed_dataset_id": did}
        r = c.post("/api/analysis", json=req, headers=b)
        assert r.status_code == 422 and "no longer available" in r.json()["message"]
        # B clearing its session leaves A intact
        c.delete("/api/session", headers=b)
        assert c.get(f"/api/datasets/{did}", headers=a).status_code == 200
        c.delete("/api/session", headers=a)


def test_headerless_requests_share_nothing():
    with TestClient(app) as c:
        did = _upload(c, {})
        # a second header-less request (or any other client) cannot reach it
        assert c.get(f"/api/datasets/{did}").status_code == 404
        assert did not in [d["id"] for d in c.get("/api/datasets").json()]
        assert c.get(f"/api/datasets/{did}", headers={"X-MW-Session": "session-alpha-0001"}).status_code == 404


def test_invalid_session_headers_are_not_honoured():
    with TestClient(app) as c:
        for bad in ("short", "x" * 65, "../../etc/passwd", "a b c d e f g h", "ephemeral-1234567890"):
            h = {"X-MW-Session": bad}
            did = c.post("/api/datasets", files={"file": ("p.csv", CSV, "text/csv")}, data={"role": "observed"}, headers=h)
            if did.status_code == 200:
                assert c.get(f"/api/datasets/{did.json()['id']}", headers=h).status_code == 404, bad


def test_ai_endpoints_require_a_session():
    with TestClient(app) as c:
        r = c.post("/api/ai/extract", json={"document_id": "doc-aldermoor-report", "consent": True})
        assert r.status_code == 400 and r.json()["error"] == "session_required"


def test_headerless_sessions_are_not_stored():
    with TestClient(app) as c:
        before = STORE.session_count()
        for _ in range(25):
            c.get("/api/datasets")
        assert STORE.session_count() == before


def test_concurrent_users_get_correct_isolated_results():
    """16 users at once, each with their own upload and the shared demo."""
    def user(i):
        h = {"X-MW-Session": f"concurrent-user-{i:04d}"}
        with TestClient(app) as c:
            did = _upload(c, h)
            req = demo_request(c)
            r = c.post("/api/analysis", json=req, headers=h).json()
            own = [d["id"] for d in c.get("/api/datasets", headers=h).json() if not d["builtin"]]
            c.delete("/api/session", headers=h)
            return r["bounds"]["lower"], r["bounds"]["upper"], r["counterexample"]["required_positive_missing"], own == [did]

    with ThreadPoolExecutor(max_workers=16) as ex:
        results = list(ex.map(user, range(48)))
    assert all(lo == 0.196 and hi == 0.996 and req == 604 and iso for lo, hi, req, iso in results)


def test_hardening_headers_and_sanitised_errors():
    with TestClient(app) as c:
        r = c.get("/api/health")
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert r.headers["X-Frame-Options"] == "SAMEORIGIN"
        assert r.headers["Referrer-Policy"] == "no-referrer"
        assert r.headers["content-type"].startswith("application/json")
        # unknown API routes are JSON 404s, never the SPA's HTML
        r = c.get("/api/does-not-exist")
        assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
        # oversized declared bodies are refused before parsing
        r = c.post("/api/documents/text", content=b"{}", headers={"content-length": str(50 * 1024 * 1024), "Content-Type": "application/json"})
        assert r.status_code == 413
        # path traversal through the SPA fallback never serves files outside the build
        r = c.get("/..%2F..%2Fbackend%2Fapp%2Fmain.py")
        assert "load_env_file" not in r.text
