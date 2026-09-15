from __future__ import annotations

import secrets
import time
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.security import hash_password, hash_secret, normalize_username, password_matches, secret_matches
from app.db import AdminSessionRecord, AdminUserRecord, AuditLogRecord


class AdminServiceError(RuntimeError):
    def __init__(self, code: str, message: str, *, status: int) -> None:
        super().__init__(message)
        self.code = code
        self.status = status


@dataclass(frozen=True)
class AdminPrincipal:
    user: AdminUserRecord
    session: AdminSessionRecord


@dataclass(frozen=True)
class CreatedAdminSession:
    principal: AdminPrincipal
    session_token: str
    csrf_token: str


def current_time_ms() -> int:
    return time.time_ns() // 1_000_000


async def create_admin_user(
    session: AsyncSession,
    *,
    username: str,
    password: str,
    now_ms: int | None = None,
) -> AdminUserRecord:
    normalized = normalize_username(username)
    if await session.scalar(select(AdminUserRecord.id).where(AdminUserRecord.username == normalized)):
        raise AdminServiceError("ADMIN_USERNAME_EXISTS", "Administrator username already exists", status=409)

    timestamp = current_time_ms() if now_ms is None else now_ms
    user = AdminUserRecord(
        public_id=f"adm_{secrets.token_urlsafe(12)}",
        username=normalized,
        password_hash=hash_password(password),
        is_active=True,
        failed_login_count=0,
        created_at_ms=timestamp,
        updated_at_ms=timestamp,
    )
    session.add(user)
    await session.flush()
    await append_audit_log(
        session,
        actor_admin_user_id=user.id,
        action="administrator.created",
        target_type="administrator",
        target_id=user.public_id,
        request_id=None,
        details={"username": user.username, "source": "cli"},
        now_ms=timestamp,
    )
    await session.commit()
    return user


async def create_admin_session(
    session: AsyncSession,
    *,
    username: str,
    password: str,
    ttl_hours: int,
    max_failures: int,
    lockout_minutes: int,
    request_id: str | None,
    now_ms: int | None = None,
) -> CreatedAdminSession:
    timestamp = current_time_ms() if now_ms is None else now_ms
    try:
        normalized = normalize_username(username)
    except ValueError:
        normalized = "invalid"
    user = await session.scalar(select(AdminUserRecord).where(AdminUserRecord.username == normalized))
    valid_password = password_matches(password, user.password_hash if user else None)
    locked = bool(user and user.locked_until_ms and user.locked_until_ms > timestamp)

    if user is None or not user.is_active or locked or not valid_password:
        if user is not None:
            failures = user.failed_login_count + 1
            locked_until = timestamp + lockout_minutes * 60_000 if failures >= max_failures else user.locked_until_ms
            await session.execute(
                update(AdminUserRecord)
                .where(AdminUserRecord.id == user.id)
                .values(
                    failed_login_count=failures,
                    locked_until_ms=locked_until,
                    updated_at_ms=timestamp,
                )
            )
        await append_audit_log(
            session,
            actor_admin_user_id=user.id if user else None,
            action="session.login_failed",
            target_type="administrator",
            target_id=user.public_id if user else None,
            request_id=request_id,
            details={},
            now_ms=timestamp,
        )
        await session.commit()
        raise AdminServiceError("ADMIN_LOGIN_REJECTED", "Username or password is incorrect", status=401)

    raw_session_token = f"vas_{secrets.token_urlsafe(32)}"
    raw_csrf_token = f"vcsrf_{secrets.token_urlsafe(24)}"
    record = AdminSessionRecord(
        public_id=f"ads_{secrets.token_urlsafe(12)}",
        admin_user_id=user.id,
        token_hash=hash_secret(raw_session_token),
        csrf_token_hash=hash_secret(raw_csrf_token),
        expires_at_ms=timestamp + ttl_hours * 3_600_000,
        created_at_ms=timestamp,
        last_seen_at_ms=timestamp,
    )
    session.add(record)
    await session.execute(
        update(AdminUserRecord)
        .where(AdminUserRecord.id == user.id)
        .values(
            failed_login_count=0,
            locked_until_ms=None,
            last_login_at_ms=timestamp,
            updated_at_ms=timestamp,
        )
    )
    await session.flush()
    await append_audit_log(
        session,
        actor_admin_user_id=user.id,
        action="session.login_succeeded",
        target_type="session",
        target_id=record.public_id,
        request_id=request_id,
        details={},
        now_ms=timestamp,
    )
    await session.commit()
    await session.refresh(user)
    return CreatedAdminSession(
        principal=AdminPrincipal(user=user, session=record),
        session_token=raw_session_token,
        csrf_token=raw_csrf_token,
    )


async def authenticate_admin_session(
    session: AsyncSession,
    *,
    session_token: str | None,
    now_ms: int | None = None,
) -> AdminPrincipal:
    timestamp = current_time_ms() if now_ms is None else now_ms
    if not session_token:
        raise AdminServiceError("ADMIN_AUTHENTICATION_REQUIRED", "Administrator authentication is required", status=401)
    record = await session.scalar(
        select(AdminSessionRecord).where(AdminSessionRecord.token_hash == hash_secret(session_token))
    )
    if record is None or record.revoked_at_ms is not None or record.expires_at_ms <= timestamp:
        raise AdminServiceError("ADMIN_SESSION_INVALID", "Administrator session is invalid or expired", status=401)
    user = await session.get(AdminUserRecord, record.admin_user_id)
    if user is None or not user.is_active:
        raise AdminServiceError("ADMIN_SESSION_INVALID", "Administrator session is invalid or expired", status=401)
    return AdminPrincipal(user=user, session=record)


def verify_csrf_token(principal: AdminPrincipal, *, header_token: str | None, cookie_token: str | None) -> None:
    if (
        not header_token
        or not cookie_token
        or not secrets.compare_digest(header_token, cookie_token)
        or not secret_matches(header_token, principal.session.csrf_token_hash)
    ):
        raise AdminServiceError("ADMIN_CSRF_INVALID", "CSRF validation failed", status=403)


async def revoke_admin_session(
    session: AsyncSession,
    *,
    principal: AdminPrincipal,
    request_id: str | None,
    now_ms: int | None = None,
) -> None:
    timestamp = current_time_ms() if now_ms is None else now_ms
    await session.execute(
        update(AdminSessionRecord)
        .where(AdminSessionRecord.id == principal.session.id, AdminSessionRecord.revoked_at_ms.is_(None))
        .values(revoked_at_ms=timestamp)
    )
    await append_audit_log(
        session,
        actor_admin_user_id=principal.user.id,
        action="session.logout",
        target_type="session",
        target_id=principal.session.public_id,
        request_id=request_id,
        details={},
        now_ms=timestamp,
    )
    await session.commit()


async def append_audit_log(
    session: AsyncSession,
    *,
    actor_admin_user_id: int | None,
    action: str,
    target_type: str,
    target_id: str | None,
    request_id: str | None,
    details: dict[str, object],
    now_ms: int | None = None,
) -> AuditLogRecord:
    record = AuditLogRecord(
        public_id=f"aud_{secrets.token_urlsafe(12)}",
        actor_admin_user_id=actor_admin_user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        request_id=request_id,
        details=details,
        created_at_ms=current_time_ms() if now_ms is None else now_ms,
    )
    session.add(record)
    return record
