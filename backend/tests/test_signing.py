"""Ed25519 certificate signatures: RFC 8032 vectors, cross-check with `cryptography`, authenticity outcomes."""
import base64
import copy
import json
import subprocess
import sys

import pytest
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from app.certificates import issue, signing
from app.certificates import verify_certificate as V
from app.engines import multiclaim as mc
from tests.test_certificates import mc_cert      # imports the app (and its .env loader) before any test edits the environment

# RFC 8032 section 7.1, TEST 1 and TEST 2: (secret, public, message, signature)
RFC = [("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60", "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
        "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
       ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb", "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
        "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00")]


@pytest.mark.parametrize("sk,pk,msg,sig", RFC)
def test_rfc8032_vectors(sk, pk, msg, sig):
    pk, msg, sig = bytes.fromhex(pk), bytes.fromhex(msg), bytes.fromhex(sig)
    assert V.ed25519_verify(pk, msg, sig)
    assert not V.ed25519_verify(pk, msg + b"x", sig)
    bad = bytearray(sig); bad[5] ^= 1
    assert not V.ed25519_verify(pk, msg, bytes(bad))
    # the library used by the server produces the same signature (Ed25519 is deterministic)
    k = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(sk))
    assert k.sign(msg) == sig


def test_pure_python_verifier_agrees_with_library_on_random_keys():
    for i in range(12):
        k = Ed25519PrivateKey.generate()
        pub = k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
        m = f"message {i}".encode() * i
        assert V.ed25519_verify(pub, m, k.sign(m))
        assert not V.ed25519_verify(pub, m + b"!", k.sign(m))


def test_malformed_inputs_rejected_not_crashing():
    assert not V.ed25519_verify(b"\x00" * 31, b"", b"\x00" * 64)
    assert not V.ed25519_verify(b"\xff" * 32, b"", b"\x00" * 64)
    assert not V.ed25519_verify(bytes.fromhex(RFC[0][1]), b"", b"\xff" * 64)     # s >= group order


@pytest.fixture
def test_key(monkeypatch):
    k = Ed25519PrivateKey.generate()
    seed = k.private_bytes(ser.Encoding.Raw, ser.PrivateFormat.Raw, ser.NoEncryption())
    monkeypatch.setenv("MW_SIGNING_KEY", base64.b64encode(seed).decode())
    signing.reset()
    yield base64.b64encode(k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)).decode()
    signing.reset()




def _issue():
    return mc_cert()


def test_unsigned_by_default(monkeypatch):
    monkeypatch.delenv("MW_SIGNING_KEY", raising=False)
    signing.reset()
    c = _issue()
    assert "signature" not in c["integrity"]
    out = V.verify(c)
    assert out["authenticity"]["status"] == "unsigned" and out["exit_code"] in (0, 3)


def test_signed_with_unlisted_key_is_valid_but_not_official(test_key):
    c = _issue()
    assert c["integrity"]["signature"]["algorithm"] == "ed25519"
    out = V.verify(c)
    assert out["authenticity"]["status"] == "signed_unknown_key"
    assert not any(x["check"] == "Ed25519 signature" for x in out["checks"])     # does not change the exit code
    out = V.verify(c, trusted_keys={V.key_id(base64.b64decode(test_key)): test_key})
    assert out["authenticity"]["status"] == "official"
    assert {"check": "Ed25519 signature", "level": "verified_signature"}.items() <= next(x for x in out["checks"] if x["check"] == "Ed25519 signature").items()


def test_resealed_tampering_breaks_the_signature(test_key):
    c = _issue()
    t = copy.deepcopy(c)
    t["summary"] = t["summary"] + " (edited)"
    t = issue.reseal(t)                       # digest recomputed: integrity check passes ...
    out = V.verify(t)
    assert out["authenticity"]["status"] == "invalid_signature" and out["exit_code"] == 1    # ... but the signature does not


