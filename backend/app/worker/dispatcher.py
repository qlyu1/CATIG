from __future__ import annotations

import time

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import DesignTaskRecord, TaskArtifactRecord
from app.design.progress import ProgressDetails
from app.tasks.artifacts import ArtifactRegistration
from app.tasks.models import TaskStage, TaskStatus


def current_time_ms() -> int:
    return time.time_ns() // 1_000_000


async def claim_next_task(
    session: AsyncSession,
    *,
    worker_id: str,
    lease_seconds: int,
    max_concurrent_tasks: int = 1,
    now_ms: int | None = None,
) -> DesignTaskRecord | None:
    """Atomically claim the oldest queued design task.

    The candidate lookup is part of the conditional UPDATE. Competing SQLite
    writers therefore cannot both move the same row from queued to running.
    """

    claimed_at_ms = current_time_ms() if now_ms is None else now_ms
    if max_concurrent_tasks < 1:
        raise ValueError("max_concurrent_tasks must be positive")
    running_count = (
        select(func.count())
        .select_from(DesignTaskRecord)
        .where(DesignTaskRecord.status.in_([TaskStatus.RUNNING.value, TaskStatus.CANCELLING.value]))
        .scalar_subquery()
    )
    candidate_id = (
        select(DesignTaskRecord.id)
        .where(DesignTaskRecord.status == TaskStatus.QUEUED.value)
        .order_by(DesignTaskRecord.created_at_ms, DesignTaskRecord.id)
        .limit(1)
        .scalar_subquery()
    )
    statement = (
        update(DesignTaskRecord)
        .where(
            DesignTaskRecord.id == candidate_id,
            DesignTaskRecord.status == TaskStatus.QUEUED.value,
            running_count < max_concurrent_tasks,
        )
        .values(
            status=TaskStatus.RUNNING.value,
            stage=TaskStage.VALIDATION.value,
            progress=0.0,
            progress_details=None,
            lease_owner=worker_id,
            lease_expires_at_ms=claimed_at_ms + lease_seconds * 1_000,
            heartbeat_at_ms=claimed_at_ms,
            attempt=DesignTaskRecord.attempt + 1,
            error_code=None,
            error_message=None,
            diagnostic_id=None,
            updated_at_ms=claimed_at_ms,
        )
        .returning(DesignTaskRecord)
    )
    task = (await session.execute(statement)).scalar_one_or_none()
    await session.commit()
    return task


async def recover_expired_tasks(
    session: AsyncSession,
    *,
    now_ms: int | None = None,
) -> tuple[str, ...]:
    """Move tasks whose worker lease expired to an explicit interrupted state."""

    recovered_at_ms = current_time_ms() if now_ms is None else now_ms
    statement = (
        update(DesignTaskRecord)
        .where(
            DesignTaskRecord.status.in_([TaskStatus.RUNNING.value, TaskStatus.CANCELLING.value]),
            DesignTaskRecord.lease_expires_at_ms.is_not(None),
            DesignTaskRecord.lease_expires_at_ms <= recovered_at_ms,
        )
        .values(
            status=TaskStatus.INTERRUPTED.value,
            lease_owner=None,
            lease_expires_at_ms=None,
            error_code="WORKER_LEASE_EXPIRED",
            error_message="The worker stopped refreshing its task lease",
            updated_at_ms=recovered_at_ms,
        )
        .returning(DesignTaskRecord.public_id)
    )
    task_ids = tuple((await session.scalars(statement)).all())
    await session.commit()
    return task_ids


async def interrupt_claimed_task(
    session: AsyncSession, *, task_id: int, worker_id: str,
) -> bool:
    """Release an interrupted execution only while this worker still owns it."""
    changed_id = await session.scalar(
        update(DesignTaskRecord)
        .where(
            DesignTaskRecord.id == task_id,
            DesignTaskRecord.lease_owner == worker_id,
            DesignTaskRecord.status.in_([TaskStatus.RUNNING.value, TaskStatus.CANCELLING.value]),
        )
        .values(
            status=TaskStatus.INTERRUPTED.value,
            lease_owner=None,
            lease_expires_at_ms=None,
            error_code="WORKER_STOPPED",
            error_message="The worker stopped before the design pipeline completed; retry the task",
            updated_at_ms=current_time_ms(),
        )
        .returning(DesignTaskRecord.id)
    )
    await session.commit()
    return changed_id is not None


async def refresh_task_lease(
    session: AsyncSession,
    *,
    task_id: int,
    worker_id: str,
    lease_seconds: int,
    now_ms: int | None = None,
) -> bool:
    heartbeat_at_ms = current_time_ms() if now_ms is None else now_ms
    statement = (
        update(DesignTaskRecord)
        .where(
            DesignTaskRecord.id == task_id,
            DesignTaskRecord.lease_owner == worker_id,
            DesignTaskRecord.status.in_([TaskStatus.RUNNING.value, TaskStatus.CANCELLING.value]),
        )
        .values(
            heartbeat_at_ms=heartbeat_at_ms,
            lease_expires_at_ms=heartbeat_at_ms + lease_seconds * 1_000,
            updated_at_ms=heartbeat_at_ms,
        )
        .returning(DesignTaskRecord.id)
    )
    changed_id = (await session.execute(statement)).scalar_one_or_none()
    await session.commit()
    return changed_id is not None


