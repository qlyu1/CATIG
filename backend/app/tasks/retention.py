"""Shared task deletion and retention; no scheduler or database schema is required."""

from __future__ import annotations

import asyncio
import logging
import shutil
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.settings_service import read_runtime_settings
from app.db import Database, DesignPreflightRecord, DesignTaskRecord, SystemSettingRecord, TaskEmailNotificationRecord
from app.settings import Settings
from app.tasks.artifacts import TASK_ID_PATTERN, task_workspace
from app.tasks.models import TERMINAL_TASK_STATUSES, TaskStatus
from app.tasks.service import TaskServiceError, get_design_task

logger = logging.getLogger(__name__)
DELETABLE_STATUSES = tuple(status.value for status in TERMINAL_TASK_STATUSES | {TaskStatus.INTERRUPTED})
CLEANUP_POLL_SECONDS = 60
CLEANUP_TIMEZONE = timezone(timedelta(hours=8))
LAST_CLEANUP_DATE_KEY = "task_cleanup_last_attempt_date"


@dataclass(frozen=True)
class RetentionReport:
    candidates: int
    removed: int
    pending_files: int = 0


def _paths(settings: Settings, task_id: str) -> tuple[Path, Path]:
    # Check before resolving: never traverse a symlink to delete another directory.
    root = settings.runtime_dir.resolve()
    tasks = root / "tasks"
    markers = root / "task-deletions"
    if not TASK_ID_PATTERN.fullmatch(task_id):
        raise ValueError("invalid task cleanup ID")
    if any(path.is_symlink() for path in (tasks, tasks / task_id, markers, markers / task_id)):
        raise ValueError("task cleanup requires real paths")
    return task_workspace(root, task_id), markers / task_id


def _mark_pending(settings: Settings, task_id: str) -> None:
    _, marker = _paths(settings, task_id)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch(exist_ok=True)


def _remove_files(settings: Settings, task_id: str) -> bool:
    try:
        workspace, marker = _paths(settings, task_id)
        try:
            shutil.rmtree(workspace)
        except FileNotFoundError:
            if workspace.exists():
                raise
        marker.unlink(missing_ok=True)
        return True
    except (OSError, ValueError):
        # Leave the marker for the worker to retry. No credentials or paths in logs.
        logger.warning("Task file cleanup deferred: %s", task_id)
        return False


def _pending_ids(settings: Settings) -> list[str]:
    root = settings.runtime_dir.resolve() / "task-deletions"
    if root.is_symlink():
        raise ValueError("task cleanup requires real paths")
    if not root.exists():
        return []
    return [
        path.name
        for path in root.iterdir()
        if TASK_ID_PATTERN.fullmatch(path.name) and not path.is_symlink() and path.is_file()
    ]


async def retry_pending_files(database: Database, settings: Settings) -> int:
    pending = 0
    for task_id in await asyncio.to_thread(_pending_ids, settings):
        async with database.sessions() as session:
            existing = await session.scalar(select(DesignTaskRecord.id).where(DesignTaskRecord.public_id == task_id))
        # A marker written by a rolled-back or uncommitted deletion never authorizes cleanup.
        if existing is None and not await asyncio.to_thread(_remove_files, settings, task_id):
            pending += 1
    return pending


async def _delete_record(
    session: AsyncSession,
    settings: Settings,
    task_id: str,
    *,
    cutoff_ms: int | None = None,
) -> bool:
    # A conditional DELETE takes the SQLite write lock before touching the filesystem.
    # Retrying/claiming a task or starting email delivery cannot race past this guard.
    sending = (
        select(TaskEmailNotificationRecord.id)
        .where(
            TaskEmailNotificationRecord.task_id == DesignTaskRecord.id,
            TaskEmailNotificationRecord.status == "sending",
            TaskEmailNotificationRecord.updated_at_ms
            > time.time_ns() // 1_000_000 - (settings.smtp_timeout_seconds * 6 + 60) * 1_000,
        )
        .exists()
    )
    statement = delete(DesignTaskRecord).where(
        DesignTaskRecord.public_id == task_id,
        DesignTaskRecord.is_example.is_(False),
        DesignTaskRecord.status.in_(DELETABLE_STATUSES),
        DesignTaskRecord.lease_owner.is_(None),
        ~sending,
    )
    if cutoff_ms is not None:
        statement = statement.where(DesignTaskRecord.updated_at_ms < cutoff_ms)
    try:
        preflight_id = (await session.execute(statement.returning(DesignTaskRecord.preflight_id))).scalar_one_or_none()
        if preflight_id is None:
            await session.rollback()
            return False
        # The empty marker survives process interruption between commit and file removal.
        # Files remain intact until commit succeeds; cascade deletes remove notification/access metadata.
        _mark_pending(settings, task_id)
        await session.execute(
            delete(DesignPreflightRecord).where(
                DesignPreflightRecord.id == preflight_id,
                ~select(DesignTaskRecord.id).where(DesignTaskRecord.preflight_id == preflight_id).exists(),
            )
        )
        await session.commit()
    except BaseException:
        await session.rollback()
        raise
    await asyncio.to_thread(_remove_files, settings, task_id)
    return True


