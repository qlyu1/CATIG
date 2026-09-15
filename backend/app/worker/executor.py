from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import signal
import sys
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

from app.db import Database, DesignTaskRecord
from app.resources import ReferenceSnapshot
from app.settings import Settings
from app.tasks.artifacts import (
    ArtifactError,
    ArtifactFile,
    discard_published_artifacts,
    publish_artifact_files,
    task_workspace,
)
from app.tasks.diagnostics import write_failure_diagnostic
from app.tasks.models import TaskStatus
from app.worker.dispatcher import (
    cancel_claimed_task,
    complete_task,
    fail_task,
    get_claimed_task_status,
    refresh_task_lease,
    update_task_progress,
)
from app.worker.protocol import CompleteEvent, ProgressEvent, RunnerProtocolError, parse_runner_event

TASK_ID_PATTERN = re.compile(r"^tsk_[A-Za-z0-9_-]{16,64}$")
MAX_EVENT_LINE_BYTES = 16 * 1024
MAX_RUNNER_LOG_BYTES = 32 * 1024
PIPELINE_RUNNER_MODULE = "app.worker.pipeline_runner"
PROGRESS_WRITE_INTERVAL_SECONDS = 5.0


class TaskExecutionError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class TaskLeaseLostError(RuntimeError):
    pass


class TaskCancellationRequested(RuntimeError):
    pass


async def execute_design_task(
    database: Database,
    settings: Settings,
    task: DesignTaskRecord,
    *,
    worker_id: str,
) -> bool:
    """Run one claimed task in an isolated process and publish verified outputs."""

    try:
        input_path = _write_task_input(settings.runtime_dir, task)
    except (OSError, TypeError, ValueError) as error:
        return await _mark_failure(
            database,
            task,
            worker_id=worker_id,
            code="TASK_INPUT_PREPARATION_FAILED",
            message="The task input could not be prepared",
            cause=error,
            runtime_dir=settings.runtime_dir,
        )

    task_root = task_workspace(settings.runtime_dir, task.public_id)
    with TemporaryDirectory(dir=task_root, prefix=".pipeline-") as temporary_directory:
        output_directory = Path(temporary_directory) / "outputs"
        runner_stderr_path = Path(temporary_directory) / "runner.stderr.log"
        try:
            stderr_handle = runner_stderr_path.open("wb")
        except OSError as error:
            return await _mark_failure(
                database,
                task,
                worker_id=worker_id,
                code="DESIGN_RUNNER_START_FAILED",
                message="The scientific design runner could not be started",
                cause=error,
                runtime_dir=settings.runtime_dir,
            )
        spawn_task = asyncio.create_task(
            asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                PIPELINE_RUNNER_MODULE,
                "--input",
                str(input_path),
                "--output",
                str(output_directory),
                "--reference-root",
                str(settings.reference_data_dir),
                "--task-id",
                task.public_id,
                "--reference-release",
                task.reference_release_id,
                "--threads",
                str(settings.worker_threads),
                "--timeout-seconds",
                str(settings.worker_task_timeout_seconds),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
            )
        )
        try:
            # A stop signal can arrive while asyncio is handing over the child.
            # Retain the spawn result so cleanup always has a process-group ID.
            process = await asyncio.shield(spawn_task)
        except asyncio.CancelledError:
            try:
                process = await spawn_task
            except OSError:
                pass
            else:
                await _terminate_process_group(process)
            finally:
                stderr_handle.close()
            raise
        except OSError as error:
            stderr_handle.close()
            return await _mark_failure(
                database,
                task,
                worker_id=worker_id,
                code="DESIGN_RUNNER_START_FAILED",
                message="The scientific design runner could not be started",
                cause=error,
                runtime_dir=settings.runtime_dir,
            )

        stderr_task = asyncio.create_task(_capture_stderr(process, stderr_handle))
        try:
            await _consume_runner_events(
                process,
                database,
                settings,
                task,
                worker_id=worker_id,
            )
            await _raise_if_task_not_running(database, task, worker_id=worker_id)
            _validate_pipeline_specification(output_directory, task)
            reference_snapshot = _load_reference_snapshot(output_directory, task)
            registrations = publish_artifact_files(
                settings.runtime_dir,
                task,
                _pipeline_artifact_files(output_directory),
                reference_snapshot=reference_snapshot,
            )
            try:
                async with database.sessions() as session:
                    completed = await complete_task(
                        session,
                        task_id=task.id,
                        worker_id=worker_id,
                        artifacts=registrations,
                    )
            except BaseException:
                discard_published_artifacts(settings.runtime_dir, task)
                raise
            if not completed:
                discard_published_artifacts(settings.runtime_dir, task)
                await _raise_if_task_not_running(database, task, worker_id=worker_id)
                raise TaskLeaseLostError("task lease was lost before completion")
            return True
        except asyncio.CancelledError:
            await _terminate_process_group(process)
            raise
        except TaskCancellationRequested:
            await _terminate_process_group(process)
            async with database.sessions() as session:
                return await cancel_claimed_task(
                    session,
                    task_id=task.id,
                    worker_id=worker_id,
                )
        except TaskLeaseLostError:
            await _terminate_process_group(process)
            return False
        except TimeoutError as error:
            await _terminate_process_group(process)
            await stderr_task
            return await _mark_failure(
                database,
                task,
                worker_id=worker_id,
                code="DESIGN_RUNNER_TIMEOUT",
                message="The scientific design pipeline exceeded its execution time limit",
                cause=error,
                runtime_dir=settings.runtime_dir,
                source_paths=(runner_stderr_path, output_directory / "audit" / "crispritz.log"),
            )
        except ArtifactError as error:
            await _terminate_process_group(process)
            await stderr_task
            return await _mark_failure(
                database,
                task,
                worker_id=worker_id,
                code="DESIGN_ARTIFACT_INVALID",
                message="The scientific design pipeline did not produce a complete artifact set",
                cause=error,
                runtime_dir=settings.runtime_dir,
                source_paths=(runner_stderr_path, output_directory / "audit" / "crispritz.log"),
            )
        except (RunnerProtocolError, TaskExecutionError, ValueError) as error:
            await _terminate_process_group(process)
            await stderr_task
            code = error.code if isinstance(error, TaskExecutionError) else "DESIGN_RUNNER_PROTOCOL_ERROR"
            return await _mark_failure(
                database,
                task,
                worker_id=worker_id,
                code=code,
                message="The scientific design pipeline did not complete successfully",
                cause=error,
                runtime_dir=settings.runtime_dir,
                source_paths=(runner_stderr_path, output_directory / "audit" / "crispritz.log"),
            )
        finally:
            await asyncio.gather(stderr_task, return_exceptions=True)
            stderr_handle.close()


