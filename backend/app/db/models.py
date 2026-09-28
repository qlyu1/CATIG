from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _task_summary(context: Any) -> dict[str, Any]:
    """Small immutable projection, also populated by direct ORM task inserts."""
    specification = context.get_current_parameters()["specification"]
    return {
        "project_name": specification["project"]["name"],
        "species": specification["organism"]["species"],
        "assembly": specification["organism"]["assembly"],
        "mode": specification["experiment"]["mode"],
        "target_count": len(specification["targets"]),
        "skipped_target_count": len(specification.get("skipped_targets", [])),
    }


class DesignPreflightRecord(Base):
    __tablename__ = "design_preflights"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    input_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    input_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    reference_release_id: Mapped[str] = mapped_column(String(128), nullable=False)
    profile_id: Mapped[str] = mapped_column(String(64), nullable=False)
    profile_version: Mapped[str] = mapped_column(String(32), nullable=False)
    blocker_count: Mapped[int] = mapped_column(nullable=False, default=0, server_default=text("0"))
    required_warning_codes: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    created_at_ms: Mapped[int] = mapped_column(nullable=False)
    expires_at_ms: Mapped[int] = mapped_column(nullable=False)


class DesignTaskRecord(Base):
    __tablename__ = "design_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    preflight_id: Mapped[int] = mapped_column(ForeignKey("design_preflights.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    is_example: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("0"))
    stage: Mapped[str | None] = mapped_column(String(64))
    progress: Mapped[float] = mapped_column(Float, nullable=False)
    progress_details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    specification_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    specification: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    summary: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=_task_summary, server_default=text("'{}'")
    )
    profile_id: Mapped[str] = mapped_column(String(64), nullable=False)
    profile_version: Mapped[str] = mapped_column(String(32), nullable=False)
    reference_release_id: Mapped[str] = mapped_column(String(128), nullable=False)
    task_access_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    lease_owner: Mapped[str | None] = mapped_column(String(128))
    lease_expires_at_ms: Mapped[int | None] = mapped_column()
    heartbeat_at_ms: Mapped[int | None] = mapped_column()
    attempt: Mapped[int] = mapped_column(nullable=False, default=0, server_default=text("0"))
    cancel_requested_at_ms: Mapped[int | None] = mapped_column()
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(String(500))
    diagnostic_id: Mapped[str | None] = mapped_column(String(80))
    created_at_ms: Mapped[int] = mapped_column(nullable=False)
    updated_at_ms: Mapped[int] = mapped_column(nullable=False)

    __table_args__ = (
        Index("ix_design_tasks_example_created", "is_example", "created_at_ms"),
        Index("ix_design_tasks_status_created", "status", "created_at_ms"),
        Index("ix_design_tasks_status_lease", "status", "lease_expires_at_ms"),
    )


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"

    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    request_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    task_id: Mapped[int] = mapped_column(ForeignKey("design_tasks.id", ondelete="CASCADE"), unique=True, nullable=False)
    token_key_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at_ms: Mapped[int] = mapped_column(nullable=False)
    expires_at_ms: Mapped[int] = mapped_column(nullable=False)


class TaskArtifactRecord(Base):
    __tablename__ = "task_artifacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    task_id: Mapped[int] = mapped_column(ForeignKey("design_tasks.id", ondelete="CASCADE"), nullable=False)
    artifact_key: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    relative_path: Mapped[str] = mapped_column(String(500), nullable=False)
    media_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at_ms: Mapped[int] = mapped_column(nullable=False)

    __table_args__ = (
        UniqueConstraint("task_id", "artifact_key", name="uq_task_artifacts_task_key"),
        Index("ix_task_artifacts_task_created", "task_id", "created_at_ms"),
    )


class TaskEmailNotificationRecord(Base):
    __tablename__ = "task_email_notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    task_id: Mapped[int] = mapped_column(ForeignKey("design_tasks.id", ondelete="CASCADE"), unique=True, nullable=False)
    recipient_email: Mapped[str] = mapped_column(String(320), nullable=False)
    access_token_ciphertext: Mapped[str] = mapped_column(String(1_024), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    next_attempt_at_ms: Mapped[int] = mapped_column(nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(500))
    created_at_ms: Mapped[int] = mapped_column(nullable=False)
    updated_at_ms: Mapped[int] = mapped_column(nullable=False)
    sent_at_ms: Mapped[int | None] = mapped_column()

    __table_args__ = (Index("ix_task_email_notifications_status_next", "status", "next_attempt_at_ms"),)


class AdminUserRecord(Base):
    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("1"))
    failed_login_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    locked_until_ms: Mapped[int | None] = mapped_column()
    last_login_at_ms: Mapped[int | None] = mapped_column()
    created_at_ms: Mapped[int] = mapped_column(nullable=False)
    updated_at_ms: Mapped[int] = mapped_column(nullable=False)


class AdminSessionRecord(Base):
    __tablename__ = "admin_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    admin_user_id: Mapped[int] = mapped_column(ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    csrf_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at_ms: Mapped[int] = mapped_column(nullable=False)
    revoked_at_ms: Mapped[int | None] = mapped_column()
    created_at_ms: Mapped[int] = mapped_column(nullable=False)
    last_seen_at_ms: Mapped[int] = mapped_column(nullable=False)

    __table_args__ = (
        Index("ix_admin_sessions_user_expires", "admin_user_id", "expires_at_ms"),
        Index("ix_admin_sessions_token_active", "token_hash", "revoked_at_ms"),
    )


class SystemSettingRecord(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON, nullable=False)
    updated_by_admin_user_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    updated_at_ms: Mapped[int] = mapped_column(nullable=False)


class AuditLogRecord(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    actor_admin_user_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[str | None] = mapped_column(String(128))
    request_id: Mapped[str | None] = mapped_column(String(80))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at_ms: Mapped[int] = mapped_column(nullable=False)

    __table_args__ = (Index("ix_audit_logs_created", "created_at_ms", "id"),)
