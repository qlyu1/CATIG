from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from alembic.config import Config
from sqlalchemy import inspect, select

from alembic import command
from app.api.routes import _task_snapshot
from app.db import Database, DesignTaskRecord
from app.settings import Settings
from app.tasks.service import get_design_task
from app.worker.executor import TaskCancellationRequested, _consume_runner_events
from tests.test_worker_execution import create_queued_task


@pytest.mark.asyncio
async def test_snapshot_reads_summary_without_loading_or_validating_specification(
    client, migrated_database_url, monkeypatch,
):
    accepted = await create_queued_task(client, key="summary_0123456789abcdef0123456789abcdef")
    expected = accepted["task"]
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            task = await get_design_task(
                session, task_id=expected["id"], access_token=accepted["task_access_token"],
                include_specification=False,
            )
            assert "specification" in inspect(task).unloaded
            assert _task_snapshot(task).model_dump(mode="json") == expected

        def forbid_full_validation(*args, **kwargs):
            raise AssertionError("status polling must not revalidate the full gene list")

        monkeypatch.setattr("app.api.routes.DesignSpecification.model_validate", forbid_full_validation)
        response = await client.get(
            f"/api/v1/design-tasks/{expected['id']}",
            headers={"Authorization": f"Task {accepted['task_access_token']}"},
        )
        assert response.status_code == 200
        assert response.json() == expected
        denied = await client.get(f"/api/v1/design-tasks/{expected['id']}", headers={"Authorization": "Task wrong"})
        assert denied.status_code == 404
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_summary_migration_backfills_existing_tasks(client, migrated_database_url):
    accepted = await create_queued_task(client, key="migration_0123456789abcdef0123456789abcdef")
    config = Config(Path(__file__).resolve().parents[1] / "alembic.ini")
    config.set_main_option("sqlalchemy.url", migrated_database_url)
    await asyncio.to_thread(command.downgrade, config, "20260914_0002")
    await asyncio.to_thread(command.upgrade, config, "head")
    response = await client.get(
        f"/api/v1/design-tasks/{accepted['task']['id']}",
        headers={"Authorization": f"Task {accepted['task_access_token']}"},
    )
    assert response.status_code == 200
    assert response.json() == accepted["task"]


@pytest.mark.asyncio
@pytest.mark.parametrize("gene_count", [100, 1000, 10000])
async def test_large_task_status_reads_remain_small(client, migrated_database_url, gene_count, record_property):
    accepted = await create_queued_task(client, key=f"large{gene_count}_0123456789abcdef0123456789abcdef")
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            source = await session.scalar(select(DesignTaskRecord))
            spec = {**source.specification, "targets": source.specification["targets"] * gene_count}
            large = DesignTaskRecord(
                public_id=f"tsk_large_{gene_count}", preflight_id=source.preflight_id,
                status=source.status, progress=0, specification=spec,
                specification_checksum=source.specification_checksum, profile_id=source.profile_id,
                profile_version=source.profile_version, reference_release_id=source.reference_release_id,
                task_access_token_hash=source.task_access_token_hash,
                created_at_ms=source.created_at_ms, updated_at_ms=source.updated_at_ms,
            )
            session.add(large)
            await session.commit()
        started = perf_counter()
        for _ in range(10):
            async with database.sessions() as session:
                task = await get_design_task(
                    session, task_id=f"tsk_large_{gene_count}", access_token=accepted["task_access_token"],
                    include_specification=False,
                )
                assert "specification" in inspect(task).unloaded
                snapshot = _task_snapshot(task)
                assert snapshot.target_count == gene_count
                assert len(snapshot.model_dump_json()) < 2048
        record_property("ten_status_reads_ms", round((perf_counter() - started) * 1000, 2))
    finally:
        await database.close()


