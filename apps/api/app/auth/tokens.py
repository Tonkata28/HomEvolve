"""Helpers for the secrets the auth module hands out. Only hashes are ever stored."""

import hashlib
import hmac
import secrets


def random_token() -> str:
    """A URL-safe random secret with 256 bits of entropy."""
    return secrets.token_urlsafe(32)


def random_digits(length: int) -> str:
    """A numeric code such as "042917", from a cryptographic random source."""
    return "".join(str(secrets.randbelow(10)) for _ in range(length))


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def hmac_sha256(value: str, secret: str) -> str:
    """Keyed hash for short codes.

    A six-digit code has too few possibilities for a plain hash, so the server secret is
    mixed in: a leaked database alone cannot reveal the code.
    """
    return hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()


def safe_equal(a: str, b: str) -> bool:
    """Constant-time comparison, so response time does not leak how close a guess was."""
    return hmac.compare_digest(a, b)
