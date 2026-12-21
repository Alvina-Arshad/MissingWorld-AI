"""Proof certificates: standalone verifier, proof objects, tampering, API."""
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.certificates import issue
from app.certificates import verify_certificate as V
from app.engines import adversarial as adv
from app.engines import decision as dec
from app.engines import multiclaim as mc
from app.main import app

VERIFIER = Path(V.__file__)


def mc_cert(pid="employee-contradiction"):
    s = mc.preset(pid)
    return issue.multiclaim_certificate(s, mc.solve(s))


def run_cli(tmp_path, cert, *flags):
    """Run the verifier as a standalone script from an empty folder (-I: no app imports possible)."""
    d = tmp_path / "pkg"
    d.mkdir(exist_ok=True)
    shutil.copy(VERIFIER, d / "verify_certificate.py")
    (d / "certificate.json").write_text(json.dumps(cert))
    return subprocess.run([sys.executable, "-I", str(d / "verify_certificate.py"), str(d / "certificate.json"), *flags],
                          capture_output=True, text=True, cwd=d, timeout=120)


def test_verifier_is_standard_library_only():
    src = VERIFIER.read_text()
    imports = {l.split()[1].split(".")[0] for l in src.splitlines() if l.startswith(("import ", "from ")) and "__future__" not in l}
    assert imports <= {"base64", "hashlib", "itertools", "json", "math", "re", "sys", "fractions"}


def test_employee_conflict_has_checked_farkas_proof(tmp_path):
    c = mc_cert()
    sub = c["result"]["substantive_conflict"]
    assert set(sub["claims"]) == {"eng_n", "ops_n", "ops_rate", "overall"} and sub["farkas"]
    out = V.verify(c)
    lv = {x["check"]: x["level"] for x in out["checks"]}
    assert lv[f"claims {sub['claims']} conflict even with fractional counts"] == "independently_checked_proof"
    assert any(v == "not_independently_checked" for v in lv.values())     # minimum cardinality is solver-only
    r = run_cli(tmp_path, c)
    assert r.returncode == 3 and "independently_checked_proof" in r.stdout


def test_consistent_preset_fully_verified_exit_0(tmp_path):
    c = mc_cert("consistent")
    assert V.verify(c)["status"] == "verified"
    assert run_cli(tmp_path, c).returncode == 0


def test_tampering_detected_with_and_without_reseal(tmp_path):
    c = mc_cert()
    t = copy.deepcopy(c)
    t["result"]["repair"]["objective"] = "60"
    assert run_cli(tmp_path, t).returncode == 1
    out = V.verify(t)
    assert out["checks"][0]["level"] == "failed"                         # digest
    f = issue.reseal(t)
    out = V.verify(f)
    assert out["checks"][0]["level"] != "failed" and out["status"] == "failed"   # arithmetic catches it


def test_forged_farkas_multiplier_rejected():
    c = mc_cert()
    fk = c["result"]["substantive_conflict"]["farkas"]
    k = next(iter(fk))
    fk[k] = str(V.Q(fk[k]) * 3)
    assert V.verify(issue.reseal(c))["status"] == "failed"


def test_farkas_checker_rejects_non_contradictions():
    rows = [V.row("a", {"x": 1}, -5, "<="), V.row("b", {"x": -1}, 2, "<=")]       # x <= 5, x >= 2: feasible
    ok, _ = V.check_farkas(rows, {"a": "1", "b": "1"})
    assert not ok
    rows = [V.row("a", {"x": 1}, -2, "<="), V.row("b", {"x": -1}, 5, "<=")]       # x <= 2, x >= 5
    assert V.check_farkas(rows, {"a": "1", "b": "1"})[0]
    assert not V.check_farkas(rows, {"a": "-1", "b": "1"})[0]                     # negative multiplier
    assert issue.farkas(rows) is not None
    assert issue.farkas([V.row("a", {"x": 1}, -5, "<=")]) is None


