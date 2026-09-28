from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.management import get_admin_task
from app.admin.service import AdminPrincipal, AdminServiceError, append_audit_log
from app.db import DesignTaskRecord, TaskArtifactRecord
from app.design.result_index import read_overview
from app.design.results import QcDocument
from app.settings import Settings
from app.tasks.artifacts import ArtifactError, resolve_artifact_path
from app.tasks.result_queries import get_result_index
from app.tasks.service import TaskServiceError


def read_example_qc(runtime: Path, task: DesignTaskRecord, artifacts: tuple[TaskArtifactRecord, ...]) -> QcDocument:
    artifact = next((item for item in artifacts if item.artifact_key == "qc_report"), None)
    if artifact is None:
        raise ValueError("QC report is missing")
    try:
        path = resolve_artifact_path(runtime, task, artifact)
    except ArtifactError as error:
        raise ValueError("QC report failed verification") from error
    qc = QcDocument.model_validate_json(path.read_text(encoding="utf-8"))
    if qc.task_id != task.public_id:
        raise ValueError("QC identity does not match task")
    return qc


def validate_example(runtime: Path, task: DesignTaskRecord, artifacts: tuple[TaskArtifactRecord, ...]) -> None:
    if not {"result", "qc_report"}.issubset({item.artifact_key for item in artifacts}):
        raise ValueError("Result and QC report are required")
    for artifact in artifacts:
        resolve_artifact_path(runtime, task, artifact)
    overview = read_overview(get_result_index(runtime, task, artifacts))
    if overview.task_id != task.public_id:
        raise ValueError("Result identity does not match task")
    read_example_qc(runtime, task, artifacts)


async def set_example(
    session: AsyncSession,
    settings: Settings,
    *,
    task_id: str,
    enabled: bool,
    principal: AdminPrincipal,
    request_id: str | None,
) -> DesignTaskRecord:
    task, artifacts = await get_admin_task(session, task_id=task_id)
    if enabled:
        if task.status != "completed" or task.lease_owner is not None:
            raise AdminServiceError("EXAMPLE_NOT_READY", "Only completed tasks can be published", status=409)
        try:
            await run_in_threadpool(validate_example, settings.runtime_dir, task, artifacts)
        except (OSError, ValueError, sqlite3.Error, ArtifactError, TaskServiceError) as error:
            raise AdminServiceError(
                "EXAMPLE_NOT_READY",
                "Example results are missing or invalid",
                status=409,
            ) from error
    statement = update(DesignTaskRecord).where(
        DesignTaskRecord.id == task.id,
        DesignTaskRecord.is_example == task.is_example,
    )
    if enabled:
        statement = statement.where(DesignTaskRecord.status == "completed", DesignTaskRecord.lease_owner.is_(None))
    # Keep the original task completion time and retention age unchanged.
    changed = (
        await session.execute(
            statement.values(is_example=enabled).returning(DesignTaskRecord),
        )
    ).scalar_one_or_none()
    if changed is None:
        await session.rollback()
        raise AdminServiceError("EXAMPLE_STATE_CHANGED", "Task changed; refresh and retry", status=409)
    await append_audit_log(
        session,
        actor_admin_user_id=principal.user.id,
        action="task.example_published" if enabled else "task.example_unpublished",
        target_type="design_task",
        target_id=task.public_id,
        request_id=request_id,
        details={"is_example": enabled},
    )
    await session.commit()
    return changed


async def get_example(
    session: AsyncSession,
    task_id: str,
) -> tuple[DesignTaskRecord, tuple[TaskArtifactRecord, ...]]:
    task = await session.scalar(
        select(DesignTaskRecord).where(
            DesignTaskRecord.public_id == task_id,
            DesignTaskRecord.is_example.is_(True),
            DesignTaskRecord.status == "completed",
        )
    )
    if task is None:
        raise TaskServiceError("EXAMPLE_NOT_FOUND", "Example is unavailable", status=404)
    artifacts = tuple(
        (
            await session.scalars(
                select(TaskArtifactRecord).where(
                    TaskArtifactRecord.task_id == task.id,
                )
            )
        ).all()
    )
    return task, artifacts
