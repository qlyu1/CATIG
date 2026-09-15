from __future__ import annotations

import asyncio
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

import typer
from sqlalchemy import delete, select

from app.db import Database, DesignPreflightRecord, DesignTaskRecord
from app.settings import Settings
from app.tasks.artifacts import task_workspace
from app.tasks.models import TaskStatus

cli = typer.Typer(
    name="vivo-sgrna-maintenance",
    help="Runtime retention and maintenance commands.",
    no_args_is_help=True,
)


@cli.command("status")
def status() -> None:
    """Check that the configured runtime database can be opened."""

    settings = Settings()
    database = Database(settings.database_url, busy_timeout_ms=settings.sqlite_busy_timeout_ms)

    async def ping() -> None:
        try:
            await database.ping()
        finally:
            await database.close()

    asyncio.run(ping())
    typer.echo("runtime database: ok")


@dataclass(frozen=True)
class RetentionReport:
    candidates: int
    removed: int


async def _prune(settings: Settings, *, retention_days: int, dry_run: bool) -> RetentionReport:
    if retention_days < 1:
        raise ValueError("retention_days must be positive")
    cutoff_ms = time.time_ns() // 1_000_000 - retention_days * 86_400_000
    terminal = tuple(
        status.value
        for status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED, TaskStatus.INTERRUPTED)
    )
    database = Database(settings.database_url, busy_timeout_ms=settings.sqlite_busy_timeout_ms)
    removed_paths: list[Path] = []
    try:
        async with database.sessions() as session:
            tasks = tuple(
                (
                    await session.execute(
                        select(DesignTaskRecord.id, DesignTaskRecord.public_id).where(
                            DesignTaskRecord.status.in_(terminal),
                            DesignTaskRecord.updated_at_ms < cutoff_ms,
                        )
                    )
                ).all()
            )
            if dry_run:
                return RetentionReport(candidates=len(tasks), removed=0)
            # End the candidate-read transaction. Each DELETE below rechecks
            # status/age atomically, so a concurrently retried task is retained.
            await session.rollback()
            for task in tasks:
                tasks_root = settings.runtime_dir.resolve() / "tasks"
                if tasks_root.is_symlink() or (tasks_root / task.public_id).is_symlink():
                    raise ValueError("task cleanup requires real workspace directories, not symbolic links")
                workspace = task_workspace(settings.runtime_dir, task.public_id)
                deleted = (
                    await session.execute(
                        delete(DesignTaskRecord)
                        .where(
                            DesignTaskRecord.id == task.id,
                            DesignTaskRecord.status.in_(terminal),
                            DesignTaskRecord.updated_at_ms < cutoff_ms,
                        )
                        .returning(DesignTaskRecord.preflight_id)
                    )
                ).scalar_one_or_none()
                if deleted is None:
                    continue
                # Artifact, idempotency and notification records use ON DELETE
                # CASCADE. A preflight can still be referenced by another task.
                await session.execute(
                    delete(DesignPreflightRecord).where(
                        DesignPreflightRecord.id == deleted,
                        ~select(DesignTaskRecord.id).where(DesignTaskRecord.preflight_id == deleted).exists(),
                    )
                )
                removed_paths.append(workspace)
            # File removal is irreversible, so it starts only after a confirmed
            # database commit. On commit failure every workspace remains intact.
            await session.commit()
            failures: list[Path] = []
            for workspace in removed_paths:
                try:
                    shutil.rmtree(workspace)
                except FileNotFoundError:
                    if workspace.exists():
                        failures.append(workspace)
                except OSError:
                    failures.append(workspace)
            if failures:
                paths = ", ".join(str(path) for path in failures)
                raise RuntimeError(
                    f"Removed {len(removed_paths)} task record(s), but some files remain at: {paths}. "
                    "Review these directories before removing the remaining files."
                )
            return RetentionReport(candidates=len(tasks), removed=len(removed_paths))
    finally:
        await database.close()


@cli.command("prune")
def prune(
    retention_days: int = typer.Option(None, min=1, max=3_650, help="Override configured terminal-task retention."),
    dry_run: bool = typer.Option(False, help="Report candidates without changing the database or files."),
) -> None:
    """Remove terminal tasks and their artifacts after the retention window."""

    settings = Settings()
    selected_days = retention_days or settings.task_retention_days
    report = asyncio.run(_prune(settings, retention_days=selected_days, dry_run=dry_run))
    action = "would remove" if dry_run else "removed"
    typer.echo(f"{action} {report.removed if not dry_run else report.candidates} task(s); retention={selected_days}d")


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