async def update_task_progress(
    session: AsyncSession,
    *,
    task_id: int,
    worker_id: str,
    stage: TaskStage,
    progress: float,
    lease_seconds: int,
    details: ProgressDetails | None = None,
    now_ms: int | None = None,
) -> bool:
    if not 0 <= progress <= 1:
        raise ValueError("progress must be between zero and one")

    progress_at_ms = current_time_ms() if now_ms is None else now_ms
    statement = (
        update(DesignTaskRecord)
        .where(
            DesignTaskRecord.id == task_id,
            DesignTaskRecord.lease_owner == worker_id,
            DesignTaskRecord.status == TaskStatus.RUNNING.value,
            DesignTaskRecord.progress <= progress,
        )
        .values(
            stage=stage.value,
            progress=progress,
            progress_details=details.model_dump(mode="json") if details else None,
            heartbeat_at_ms=progress_at_ms,
            lease_expires_at_ms=progress_at_ms + lease_seconds * 1_000,
            updated_at_ms=progress_at_ms,
        )
        .returning(DesignTaskRecord.id)
    )
    changed_id = (await session.execute(statement)).scalar_one_or_none()
    await session.commit()
    return changed_id is not None


async def get_claimed_task_status(
    session: AsyncSession,
    *,
    task_id: int,
    worker_id: str,
) -> TaskStatus | None:
    status = await session.scalar(
        select(DesignTaskRecord.status).where(
            DesignTaskRecord.id == task_id,
            DesignTaskRecord.lease_owner == worker_id,
        )
    )
    return TaskStatus(status) if status is not None else None


async def cancel_claimed_task(
    session: AsyncSession,
    *,
    task_id: int,
    worker_id: str,
    now_ms: int | None = None,
) -> bool:
    cancelled_at_ms = current_time_ms() if now_ms is None else now_ms
    statement = (
        update(DesignTaskRecord)
        .where(
            DesignTaskRecord.id == task_id,
            DesignTaskRecord.lease_owner == worker_id,
            DesignTaskRecord.status == TaskStatus.CANCELLING.value,
        )
        .values(
            status=TaskStatus.CANCELLED.value,
            lease_owner=None,
            lease_expires_at_ms=None,
            heartbeat_at_ms=cancelled_at_ms,
            updated_at_ms=cancelled_at_ms,
        )
        .returning(DesignTaskRecord.id)
    )
    changed_id = (await session.execute(statement)).scalar_one_or_none()
    await session.commit()
    return changed_id is not None


async def complete_task(
    session: AsyncSession,
    *,
    task_id: int,
    worker_id: str,
    artifacts: tuple[ArtifactRegistration, ...] = (),
    now_ms: int | None = None,
) -> bool:
    completed_at_ms = current_time_ms() if now_ms is None else now_ms
    statement = (
        update(DesignTaskRecord)
        .where(
            DesignTaskRecord.id == task_id,
            DesignTaskRecord.lease_owner == worker_id,
            DesignTaskRecord.status == TaskStatus.RUNNING.value,
        )
        .values(
            status=TaskStatus.COMPLETED.value,
            stage=TaskStage.ARTIFACTS.value,
            progress=1.0,
            lease_owner=None,
            lease_expires_at_ms=None,
            heartbeat_at_ms=completed_at_ms,
            updated_at_ms=completed_at_ms,
        )
        .returning(DesignTaskRecord.id)
    )
    changed_id = (await session.execute(statement)).scalar_one_or_none()
    if changed_id is None:
        await session.rollback()
        return False
    for artifact in artifacts:
        session.add(
            TaskArtifactRecord(
                public_id=artifact.public_id,
                task_id=task_id,
                artifact_key=artifact.artifact_key,
                category=artifact.category,
                filename=artifact.filename,
                relative_path=artifact.relative_path,
                media_type=artifact.media_type,
                size_bytes=artifact.size_bytes,
                sha256=artifact.sha256,
                created_at_ms=artifact.created_at_ms,
            )
        )
    await session.commit()
    return True


async def fail_task(
    session: AsyncSession,
    *,
    task_id: int,
    worker_id: str,
    error_code: str,
    error_message: str,
    diagnostic_id: str,
    now_ms: int | None = None,
) -> bool:
    failed_at_ms = current_time_ms() if now_ms is None else now_ms
    statement = (
        update(DesignTaskRecord)
        .where(
            DesignTaskRecord.id == task_id,
            DesignTaskRecord.lease_owner == worker_id,
            DesignTaskRecord.status.in_([TaskStatus.RUNNING.value, TaskStatus.CANCELLING.value]),
        )
        .values(
            status=TaskStatus.FAILED.value,
            lease_owner=None,
            lease_expires_at_ms=None,
            heartbeat_at_ms=failed_at_ms,
            error_code=error_code,
            error_message=error_message[:500],
            diagnostic_id=diagnostic_id,
            updated_at_ms=failed_at_ms,
        )
        .returning(DesignTaskRecord.id)
    )
    changed_id = (await session.execute(statement)).scalar_one_or_none()
    await session.commit()
    return changed_id is not None
