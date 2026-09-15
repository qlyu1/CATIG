from __future__ import annotations

from app.tasks.security import (
    derive_task_access_token,
    hash_idempotency_key,
    hash_task_access_token,
    task_access_token_matches,
)


def test_task_credentials_are_deterministic_but_not_stored_in_plaintext() -> None:
    secret = "test-secret"
    idempotency_key = "submission_0123456789abcdef0123456789abcdef"
    token = derive_task_access_token("tsk_example", idempotency_key, secret, "v1")

    assert token == derive_task_access_token("tsk_example", idempotency_key, secret, "v1")
    assert idempotency_key not in hash_idempotency_key(idempotency_key, secret)
    assert token not in hash_task_access_token(token)
    assert task_access_token_matches(token, hash_task_access_token(token)) is True
    assert task_access_token_matches("tat_wrong", hash_task_access_token(token)) is False
