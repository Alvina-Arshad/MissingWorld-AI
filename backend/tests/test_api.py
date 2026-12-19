from fastapi.testclient import TestClient

from app.main import app

H = {"X-MW-Session": "test-session-1"}


def client():
    return TestClient(app)


def demo_request(c):
    d = c.get("/api/demos/aldermoor").json()
    claim = {**d["claim"], "status": "confirmed"}
    return {"claim": claim, "mapping": d["mapping"]}


def test_health_and_config_do_not_leak_secrets(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret-value")
    with client() as c:
        assert c.get("/api/health").json()["status"] == "ok"
        body = c.get("/api/config").text
        assert "super-secret-value" not in body


def test_demo_analysis_roundtrip():
    with client() as c:
        req = demo_request(c)
        r = c.post("/api/analysis", json=req, headers=H)
        assert r.status_code == 200
        j = r.json()
        assert j["counterexample"]["required_positive_missing"] == 604
        assert j["verdict"] == "Not established by supplied evidence"
        assert {n["kind"] for n in j["graph"]["nodes"]} >= {"claim", "dataset", "reference", "bounds", "verdict", "missing"}


def test_upload_validation_and_session_isolation():
    with client() as c:
        r = c.post("/api/datasets", files={"file": ("x.csv", b"id,id\n1,2\n", "text/csv")}, data={"role": "observed"}, headers=H)
        assert r.status_code == 422 and "Duplicate" in r.json()["message"]
        r = c.post("/api/datasets", files={"file": ("x.csv", b"id,out\n1,yes\n2,no\n", "text/csv")}, data={"role": "observed"}, headers=H)
        did = r.json()["id"]
        assert c.get(f"/api/datasets/{did}", headers=H).status_code == 200
        assert c.get(f"/api/datasets/{did}", headers={"X-MW-Session": "other"}).status_code == 404
        assert c.patch(f"/api/datasets/{did}", json={"label": "Renamed"}, headers=H).json()["label"] == "Renamed"
        assert c.delete("/api/datasets/demo-aldermoor-survey", headers=H).status_code == 403
        assert c.delete(f"/api/datasets/{did}", headers=H).status_code == 200
        assert c.delete("/api/session", headers=H).status_code == 200


def test_ai_requires_consent_and_credentials(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    from app.ai import provider
    provider.set_provider(None)
    with client() as c:
        r = c.post("/api/ai/extract", json={"document_id": "doc-aldermoor-report", "consent": False}, headers=H)
        assert r.status_code == 400 and r.json()["error"] == "consent_required"
        r = c.post("/api/ai/extract", json={"document_id": "doc-aldermoor-report", "consent": True}, headers=H)
        assert r.status_code == 503 and r.json()["error"] == "missing_credentials"
        d = c.post("/api/ai/extract/disclosure", json={"document_id": "doc-aldermoor-report", "observed_dataset_id": "demo-aldermoor-survey"}, headers=H).json()
        assert d["rows_sent"] == 0
    provider.set_provider(None)


def test_agent_falls_back_to_planner_without_ai(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    from app.ai import provider
    provider.set_provider(None)
    with client() as c:
        req = demo_request(c)
        r = c.post("/api/agent/run", json={"analysis": req, "consent": True}, headers=H).json()
        assert r["mode"] == "deterministic_planner" and r["live_ai"] is False
        unconfirmed = {**req, "claim": {**req["claim"], "status": "proposed"}}
        assert c.post("/api/agent/run", json={"analysis": unconfirmed}, headers=H).status_code == 422


def test_reports_and_exports():
    with client() as c:
        req = demo_request(c)
        rep = c.post("/api/report", json={"analysis": req, "document_id": "doc-aldermoor-report"}, headers=H).json()
        assert rep["sections"]["verdict"]["verdict"].startswith("Not established")
        assert "not a statistical" in rep["disclaimer"]
        md = c.post("/api/report/markdown", json={"analysis": req}, headers=H).text
        assert "604" in md and "identification bounds, not confidence intervals" in md
        csv = c.post("/api/export/worlds.csv", json=req, headers=H).text
        assert "boundary_satisfy" in csv
        rec = c.post("/api/export/world/boundary_satisfy.csv", json=req, headers=H).text.splitlines()
        assert len(rec) == 1 + 1000
        hyp = [l for l in rec if "HYPOTHETICAL" in l]
        assert len(hyp) == 800 and sum(",positive," in l for l in hyp) == 604


def test_uci_ground_truth_and_report():
    with client() as c:
        d = c.get("/api/demos/uci-mnar").json()
        req = {"claim": {**d["claim"], "status": "confirmed"}, "mapping": d["mapping"]}
        gt = c.get("/api/demos/uci-mnar/ground-truth").json()
        res = c.post("/api/analysis", json=req, headers=H).json()
        assert res["bounds"]["lower"] <= gt["true_rate"] <= res["bounds"]["upper"]
        rep = c.post("/api/report", json={"analysis": req, "demo_id": "uci-mnar"}, headers=H).json()
        assert rep["sections"]["controlled_experiment"]["within_bounds"] is True


def test_errors_are_sanitised():
    with client() as c:
        r = c.post("/api/analysis", json={"claim": {"id": "x"}, "mapping": {}}, headers=H)
        assert r.status_code == 422 and "Traceback" not in r.text
        r = c.post("/api/analysis", json={"claim": {"id": "x", "text": "t", "claim_type": "proportion", "scope": "respondents",
                                                    "outcome": {"column": "nope", "positive_values": ["Yes"]}},
                                          "mapping": {"observed_dataset_id": "demo-aldermoor-survey"}}, headers=H)
        assert r.status_code == 422 and "does not exist" in r.json()["message"]


def test_csv_cells_cannot_start_formulas():
    from app.report import _safe_cell
    for bad in ("=SUM(A1)", "+1", "-2+3", "@cmd", "\t=1"):
        assert not _safe_cell(bad).startswith(("=", "+", "-", "@", "\t"))
    assert _safe_cell("Engineering") == "Engineering"
