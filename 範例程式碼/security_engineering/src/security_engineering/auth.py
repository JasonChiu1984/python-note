from __future__ import annotations

import base64
import hashlib
import hmac
import os


ALGORITHM = "pbkdf2_sha256"
# Teaching values only; choose production parameters from current guidance
# (for example OWASP Password Storage) and measured login capacity.
MIN_ITERATIONS = 100_000
# Upper bound for iterations read back from a stored hash, so a corrupted or
# planted record cannot make one login attempt burn minutes of CPU.
MAX_ITERATIONS = 5_000_000
MIN_SALT_BYTES = 16


class PasswordHasher:
    def __init__(self, iterations: int = 200_000) -> None:
        if not MIN_ITERATIONS <= iterations <= MAX_ITERATIONS:
            raise ValueError(f"iterations must be between {MIN_ITERATIONS} and {MAX_ITERATIONS}")
        self.iterations = iterations

    def hash_password(self, password: str, *, salt: bytes | None = None) -> str:
        if len(password) < 12:
            raise ValueError("password must be at least 12 characters")
        if salt is None:
            salt = os.urandom(MIN_SALT_BYTES)
        elif len(salt) < MIN_SALT_BYTES:
            raise ValueError(f"salt must be at least {MIN_SALT_BYTES} bytes")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, self.iterations)
        return ".".join(
            [
                ALGORITHM,
                str(self.iterations),
                base64.urlsafe_b64encode(salt).decode("ascii"),
                base64.urlsafe_b64encode(digest).decode("ascii"),
            ]
        )

    @staticmethod
    def _parse(encoded_hash: str) -> tuple[int, bytes, bytes] | None:
        """Return (iterations, salt, digest), or None if the record is unusable."""
        try:
            algorithm, iterations_text, salt_b64, digest_b64 = encoded_hash.split(".")
            iterations = int(iterations_text)
            salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
            digest = base64.urlsafe_b64decode(digest_b64.encode("ascii"))
        except (AttributeError, ValueError, UnicodeEncodeError):
            return None
        if algorithm != ALGORITHM:
            return None
        # Fail closed on parameters the hasher would refuse to create: a record
        # with iterations=1 is a downgrade, a huge value is a denial of service.
        if not MIN_ITERATIONS <= iterations <= MAX_ITERATIONS:
            return None
        if len(salt) < MIN_SALT_BYTES or len(digest) != 32:
            return None
        return iterations, salt, digest

    def verify(self, password: str, encoded_hash: str) -> bool:
        if not isinstance(password, str):
            return False
        parsed = self._parse(encoded_hash)
        if parsed is None:
            return False
        iterations, salt, expected = parsed
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(expected, actual)

    def needs_rehash(self, encoded_hash: str) -> bool:
        """True when a stored hash uses fewer iterations than this hasher.

        Call after a successful verify() and store a fresh hash_password().
        """
        parsed = self._parse(encoded_hash)
        return parsed is None or parsed[0] < self.iterations


def constant_time_token_match(expected: str, actual: str) -> bool:
    if not isinstance(expected, str) or not isinstance(actual, str):
        return False
    return hmac.compare_digest(expected.encode("utf-8"), actual.encode("utf-8"))
