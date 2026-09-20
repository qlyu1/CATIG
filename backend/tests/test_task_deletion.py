from __future__ import annotations

import asyncio
import time

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import Database, DesignPreflightRecord, DesignTaskRecord, IdempotencyRecord, TaskEmailNotificationRecord
from app.settings import Settings
from app.tasks.retention import prune_tasks, retry_pending_files, run_retention_loop
from tests.factories import prepare_specification


async def create_task(client, database_url, runtime, status="completed"):
    specification = await prepare_specification(client)
    specification["notification_email"] = "recipient@example.org"
    response = await client.post(
        "/api/v1/design-tasks",
        json=specification,
        headers={"Idempotency-Key": "delete_test_0123456789abcdef0123456789"},
    )
    assert response.status_code == 202, response.text
    payload = response.json()
    task_id = payload["task"]["id"]
    database = Database(database_url)
    try:
        async with database.sessions() as session:
            await session.execute(
                update(DesignTaskRecord).where(DesignTaskRecord.public_id == task_id).values(status=status)
            )
            await session.commit()
    finally:
        await database.close()
    directory = runtime / "tasks" / task_id
    directory.mkdir(parents=True)
    (directory / "result.txt").write_text("private result")
    return task_id, {"Authorization": f"Task {payload['task_access_token']}"}


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["completed", "failed", "cancelled", "interrupted"])
async def test_authorized_delete_removes_task_and_related_data(client, migrated_database_url, tmp_path, status):
    task_id, headers = await create_task(client, migrated_database_url, tmp_path, status)
    response = await client.delete(f"/api/v1/design-tasks/{task_id}", headers=headers)
    assert response.status_code == 204, response.text
    assert response.content == b""
    assert not (tmp_path / "tasks" / task_id).exists()
    assert not (tmp_path / "task-deletions" / task_id).exists()
    for path in ("", "/result/overview", "/archive"):
        assert (await client.get(f"/api/v1/design-tasks/{task_id}{path}", headers=headers)).status_code == 404
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            for model in (DesignTaskRecord, DesignPreflightRecord, TaskEmailNotificationRecord, IdempotencyRecord):
                assert await session.scalar(select(func.count()).select_from(model)) == 0
    finally:
        await database.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["queued", "running", "cancelling"])
async def test_active_task_cannot_be_deleted(client, migrated_database_url, tmp_path, status):
    task_id, headers = await create_task(client, migrated_database_url, tmp_path, status)
    response = await client.delete(f"/api/v1/design-tasks/{task_id}", headers=headers)
    assert response.status_code == 409
    assert response.json()["code"] == "TASK_NOT_DELETABLE"
    assert (tmp_path / "tasks" / task_id / "result.txt").is_file()


@pytest.mark.asyncio
async def test_deletion_requires_the_task_capability(client, migrated_database_url, tmp_path):
    task_id, headers = await create_task(client, migrated_database_url, tmp_path)
    assert (await client.delete(f"/api/v1/design-tasks/{task_id}")).status_code == 404
    invalid = {"Authorization": "Task tat_some_other_tasks_token"}
    assert (await client.delete(f"/api/v1/design-tasks/{task_id}", headers=invalid)).status_code == 404
    assert (await client.get(f"/api/v1/design-tasks/{task_id}", headers=headers)).status_code == 200
    assert (tmp_path / "tasks" / task_id / "result.txt").is_file()


@pytest.mark.asyncio
async def test_active_notification_blocks_deletion_but_expired_lease_does_not(
    client,
    migrated_database_url,
    tmp_path,
):
    task_id, headers = await create_task(client, migrated_database_url, tmp_path)
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            await session.execute(
                update(TaskEmailNotificationRecord).values(
                    status="sending",
                    updated_at_ms=time.time_ns() // 1_000_000,
                )
            )
            await session.commit()
        assert (await client.delete(f"/api/v1/design-tasks/{task_id}", headers=headers)).status_code == 409
        async with database.sessions() as session:
            await session.execute(update(TaskEmailNotificationRecord).values(updated_at_ms=0))
            await session.commit()
        assert (await client.delete(f"/api/v1/design-tasks/{task_id}", headers=headers)).status_code == 204
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_cleanup_marker_never_deletes_a_task_after_rollback(client, migrated_database_url, tmp_path, monkeypatch):
    task_id, _ = await create_task(client, migrated_database_url, tmp_path)
    database = Database(migrated_database_url)
    settings = Settings(database_url=migrated_database_url, runtime_dir=tmp_path)
    try:
        async with database.sessions() as session:
            await session.execute(update(DesignTaskRecord).values(updated_at_ms=0))
            await session.commit()

        async def fail_commit(session):
            raise RuntimeError("simulated commit failure")

        monkeypatch.setattr(AsyncSession, "commit", fail_commit)
        with pytest.raises(RuntimeError, match="simulated"):
            await prune_tasks(database, settings, retention_days=30)
        monkeypatch.undo()
        assert await retry_pending_files(database, settings) == 0
        assert (tmp_path / "tasks" / task_id / "result.txt").is_file()
        async with database.sessions() as session:
            assert await session.scalar(select(DesignTaskRecord.id)) is not None
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_cleanup_refuses_symlinked_workspace(client, migrated_database_url, tmp_path):
    task_id, headers = await create_task(client, migrated_database_url, tmp_path)
    directory = tmp_path / "tasks" / task_id
    external = tmp_path / "unrelated-data"
    directory.rename(external)
    directory.symlink_to(external, target_is_directory=True)
    response = await client.delete(f"/api/v1/design-tasks/{task_id}", headers=headers)
    assert response.status_code == 503
    assert (external / "result.txt").read_text() == "private result"
    assert (await client.get(f"/api/v1/design-tasks/{task_id}", headers=headers)).status_code == 200


@pytest.mark.asyncio
async def test_retention_loop_retries_failure_without_stopping_worker(monkeypatch):
    calls = 0
    succeeded = asyncio.Event()

    async def check_due(database, settings):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("simulated transient failure")
        assert settings.task_retention_days == 17
        succeeded.set()

    monkeypatch.setattr("app.tasks.retention.run_due_retention", check_due)
    monkeypatch.setattr("app.tasks.retention.CLEANUP_POLL_SECONDS", 0.01)
    task = asyncio.create_task(run_retention_loop(None, Settings(task_retention_days=17)))
    try:
        await asyncio.wait_for(succeeded.wait(), timeout=2)
        assert calls >= 2 and not task.done()
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
