"""Pure-function unit tests for `quickcontract.signing`.

No network. The canonical-JSON ordering invariant is the contract that
must match the backend's `canonicalJson`; if it drifts, every Ed25519
event signature verifies as invalid even though the bytes look right.
"""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from quickcontract.signing import (
    build_event_message,
    canonical_json,
    sign_event,
    verify_event_signature,
    verify_webhook_signature,
)


# ─── canonical_json ────────────────────────────────────────────────────────


class TestCanonicalJson:
    def test_primitive_null(self) -> None:
        assert canonical_json(None) == "null"

    def test_primitive_bool(self) -> None:
        assert canonical_json(True) == "true"
        assert canonical_json(False) == "false"

    def test_primitive_number(self) -> None:
        assert canonical_json(42) == "42"
        assert canonical_json(0) == "0"
        assert canonical_json(-7) == "-7"
        # Floats use the same wire format as JSON.stringify for finite values.
        assert canonical_json(1.5) == "1.5"

    def test_primitive_string(self) -> None:
        assert canonical_json("hello") == '"hello"'
        # Unicode and special characters preserved.
        assert canonical_json("naïve") == '"naïve"'
        assert canonical_json('a"b') == '"a\\"b"'

    def test_array_preserves_order(self) -> None:
        assert canonical_json([3, 1, 2]) == "[3,1,2]"
        assert canonical_json(["b", "a", "c"]) == '["b","a","c"]'

    def test_object_sorts_keys_at_top_level(self) -> None:
        out = canonical_json({"b": 1, "a": 2, "c": 3})
        assert out == '{"a":2,"b":1,"c":3}'

    def test_object_sorts_keys_deeply(self) -> None:
        value = {"z": {"b": 1, "a": 2}, "a": {"y": 9, "x": [3, 2, 1]}}
        out = canonical_json(value)
        assert out == '{"a":{"x":[3,2,1],"y":9},"z":{"a":2,"b":1}}'

    def test_ordering_invariant(self) -> None:
        """Same logical object → identical canonical bytes regardless of
        insertion order. This is the property the backend verifier relies
        on."""
        a = {"carrier": "Northwind", "tracking_id": "X-1", "weight_kg": 12.5}
        b = {"weight_kg": 12.5, "tracking_id": "X-1", "carrier": "Northwind"}
        assert canonical_json(a) == canonical_json(b)

    def test_empty_containers(self) -> None:
        assert canonical_json({}) == "{}"
        assert canonical_json([]) == "[]"

    def test_nested_arrays_inside_objects(self) -> None:
        value = {"items": [{"sku": "A"}, {"sku": "B"}]}
        out = canonical_json(value)
        assert out == '{"items":[{"sku":"A"},{"sku":"B"}]}'

    def test_matches_backend_canonical_for_known_input(self) -> None:
        """Mirror of the backend reference vector — same input must yield
        same string at all depths."""
        ev = {"a": 1, "b": [2, {"d": 4, "c": 3}], "x": None}
        out = canonical_json(ev)
        # Manually verified against backend `canonicalJson`.
        assert out == '{"a":1,"b":[2,{"c":3,"d":4}],"x":null}'


# ─── build_event_message ───────────────────────────────────────────────────


class TestBuildEventMessage:
    def test_stable_bytes_for_same_input(self) -> None:
        msg1 = build_event_message(
            term_id="term_abc",
            evidence={"a": 1, "b": 2},
            timestamp="2026-05-18T12:00:00Z",
        )
        msg2 = build_event_message(
            term_id="term_abc",
            evidence={"b": 2, "a": 1},
            timestamp="2026-05-18T12:00:00Z",
        )
        assert msg1 == msg2
        assert len(msg1) == 32  # SHA-256 digest

    def test_differs_when_term_id_differs(self) -> None:
        a = build_event_message(term_id="t1", evidence={}, timestamp="2026-01-01T00:00:00Z")
        b = build_event_message(term_id="t2", evidence={}, timestamp="2026-01-01T00:00:00Z")
        assert a != b

    def test_differs_when_evidence_differs(self) -> None:
        a = build_event_message(term_id="t", evidence={"x": 1}, timestamp="2026-01-01T00:00:00Z")
        b = build_event_message(term_id="t", evidence={"x": 2}, timestamp="2026-01-01T00:00:00Z")
        assert a != b

    def test_differs_when_timestamp_differs(self) -> None:
        a = build_event_message(term_id="t", evidence={}, timestamp="2026-01-01T00:00:00Z")
        b = build_event_message(term_id="t", evidence={}, timestamp="2026-01-01T00:00:01Z")
        assert a != b

    def test_matches_backend_hash_for_known_input(self) -> None:
        """Recompute the exact hash the backend would, byte for byte."""
        term_id = "term_demo"
        evidence = {"a": 1, "b": [2, 3]}
        ts = "2026-05-18T12:00:00Z"
        canon = canonical_json(evidence)
        payload = f"{term_id}|{canon}|{ts}".encode("utf-8")
        expected = hashlib.sha256(payload).digest()
        actual = build_event_message(term_id=term_id, evidence=evidence, timestamp=ts)
        assert actual == expected


# ─── sign_event / verify_event_signature ───────────────────────────────────


