from __future__ import annotations

import base64
import hashlib
import hmac
import secrets


class NotificationTokenError(ValueError):
    pass


def _key(secret: str) -> bytes:
    return hashlib.sha256(f"task-email-token:{secret}".encode()).digest()


def _crypt(payload: bytes, key: bytes, nonce: bytes) -> bytes:
    output = bytearray()
    for index in range(0, len(payload), 32):
        counter = index // 32
        stream = hmac.new(key, b"stream:" + nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        output.extend(left ^ right for left, right in zip(payload[index : index + 32], stream, strict=False))
    return bytes(output)


def encrypt_access_token(token: str, secret: str) -> str:
    key = _key(secret)
    nonce = secrets.token_bytes(16)
    ciphertext = _crypt(token.encode("utf-8"), key, nonce)
    tag = hmac.new(key, b"token:" + nonce + ciphertext, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(nonce + ciphertext + tag).decode("ascii")


def decrypt_access_token(ciphertext: str, secret: str) -> str:
    try:
        payload = base64.urlsafe_b64decode(ciphertext.encode("ascii"))
        if len(payload) < 16 + 32:
            raise NotificationTokenError("ciphertext is too short")
        key = _key(secret)
        nonce, encrypted, tag = payload[:16], payload[16:-32], payload[-32:]
        expected = hmac.new(key, b"token:" + nonce + encrypted, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected):
            raise NotificationTokenError("ciphertext authentication failed")
        return _crypt(encrypted, key, nonce).decode("utf-8")
    except (UnicodeDecodeError, ValueError) as error:
        raise NotificationTokenError("task access token could not be decrypted") from error
