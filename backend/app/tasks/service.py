from __future__ import annotations

import secrets
import time
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.db import (
    DesignPreflightRecord,
    DesignTaskRecord,
    IdempotencyRecord,
    TaskArtifactRecord,
    TaskEmailNotificationRecord,
)
from app.design.models import DesignInput, DesignSpecification
from app.design.validation import (
    preflight_input_checksum,
    specification_checksum,
    validate_specification_dependencies,
)
from app.notifications.config import validate_email_address
from app.notifications.service import create_task_email_notification
from app.tasks.models import TaskStatus
from app.tasks.security import (
    derive_task_access_token,
    hash_idempotency_key,
    hash_task_access_token,
    task_access_token_matches,
)


class TaskServiceError(ValueError):
    def __init__(self, code: str, message: str, *, status: int):
        super().__init__(message)
        self.code = code
        self.status = status


@dataclass(frozen=True)
class TaskCreation:
    task: DesignTaskRecord
    access_token: str
    reused: bool


def current_time_ms() -> int:
    return time.time_ns() // 1_000_000


async def create_preflight(
    session: AsyncSession,
    design_input: DesignInput,
    *,
    reference_release_id: str,
    profile_id: str,
    profile_version: str,
    ttl_minutes: int,
    blocker_count: int,
    required_warning_codes: tuple[str, ...],
) -> DesignPreflightRecord:
    now_ms = current_time_ms()
    record = DesignPreflightRecord(
        public_id=f"pfl_{secrets.token_urlsafe(18)}",
        input_checksum=preflight_input_checksum(design_input),
        input_payload=design_input.model_dump(mode="json"),
        reference_release_id=reference_release_id,
        profile_id=profile_id,
        profile_version=profile_version,
        blocker_count=blocker_count,
        required_warning_codes=list(required_warning_codes),
        created_at_ms=now_ms,
        expires_at_ms=now_ms + ttl_minutes * 60_000,
    )
    session.add(record)
    await session.commit()
    return record


async def create_design_task(
    session: AsyncSession,
    specification: DesignSpecification,
    *,
    idempotency_key: str,
    token_secret: str,
    token_key_version: str,
    idempotency_ttl_hours: int,
) -> TaskCreation:
    now_ms = current_time_ms()
    request_checksum = specification_checksum(specification)
    key_hash = hash_idempotency_key(idempotency_key, token_secret)

    existing = await session.get(IdempotencyRecord, key_hash)
    if existing is not None:
        return await _resolve_existing_submission(
            session,
            existing,
            idempotency_key=idempotency_key,
            request_checksum=request_checksum,
            token_secret=token_secret,
            token_key_version=token_key_version,
            now_ms=now_ms,
        )

    preflight = await _require_valid_preflight(session, specification, now_ms=now_ms)
    task_id = f"tsk_{secrets.token_urlsafe(18)}"
    access_token = derive_task_access_token(task_id, idempotency_key, token_secret, token_key_version)
    profile = specification.experiment.algorithm_profile
    task = DesignTaskRecord(
        public_id=task_id,
        preflight_id=preflight.id,
        status=TaskStatus.QUEUED.value,
        stage=None,
        progress=0.0,
        specification_checksum=request_checksum,
        specification=specification.model_dump(mode="json"),
        profile_id=profile.id,
        profile_version=profile.version,
        reference_release_id=preflight.reference_release_id,
        task_access_token_hash=hash_task_access_token(access_token),
        created_at_ms=now_ms,
        updated_at_ms=now_ms,
    )
    session.add(task)
    await session.flush()
    if specification.notification_email:
        try:
            recipient_email = validate_email_address(specification.notification_email)
        except ValueError as error:
            raise TaskServiceError("NOTIFICATION_EMAIL_INVALID", "Notification email is invalid", status=422) from error
        create_task_email_notification(
            session,
            task_id=task.id,
            recipient_email=recipient_email,
            access_token=access_token,
            token_secret=token_secret,
            now_ms=now_ms,
        )
    idempotency = IdempotencyRecord(
        key_hash=key_hash,
        request_checksum=request_checksum,
        task_id=task.id,
        token_key_version=token_key_version,
        created_at_ms=now_ms,
        expires_at_ms=now_ms + idempotency_ttl_hours * 3_600_000,
    )
    session.add(idempotency)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        winner = await session.get(IdempotencyRecord, key_hash)
        if winner is None:
            raise
        return await _resolve_existing_submission(
            session,
            winner,
            idempotency_key=idempotency_key,
            request_checksum=request_checksum,
            token_secret=token_secret,
            token_key_version=token_key_version,
            now_ms=now_ms,
        )
    return TaskCreation(task=task, access_token=access_token, reused=False)