class TestSignEvent:
    def _new_keypair(self) -> tuple[str, str]:
        sk = Ed25519PrivateKey.generate()
        priv = sk.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()).hex()
        pub = sk.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
        return priv, pub

    def test_roundtrip_signs_and_verifies(self) -> None:
        priv, pub = self._new_keypair()
        sig = sign_event(
            term_id="term_xyz",
            evidence={"carrier": "Northwind", "weight": 12},
            timestamp="2026-05-18T10:30:00Z",
            private_key_hex=priv,
        )
        assert len(sig) == 128  # Ed25519 signature is 64 bytes → 128 hex
        ok = verify_event_signature(
            term_id="term_xyz",
            evidence={"weight": 12, "carrier": "Northwind"},  # different insertion order
            timestamp="2026-05-18T10:30:00Z",
            signature_hex=sig,
            public_key_hex=pub,
        )
        assert ok is True

    def test_verify_fails_on_tampered_evidence(self) -> None:
        priv, pub = self._new_keypair()
        sig = sign_event(
            term_id="t",
            evidence={"x": 1},
            timestamp="2026-05-18T10:30:00Z",
            private_key_hex=priv,
        )
        bad = verify_event_signature(
            term_id="t",
            evidence={"x": 2},
            timestamp="2026-05-18T10:30:00Z",
            signature_hex=sig,
            public_key_hex=pub,
        )
        assert bad is False

    def test_verify_fails_on_different_term(self) -> None:
        priv, pub = self._new_keypair()
        sig = sign_event(
            term_id="t1",
            evidence={},
            timestamp="2026-05-18T10:30:00Z",
            private_key_hex=priv,
        )
        assert (
            verify_event_signature(
                term_id="t2",
                evidence={},
                timestamp="2026-05-18T10:30:00Z",
                signature_hex=sig,
                public_key_hex=pub,
            )
            is False
        )

    def test_verify_fails_with_wrong_public_key(self) -> None:
        priv_a, _ = self._new_keypair()
        _, pub_b = self._new_keypair()
        sig = sign_event(
            term_id="t",
            evidence={},
            timestamp="2026-05-18T10:30:00Z",
            private_key_hex=priv_a,
        )
        assert (
            verify_event_signature(
                term_id="t",
                evidence={},
                timestamp="2026-05-18T10:30:00Z",
                signature_hex=sig,
                public_key_hex=pub_b,
            )
            is False
        )

    def test_rejects_malformed_private_key(self) -> None:
        with pytest.raises(ValueError):
            sign_event(
                term_id="t",
                evidence={},
                timestamp="2026-05-18T10:30:00Z",
                private_key_hex="deadbeef",  # too short
            )

    def test_accepts_0x_prefix(self) -> None:
        priv, pub = self._new_keypair()
        sig = sign_event(
            term_id="t",
            evidence={},
            timestamp="2026-05-18T10:30:00Z",
            private_key_hex="0x" + priv,
        )
        assert verify_event_signature(
            term_id="t",
            evidence={},
            timestamp="2026-05-18T10:30:00Z",
            signature_hex=sig,
            public_key_hex="0x" + pub,
        )


# ─── verify_webhook_signature ──────────────────────────────────────────────


class TestVerifyWebhookSignature:
    def test_valid_signature(self) -> None:
        secret = "whsec_abc123"
        body = json.dumps({"event": "contract.signed", "id": "pdf_1"}).encode("utf-8")
        sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        assert verify_webhook_signature(body=body, signature_header=sig, secret=secret)

    def test_accepts_sha256_prefix(self) -> None:
        secret = "whsec_abc"
        body = b'{"event":"signed"}'
        sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        assert verify_webhook_signature(
            body=body,
            signature_header=f"sha256={sig}",
            secret=secret,
        )

    def test_rejects_tampered_body(self) -> None:
        secret = "whsec_abc"
        body = b'{"event":"signed"}'
        sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        tampered = b'{"event":"NOT_signed"}'
        assert not verify_webhook_signature(body=tampered, signature_header=sig, secret=secret)

    def test_rejects_wrong_secret(self) -> None:
        body = b'{"event":"signed"}'
        sig = hmac.new(b"correct_secret", body, hashlib.sha256).hexdigest()
        assert not verify_webhook_signature(body=body, signature_header=sig, secret="wrong_secret")

    def test_accepts_string_body(self) -> None:
        secret = "whsec"
        body = '{"event":"signed"}'
        sig = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
        assert verify_webhook_signature(body=body, signature_header=sig, secret=secret)

    def test_rejects_empty_header(self) -> None:
        assert not verify_webhook_signature(body=b"{}", signature_header="", secret="x")

    def test_uses_constant_time_compare(self) -> None:
        """Sanity: we should be comparing with hmac.compare_digest, not ==.

        We can only assert behaviour (rejects on mismatch); the constant-time
        property is enforced by `hmac.compare_digest` and unit-tested upstream.
        """
        secret = "whsec"
        body = b"{}"
        good = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        bad = "0" * len(good)
        assert verify_webhook_signature(body=body, signature_header=good, secret=secret)
        assert not verify_webhook_signature(body=body, signature_header=bad, secret=secret)