def test_feasible_witness_alone_does_not_claim_optimality():
    p = adv.AdvProblem(N=12, y=4, groups=[{"name": "a", "m": 4, "observed_n": 3, "observed_y": 2, "weight": 2},
                                          {"name": "b", "m": 3, "observed_n": 0, "observed_y": 0}],
                       conditions=[{"label": "overall", "op": ">=", "threshold": "1/2"}], reference={"a": 3, "b": 2},
                       objective="min_weighted_change")
    out = V.verify(issue.adversarial_certificate(p, adv.solve(p)))
    assert out["status"] == "unverified_parts"
    assert any("optimal" in x["check"] and x["level"] == "not_independently_checked" for x in out["checks"])


def test_min_changes_optimality_proved_by_bound():
    p = adv.AdvProblem(N=12, y=4, groups=[{"name": "a", "m": 4, "observed_n": 3, "observed_y": 2},
                                          {"name": "b", "m": 3, "observed_n": 0, "observed_y": 0}],
                       conditions=[{"label": "overall", "op": ">=", "threshold": "1/2"}], reference={"a": 3, "b": 2},
                       objective="min_changes")
    out = V.verify(issue.adversarial_certificate(p, adv.solve(p)))
    assert out["status"] == "verified"
    assert any(x["level"] == "independently_checked_proof" and "minimum" in x["check"] for x in out["checks"])


def test_decision_certificate_exhaustive_and_tamper():
    p = dec.DProblem(N=10, y=3, groups=[{"name": "a", "m": 4, "cost": 3}], threshold="1/2", fixed_false_approve=100, fixed_false_reject=40)
    c = issue.decision_certificate(p, dec.solve(p))
    out = V.verify(c)
    assert out["status"] == "verified" and any(x["level"] == "exhaustively_checked" for x in out["checks"])
    t = copy.deepcopy(c)
    t["result"]["recommended"] = "reject"
    assert V.verify(issue.reseal(t))["status"] == "failed"


def test_malformed_exit_2(tmp_path):
    r = run_cli(tmp_path, {"schema": "something-else"})
    assert r.returncode == 2


def test_certificate_contains_no_source_quotes_by_default():
    c = mc_cert()
    assert all(cl["source"] is None for cl in c["problem"]["claims"])
    assert "A hash is an integrity mechanism, not a digital signature" in c["integrity"]["note"]


@pytest.mark.parametrize("pid", list(mc.PRESETS))
def test_every_preset_certificate_passes(pid):
    assert V.verify(mc_cert(pid))["status"] in ("verified", "unverified_parts")


def test_api_issue_verify_package():
    import io
    import zipfile
    with TestClient(app) as c:
        h = {"X-MW-Session": "cert-api-1"}
        spec = c.get("/api/multiclaim/presets/employee-contradiction").json()
        spec.pop("summary", None)
        cert = c.post("/api/certificates/multiclaim", json={"spec": spec}, headers=h).json()
        assert c.post("/api/certificates/verify", json=cert).json()["status"] == "unverified_parts"
        z = c.post("/api/certificates/package", json=cert)
        names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
        assert set(names) == {"certificate.json", "verify_certificate.py", "README.md", "requirements.txt", "report.md"}
        assert c.get("/api/certificates/verifier.py").text.startswith("#!/usr/bin/env python3")
        ex = c.get("/api/certificates/examples").json()
        assert c.post("/api/certificates/verify", json=ex["altered_and_resealed"]["certificate"]).json()["status"] == "failed"
        big = {"schema": V.SCHEMA, "pad": "x" * 700_000}
        assert c.post("/api/certificates/verify", json=big).status_code == 413
        kinds = [e["kind"] for e in c.get("/api/replay/timeline", headers=h).json()["events"]]
        assert "certificate_issued" in kinds


def test_published_verifier_copy_matches_source():
    docs = Path(__file__).resolve().parents[2] / "docs" / "certificates" / "verify_certificate.py"
    assert docs.read_text() == VERIFIER.read_text()
