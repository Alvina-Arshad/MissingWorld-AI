"""Ed25519 certificate signing. The private seed is read only from the MW_SIGNING_KEY environment
variable (base64 of 32 bytes) and never leaves this module. Without it, certificates are issued
unsigned and say so; the mathematics in them is verifiable either way."""
from __future__ import annotations

import base64
import os
from functools import lru_cache
from typing import Optional

from . import verify_certificate as V


@lru_cache(maxsize=1)
def _key():
    raw = os.environ.get("MW_SIGNING_KEY", "").strip()
    if not raw:
        return None
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization as s
    try:
        seed = base64.b64decode(raw, validate=True)
        k = Ed25519PrivateKey.from_private_bytes(seed)
    except ValueError:
        return None          # misconfigured: issue unsigned rather than crash; /api/certificates/signing-key reports it
    pub = k.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)
    return k, pub


def reset() -> None:
    _key.cache_clear()


def info() -> dict:
    k = _key()
    configured = bool(os.environ.get("MW_SIGNING_KEY", "").strip())
    if k is None:
        return {"configured": configured, "valid": False, "algorithm": "ed25519", "key_id": None, "public_key": None, "official": False,
                "note": "Signing key is not valid base64 of 32 bytes." if configured else "No signing key configured: certificates are issued unsigned."}
    pub = base64.b64encode(k[1]).decode()
    kid = V.key_id(k[1])
    return {"configured": True, "valid": True, "algorithm": "ed25519", "key_id": kid, "public_key": pub,
            "official": V.OFFICIAL_KEYS.get(kid) == pub,
            "note": "Certificates are signed over their SHA-256 digest. The standalone verifier checks the signature and the key."}


def sign(cert: dict) -> dict:
    """Add an Ed25519 signature over the integrity digest (in place). No-op without a key."""
    k = _key()
    if k is None:
        return cert
    priv, pub = k
    msg = V.SIGNATURE_CONTEXT + cert["integrity"]["digest"].encode()
    cert["integrity"]["signature"] = {"algorithm": "ed25519", "key_id": V.key_id(pub), "public_key": base64.b64encode(pub).decode(),
                                      "value": base64.b64encode(priv.sign(msg)).decode(), "signed": "SIGNATURE_CONTEXT + digest (UTF-8 hex)"}
    return cert