async def _capture_stderr(process: asyncio.subprocess.Process, handle: BinaryIO) -> None:
    """Continuously drain stderr while retaining only a bounded tail on disk."""
    if process.stderr is None:
        return
    tail = bytearray()
    while chunk := await process.stderr.read(8192):
        tail.extend(chunk)
        del tail[:-MAX_RUNNER_LOG_BYTES]
        handle.seek(0)
        handle.write(tail)
        handle.truncate()
        handle.flush()


async def _consume_runner_events(
    process: asyncio.subprocess.Process,
    database: Database,
    settings: Settings,
    task: DesignTaskRecord,
    *,
    worker_id: str,
) -> None:
    if process.stdout is None:
        raise TaskExecutionError("DESIGN_RUNNER_STREAM_UNAVAILABLE", "runner stdout is unavailable")

    loop = asyncio.get_running_loop()
    deadline = loop.time() + settings.worker_task_timeout_seconds
    completed_event_received = False
    pending: ProgressEvent | None = None
    last_marker: tuple[object, ...] | None = None
    last_write = float("-inf")
    next_heartbeat = loop.time() + settings.worker_heartbeat_seconds

    async def flush_progress() -> None:
        nonlocal pending, last_marker, last_write, next_heartbeat
        if pending is None:
            return
        async with database.sessions() as session:
            updated = await update_task_progress(
                session, task_id=task.id, worker_id=worker_id,
                stage=pending.stage, progress=pending.progress,
                details=pending.details, lease_seconds=settings.worker_lease_seconds,
            )
        if not updated:
            await _raise_if_task_not_running(database, task, worker_id=worker_id)
            raise TaskLeaseLostError("task lease was lost while updating progress")
        last_marker = (
            pending.stage, pending.details.phase if pending.details else None,
            pending.details.round_number if pending.details else None,
        )
        pending = None
        last_write = loop.time()
        next_heartbeat = last_write + settings.worker_heartbeat_seconds

    while True:
        if pending is not None and loop.time() - last_write >= PROGRESS_WRITE_INTERVAL_SECONDS:
            await flush_progress()
        if loop.time() >= next_heartbeat:
            await _refresh_or_raise(database, settings, task, worker_id=worker_id)
            next_heartbeat = loop.time() + settings.worker_heartbeat_seconds
        remaining = deadline - loop.time()
        if remaining <= 0:
            raise TimeoutError
        wake_at = min(deadline, next_heartbeat)
        if pending is not None:
            wake_at = min(wake_at, last_write + PROGRESS_WRITE_INTERVAL_SECONDS)
        try:
            line = await asyncio.wait_for(
                process.stdout.readline(),
                timeout=max(0.001, wake_at - loop.time()),
            )
        except TimeoutError:
            continue

        if not line:
            await flush_progress()
            break
        if len(line) > MAX_EVENT_LINE_BYTES:
            raise RunnerProtocolError("runner event exceeds the size limit")
        if completed_event_received:
            raise RunnerProtocolError("runner emitted data after completion")

        event = parse_runner_event(line)
        if isinstance(event, CompleteEvent):
            await flush_progress()
            await _raise_if_task_not_running(database, task, worker_id=worker_id)
            completed_event_received = True
            continue
        if isinstance(event, ProgressEvent):
            pending = event
            marker = (
                event.stage, event.details.phase if event.details else None,
                event.details.round_number if event.details else None,
            )
            if marker != last_marker:
                await flush_progress()

    remaining = deadline - loop.time()
    if remaining <= 0:
        raise TimeoutError
    return_code = await asyncio.wait_for(process.wait(), timeout=remaining)
    if return_code != 0:
        raise TaskExecutionError("DESIGN_PIPELINE_FAILED", f"runner exited with code {return_code}")
    if not completed_event_received:
        raise TaskExecutionError("DESIGN_RUNNER_INCOMPLETE", "runner did not emit a completion event")