def progress_line(count, phase="candidates", round_number=0):
    return (json.dumps({
        "type": "progress", "stage": "candidate_generation" if phase == "candidates" else "off_target",
        "progress": 0.2 if phase == "candidates" else 0.45,
        "details": {"genes_total": 10000, "genes_processed": count, "phase": phase, "round_number": round_number},
    }) + "\n").encode()


def consumer_fixture(monkeypatch):
    writes = []

    @asynccontextmanager
    async def session():
        yield None

    async def update(*args, **kwargs):
        writes.append(kwargs["details"])
        return True

    heartbeat = AsyncMock()
    monkeypatch.setattr("app.worker.executor.update_task_progress", update)
    monkeypatch.setattr("app.worker.executor._refresh_or_raise", heartbeat)
    monkeypatch.setattr("app.worker.executor._raise_if_task_not_running", AsyncMock())
    stream = asyncio.StreamReader()
    process = SimpleNamespace(stdout=stream, wait=AsyncMock(return_value=0))
    database = SimpleNamespace(sessions=session)
    return stream, process, database, writes, heartbeat


@pytest.mark.asyncio
async def test_progress_burst_is_coalesced_but_phase_changes_and_completion_are_flushed(monkeypatch):
    stream, process, database, writes, _ = consumer_fixture(monkeypatch)
    monkeypatch.setattr("app.worker.executor.PROGRESS_WRITE_INTERVAL_SECONDS", 600)
    for count in range(1000):
        stream.feed_data(progress_line(count))
    stream.feed_data(progress_line(1000, "searching", 1))
    stream.feed_data(progress_line(1001, "searching", 1))
    stream.feed_data(progress_line(1001, "scoring", 1))
    stream.feed_data(progress_line(1002, "scoring", 1))
    stream.feed_data(b'{"type":"complete"}\n')
    stream.feed_eof()
    await _consume_runner_events(process, database, Settings(), SimpleNamespace(id=1), worker_id="test")
    assert [(x.phase, x.genes_processed) for x in writes] == [
        ("candidates", 0), ("searching", 1000), ("scoring", 1001), ("scoring", 1002),
    ]


@pytest.mark.asyncio
async def test_pending_progress_flushes_without_a_new_event_and_heartbeat_continues(monkeypatch):
    stream, process, database, writes, heartbeat = consumer_fixture(monkeypatch)
    monkeypatch.setattr("app.worker.executor.PROGRESS_WRITE_INTERVAL_SECONDS", 0.04)
    stream.feed_data(progress_line(1))
    stream.feed_data(progress_line(2))
    consumer = asyncio.create_task(_consume_runner_events(
        process, database, Settings(worker_heartbeat_seconds=0.25), SimpleNamespace(id=1), worker_id="test",
    ))
    try:
        async with asyncio.timeout(3):
            while len(writes) < 2 or not heartbeat.await_count:
                await asyncio.sleep(0.01)
        assert writes[-1].genes_processed == 2
        stream.feed_data(b'{"type":"complete"}\n')
        stream.feed_eof()
        await consumer
    finally:
        consumer.cancel()
        await asyncio.gather(consumer, return_exceptions=True)


@pytest.mark.asyncio
async def test_continuous_progress_does_not_starve_cancellation_checks(monkeypatch):
    stream, process, database, _, heartbeat = consumer_fixture(monkeypatch)
    monkeypatch.setattr("app.worker.executor.PROGRESS_WRITE_INTERVAL_SECONDS", 600)
    heartbeat.side_effect = TaskCancellationRequested

    async def produce():
        while True:
            stream.feed_data(progress_line(1))
            await asyncio.sleep(0.005)

    producer = asyncio.create_task(produce())
    try:
        with pytest.raises(TaskCancellationRequested):
            await asyncio.wait_for(_consume_runner_events(
                process, database, Settings(worker_heartbeat_seconds=0.25), SimpleNamespace(id=1), worker_id="test",
            ), timeout=3)
    finally:
        producer.cancel()
        await asyncio.gather(producer, return_exceptions=True)
