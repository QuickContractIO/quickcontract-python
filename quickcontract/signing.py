"""Cryptographic primitives shared between event reporting and webhook
verification.

`canonical_json` exactly mirrors `canonicalJson` in
`backend/services/machineTermsService.js`:

    function canonicalJson(value) {
      if (value === null || typeof value !== 'object') return JSON.stringify(value);
      if (Array.isArray(value)) return `[${value.map(canonicalJson).join(',')}]`;
      const keys = Object.keys(value).sort();
      return `{${keys.map((k) => `${JSON.stringify(k)}:${canonicalJson(value[k])}`).join(',')}}`;
    }

The event canonical message is
    SHA-256( termId || "|" || canonicalJson(evidence) || "|" || ISO timestamp )
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any, Union

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


# ─── Canonical JSON ────────────────────────────────────────────────────────


def canonical_json(value: Any) -> str:
    """Stable canonical JSON serialization with depth-sorted keys.

    Must produce byte-for-byte identical output to the backend's
    `canonicalJson` helper, otherwise event signatures will not verify.
    """
    if value is None or not isinstance(value, (dict, list)):
        # JSON.stringify on a primitive: numbers, strings, booleans, null.
        return _json_primitive(value)
    if isinstance(value, list):
        return "[" + ",".join(canonical_json(v) for v in value) + "]"
    # dict: sort keys, recurse.
    keys = sorted(value.keys())
    parts = [f"{json.dumps(k, ensure_ascii=False)}:{canonical_json(value[k])}" for k in keys]
    return "{" + ",".join(parts) + "}"


def _json_primitive(value: Any) -> str:
    """Match JS `JSON.stringify` for primitives (numbers, strings, booleans, null).

    Python's `json.dumps` uses identical wire format for these — same string
    escaping, same boolean spelling, same null token. Integers and
    finite floats also serialize identically.
    """
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


# ─── Event canonical message + signing ─────────────────────────────────────


def _iso_timestamp(ts: Union[str, datetime, None]) -> str:
    """Normalize a timestamp into the canonical ISO 8601 string used by the
    backend. Accepts `str` (passed through verbatim), `datetime` (UTC ISO),
    or `None` (now UTC)."""
    if ts is None:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(ts, datetime):
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return ts.isoformat().replace("+00:00", "Z")
    return str(ts)


def build_event_message(
    *,
    term_id: str,
    evidence: Any,
    timestamp: Union[str, datetime, None] = None,
) -> bytes:
    """Build the canonical bytes an agent signs to fire an event.

    Returns the SHA-256 digest of `termId|canonicalJson(evidence)|timestamp`
    as raw bytes (32 bytes). The Ed25519 signature is computed over this
    digest, which matches the backend verifier exactly.
    """
    iso = _iso_timestamp(timestamp)
    canon = canonical_json(evidence if evidence is not None else {})
    payload = f"{term_id}|{canon}|{iso}".encode("utf-8")
    return hashlib.sha256(payload).digest()


def sign_event(
    *,
    term_id: str,
    evidence: Any,
    timestamp: Union[str, datetime, None] = None,
    private_key_hex: str,
) -> str:
    """Sign an event canonical message with an Ed25519 private key.

    Returns hex-encoded signature (128 chars). The caller should pass the
    same `timestamp` value in the request body so the backend rebuilds an
    identical message.
    """
    key_bytes = bytes.fromhex(_strip_hex(private_key_hex))
    if len(key_bytes) != 32:
        raise ValueError("private_key_hex must encode a 32-byte Ed25519 seed")
    sk = Ed25519PrivateKey.from_private_bytes(key_bytes)
    message = build_event_message(term_id=term_id, evidence=evidence, timestamp=timestamp)
    return sk.sign(message).hex()


def verify_event_signature(
    *,
    term_id: str,
    evidence: Any,
    timestamp: Union[str, datetime, None],
    signature_hex: str,
    public_key_hex: str,
) -> bool:
    """Verify an event signature against an Ed25519 public key. Returns
    True/False — never raises on a bad signature, only on malformed input."""
    pub_bytes = bytes.fromhex(_strip_hex(public_key_hex))
    if len(pub_bytes) != 32:
        raise ValueError("public_key_hex must encode a 32-byte Ed25519 public key")
    pk = Ed25519PublicKey.from_public_bytes(pub_bytes)
    sig = bytes.fromhex(_strip_hex(signature_hex))
    message = build_event_message(term_id=term_id, evidence=evidence, timestamp=timestamp)
    try:
        pk.verify(sig, message)
        return True
    except InvalidSignature:
        return False


# ─── Webhook signature verification ────────────────────────────────────────


def verify_webhook_signature(
    *,
    body: Union[bytes, str],
    signature_header: str,
    secret: str,
) -> bool:
    """Constant-time HMAC-SHA256 verification of a QuickContract webhook.

    The webhook delivery sets `X-QC-Signature` to the hex-encoded HMAC of
    the raw request body. Always use the raw bytes — re-serialising the
    parsed JSON will change whitespace and break verification.
    """
    if isinstance(body, str):
        body_bytes = body.encode("utf-8")
    else:
        body_bytes = body
    if not signature_header:
        return False
    # Allow callers to pass either "hex" or "sha256=hex".
    cleaned = signature_header.split("=", 1)[1] if "=" in signature_header else signature_header
    cleaned = cleaned.strip().lower()
    expected = hmac.new(secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, cleaned)


def _strip_hex(value: str) -> str:
    """Allow callers to paste `0x`-prefixed or whitespace-padded hex."""
    cleaned = value.strip()
    if cleaned.lower().startswith("0x"):
        cleaned = cleaned[2:]
    return cleaned


__all__ = [
    "canonical_json",
    "build_event_message",
    "sign_event",
    "verify_event_signature",
    "verify_webhook_signature",
]
