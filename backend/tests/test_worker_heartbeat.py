from __future__ import annotations

import time
from pathlib import Path

from app.worker.heartbeat import latest_heartbeat, remove_heartbeat, write_heartbeat


def test_worker_heartbeat_is_atomic_and_expiry_aware(tmp_path: Path) -> None:
    write_heartbeat(
        tmp_path,
        worker_id="host:1234:abcd",
        reference_release_id="reference-test",
        concurrency=2,
    )
    current = latest_heartbeat(tmp_path, max_age_seconds=30)
    assert current is not None
    assert current["worker_id"] == "host:1234:abcd"
    assert current["reference_release_id"] == "reference-test"
    assert current["concurrency"] == 2

    path = next((tmp_path / "worker-heartbeats").glob("*.json"))
    path.write_text('{"updated_at_ms": 0}', encoding="utf-8")
    assert latest_heartbeat(tmp_path, max_age_seconds=30) is None
    remove_heartbeat(tmp_path, worker_id="host:1234:abcd")
    assert not path.exists()


def test_worker_heartbeat_rejects_stale_timestamp(tmp_path: Path) -> None:
    write_heartbeat(tmp_path, worker_id="worker")
    path = next((tmp_path / "worker-heartbeats").glob("*.json"))
    stale = time.time_ns() // 1_000_000 - 120_000
    path.write_text(f'{{"updated_at_ms": {stale}}}', encoding="utf-8")
    assert latest_heartbeat(tmp_path, max_age_seconds=30) is None
