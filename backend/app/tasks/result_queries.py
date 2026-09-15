"""Authorize at the route boundary; query verified immutable task artifacts in threads."""

from __future__ import annotations

import hashlib
import os
import sqlite3
from collections import OrderedDict
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from pydantic import ValidationError

from app.db import DesignTaskRecord, TaskArtifactRecord
from app.design.models import DesignSpecification
from app.design.result_index import INDEX_VERSION, read_overview, write_result_index
from app.design.results import load_design_result_json
from app.tasks.artifacts import ArtifactError, resolve_artifact_path, task_workspace
from app.tasks.service import TaskServiceError

_task_locks = tuple(Lock() for _ in range(32))
_verified_lock = Lock()
_verified: OrderedDict[tuple[object, ...], Path] = OrderedDict()


def _verified_path(runtime: Path, task: DesignTaskRecord, artifact: TaskArtifactRecord) -> Path:
    # Cache integrity checks only while all filesystem identity/change markers match.
    root = task_workspace(runtime, task.public_id)
    path = (root / artifact.relative_path).resolve()
    if not path.is_relative_to(root) or path.name != artifact.filename:
        raise ArtifactError("Unsafe artifact path")
    stat = path.stat()
    key = (
        str(path),
        artifact.sha256,
        artifact.size_bytes,
        stat.st_size,
        stat.st_mtime_ns,
        stat.st_ctime_ns,
        stat.st_ino,
    )
    with _verified_lock:
        if key in _verified:
            _verified.move_to_end(key)
            return _verified[key]
    verified = resolve_artifact_path(runtime, task, artifact)
    with _verified_lock:
        _verified[key] = verified
        while len(_verified) > 64:
            _verified.popitem(last=False)
    return verified


def get_result_index(runtime: Path, task: DesignTaskRecord, artifacts: Sequence[TaskArtifactRecord]) -> Path:
    try:
        # Bounded striped locks deduplicate a task's initial projection without
        # serializing all unrelated result queries behind one large build.
        with _task_locks[hash(task.public_id) % len(_task_locks)]:
            by_key = {artifact.artifact_key: artifact for artifact in artifacts}
            if "result_index" in by_key:
                return _verified_path(runtime, task, by_key["result_index"])
            artifact = by_key.get("result")
            if artifact is None:
                raise TaskServiceError("TASK_RESULT_NOT_READY", "Task result is not available", status=409)
            source = _verified_path(runtime, task, artifact)
            # Completed results from before indexing are projected once, never recalculated.
            identity = hashlib.sha256(
                f"{INDEX_VERSION}:{artifact.sha256}:{task.specification_checksum}".encode()
            ).hexdigest()[:24]
            root = task_workspace(runtime, task.public_id)
            cache = root / f".result-index-{identity}.sqlite3"
            if cache.is_symlink():
                raise ArtifactError("Unsafe result index")
            if cache.is_file():
                return cache
            with TemporaryDirectory(prefix=".index-", dir=root) as temporary:
                path = Path(temporary) / "index.sqlite3"
                write_result_index(
                    path,
                    DesignSpecification.model_validate(task.specification),
                    load_design_result_json(source.read_text(encoding="utf-8")),
                )
                if read_overview(path).task_id != task.public_id:
                    raise ArtifactError("Result identity does not match task")
                os.chmod(path, 0o600)
                path.replace(cache)
            return cache
    except TaskServiceError:
        raise
    except (ArtifactError, OSError, sqlite3.Error, ValueError, ValidationError) as error:
        raise TaskServiceError("ARTIFACT_UNAVAILABLE", "The result data could not be read", status=503) from error