async def get_design_task(
    session: AsyncSession,
    *,
    task_id: str,
    access_token: str,
    include_specification: bool = True,
) -> DesignTaskRecord:
    statement = select(DesignTaskRecord).where(DesignTaskRecord.public_id == task_id)
    if not include_specification:
        statement = statement.options(defer(DesignTaskRecord.specification, raiseload=True))
    task = await session.scalar(statement)
    if task is None or not task_access_token_matches(access_token, task.task_access_token_hash):
        raise TaskServiceError("TASK_NOT_FOUND", "Task was not found", status=404)
    return task


async def request_design_task_cancellation(
    session: AsyncSession,
    *,
    task_id: str,
    access_token: str,
    now_ms: int | None = None,
) -> DesignTaskRecord:
    task = await get_design_task(session, task_id=task_id, access_token=access_token)
    requested_at_ms = current_time_ms() if now_ms is None else now_ms

    if task.status == TaskStatus.CANCELLING.value:
        return task
    if task.status == TaskStatus.QUEUED.value:
        target_status = TaskStatus.CANCELLED
    elif task.status == TaskStatus.RUNNING.value:
        target_status = TaskStatus.CANCELLING
    else:
        raise TaskServiceError(
            "TASK_NOT_CANCELLABLE",
            "Task cannot be cancelled in its current state",
            status=409,
        )

    statement = (
        update(DesignTaskRecord)
        .where(
            DesignTaskRecord.id == task.id,
            DesignTaskRecord.status == task.status,
        )
        .values(
            status=target_status.value,
            cancel_requested_at_ms=requested_at_ms,
            updated_at_ms=requested_at_ms,
        )
        .returning(DesignTaskRecord)
    )
    changed = (await session.execute(statement)).scalar_one_or_none()
    if changed is not None:
        await session.commit()
        return changed

    await session.rollback()
    current = await session.get(DesignTaskRecord, task.id)
    if current is not None and current.status == TaskStatus.CANCELLING.value:
        return current
    raise TaskServiceError(
        "TASK_NOT_CANCELLABLE",
        "Task cannot be cancelled in its current state",
        status=409,
    )


async def retry_design_task(
    session: AsyncSession,
    *,
    task_id: str,
    access_token: str,
    now_ms: int | None = None,
) -> DesignTaskRecord:
    """Re-queue a failed or interrupted task without changing its input.

    The task capability remains valid because retrying is an execution action
    on the same immutable task specification.  A new worker lease and attempt
    are assigned only when the dispatcher claims the queued task.
    """

    task = await get_design_task(session, task_id=task_id, access_token=access_token)
    if task.is_example or task.status not in {TaskStatus.FAILED.value, TaskStatus.INTERRUPTED.value}:
        raise TaskServiceError(
            "TASK_NOT_RETRYABLE",
            "Only failed or interrupted tasks can be retried",
            status=409,
        )

    queued_at_ms = current_time_ms() if now_ms is None else now_ms
    statement = (
        update(DesignTaskRecord)
        .where(
            DesignTaskRecord.id == task.id,
            DesignTaskRecord.status == task.status,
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
            updated_at_ms=queued_at_ms,
        )
        .returning(DesignTaskRecord)
    )
    queued = (await session.execute(statement)).scalar_one_or_none()
    if queued is None:
        await session.rollback()
        raise TaskServiceError(
            "TASK_NOT_RETRYABLE",
            "Task state changed; refresh and retry",
            status=409,
        )
    # A task has at most one notification record. Re-arm it for the new
    # execution attempt so a failure notice already sent for the previous
    # attempt does not suppress the completion/failure notice for this retry.
    notification = await session.scalar(
        select(TaskEmailNotificationRecord).where(TaskEmailNotificationRecord.task_id == task.id)
    )
    if notification is not None:
        notification.public_id = f"ntf_{secrets.token_urlsafe(18)}"
        notification.status = "pending"
        notification.attempt_count = 0
        notification.next_attempt_at_ms = queued_at_ms
        notification.last_error = None
        notification.sent_at_ms = None
        notification.updated_at_ms = queued_at_ms
    await session.commit()
    return queued