def test_swapped_key_and_bad_blocks_fail(test_key):
    c = _issue()
    other = Ed25519PrivateKey.generate().public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    t = copy.deepcopy(c); t["integrity"]["signature"]["public_key"] = base64.b64encode(other).decode()
    assert V.verify(t)["authenticity"]["status"] == "invalid_signature"            # key id no longer matches
    t["integrity"]["signature"]["key_id"] = V.key_id(other)
    assert V.verify(t)["exit_code"] == 1                                           # signature does not verify under that key
    for bad in ({"algorithm": "rsa"}, {"algorithm": "ed25519", "public_key": "%%%", "value": "x"}, "nonsense"):
        t = copy.deepcopy(c); t["integrity"]["signature"] = bad
        assert V.verify(t)["exit_code"] == 1


def test_cli_trusted_key_flag(test_key, tmp_path):
    c = _issue()
    p = tmp_path / "c.json"; p.write_text(json.dumps(c))
    r = subprocess.run([sys.executable, "-I", V.__file__, str(p), "--trusted-key", test_key], capture_output=True, text=True)
    assert "Authenticity: official" in r.stdout and r.returncode in (0, 3)
    r = subprocess.run([sys.executable, "-I", V.__file__, str(p)], capture_output=True, text=True)
    assert "signed_unknown_key" in r.stdout
    r = subprocess.run([sys.executable, "-I", V.__file__, str(p), "--trusted-key"], capture_output=True, text=True)
    assert r.returncode == 2


def test_signing_key_endpoint_never_exposes_the_seed(test_key):
    from app.main import app
    import os
    info = TestClient(app).get("/api/certificates/signing-key").json()
    assert info["public_key"] == test_key and info["official"] is False
    assert os.environ["MW_SIGNING_KEY"] not in json.dumps(info)


def test_bad_key_configuration_issues_unsigned(monkeypatch):
    monkeypatch.setenv("MW_SIGNING_KEY", "not-base64!!")
    signing.reset()
    try:
        assert "signature" not in _issue()["integrity"]
        assert signing.info()["valid"] is False
    finally:
        signing.reset()


def test_official_key_in_verifier_is_well_formed():
    for kid, pub in V.OFFICIAL_KEYS.items():
        raw = base64.b64decode(pub, validate=True)
        assert len(raw) == 32 and V.key_id(raw) == kid


def test_local_official_key_if_configured():
    """With the deployment's own key configured (local .env / Render), certificates verify as official."""
    signing.reset()
    if not signing.info()["valid"]:
        pytest.skip("no signing key configured in this environment")
    c = _issue()
    assert V.verify(c)["authenticity"]["status"] == ("official" if signing.info()["official"] else "signed_unknown_key")


def test_certificates_survive_a_javascript_round_trip():
    """Found in production preparation: a decision certificate holding 250000.0 stopped matching its digest after
    the browser re-serialised it as 250000. Every certificate kind must serialise identically in Python and JS."""
    import re
    from fastapi.testclient import TestClient
    from app.main import app

    def js_like(o):            # what JSON.parse + JSON.stringify do to numbers
        if isinstance(o, float):
            return int(o) if o.is_integer() else o
        if isinstance(o, dict):
            return {k: js_like(v) for k, v in o.items()}
        if isinstance(o, list):
            return [js_like(v) for v in o]
        return o

    with TestClient(app) as c:
        h = {"X-MW-Session": "js-roundtrip-0001"}
        r = c.post("/api/investigations", json={"preset_id": "halvern", "mode": "reference", "auto_confirm": True}, headers=h).json()
        c.post(f"/api/investigations/{r['id']}/run", headers=h)
        c.post(f"/api/investigations/{r['id']}/repair", json={"option": {"type": "set_aside", "claim_id": "s15"}}, headers=h)
        c.post(f"/api/investigations/{r['id']}/run", headers=h)
        certs = c.get(f"/api/investigations/{r['id']}/certificates", headers=h).json()
        certs = certs.get("certificates", certs) if isinstance(certs, dict) else certs
        assert {x["name"] for x in certs} >= {"decision", "adversarial"}
        for x in certs:
            cert = js_like(x["certificate"])
            assert V.digest(cert) == cert["integrity"]["digest"], x["name"]
            assert V.verify(cert)["exit_code"] in (0, 3), x["name"]
            assert not re.search(r"\d\.0[,}\]]", json.dumps(x["certificate"])), x["name"]
