from __future__ import annotations

import asyncio
import logging
import os
import secrets
import signal
import socket
from dataclasses import dataclass

import typer

from app.admin.settings_service import apply_database_worker_settings
from app.db import Database
from app.design.native.build import prepare_binary
from app.notifications.service import deliver_one_pending_notification
from app.resources import ReferenceRegistry
from app.settings import Settings
from app.tasks.retention import run_due_retention, run_retention_loop
from app.worker.dispatcher import claim_next_task, interrupt_claimed_task, recover_expired_tasks
from app.worker.executor import execute_design_task
from app.worker.heartbeat import remove_heartbeat, write_heartbeat

cli = typer.Typer(
    name="vivo-sgrna-worker",
    help="Design Worker process commands.",
    no_args_is_help=True,
)


@cli.callback()
def worker_commands() -> None:
    """Commands owned by the independent Design Worker process."""


@dataclass(frozen=True)
class WorkerDependencyHealth:
    ready: bool
    reference_release_id: str | None
    errors: tuple[str, ...]


async def check_worker_dependencies(settings: Settings) -> WorkerDependencyHealth:
    errors: list[str] = []
    database = Database(settings.database_url, busy_timeout_ms=settings.sqlite_busy_timeout_ms)
    try:
        try:
            await database.ping()
        except Exception:
            errors.append("DATABASE_UNAVAILABLE")
    finally:
        await database.close()

    resource_health = ReferenceRegistry(settings.reference_data_dir).health()
    errors.extend(resource_health.errors)
    return WorkerDependencyHealth(
        ready=not errors,
        reference_release_id=resource_health.release_id,
        errors=tuple(sorted(set(errors))),
    )


