"""Password hashing with Argon2id (the current OWASP recommendation)."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()  # Argon2id with the library's recommended cost settings

# A valid hash of a random value, used to keep login timing equal for unknown e-mails.
_dummy_hash = _hasher.hash("dummy-password-for-timing")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def verify_against_dummy(password: str) -> None:
    """Spends the same time as a real check when the account does not exist,
    so response time cannot be used to find out which e-mails are registered."""
    verify_password(_dummy_hash, password)