def _pipeline_artifact_files(output_directory: Path) -> tuple[ArtifactFile, ...]:
    files = [
        ArtifactFile(
            "specification",
            "manifest",
            "specification.json",
            "application/json",
            output_directory / "specification.json",
        ),
        ArtifactFile("result", "result", "result.json", "application/json", output_directory / "result.json"),
        ArtifactFile(
            "qc_report",
            "qc",
            "qc_report.json",
            "application/json",
            output_directory / "qc_report.json",
        ),
        ArtifactFile(
            "selected_library",
            "data",
            "selected_library.csv",
            "text/csv",
            output_directory / "selected_library.csv",
        ),
        ArtifactFile(
            "all_candidates",
            "data",
            "all_candidates.csv",
            "text/csv",
            output_directory / "all_candidates.csv",
        ),
        ArtifactFile(
            "reference_snapshot",
            "manifest",
            "reference_snapshot.json",
            "application/json",
            output_directory / "reference_snapshot.json",
        ),
    ]
    optional_files = (
        ArtifactFile(
            "result_index",
            "data",
            "result_index.sqlite3",
            "application/vnd.sqlite3",
            output_directory / "result_index.sqlite3",
        ),
        ArtifactFile("gene_summary", "result", "gene_summary.csv", "text/csv", output_directory / "gene_summary.csv"),
        ArtifactFile(
            "guide_details", "result", "guide_details.csv", "text/csv", output_directory / "guide_details.csv"
        ),
        ArtifactFile(
            "crispritz_log",
            "data",
            "crispritz.log",
            "text/plain",
            output_directory / "audit" / "crispritz.log",
        ),
        ArtifactFile(
            "crispritz_targets",
            "data",
            "crispritz_shortlist.targets.txt",
            "text/tab-separated-values",
            output_directory / "audit" / "crispritz_shortlist.targets.txt",
        ),
        ArtifactFile(
            "shortlist_guides",
            "data",
            "shortlist.guides.txt",
            "text/plain",
            output_directory / "audit" / "shortlist.guides.txt",
        ),
    )
    files.extend(item for item in optional_files if item.source_path.is_file())
    return tuple(files)


