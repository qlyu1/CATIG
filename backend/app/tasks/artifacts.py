from __future__ import annotations

import hashlib
import json
import platform
import re
import secrets
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal
from zipfile import ZIP_DEFLATED, ZipFile

from app import __version__ as application_version
from app.db import DesignTaskRecord, TaskArtifactRecord
from app.design.profile import CRISPRITZ_VERSION
from app.resources import ReferenceSnapshot
from app.tasks.archive_readme import ARCHIVE_README_NAME, render_archive_readme
from app.tasks.service import current_time_ms

TASK_ID_PATTERN = re.compile(r"^tsk_[A-Za-z0-9_-]{16,64}$")
ARTIFACT_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
ArtifactCategory = Literal["result", "qc", "data", "manifest"]


@dataclass(frozen=True)
class ArtifactPayload:
    artifact_key: str
    category: ArtifactCategory
    filename: str
    media_type: str
    content: bytes


@dataclass(frozen=True)
class ArtifactFile:
    artifact_key: str
    category: ArtifactCategory
    filename: str
    media_type: str
    source_path: Path


@dataclass(frozen=True)
class ArtifactRegistration:
    public_id: str
    artifact_key: str
    category: ArtifactCategory
    filename: str
    relative_path: str
    media_type: str
    size_bytes: int
    sha256: str
    created_at_ms: int


class ArtifactError(RuntimeError):
    pass


def publish_artifacts(
    runtime_dir: Path,
    task: DesignTaskRecord,
    payloads: tuple[ArtifactPayload, ...],
) -> tuple[ArtifactRegistration, ...]:
    """Atomically publish files already produced by the scientific pipeline."""

    _validate_payloads(payloads)
    task_root = task_workspace(runtime_dir, task.public_id)
    task_root.mkdir(parents=True, exist_ok=True)
    final_directory = task_root / "artifacts"
    if final_directory.exists():
        raise ArtifactError("task artifact directory already exists")

    created_at_ms = current_time_ms()
    with TemporaryDirectory(dir=task_root, prefix=".artifacts-") as temporary_directory:
        staging_directory = Path(temporary_directory)
        registrations = tuple(
            _write_artifact(
                staging_directory,
                artifact_key=payload.artifact_key,
                category=payload.category,
                filename=payload.filename,
                media_type=payload.media_type,
                content=payload.content,
                created_at_ms=created_at_ms,
            )
            for payload in payloads
        )
        staging_directory.replace(final_directory)
    return registrations


