from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from app.settings import Settings
from app.worker.main import check_worker_dependencies, run_worker


@pytest.mark.asyncio
async def test_worker_dependencies_are_available(tmp_path: Path, reference_data_dir: Path) -> None:
    settings = Settings(
        reference_data_dir=reference_data_dir,
        runtime_dir=tmp_path,
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'worker.db'}",
    )

    health = await check_worker_dependencies(settings)

    assert health.ready is True
    assert health.reference_release_id == "vivo-sgrna-reference-2026.09"
    assert health.errors == ()


@pytest.mark.asyncio
async def test_notifications_run_while_compute_slot_is_busy(
    tmp_path, reference_data_dir, migrated_database_url, monkeypatch
) -> None:
    computing = asyncio.Event()
    notified = asyncio.Event()

    async def busy_slot(self):
        computing.set()
        await asyncio.Event().wait()

    async def deliver(database, settings):
        await computing.wait()
        notified.set()

    monkeypatch.setattr("app.worker.main.DesignWorker.run_once", busy_slot)
    monkeypatch.setattr("app.worker.main.prepare_binary", lambda *a, **k: tmp_path / "test-search")
    monkeypatch.setattr("app.worker.main.ReferenceRegistry.file_for", lambda *a, **k: tmp_path / "test-search")
    monkeypatch.setattr("app.worker.main.deliver_one_pending_notification", deliver)
    settings = Settings(
        runtime_dir=tmp_path,
        reference_data_dir=reference_data_dir,
        database_url=migrated_database_url,
        worker_poll_interval_seconds=0.05,
    )
    worker = asyncio.create_task(run_worker(settings, once=False, worker_id="notification-test"))
    try:
        await asyncio.wait_for(notified.wait(), timeout=2)
        assert not worker.done()
    finally:
        if worker.done() and not worker.cancelled():
            worker.result()
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
    assert not list((tmp_path / "worker-heartbeats").glob("*.json"))
