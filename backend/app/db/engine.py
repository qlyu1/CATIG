from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine


class Database:
    """Owns the async engine and applies the SQLite runtime contract."""

    def __init__(self, database_url: str, *, busy_timeout_ms: int = 5_000) -> None:
        if busy_timeout_ms < 100:
            raise ValueError("busy_timeout_ms must be at least 100")

        self.database_url = database_url
        self.busy_timeout_ms = busy_timeout_ms
        self._prepare_sqlite_parent()
        self.engine = self._create_engine()
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False, class_=AsyncSession)

    def _create_engine(self) -> AsyncEngine:
        url = make_url(self.database_url)
        if url.get_backend_name() != "sqlite":
            raise ValueError("ContextTSS-CRISPR v2 currently supports SQLite only")

        engine = create_async_engine(
            self.database_url,
            connect_args={"timeout": self.busy_timeout_ms / 1_000},
            pool_pre_ping=True,
        )

        @event.listens_for(engine.sync_engine, "connect")
        def configure_sqlite(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute(f"PRAGMA busy_timeout={self.busy_timeout_ms:d}")
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA synchronous=NORMAL")
            finally:
                cursor.close()

        return engine

    def _prepare_sqlite_parent(self) -> None:
        database = make_url(self.database_url).database
        if not database or database == ":memory:":
            return
        Path(database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

    async def ping(self) -> None:
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def close(self) -> None:
        await self.engine.dispose()
