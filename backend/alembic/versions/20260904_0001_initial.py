"""Create the initial Vivo-sgRNA v2 database schema.

Revision ID: 20260904_0001
Revises:
Create Date: 2026-09-04

This migration intentionally contains the complete schema for the first v2
release. Future schema changes should be added as incremental migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260904_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "design_preflights",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("public_id", sa.String(length=80), nullable=False),
        sa.Column("input_checksum", sa.String(length=64), nullable=False),
        sa.Column("input_payload", sa.JSON(), nullable=False),
        sa.Column("reference_release_id", sa.String(length=128), nullable=False),
        sa.Column("profile_id", sa.String(length=64), nullable=False),
        sa.Column("profile_version", sa.String(length=32), nullable=False),
        sa.Column("blocker_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("required_warning_codes", sa.JSON(), nullable=False),
        sa.Column("created_at_ms", sa.Integer(), nullable=False),
        sa.Column("expires_at_ms", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_design_preflights")),
        sa.UniqueConstraint("public_id", name=op.f("uq_design_preflights_public_id")),
    )
    op.create_table(
        "design_tasks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("public_id", sa.String(length=80), nullable=False),
        sa.Column("preflight_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("stage", sa.String(length=64), nullable=True),
        sa.Column("progress", sa.Float(), nullable=False),
        sa.Column("specification_checksum", sa.String(length=64), nullable=False),
        sa.Column("specification", sa.JSON(), nullable=False),
        sa.Column("profile_id", sa.String(length=64), nullable=False),
        sa.Column("profile_version", sa.String(length=32), nullable=False),
        sa.Column("reference_release_id", sa.String(length=128), nullable=False),
        sa.Column("task_access_token_hash", sa.String(length=64), nullable=False),
        sa.Column("lease_owner", sa.String(length=128), nullable=True),
        sa.Column("lease_expires_at_ms", sa.Integer(), nullable=True),
        sa.Column("heartbeat_at_ms", sa.Integer(), nullable=True),
        sa.Column("attempt", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("cancel_requested_at_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("diagnostic_id", sa.String(length=80), nullable=True),
        sa.Column("created_at_ms", sa.Integer(), nullable=False),
        sa.Column("updated_at_ms", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["preflight_id"],
            ["design_preflights.id"],
            name=op.f("fk_design_tasks_preflight_id_design_preflights"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_design_tasks")),
        sa.UniqueConstraint("public_id", name=op.f("uq_design_tasks_public_id")),
    )
    op.create_index("ix_design_tasks_status_created", "design_tasks", ["status", "created_at_ms"], unique=False)
    op.create_index("ix_design_tasks_status_lease", "design_tasks", ["status", "lease_expires_at_ms"], unique=False)

    op.create_table(
        "idempotency_records",
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("request_checksum", sa.String(length=64), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("token_key_version", sa.String(length=32), nullable=False),
        sa.Column("created_at_ms", sa.Integer(), nullable=False),
        sa.Column("expires_at_ms", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["design_tasks.id"],
            name=op.f("fk_idempotency_records_task_id_design_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("key_hash", name=op.f("pk_idempotency_records")),
        sa.UniqueConstraint("task_id", name=op.f("uq_idempotency_records_task_id")),
    )

    op.create_table(
        "task_artifacts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("public_id", sa.String(length=80), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("artifact_key", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("relative_path", sa.String(length=500), nullable=False),
        sa.Column("media_type", sa.String(length=128), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at_ms", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["task_id"], ["design_tasks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("task_id", "artifact_key", name="uq_task_artifacts_task_key"),
    )
    op.create_index("ix_task_artifacts_task_created", "task_artifacts", ["task_id", "created_at_ms"], unique=False)

    op.create_table(
        "admin_users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("public_id", sa.String(length=80), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("password_hash", sa.String(length=512), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
        sa.Column("failed_login_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("locked_until_ms", sa.Integer(), nullable=True),
        sa.Column("last_login_at_ms", sa.Integer(), nullable=True),
        sa.Column("created_at_ms", sa.Integer(), nullable=False),
        sa.Column("updated_at_ms", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_users")),
        sa.UniqueConstraint("public_id", name=op.f("uq_admin_users_public_id")),
        sa.UniqueConstraint("username", name=op.f("uq_admin_users_username")),
    )
    op.create_table(
        "admin_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("public_id", sa.String(length=80), nullable=False),
        sa.Column("admin_user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("csrf_token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at_ms", sa.Integer(), nullable=False),
        sa.Column("revoked_at_ms", sa.Integer(), nullable=True),
        sa.Column("created_at_ms", sa.Integer(), nullable=False),
        sa.Column("last_seen_at_ms", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["admin_user_id"],
            ["admin_users.id"],
            name=op.f("fk_admin_sessions_admin_user_id_admin_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_sessions")),
        sa.UniqueConstraint("public_id", name=op.f("uq_admin_sessions_public_id")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_admin_sessions_token_hash")),
    )
    op.create_index("ix_admin_sessions_token_active", "admin_sessions", ["token_hash", "revoked_at_ms"], unique=False)
    op.create_index(
        "ix_admin_sessions_user_expires", "admin_sessions", ["admin_user_id", "expires_at_ms"], unique=False
    )

    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("updated_by_admin_user_id", sa.Integer(), nullable=True),
        sa.Column("updated_at_ms", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["updated_by_admin_user_id"],
            ["admin_users.id"],
            name=op.f("fk_system_settings_updated_by_admin_user_id_admin_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_system_settings")),
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("public_id", sa.String(length=80), nullable=False),
        sa.Column("actor_admin_user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.String(length=128), nullable=True),
        sa.Column("request_id", sa.String(length=80), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at_ms", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_admin_user_id"],
            ["admin_users.id"],
            name=op.f("fk_audit_logs_actor_admin_user_id_admin_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
        sa.UniqueConstraint("public_id", name=op.f("uq_audit_logs_public_id")),
    )
    op.create_index("ix_audit_logs_created", "audit_logs", ["created_at_ms", "id"], unique=False)

    op.create_table(
        "task_email_notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("public_id", sa.String(length=80), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("recipient_email", sa.String(length=320), nullable=False),
        sa.Column("access_token_ciphertext", sa.String(length=1024), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_attempt_at_ms", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("created_at_ms", sa.Integer(), nullable=False),
        sa.Column("updated_at_ms", sa.Integer(), nullable=False),
        sa.Column("sent_at_ms", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["design_tasks.id"],
            name=op.f("fk_task_email_notifications_task_id_design_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_email_notifications")),
        sa.UniqueConstraint("public_id", name=op.f("uq_task_email_notifications_public_id")),
        sa.UniqueConstraint("task_id", name=op.f("uq_task_email_notifications_task_id")),
    )
    op.create_index(
        "ix_task_email_notifications_status_next",
        "task_email_notifications",
        ["status", "next_attempt_at_ms"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_task_email_notifications_status_next", table_name="task_email_notifications")
    op.drop_table("task_email_notifications")
    op.drop_index("ix_audit_logs_created", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_table("system_settings")
    op.drop_index("ix_admin_sessions_user_expires", table_name="admin_sessions")
    op.drop_index("ix_admin_sessions_token_active", table_name="admin_sessions")
    op.drop_table("admin_sessions")
    op.drop_table("admin_users")
    op.drop_index("ix_task_artifacts_task_created", table_name="task_artifacts")
    op.drop_table("task_artifacts")
    op.drop_table("idempotency_records")
    op.drop_index("ix_design_tasks_status_lease", table_name="design_tasks")
    op.drop_index("ix_design_tasks_status_created", table_name="design_tasks")
    op.drop_table("design_tasks")
    op.drop_table("design_preflights")
