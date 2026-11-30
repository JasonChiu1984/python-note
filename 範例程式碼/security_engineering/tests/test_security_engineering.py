from __future__ import annotations

import base64
import hashlib
import unittest

from security_engineering.audit import AuditLog
from security_engineering.auth import PasswordHasher, constant_time_token_match
from security_engineering.policy import RolePolicy
from security_engineering.rate_limit import SlidingWindowRateLimiter
from security_engineering.supply_chain import DependencyRecord, validate_manifest
from security_engineering.validation import ValidationError, safe_error_response, validate_user_payload


FAKE_SHA256 = "sha256:" + "0" * 64  # well-formed, test-only


def encoded_with(iterations: int, password: str = "correct-horse-battery") -> str:
    salt = b"1234567890abcdef"
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return ".".join(["pbkdf2_sha256", str(iterations), base64.urlsafe_b64encode(salt).decode(), base64.urlsafe_b64encode(digest).decode()])


class SecurityEngineeringTests(unittest.TestCase):
    def test_password_hash_verifies_and_rejects_wrong_password(self) -> None:
        hasher = PasswordHasher(iterations=120_000)
        encoded = hasher.hash_password("correct-horse-battery", salt=b"1234567890abcdef")

        self.assertTrue(hasher.verify("correct-horse-battery", encoded))
        self.assertFalse(hasher.verify("wrong-password", encoded))

    def test_policy_denies_unknown_permission_by_default(self) -> None:
        policy = RolePolicy()

        self.assertTrue(policy.can("operator", "write", "order"))
        self.assertFalse(policy.can("operator", "delete", "order"))
        self.assertFalse(policy.can("unknown", "read", "order"))

    def test_validation_and_safe_error_response(self) -> None:
        payload = validate_user_payload({"email": "operator@example.com", "role": "operator"})

        self.assertEqual(payload.role, "operator")
        with self.assertRaises(ValidationError):
            validate_user_payload({"email": "../bad", "role": "admin"})
        self.assertEqual(safe_error_response("invalid_request", "trace-1")["trace_id"], "trace-1")

    def test_audit_log_redacts_sensitive_fields(self) -> None:
        audit = AuditLog()

        event = audit.record("login.failed", "operator@example.com", "trace-2", token="secret-token")

        self.assertEqual(event["token"], "***")
        self.assertEqual(event["trace_id"], "trace-2")

    def test_rate_limit_blocks_after_threshold(self) -> None:
        limiter = SlidingWindowRateLimiter(limit=2, window_seconds=60)

        self.assertTrue(limiter.allow("actor-1", 1))
        self.assertTrue(limiter.allow("actor-1", 2))
        self.assertFalse(limiter.allow("actor-1", 3))
        self.assertTrue(limiter.allow("actor-1", 62))

    def test_manifest_gate_requires_hashes(self) -> None:
        ok = validate_manifest([DependencyRecord("fastapi", "0.120.0", FAKE_SHA256)])
        bad = validate_manifest([DependencyRecord("unknown", "1.0.0", "nohash")])

        self.assertTrue(ok["passed"])
        self.assertFalse(bad["passed"])
        self.assertEqual(bad["missing_or_invalid"], ["unknown"])

    def test_constant_time_token_match(self) -> None:
        self.assertTrue(constant_time_token_match("token-a", "token-a"))
        self.assertFalse(constant_time_token_match("token-a", "token-b"))

    def test_verify_rejects_downgraded_or_oversized_iterations(self) -> None:
        hasher = PasswordHasher(iterations=120_000)
        # A planted record with iterations=1 would otherwise verify in microseconds.
        self.assertFalse(hasher.verify("correct-horse-battery", encoded_with(1)))
        oversized = encoded_with(120_000).replace(".120000.", ".999999999.")
        self.assertFalse(hasher.verify("correct-horse-battery", oversized))  # returns at once, no CPU burn
        self.assertFalse(hasher.verify("correct-horse-battery", None))  # type: ignore[arg-type]

    def test_needs_rehash_after_raising_iterations(self) -> None:
        old = PasswordHasher(iterations=120_000).hash_password("correct-horse-battery")
        new_hasher = PasswordHasher(iterations=200_000)
        self.assertTrue(new_hasher.verify("correct-horse-battery", old))
        self.assertTrue(new_hasher.needs_rehash(old))
        self.assertFalse(new_hasher.needs_rehash(new_hasher.hash_password("correct-horse-battery")))

    def test_short_salt_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            PasswordHasher().hash_password("correct-horse-battery", salt=b"short")

    def test_policy_contents_cannot_be_mutated(self) -> None:
        policy = RolePolicy()
        with self.assertRaises(AttributeError):
            policy.permissions["operator"].add(("delete", "order"))  # type: ignore[attr-defined]
        with self.assertRaises(TypeError):
            policy.permissions["operator"] = frozenset({("delete", "order")})  # type: ignore[index]
        self.assertFalse(policy.can("operator", "delete", "order"))

    def test_validation_rejects_wrong_shapes_as_validation_error(self) -> None:
        for bad in (
            {"email": "operator@example.com", "role": ["admin"]},
            {"email": None, "role": "admin"},
            ["operator@example.com", "admin"],
            {"email": "a" * 200 + "@example.com", "role": "admin"},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                validate_user_payload(bad)  # type: ignore[arg-type]

    def test_audit_redacts_variants_and_nested_fields(self) -> None:
        event = AuditLog().record(
            "api.call", "svc", "trace-3",
            access_token="t1", client_secret="s1", headers={"Authorization": "Bearer x", "X-Api-Key": "k"},
            items=[{"password": "p"}], resource="order",
        )
        self.assertEqual(event["access_token"], "***")
        self.assertEqual(event["client_secret"], "***")
        self.assertEqual(event["headers"], {"Authorization": "***", "X-Api-Key": "***"})
        self.assertEqual(event["items"], [{"password": "***"}])
        self.assertEqual(event["resource"], "order")

    def test_manifest_rejects_fake_hash_ranges_duplicates_and_empty(self) -> None:
        self.assertEqual(validate_manifest([DependencyRecord("fastapi", "0.120.0", "sha256:abc123")])["missing_or_invalid"], ["fastapi"])
        self.assertEqual(validate_manifest([DependencyRecord("fastapi", ">=0.120", FAKE_SHA256)])["missing_or_invalid"], ["fastapi"])
        dup = validate_manifest([DependencyRecord("Pydantic_Core", "2.41.5", FAKE_SHA256), DependencyRecord("pydantic-core", "2.41.4", FAKE_SHA256)])
        self.assertEqual(dup["duplicates"], ["pydantic-core"])
        self.assertFalse(dup["passed"])
        self.assertFalse(validate_manifest([])["passed"])

    def test_rate_limiter_validates_and_prunes(self) -> None:
        with self.assertRaises(ValueError):
            SlidingWindowRateLimiter(limit=0, window_seconds=60)
        limiter = SlidingWindowRateLimiter(limit=2, window_seconds=60)
        for index in range(100):
            limiter.allow(f"spoofed-{index}", 1)
        self.assertEqual(len(limiter.attempts), 100)
        self.assertEqual(limiter.prune(61), 100)
        self.assertEqual(limiter.attempts, {})


if __name__ == "__main__":
    unittest.main()