async def get_design_task_artifacts(
    session: AsyncSession,
    *,
    task_id: str,
    access_token: str,
) -> tuple[DesignTaskRecord, tuple[TaskArtifactRecord, ...]]:
    task = await get_design_task(session, task_id=task_id, access_token=access_token)
    artifacts = tuple(
        (
            await session.scalars(
                select(TaskArtifactRecord).where(TaskArtifactRecord.task_id == task.id).order_by(TaskArtifactRecord.id)
            )
        ).all()
    )
    return task, artifacts


async def get_design_task_artifact_by_key(
    session: AsyncSession,
    *,
    task_id: str,
    access_token: str,
    artifact_key: str,
) -> tuple[DesignTaskRecord, TaskArtifactRecord]:
    task = await get_design_task(session, task_id=task_id, access_token=access_token)
    artifact = await session.scalar(
        select(TaskArtifactRecord).where(
            TaskArtifactRecord.task_id == task.id,
            TaskArtifactRecord.artifact_key == artifact_key,
        )
    )
    if artifact is None:
        raise TaskServiceError("TASK_RESULT_NOT_READY", "Task result is not available", status=409)
    return task, artifact


async def get_design_task_artifact_by_id(
    session: AsyncSession,
    *,
    task_id: str,
    access_token: str,
    artifact_id: str,
) -> tuple[DesignTaskRecord, TaskArtifactRecord]:
    task = await get_design_task(session, task_id=task_id, access_token=access_token)
    artifact = await session.scalar(
        select(TaskArtifactRecord).where(
            TaskArtifactRecord.task_id == task.id,
            TaskArtifactRecord.public_id == artifact_id,
        )
    )
    if artifact is None:
        raise TaskServiceError("ARTIFACT_NOT_FOUND", "Artifact was not found", status=404)
    return task, artifact


async def _require_valid_preflight(
    session: AsyncSession,
    specification: DesignSpecification,
    *,
    now_ms: int,
) -> DesignPreflightRecord:
    preflight = await session.scalar(
        select(DesignPreflightRecord).where(DesignPreflightRecord.public_id == specification.preflight.id)
    )
    if preflight is None:
        raise TaskServiceError("PREFLIGHT_NOT_FOUND", "Preflight was not found", status=409)
    if preflight.expires_at_ms <= now_ms:
        raise TaskServiceError("PREFLIGHT_EXPIRED", "Preflight has expired", status=409)
    if preflight.input_checksum != specification.preflight.input_checksum:
        raise TaskServiceError("PREFLIGHT_INPUT_STALE", "Preflight does not match the current design input", status=409)
    expected_expiry_ms = int(specification.preflight.expires_at.timestamp() * 1_000)
    if expected_expiry_ms != preflight.expires_at_ms:
        raise TaskServiceError("PREFLIGHT_INVALID", "Preflight metadata does not match", status=409)
    if preflight.blocker_count:
        raise TaskServiceError("PREFLIGHT_BLOCKED", "Preflight blockers must be resolved", status=409)
    required_warnings = set(preflight.required_warning_codes)
    if not required_warnings.issubset(specification.acknowledged_warnings):
        raise TaskServiceError("WARNINGS_NOT_ACKNOWLEDGED", "Required warnings were not acknowledged", status=409)

    validate_specification_dependencies(
        specification,
        reference_release_id=preflight.reference_release_id,
        profile_id=preflight.profile_id,
        profile_version=preflight.profile_version,
    )
    return preflight


async def _resolve_existing_submission(
    session: AsyncSession,
    record: IdempotencyRecord,
    *,
    idempotency_key: str,
    request_checksum: str | None,
    token_secret: str,
    token_key_version: str,
    now_ms: int,
) -> TaskCreation:
    if record.expires_at_ms <= now_ms:
        raise TaskServiceError("IDEMPOTENCY_EXPIRED", "Idempotency record has expired", status=409)
    if request_checksum is not None and record.request_checksum != request_checksum:
        raise TaskServiceError("IDEMPOTENCY_KEY_REUSED", "Idempotency key was used for another request", status=409)
    if record.token_key_version != token_key_version:
        raise TaskServiceError(
            "TOKEN_KEY_VERSION_UNAVAILABLE",
            "The submission token key version is no longer available",
            status=410,
        )
    task = await session.get(DesignTaskRecord, record.task_id)
    if task is None:
        raise TaskServiceError("SUBMISSION_NOT_FOUND", "Submission was not found", status=404)
    access_token = derive_task_access_token(task.public_id, idempotency_key, token_secret, token_key_version)
    return TaskCreation(task=task, access_token=access_token, reused=True)