def _load_reference_snapshot(
    output_directory: Path,
    task: DesignTaskRecord,
) -> ReferenceSnapshot:
    snapshot_path = output_directory / "reference_snapshot.json"
    if snapshot_path.is_symlink() or not snapshot_path.is_file():
        raise ArtifactError("pipeline reference snapshot is missing")
    try:
        snapshot = ReferenceSnapshot.model_validate_json(snapshot_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ArtifactError("pipeline reference snapshot is invalid") from error
    specification = task.specification
    organism = specification.get("organism")
    if not isinstance(organism, dict):
        raise ArtifactError("task organism is unavailable")
    if (
        snapshot.release_id != task.reference_release_id
        or snapshot.species != organism.get("species")
        or snapshot.assembly != organism.get("assembly")
    ):
        raise ArtifactError("pipeline reference snapshot does not match the task")
    return snapshot


def _validate_pipeline_specification(
    output_directory: Path,
    task: DesignTaskRecord,
) -> None:
    specification_path = output_directory / "specification.json"
    if specification_path.is_symlink() or not specification_path.is_file():
        raise ArtifactError("pipeline specification is missing")
    try:
        specification = json.loads(specification_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ArtifactError("pipeline specification is invalid") from error
    if specification != task.specification:
        raise ArtifactError("pipeline specification does not match the task")


async def _refresh_or_raise(
    database: Database,
    settings: Settings,
    task: DesignTaskRecord,
    *,
    worker_id: str,
) -> None:
    await _raise_if_task_not_running(database, task, worker_id=worker_id)
    async with database.sessions() as session:
        refreshed = await refresh_task_lease(
            session,
            task_id=task.id,
            worker_id=worker_id,
            lease_seconds=settings.worker_lease_seconds,
        )
    if not refreshed:
        raise TaskLeaseLostError("task lease was lost during heartbeat")


async def _raise_if_task_not_running(
    database: Database,
    task: DesignTaskRecord,
    *,
    worker_id: str,
) -> None:
    async with database.sessions() as session:
        status = await get_claimed_task_status(
            session,
            task_id=task.id,
            worker_id=worker_id,
        )
    if status is TaskStatus.CANCELLING:
        raise TaskCancellationRequested("task cancellation was requested")
    if status is not TaskStatus.RUNNING:
        raise TaskLeaseLostError("task lease was lost")


def _write_task_input(runtime_dir: Path, task: DesignTaskRecord) -> Path:
    if not TASK_ID_PATTERN.fullmatch(task.public_id):
        raise ValueError("task ID is not safe for a workspace path")

    task_root = (runtime_dir / "tasks" / task.public_id).resolve()
    expected_parent = (runtime_dir / "tasks").resolve()
    if task_root.parent != expected_parent:
        raise ValueError("task workspace escaped the runtime directory")

    input_dir = task_root / "input"
    input_dir.mkdir(parents=True, exist_ok=True)
    input_path = input_dir / "specification.json"
    temporary_path = input_dir / ".specification.tmp"
    temporary_path.write_text(
        json.dumps(task.specification, ensure_ascii=False, separators=(",", ":"), sort_keys=True),
        encoding="utf-8",
    )
    temporary_path.replace(input_path)
    return input_path


async def _mark_failure(
    database: Database,
    task: DesignTaskRecord,
    *,
    worker_id: str,
    code: str,
    message: str,
    cause: BaseException,
    runtime_dir: Path,
    source_paths: tuple[Path, ...] = (),
) -> bool:
    diagnostic_id = f"diag_{secrets.token_urlsafe(12)}"
    with suppress(OSError, ValueError):
        write_failure_diagnostic(
            runtime_dir,
            task.public_id,
            diagnostic_id,
            error_code=code,
            error_message=message,
            cause=cause,
            source_paths=source_paths,
        )
        # Failure persistence must not prevent the task from reaching a stable
        # terminal state. The structured database fields remain available.
    async with database.sessions() as session:
        return await fail_task(
            session,
            task_id=task.id,
            worker_id=worker_id,
            error_code=code,
            error_message=message,
            diagnostic_id=diagnostic_id,
        )


async def _terminate_process_group(process: asyncio.subprocess.Process) -> None:
    if process.returncode is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        await asyncio.wait_for(process.wait(), timeout=2)
    except TimeoutError:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            return
        await process.wait()
