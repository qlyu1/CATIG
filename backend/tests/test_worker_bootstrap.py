from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

import pytest

from app.settings import Settings
from app.worker.main import check_worker_dependencies, run_worker


@pytest.mark.asyncio
async def test_retention_starts_while_compute_slot_is_busy(
    tmp_path, reference_data_dir, migrated_database_url, monkeypatch,
):
    computing = asyncio.Event()
    cleaned = asyncio.Event()

    async def busy_slot(self):
        computing.set()
        await asyncio.Event().wait()

    async def clean(database, settings):
        await computing.wait()
        assert settings.task_retention_days == 30
        cleaned.set()
        await asyncio.Event().wait()

    async def no_notification(*args):
        return None

    monkeypatch.setattr("app.worker.main.DesignWorker.run_once", busy_slot)
    monkeypatch.setattr("app.worker.main.prepare_binary", lambda *a, **k: tmp_path / "test-search")
    monkeypatch.setattr("app.worker.main.ReferenceRegistry.file_for", lambda *a, **k: tmp_path / "test-search")
    monkeypatch.setattr("app.worker.main.deliver_one_pending_notification", no_notification)
    monkeypatch.setattr("app.worker.main.run_retention_loop", clean)
    worker = asyncio.create_task(run_worker(Settings(
        runtime_dir=tmp_path, reference_data_dir=reference_data_dir, database_url=migrated_database_url,
        task_retention_days=30,
    ), once=False, worker_id="retention-test"))
    try:
        await asyncio.wait_for(cleaned.wait(), timeout=2)
        assert not worker.done()
    finally:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
    assert not list((tmp_path / "worker-heartbeats").glob("*.json"))


@pytest.mark.asyncio
async def test_worker_dependencies_are_available(tmp_path: Path, reference_data_dir: Path) -> None:
    settings = Settings(
        reference_data_dir=reference_data_dir,
        runtime_dir=tmp_path,
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'worker.db'}",
    )

    health = await check_worker_dependencies(settings)

    assert health.ready is True
    assert health.reference_release_id == "contexttss-crispr-reference-2026.09"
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


def test_sigterm_waits_for_cleanup_and_ignores_repeated_stop() -> None:
    # Deliver real signals only to an isolated child, never to the pytest process.
    program = """
import asyncio, os, signal
import app.worker.main as worker
from app.settings import Settings

async def busy(*args, **kwargs):
    loop = asyncio.get_running_loop()
    loop.call_later(0.05, os.kill, os.getpid(), signal.SIGTERM)
    loop.call_later(0.08, os.kill, os.getpid(), signal.SIGTERM)
    try:
        await asyncio.Event().wait()
    finally:
        await asyncio.sleep(0.1)
        print('cleanup-complete')

worker.run_worker = busy
asyncio.run(worker.run_worker_until_stopped(Settings(_env_file=None), once=False, worker_id='test'))
print('stopped-cleanly')
"""
    result = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["cleanup-complete", "stopped-cleanly"]


@pytest.mark.asyncio
async def test_external_cancellation_is_not_swallowed(monkeypatch) -> None:
    from app.worker.main import run_worker_until_stopped

    started = asyncio.Event()

    async def busy(*args, **kwargs):
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr("app.worker.main.run_worker", busy)
    worker = asyncio.create_task(run_worker_until_stopped(Settings(), once=False, worker_id="test"))
    await asyncio.wait_for(started.wait(), timeout=2)
    worker.cancel()
    with pytest.raises(asyncio.CancelledError):
        await worker
