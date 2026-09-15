from __future__ import annotations

import base64
import hashlib
import hmac


def hash_idempotency_key(key: str, secret: str) -> str:
    return hmac.new(secret.encode(), f"idempotency:{key}".encode(), hashlib.sha256).hexdigest()


def derive_task_access_token(task_id: str, idempotency_key: str, secret: str, key_version: str) -> str:
    message = f"task-access:{key_version}:{task_id}:{idempotency_key}".encode()
    digest = hmac.new(secret.encode(), message, hashlib.sha256).digest()
    encoded = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return f"tat_{encoded}"


def hash_task_access_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def task_access_token_matches(token: str, expected_hash: str) -> bool:
    return hmac.compare_digest(hash_task_access_token(token), expected_hash)
