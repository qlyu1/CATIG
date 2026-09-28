from __future__ import annotations

import asyncio
import secrets
import time
from dataclasses import dataclass
from urllib.parse import quote

from sqlalchemy import case, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import Database, DesignTaskRecord, TaskEmailNotificationRecord
from app.notifications.config import EmailConfig, read_email_config
from app.notifications.email import EmailDeliveryError, send_message
from app.notifications.security import NotificationTokenError, decrypt_access_token, encrypt_access_token
from app.notifications.templates import render_task_message
from app.settings import Settings
from app.tasks.models import TERMINAL_TASK_STATUSES


@dataclass(frozen=True)
class NotificationDelivery:
    notification_id: int
    status: str


def current_time_ms() -> int:
    return time.time_ns() // 1_000_000


def create_task_email_notification(
    session: AsyncSession,
    *,
    task_id: int,
    recipient_email: str,
    access_token: str,
    token_secret: str,
    now_ms: int,
) -> TaskEmailNotificationRecord:
    record = TaskEmailNotificationRecord(
        public_id=f"ntf_{secrets.token_urlsafe(18)}",
        task_id=task_id,
        recipient_email=recipient_email,
        access_token_ciphertext=encrypt_access_token(access_token, token_secret),
        status="pending",
        attempt_count=0,
        next_attempt_at_ms=now_ms,
        created_at_ms=now_ms,
        updated_at_ms=now_ms,
    )
    session.add(record)
    return record


async def deliver_one_pending_notification(database: Database, settings: Settings) -> NotificationDelivery | None:
    config = read_email_config(settings)
    if config.status != "ready":
        return None

    now_ms = current_time_ms()
    delivery_timeout = config.smtp_timeout_seconds * 6
    async with database.sessions() as session:
        # A crashed sender leaves a durable lease in updated_at_ms. Recovery
        # is bounded by max_attempts; SMTP itself provides at-least-once delivery.
        await session.execute(
            update(TaskEmailNotificationRecord)
            .where(
                TaskEmailNotificationRecord.status == "sending",
                TaskEmailNotificationRecord.updated_at_ms <= now_ms - (delivery_timeout + 60) * 1_000,
            )
            .values(
                status=case(
                    (TaskEmailNotificationRecord.attempt_count < config.max_attempts, "pending"), else_="failed"
                ),
                next_attempt_at_ms=now_ms,
                updated_at_ms=now_ms,
                last_error="Previous delivery lease expired",
            )
        )
        candidate_id = (
            select(TaskEmailNotificationRecord.id)
            .join(DesignTaskRecord, DesignTaskRecord.id == TaskEmailNotificationRecord.task_id)
            .where(
                TaskEmailNotificationRecord.status == "pending",
                TaskEmailNotificationRecord.next_attempt_at_ms <= now_ms,
                DesignTaskRecord.status.in_([status.value for status in TERMINAL_TASK_STATUSES] + ["interrupted"]),
            )
            .order_by(TaskEmailNotificationRecord.created_at_ms, TaskEmailNotificationRecord.id)
            .limit(1)
            .scalar_subquery()
        )
        changed = (
            await session.execute(
                update(TaskEmailNotificationRecord)
                .where(
                    TaskEmailNotificationRecord.id == candidate_id,
                    TaskEmailNotificationRecord.status == "pending",
                )
                .values(
                    status="sending",
                    attempt_count=TaskEmailNotificationRecord.attempt_count + 1,
                    updated_at_ms=now_ms,
                )
                .returning(TaskEmailNotificationRecord)
            )
        ).scalar_one_or_none()
        await session.commit()
    if changed is None:
        return None

    record = changed
    async with database.sessions() as session:
        task = await session.get(DesignTaskRecord, record.task_id)
    if task is None:
        return NotificationDelivery(notification_id=record.id, status="failed")

    # A task retry rotates public_id; old in-flight sends cannot complete the
    # new execution's notification, even when its attempt counter restarts.
    claim = (
        TaskEmailNotificationRecord.id == record.id,
        TaskEmailNotificationRecord.public_id == record.public_id,
        TaskEmailNotificationRecord.status == "sending",
        TaskEmailNotificationRecord.attempt_count == record.attempt_count,
        TaskEmailNotificationRecord.updated_at_ms == now_ms,
    )

    try:
        token = decrypt_access_token(record.access_token_ciphertext, settings.task_token_secret.get_secret_value())
        subject, body, html_body = _task_message(config, task, token)
        await asyncio.wait_for(
            send_message(config, record.recipient_email, subject, body, html_body=html_body),
            timeout=delivery_timeout,
        )
    except (NotificationTokenError, EmailDeliveryError, TimeoutError):
        retry = record.attempt_count < config.max_attempts
        status = "pending" if retry else "failed"
        async with database.sessions() as session:
            result = await session.execute(
                update(TaskEmailNotificationRecord)
                .where(*claim)
                .values(
                    status=status,
                    next_attempt_at_ms=current_time_ms() + min(3_600_000, 60_000 * (2 ** (record.attempt_count - 1))),
                    last_error="Email delivery failed or timed out",
                    updated_at_ms=current_time_ms(),
                )
                .returning(TaskEmailNotificationRecord.id)
            )
            updated = result.scalar_one_or_none()
            await session.commit()
        return NotificationDelivery(notification_id=record.id, status=status if updated else "superseded")

    async with database.sessions() as session:
        result = await session.execute(
            update(TaskEmailNotificationRecord)
            .where(*claim)
            .values(
                status="sent",
                sent_at_ms=current_time_ms(),
                updated_at_ms=current_time_ms(),
                last_error=None,
            )
            .returning(TaskEmailNotificationRecord.id)
        )
        updated = result.scalar_one_or_none()
        await session.commit()
    return NotificationDelivery(notification_id=record.id, status="sent" if updated else "superseded")


def _task_message(config: EmailConfig, task: DesignTaskRecord, token: str) -> tuple[str, str, str]:
    specification = task.specification
    project = str(specification.get("project", {}).get("name", task.public_id))
    link = (
        f"{config.frontend_base_url.rstrip('/')}/tasks/{quote(task.public_id, safe='')}"
        f"#access_token={quote(token, safe='')}"
    )
    return render_task_message(
        project=project, task_id=task.public_id, status=task.status, link=link,
    )
