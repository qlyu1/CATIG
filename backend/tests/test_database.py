from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import text

from alembic import command
from app.db import Database

BACKEND_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.asyncio
async def test_sqlite_runtime_contract(tmp_path: Path) -> None:
    database_path = tmp_path / "runtime" / "app.db"
    database = Database(f"sqlite+aiosqlite:///{database_path}", busy_timeout_ms=7_500)
    try:
        await database.ping()
        async with database.engine.connect() as connection:
            foreign_keys = (await connection.execute(text("PRAGMA foreign_keys"))).scalar_one()
            journal_mode = (await connection.execute(text("PRAGMA journal_mode"))).scalar_one()
            busy_timeout = (await connection.execute(text("PRAGMA busy_timeout"))).scalar_one()
    finally:
        await database.close()

    assert foreign_keys == 1
    assert journal_mode == "wal"
    assert busy_timeout == 7_500


def test_migrations_upgrade_downgrade_and_upgrade(tmp_path: Path) -> None:
    database_path = tmp_path / "not-created-yet" / "migration.db"
    config = Config(BACKEND_ROOT / "alembic.ini")
    config.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{database_path}")

    command.upgrade(config, "head")
    with sqlite3.connect(database_path) as connection:
        version = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        artifact_columns = {row[1] for row in connection.execute("PRAGMA table_info(task_artifacts)").fetchall()}
        task_columns = {row[1] for row in connection.execute("PRAGMA table_info(design_tasks)").fetchall()}
        tables = {
            row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        }
    assert version == ("20260914_0003",)
    assert {"summary", "specification", "progress_details"} <= task_columns
    assert {"task_id", "artifact_key", "relative_path", "sha256"} <= artifact_columns
    assert {"admin_users", "admin_sessions", "system_settings", "audit_logs", "task_email_notifications"} <= tables

    command.downgrade(config, "base")
    command.upgrade(config, "head")
