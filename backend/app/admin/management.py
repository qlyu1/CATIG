from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.service import AdminPrincipal, AdminServiceError, append_audit_log, current_time_ms
from app.db import (
    AdminUserRecord,
    AuditLogRecord,
    DesignTaskRecord,
    TaskArtifactRecord,
    TaskEmailNotificationRecord,
)
from app.tasks.models import TaskStatus


@dataclass(frozen=True)
class DashboardTaskCounts:
    by_status: dict[str, int]
    failed_last_24_hours: int


async def dashboard_task_counts(
    session: AsyncSession,
    *,
    now_ms: int | None = None,
) -> DashboardTaskCounts:
    timestamp = current_time_ms() if now_ms is None else now_ms
    rows = await session.execute(
        select(DesignTaskRecord.status, func.count(DesignTaskRecord.id)).group_by(DesignTaskRecord.status)
    )
    by_status = {str(status): int(count) for status, count in rows.all()}
    failed_last_day = await session.scalar(
        select(func.count(DesignTaskRecord.id)).where(
            DesignTaskRecord.status.in_([TaskStatus.FAILED.value, TaskStatus.INTERRUPTED.value]),
            DesignTaskRecord.updated_at_ms >= timestamp - 86_400_000,
        )
    )
    return DashboardTaskCounts(by_status=by_status, failed_last_24_hours=int(failed_last_day or 0))


async def list_admin_tasks(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    status: str | None,
    query: str,
    is_example: bool | None = None,
) -> tuple[tuple[DesignTaskRecord, ...], int]:
    conditions = []
    if is_example is not None:
        conditions.append(DesignTaskRecord.is_example == is_example)
    if status:
        conditions.append(DesignTaskRecord.status == status)
    if query:
        pattern = f"%{query.strip()}%"
        conditions.append(
            or_(
                DesignTaskRecord.public_id.ilike(pattern),
                func.json_extract(DesignTaskRecord.specification, "$.project.name").ilike(pattern),
            )
        )
    count = await session.scalar(select(func.count(DesignTaskRecord.id)).where(*conditions))
    records = tuple(
        (
            await session.scalars(
                select(DesignTaskRecord)
                .where(*conditions)
                .order_by(DesignTaskRecord.created_at_ms.desc(), DesignTaskRecord.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
    )
    return records, int(count or 0)


async def get_admin_task(
    session: AsyncSession,
    *,
    task_id: str,
) -> tuple[DesignTaskRecord, tuple[TaskArtifactRecord, ...]]:
    task = await session.scalar(select(DesignTaskRecord).where(DesignTaskRecord.public_id == task_id))
    if task is None:
        raise AdminServiceError("ADMIN_TASK_NOT_FOUND", "Task was not found", status=404)
    artifacts = tuple(
        (
            await session.scalars(
                select(TaskArtifactRecord).where(TaskArtifactRecord.task_id == task.id).order_by(TaskArtifactRecord.id)
            )
        ).all()
    )
    return task, artifacts


async def cancel_admin_task(
    session: AsyncSession,
    *,
    task_id: str,
    principal: AdminPrincipal,
    request_id: str | None,
    now_ms: int | None = None,
) -> DesignTaskRecord:
    task, _ = await get_admin_task(session, task_id=task_id)
    timestamp = current_time_ms() if now_ms is None else now_ms
    if task.status == TaskStatus.CANCELLING.value:
        return task
    if task.status == TaskStatus.QUEUED.value:
        target_status = TaskStatus.CANCELLED
    elif task.status == TaskStatus.RUNNING.value:
        target_status = TaskStatus.CANCELLING
    else:
        raise AdminServiceError("ADMIN_TASK_NOT_CANCELLABLE", "Task cannot be cancelled", status=409)

    changed = (
        await session.execute(
            update(DesignTaskRecord)
            .where(DesignTaskRecord.id == task.id, DesignTaskRecord.status == task.status)
            .values(
                status=target_status.value,
                cancel_requested_at_ms=timestamp,
                updated_at_ms=timestamp,
            )
            .returning(DesignTaskRecord)
        )
    ).scalar_one_or_none()
    if changed is None:
        await session.rollback()
        raise AdminServiceError("ADMIN_TASK_NOT_CANCELLABLE", "Task state changed; refresh and retry", status=409)
    await append_audit_log(
        session,
        actor_admin_user_id=principal.user.id,
        action="task.cancel_requested",
        target_type="design_task",
        target_id=task.public_id,
        request_id=request_id,
        details={"previous_status": task.status, "status": target_status.value},
        now_ms=timestamp,
    )
    await session.commit()
    return changed


async def retry_admin_task(
    session: AsyncSession,
    *,
    task_id: str,
    principal: AdminPrincipal,
    request_id: str | None,
    now_ms: int | None = None,
) -> DesignTaskRecord:
    """Re-queue a failed or interrupted task from the administration console."""

    task, _ = await get_admin_task(session, task_id=task_id)
    if task.is_example or task.status not in {TaskStatus.FAILED.value, TaskStatus.INTERRUPTED.value}:
        raise AdminServiceError("ADMIN_TASK_NOT_RETRYABLE", "Task cannot be retried", status=409)

    timestamp = current_time_ms() if now_ms is None else now_ms
    changed = (
        await session.execute(
            update(DesignTaskRecord)
            .where(
                DesignTaskRecord.id == task.id, DesignTaskRecord.status == task.status,
                DesignTaskRecord.is_example.is_(False),
            )
            .values(
                status=TaskStatus.QUEUED.value,
                stage=None,
                progress=0.0,
                progress_details=None,
                lease_owner=None,
                lease_expires_at_ms=None,
                heartbeat_at_ms=None,
                cancel_requested_at_ms=None,
                error_code=None,
                error_message=None,
                diagnostic_id=None,
                updated_at_ms=timestamp,
            )
            .returning(DesignTaskRecord)
        )
    ).scalar_one_or_none()
    if changed is None:
        await session.rollback()
        raise AdminServiceError("ADMIN_TASK_NOT_RETRYABLE", "Task state changed; refresh and retry", status=409)

    notification = await session.scalar(
        select(TaskEmailNotificationRecord).where(TaskEmailNotificationRecord.task_id == task.id)
    )
    if notification is not None:
        notification.status = "pending"
        notification.attempt_count = 0
        notification.next_attempt_at_ms = timestamp
        notification.last_error = None
        notification.sent_at_ms = None
        notification.updated_at_ms = timestamp

    await append_audit_log(
        session,
        actor_admin_user_id=principal.user.id,
        action="task.retry_requested",
        target_type="design_task",
        target_id=task.public_id,
        request_id=request_id,
        details={"previous_status": task.status, "status": TaskStatus.QUEUED.value},
        now_ms=timestamp,
    )
    await session.commit()
    return changed


async def list_audit_logs(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
) -> tuple[tuple[tuple[AuditLogRecord, str | None], ...], int]:
    total = int(await session.scalar(select(func.count(AuditLogRecord.id))) or 0)
    rows = await session.execute(
        select(AuditLogRecord, AdminUserRecord.username)
        .outerjoin(AdminUserRecord, AdminUserRecord.id == AuditLogRecord.actor_admin_user_id)
        .order_by(AuditLogRecord.created_at_ms.desc(), AuditLogRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return tuple((record, username) for record, username in rows.all()), total


async def list_administrators(session: AsyncSession) -> tuple[AdminUserRecord, ...]:
    return tuple((await session.scalars(select(AdminUserRecord).order_by(AdminUserRecord.username))).all())
