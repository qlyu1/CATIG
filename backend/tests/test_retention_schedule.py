from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from app.db import Database, SystemSettingRecord
from app.settings import Settings
from app.tasks.retention import CLEANUP_TIMEZONE, RetentionReport, run_due_retention


@pytest.mark.asyncio
async def test_daily_cleanup_time_and_restart(migrated_database_url, monkeypatch):
    prune = AsyncMock(return_value=RetentionReport(0, 0))
    monkeypatch.setattr("app.tasks.retention.prune_tasks", prune)
    database = Database(migrated_database_url)
    settings = Settings()
    try:
        async def tick(day, hour, minute=0):
            return await run_due_retention(
                database, settings, now=datetime(2026, 9, day, hour, minute, tzinfo=CLEANUP_TIMEZONE),
            )

        assert await tick(20, 1, 59) is None
        prune.assert_not_awaited()
        assert await tick(20, 2) is not None
        assert await tick(20, 2, 1) is None
        # A new database owner simulates a Worker restart; no duplicate cleanup.
        await database.close()
        database = Database(migrated_database_url)
        assert await tick(20, 23, 59) is None
        assert prune.await_count == 1
        # A missed scheduled time is caught up once on recovery.
        assert await tick(21, 10) is not None
        assert prune.await_count == 2
        # 18:00 UTC is 02:00 on the following day in Beijing.
        await run_due_retention(database, settings, now=datetime(2026, 9, 21, 18, tzinfo=UTC))
        assert prune.await_count == 3
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_cleanup_time_is_reloaded_and_midnight_is_valid(migrated_database_url, monkeypatch):
    prune = AsyncMock(return_value=RetentionReport(0, 0))
    monkeypatch.setattr("app.tasks.retention.prune_tasks", prune)
    database = Database(migrated_database_url)
    settings = Settings()
    now = datetime(2026, 9, 20, 0, 0, tzinfo=CLEANUP_TIMEZONE)
    try:
        assert await run_due_retention(database, settings, now=now) is None
        async with database.sessions() as session:
            session.add(SystemSettingRecord(key="task_cleanup_minute_of_day", value=0, updated_at_ms=0))
            await session.commit()
        assert await run_due_retention(database, settings, now=now) is not None
        prune.assert_awaited_once()
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_multiple_workers_claim_only_one_daily_attempt(migrated_database_url, monkeypatch):
    prune = AsyncMock(return_value=RetentionReport(0, 0))
    monkeypatch.setattr("app.tasks.retention.prune_tasks", prune)
    database = Database(migrated_database_url)
    other_database = Database(migrated_database_url)
    settings = Settings()
    now = datetime(2026, 9, 20, 2, 0, tzinfo=CLEANUP_TIMEZONE)
    try:
        # Initialize connection pragmas before exercising concurrent claims.
        await database.ping()
        await other_database.ping()
        await asyncio.gather(
            run_due_retention(database, settings, now=now),
            run_due_retention(other_database, settings, now=now),
        )
        prune.assert_awaited_once()
    finally:
        await database.close()
        await other_database.close()


@pytest.mark.asyncio
async def test_failed_cleanup_waits_until_next_day(migrated_database_url, monkeypatch):
    prune = AsyncMock(side_effect=[OSError("temporary failure"), RetentionReport(0, 0)])
    monkeypatch.setattr("app.tasks.retention.prune_tasks", prune)
    database = Database(migrated_database_url)
    settings = Settings()
    try:
        now = datetime(2026, 9, 20, 2, 0, tzinfo=CLEANUP_TIMEZONE)
        with pytest.raises(OSError):
            await run_due_retention(database, settings, now=now)
        assert await run_due_retention(database, settings, now=now) is None
        assert await run_due_retention(
            database, settings, now=datetime(2026, 9, 21, 2, 0, tzinfo=CLEANUP_TIMEZONE),
        ) is not None
        assert prune.await_count == 2
    finally:
        await database.close()