def publish_artifact_files(
    runtime_dir: Path,
    task: DesignTaskRecord,
    files: tuple[ArtifactFile, ...],
    *,
    reference_snapshot: ReferenceSnapshot,
) -> tuple[ArtifactRegistration, ...]:
    """Copy pipeline outputs into an atomic task artifact set and append its manifest."""

    _validate_artifact_identities(tuple((item.artifact_key, item.filename, item.media_type) for item in files))
    for item in files:
        if item.source_path.is_symlink() or not item.source_path.resolve().is_file():
            raise ArtifactError(f"pipeline artifact is missing: {item.filename}")

    task_root = task_workspace(runtime_dir, task.public_id)
    task_root.mkdir(parents=True, exist_ok=True)
    final_directory = task_root / "artifacts"
    if final_directory.exists():
        raise ArtifactError("task artifact directory already exists")

    created_at_ms = current_time_ms()
    with TemporaryDirectory(dir=task_root, prefix=".artifacts-") as temporary_directory:
        staging_directory = Path(temporary_directory)
        registrations = [
            _copy_artifact(
                staging_directory,
                artifact_key=item.artifact_key,
                category=item.category,
                filename=item.filename,
                media_type=item.media_type,
                source_path=item.source_path,
                created_at_ms=created_at_ms,
            )
            for item in files
        ]
        run_identity_inputs = {
            "pipeline": task.profile_id,
            "specification_checksum": task.specification_checksum,
            "algorithm_profile": {"id": task.profile_id, "version": task.profile_version},
            "reference_release_id": task.reference_release_id,
            "reference_snapshot_id": reference_snapshot.snapshot_id,
        }
        manifest = {
            "schema_version": "1.0",
            "task_id": task.public_id,
            "specification_checksum": task.specification_checksum,
            "algorithm_profile": {"id": task.profile_id, "version": task.profile_version},
            "reference_release_id": task.reference_release_id,
            "reference_snapshot": reference_snapshot.model_dump(mode="json"),
            "pipeline": task.profile_id,
            "run_identity": {
                "sha256": _canonical_sha256(run_identity_inputs),
                "inputs": run_identity_inputs,
            },
            "runtime": {
                "application_version": application_version,
                "python_version": platform.python_version(),
                "numpy_version": _package_version("numpy"),
                "crispritz_version": CRISPRITZ_VERSION,
            },
            "completeness": "complete",
            "artifacts": [
                {
                    "key": item.artifact_key,
                    "filename": item.filename,
                    "size_bytes": item.size_bytes,
                    "sha256": item.sha256,
                }
                for item in registrations
            ],
        }
        registrations.append(
            _write_artifact(
                staging_directory,
                artifact_key="run_manifest",
                category="manifest",
                filename="run_manifest.json",
                media_type="application/json",
                content=(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"),
                created_at_ms=created_at_ms,
            )
        )
        staging_directory.replace(final_directory)
    return tuple(registrations)


def discard_published_artifacts(runtime_dir: Path, task: DesignTaskRecord) -> None:
    """Remove an artifact set when its matching database transaction cannot commit."""

    final_directory = task_workspace(runtime_dir, task.public_id) / "artifacts"
    if not final_directory.exists():
        return
    if final_directory.is_symlink() or not final_directory.is_dir():
        raise ArtifactError("task artifact directory is unsafe")
    shutil.rmtree(final_directory)


def task_workspace(runtime_dir: Path, task_id: str) -> Path:
    if not TASK_ID_PATTERN.fullmatch(task_id):
        raise ArtifactError("task ID is not safe for a workspace path")
    tasks_root = (runtime_dir / "tasks").resolve()
    task_root = (tasks_root / task_id).resolve()
    if task_root.parent != tasks_root:
        raise ArtifactError("task workspace escaped the runtime directory")
    return task_root


def resolve_artifact_path(
    runtime_dir: Path,
    task: DesignTaskRecord,
    artifact: TaskArtifactRecord,
) -> Path:
    task_root = task_workspace(runtime_dir, task.public_id)
    artifact_path = (task_root / artifact.relative_path).resolve()
    if not artifact_path.is_relative_to(task_root) or artifact_path.name != artifact.filename:
        raise ArtifactError("artifact path escaped the task workspace")
    if not artifact_path.is_file() or artifact_path.stat().st_size != artifact.size_bytes:
        raise ArtifactError("artifact file is missing or does not match its metadata")
    if _sha256_file(artifact_path) != artifact.sha256:
        raise ArtifactError("artifact checksum does not match its metadata")
    return artifact_path


def write_artifact_archive(
    runtime_dir: Path,
    task: DesignTaskRecord,
    artifacts: tuple[TaskArtifactRecord, ...],
    destination: Path,
) -> None:
    """Add a small reading guide to verified outputs; keep large files off the Python heap."""
    if not artifacts:
        raise ArtifactError("no published artifacts")
    filenames = {ARCHIVE_README_NAME.casefold()}
    for artifact in artifacts:
        name = artifact.filename
        if (
            not name or name in {".", ".."} or Path(name).name != name
            or any(character in name for character in "\\:\x00") or name.casefold() in filenames
        ):
            raise ArtifactError("archive filename is unsafe or duplicated")
        filenames.add(name.casefold())
    readme = render_archive_readme(task.public_id, tuple((item.artifact_key, item.filename) for item in artifacts))
    with ZipFile(destination, "w", compression=ZIP_DEFLATED, compresslevel=1, allowZip64=True) as archive:
        archive.writestr(ARCHIVE_README_NAME, readme.encode("utf-8"))
        for artifact in artifacts:
            name = artifact.filename
            path = resolve_artifact_path(runtime_dir, task, artifact)
            archive.write(path, arcname=name)


def _validate_payloads(payloads: tuple[ArtifactPayload, ...]) -> None:
    if not payloads:
        raise ArtifactError("at least one artifact is required")

    _validate_artifact_identities(
        tuple((payload.artifact_key, payload.filename, payload.media_type) for payload in payloads)
    )


def _validate_artifact_identities(identities: tuple[tuple[str, str, str], ...]) -> None:
    if not identities:
        raise ArtifactError("at least one artifact is required")

    artifact_keys: set[str] = set()
    filenames: set[str] = set()
    for artifact_key, filename, media_type in identities:
        if not ARTIFACT_KEY_PATTERN.fullmatch(artifact_key):
            raise ArtifactError("artifact key is invalid")
        if artifact_key in artifact_keys or artifact_key == "run_manifest":
            raise ArtifactError("artifact keys must be unique")
        if Path(filename).name != filename or filename in {".", "..", "run_manifest.json"}:
            raise ArtifactError("artifact filename is unsafe")
        if filename in filenames:
            raise ArtifactError("artifact filenames must be unique")
        if not media_type or any(character in media_type for character in "\r\n"):
            raise ArtifactError("artifact media type is invalid")
        artifact_keys.add(artifact_key)
        filenames.add(filename)


def _copy_artifact(
    directory: Path,
    *,
    artifact_key: str,
    category: ArtifactCategory,
    filename: str,
    media_type: str,
    source_path: Path,
    created_at_ms: int,
) -> ArtifactRegistration:
    destination = directory / filename
    with source_path.open("rb") as source, destination.open("wb") as output:
        shutil.copyfileobj(source, output, length=1024 * 1024)
    return ArtifactRegistration(
        public_id=f"art_{secrets.token_urlsafe(12)}",
        artifact_key=artifact_key,
        category=category,
        filename=filename,
        relative_path=f"artifacts/{filename}",
        media_type=media_type,
        size_bytes=destination.stat().st_size,
        sha256=_sha256_file(destination),
        created_at_ms=created_at_ms,
    )


def _write_artifact(
    directory: Path,
    *,
    artifact_key: str,
    category: ArtifactCategory,
    filename: str,
    media_type: str,
    content: bytes,
    created_at_ms: int,
) -> ArtifactRegistration:
    path = directory / filename
    path.write_bytes(content)
    return ArtifactRegistration(
        public_id=f"art_{secrets.token_urlsafe(12)}",
        artifact_key=artifact_key,
        category=category,
        filename=filename,
        relative_path=f"artifacts/{filename}",
        media_type=media_type,
        size_bytes=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        created_at_ms=created_at_ms,
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical_sha256(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _package_version(name: str) -> str:
    try:
        return package_version(name)
    except PackageNotFoundError:
        return "unavailable"
