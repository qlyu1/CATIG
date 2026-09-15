from __future__ import annotations

import json
import os
import time
from contextlib import suppress
from pathlib import Path


def heartbeat_directory(runtime_dir: Path) -> Path:
    return runtime_dir / "worker-heartbeats"


def heartbeat_path(runtime_dir: Path, worker_id: str) -> Path:
    safe_id = "".join(char if char.isalnum() or char in "._-" else "_" for char in worker_id)
    return heartbeat_directory(runtime_dir) / f"{safe_id}.json"


def write_heartbeat(
    runtime_dir: Path,
    *,
    worker_id: str,
    reference_release_id: str | None = None,
    concurrency: int | None = None,
) -> Path:
    directory = heartbeat_directory(runtime_dir)
    directory.mkdir(parents=True, exist_ok=True)
    destination = heartbeat_path(runtime_dir, worker_id)
    temporary = destination.with_suffix(".tmp")
    payload = {
        "worker_id": worker_id,
        "pid": os.getpid(),
        "updated_at_ms": time.time_ns() // 1_000_000,
        "reference_release_id": reference_release_id,
        "concurrency": concurrency,
    }
    temporary.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(destination)
    return destination


def remove_heartbeat(runtime_dir: Path, *, worker_id: str) -> None:
    with suppress(FileNotFoundError):
        heartbeat_path(runtime_dir, worker_id).unlink()


def latest_heartbeat(runtime_dir: Path, *, max_age_seconds: float) -> dict[str, object] | None:
    directory = heartbeat_directory(runtime_dir)
    if not directory.is_dir():
        return None
    now_ms = time.time_ns() // 1_000_000
    newest: dict[str, object] | None = None
    newest_timestamp = -1
    for path in directory.glob("*.json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            timestamp = int(payload["updated_at_ms"])
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
            continue
        if now_ms - timestamp <= max_age_seconds * 1_000 and timestamp > newest_timestamp:
            newest = payload
            newest_timestamp = timestamp
    return newest