@cli.command("check")
def check() -> None:
    """Verify that the Design Worker can access SQLite and reference data."""

    health = asyncio.run(check_worker_dependencies(Settings()))
    if not health.ready:
        typer.echo(f"not ready: {', '.join(health.errors)}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"ready: reference_release={health.reference_release_id}")


class DesignWorker:
    def __init__(self, settings: Settings, *, worker_id: str) -> None:
        if settings.worker_heartbeat_seconds >= settings.worker_lease_seconds:
            raise ValueError("worker heartbeat interval must be shorter than its lease")
        self.settings = settings
        self.worker_id = worker_id
        self.database = Database(
            settings.database_url,
            busy_timeout_ms=settings.sqlite_busy_timeout_ms,
        )

    async def close(self) -> None:
        await self.database.close()

    async def run_once(self) -> str | None:
        async with self.database.sessions() as session:
            await recover_expired_tasks(session)
        async with self.database.sessions() as session:
            task = await claim_next_task(
                session,
                worker_id=self.worker_id,
                lease_seconds=self.settings.worker_lease_seconds,
                max_concurrent_tasks=self.settings.worker_max_concurrent_tasks,
            )
        if task is None:
            return None
        try:
            await execute_design_task(
                self.database,
                self.settings,
                task,
                worker_id=self.worker_id,
            )
        except asyncio.CancelledError:
            # The executor has finished terminating the scientific process group.
            async with self.database.sessions() as session:
                await interrupt_claimed_task(session, task_id=task.id, worker_id=self.worker_id)
            raise
        return task.public_id


async def run_worker(settings: Settings, *, once: bool, worker_id: str) -> str | None:
    database = Database(settings.database_url, busy_timeout_ms=settings.sqlite_busy_timeout_ms)
    try:
        async with database.sessions() as session:
            effective_settings = await apply_database_worker_settings(session, settings)
    finally:
        await database.close()

    resource_health = ReferenceRegistry(effective_settings.reference_data_dir).health()
    if not resource_health.ready:
        raise RuntimeError(f"reference data is not ready: {', '.join(resource_health.errors)}")
    # Fail before claiming work if the image/local native build is out of date.
    prepare_binary(
        ReferenceRegistry(effective_settings.reference_data_dir)
        .file_for("offtarget.crispritz.2-6-6", "search_binary")
        .parent
        / "CRISPRofiler",
        effective_settings.runtime_dir / "native",
    )

    if once:
        write_heartbeat(
            effective_settings.runtime_dir,
            worker_id=worker_id,
            reference_release_id=resource_health.release_id,
            concurrency=1,
        )
        worker = DesignWorker(effective_settings, worker_id=worker_id)
        try:
            result = await worker.run_once()
            await deliver_one_pending_notification(worker.database, effective_settings)
            await run_due_retention(worker.database, effective_settings)
            return result
        finally:
            await worker.close()
            remove_heartbeat(effective_settings.runtime_dir, worker_id=worker_id)

    async def refresh_process_heartbeat() -> None:
        while True:
            write_heartbeat(
                effective_settings.runtime_dir,
                worker_id=worker_id,
                reference_release_id=resource_health.release_id,
                concurrency=effective_settings.worker_max_concurrent_tasks,
            )
            await asyncio.sleep(effective_settings.worker_heartbeat_seconds)

    async def run_notifications() -> None:
        notification_database = Database(
            effective_settings.database_url,
            busy_timeout_ms=effective_settings.sqlite_busy_timeout_ms,
        )
        try:
            while True:
                try:
                    delivery = await deliver_one_pending_notification(notification_database, effective_settings)
                except Exception:
                    # Do not log exception text: third-party errors may include credentials.
                    logging.getLogger(__name__).warning("Notification delivery iteration failed; retrying")
                    delivery = None
                await asyncio.sleep(0.1 if delivery else effective_settings.worker_poll_interval_seconds)
        finally:
            await notification_database.close()

    async def run_slot(slot: int) -> None:
        slot_worker = DesignWorker(effective_settings, worker_id=f"{worker_id}:slot-{slot + 1}")
        try:
            while True:
                task_id = await slot_worker.run_once()
                if task_id is None:
                    await asyncio.sleep(effective_settings.worker_poll_interval_seconds)
        finally:
            await slot_worker.close()

    async def run_retention() -> None:
        retention_database = Database(
            effective_settings.database_url, busy_timeout_ms=effective_settings.sqlite_busy_timeout_ms,
        )
        try:
            await run_retention_loop(retention_database, effective_settings)
        finally:
            await retention_database.close()

    try:
        async with asyncio.TaskGroup() as group:
            group.create_task(refresh_process_heartbeat())
            group.create_task(run_notifications())
            group.create_task(run_retention())
            for slot in range(effective_settings.worker_max_concurrent_tasks):
                group.create_task(run_slot(slot))
    finally:
        remove_heartbeat(effective_settings.runtime_dir, worker_id=worker_id)
    return None


def default_worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}:{secrets.token_hex(4)}"


async def run_worker_until_stopped(settings: Settings, *, once: bool, worker_id: str) -> str | None:
    """Translate Docker SIGTERM into cooperative asyncio cancellation and cleanup."""
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    assert task is not None
    stopping = False

    def request_stop() -> None:
        nonlocal stopping
        if not stopping:
            stopping = True
            logging.getLogger(__name__).info("Stopping worker and active design processes")
            task.cancel()

    previous_handler = signal.getsignal(signal.SIGTERM)
    loop.add_signal_handler(signal.SIGTERM, request_stop)
    try:
        return await run_worker(settings, once=once, worker_id=worker_id)
    except asyncio.CancelledError:
        if not stopping:
            raise
        return None
    finally:
        loop.remove_signal_handler(signal.SIGTERM)
        signal.signal(signal.SIGTERM, previous_handler)


@cli.command("run")
def run(
    once: bool = typer.Option(default=False, help="Process at most one queued task, then exit."),
    worker_id: str | None = typer.Option(default=None, help="Stable worker identity for leases."),
) -> None:
    """Run the dispatcher and execute claimed tasks in isolated child processes."""

    selected_worker_id = worker_id or default_worker_id()
    task_id = asyncio.run(run_worker_until_stopped(Settings(), once=once, worker_id=selected_worker_id))
    if once:
        typer.echo(f"processed: {task_id}" if task_id else "idle: no queued task")


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
