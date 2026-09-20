from __future__ import annotations

from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli.maintenance import _prune
from app.db import Database, DesignPreflightRecord, DesignTaskRecord
from app.settings import Settings
from tests.factories import prepare_specification


async def prepare_tasks(client: AsyncClient, database_url: str, runtime: Path) -> tuple[str, str]:
    specification = await prepare_specification(client)
    ids = []
    for index in range(2):
        response = await client.post(
            "/api/v1/design-tasks",
            json=specification,
            headers={"Idempotency-Key": f"maintenance_0123456789abcdef0123456789_{index}"},
        )
        assert response.status_code == 202
        task_id = response.json()["task"]["id"]
        ids.append(task_id)
        directory = runtime / "tasks" / task_id
        directory.mkdir(parents=True)
        (directory / "result.txt").write_text("keep until database commit")
    database = Database(database_url)
    try:
        async with database.sessions() as session:
            await session.execute(
                update(DesignTaskRecord)
                .where(DesignTaskRecord.public_id == ids[0])
                .values(status="failed", updated_at_ms=0)
            )
            await session.commit()
    finally:
        await database.close()
    return ids[0], ids[1]


@pytest.mark.asyncio
@pytest.mark.parametrize("dry_run", [True, False])
async def test_cleanup_retains_active_task_and_shared_preflight(client, migrated_database_url, tmp_path, dry_run):
    old, active = await prepare_tasks(client, migrated_database_url, tmp_path)
    report = await _prune(
        Settings(database_url=migrated_database_url, runtime_dir=tmp_path), retention_days=30, dry_run=dry_run
    )
    assert report.candidates == 1
    assert report.removed == (0 if dry_run else 1)
    assert (tmp_path / "tasks" / old).exists() is dry_run
    assert (tmp_path / "tasks" / active / "result.txt").is_file()
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            assert len((await session.scalars(select(DesignTaskRecord))).all()) == (2 if dry_run else 1)
            assert len((await session.scalars(select(DesignPreflightRecord))).all()) == 1
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_database_commit_failure_leaves_all_files_and_records(
    client, migrated_database_url, tmp_path, monkeypatch
):
    old, active = await prepare_tasks(client, migrated_database_url, tmp_path)

    async def fail_commit(session):
        raise RuntimeError("synthetic commit failure")

    monkeypatch.setattr(AsyncSession, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="commit failure"):
        await _prune(
            Settings(database_url=migrated_database_url, runtime_dir=tmp_path), retention_days=30, dry_run=False
        )
    for task_id in (old, active):
        assert (tmp_path / "tasks" / task_id / "result.txt").read_text() == "keep until database commit"
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            assert len((await session.scalars(select(DesignTaskRecord))).all()) == 2
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_cleanup_rechecks_tasks_retried_after_candidate_selection(
    client, migrated_database_url, tmp_path, monkeypatch
):
    old, _ = await prepare_tasks(client, migrated_database_url, tmp_path)
    original_rollback = AsyncSession.rollback
    retried = False

    async def retry_after_read(session):
        nonlocal retried
        await original_rollback(session)
        if retried:
            return
        retried = True
        database = Database(migrated_database_url)
        try:
            async with database.sessions() as other:
                await other.execute(
                    update(DesignTaskRecord).where(DesignTaskRecord.public_id == old).values(status="queued")
                )
                await other.commit()
        finally:
            await database.close()

    monkeypatch.setattr(AsyncSession, "rollback", retry_after_read)
    report = await _prune(
        Settings(database_url=migrated_database_url, runtime_dir=tmp_path), retention_days=30, dry_run=False
    )
    assert report.candidates == 1 and report.removed == 0
    assert (tmp_path / "tasks" / old / "result.txt").is_file()


@pytest.mark.asyncio
async def test_file_cleanup_failure_is_retried_after_record_deletion(
    client, migrated_database_url, tmp_path, monkeypatch,
):
    old, _ = await prepare_tasks(client, migrated_database_url, tmp_path)

    def fail_removal(path):
        raise PermissionError("synthetic file failure")

    monkeypatch.setattr("app.tasks.retention.shutil.rmtree", fail_removal)
    settings = Settings(database_url=migrated_database_url, runtime_dir=tmp_path)
    report = await _prune(settings, retention_days=30, dry_run=False)
    assert report.removed == 1 and report.pending_files == 1
    assert (tmp_path / "task-deletions" / old).is_file()
    assert (tmp_path / "tasks" / old / "result.txt").is_file()
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            assert await session.scalar(select(DesignTaskRecord).where(DesignTaskRecord.public_id == old)) is None
    finally:
        await database.close()
    monkeypatch.undo()
    report = await _prune(settings, retention_days=30, dry_run=False)
    assert report.removed == 0 and report.pending_files == 0
    assert not (tmp_path / "tasks" / old).exists()
    assert not (tmp_path / "task-deletions" / old).exists()
