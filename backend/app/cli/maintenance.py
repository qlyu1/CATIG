from __future__ import annotations

import asyncio

import typer

from app.db import Database
from app.settings import Settings
from app.tasks.retention import RetentionReport, prune_tasks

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


async def _prune(settings: Settings, *, retention_days: int, dry_run: bool) -> RetentionReport:
    database = Database(settings.database_url, busy_timeout_ms=settings.sqlite_busy_timeout_ms)
    try:
        return await prune_tasks(database, settings, retention_days=retention_days, dry_run=dry_run)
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
    if report.pending_files:
        typer.echo(f"file cleanup pending retry for {report.pending_files} task(s)")


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
