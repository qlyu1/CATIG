from __future__ import annotations

import hashlib
import hmac
import re

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

USERNAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{2,63}$")
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128

_password_hasher = PasswordHasher(time_cost=3, memory_cost=65_536, parallelism=2, hash_len=32)
_dummy_password_hash = _password_hasher.hash("not-a-real-administrator-password")


def normalize_username(username: str) -> str:
    normalized = username.strip().lower()
    if not USERNAME_PATTERN.fullmatch(normalized):
        raise ValueError("username must contain 3-64 lowercase letters, numbers, dots, dashes, or underscores")
    return normalized


def validate_password(password: str) -> None:
    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        raise ValueError(f"password must contain {PASSWORD_MIN_LENGTH}-{PASSWORD_MAX_LENGTH} characters")


def hash_password(password: str) -> str:
    validate_password(password)
    return _password_hasher.hash(password)


def password_matches(password: str, encoded_hash: str | None) -> bool:
    candidate_hash = encoded_hash or _dummy_password_hash
    try:
        return _password_hasher.verify(candidate_hash, password)
    except (InvalidHashError, VerifyMismatchError):
        return False


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def secret_matches(value: str, expected_hash: str) -> bool:
    return hmac.compare_digest(hash_secret(value), expected_hash)