async def delete_authorized_task(
    database: Database,
    settings: Settings,
    *,
    task_id: str,
    access_token: str,
) -> None:
    async with database.sessions() as session:
        task = await get_design_task(session, task_id=task_id, access_token=access_token, include_specification=False)
        if task.is_example:
            raise TaskServiceError("EXAMPLE_PROTECTED", "Unpublish the example before deleting it", status=409)
        await session.rollback()
        try:
            deleted = await _delete_record(session, settings, task_id)
        except (OSError, ValueError) as error:
            raise TaskServiceError("TASK_DELETE_FAILED", "Task deletion could not be completed", status=503) from error
        if not deleted:
            raise TaskServiceError(
                "TASK_NOT_DELETABLE",
                "End the task and wait for pending operations before deleting it",
                status=409,
            )


async def prune_tasks(
    database: Database,
    settings: Settings,
    *,
    retention_days: int,
    dry_run: bool = False,
) -> RetentionReport:
    if retention_days < 1:
        raise ValueError("retention_days must be positive")
    cutoff_ms = time.time_ns() // 1_000_000 - retention_days * 86_400_000
    eligible = (
        DesignTaskRecord.status.in_(DELETABLE_STATUSES), DesignTaskRecord.updated_at_ms < cutoff_ms,
        DesignTaskRecord.is_example.is_(False),
    )
    async with database.sessions() as session:
        count = await session.scalar(select(func.count()).select_from(DesignTaskRecord).where(*eligible)) or 0
    if dry_run:
        return RetentionReport(candidates=count, removed=0)
    removed = 0
    cursor = ""
    while True:
        async with database.sessions() as session:
            ids = list(
                await session.scalars(
                    select(DesignTaskRecord.public_id)
                    .where(
                        *eligible,
                        DesignTaskRecord.public_id > cursor,
                    )
                    .order_by(DesignTaskRecord.public_id)
                    .limit(100)
                )
            )
            await session.rollback()
        if not ids:
            break
        for task_id in ids:
            async with database.sessions() as session:
                try:
                    removed += int(await _delete_record(session, settings, task_id, cutoff_ms=cutoff_ms))
                except (OSError, ValueError):
                    logger.warning("Task retention cleanup deferred: %s", task_id)
        cursor = ids[-1]
    pending = await retry_pending_files(database, settings)
    return RetentionReport(candidates=count, removed=removed, pending_files=pending)


async def run_due_retention(
    database: Database, settings: Settings, *, now: datetime | None = None,
) -> RetentionReport | None:
    """Claim one daily attempt in SQLite; independent of host/container timezone."""
    local_now = (now or datetime.now(CLEANUP_TIMEZONE)).astimezone(CLEANUP_TIMEZONE)
    today = local_now.date().isoformat()
    async with database.sessions() as session:
        values = {item.key: item.effective for item in await read_runtime_settings(session, settings)}
        if local_now.hour * 60 + local_now.minute < values["task_cleanup_minute_of_day"]:
            return None
        last_attempt = await session.get(SystemSettingRecord, LAST_CLEANUP_DATE_KEY)
        if last_attempt and str(last_attempt.value) >= today:
            return None
        # End the read transaction before acquiring SQLite's write lock.
        await session.rollback()
        statement = insert(SystemSettingRecord).values(
            key=LAST_CLEANUP_DATE_KEY, value=today, updated_at_ms=int(local_now.timestamp() * 1_000),
        )
        claimed = await session.scalar(statement.on_conflict_do_update(
            index_elements=[SystemSettingRecord.key],
            set_={"value": today, "updated_at_ms": int(local_now.timestamp() * 1_000)},
            where=func.json_extract(SystemSettingRecord.value, "$") < today,
        ).returning(SystemSettingRecord.key))
        await session.commit()
    if claimed is None:
        return None
    return await prune_tasks(database, settings, retention_days=settings.task_retention_days)


async def run_retention_loop(database: Database, settings: Settings) -> None:
    while True:
        try:
            await run_due_retention(database, settings)
        except Exception:
            logger.warning("Task retention check failed; claimed cleanup attempts resume on the next day")
        await asyncio.sleep(CLEANUP_POLL_SECONDS)
