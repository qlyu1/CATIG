#!/usr/bin/env python3
"""Restore a runtime backup into an explicitly selected directory."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import tarfile
import tempfile
import uuid
from pathlib import Path


def _safe_members(archive: tarfile.TarFile, destination: Path) -> list[tarfile.TarInfo]:
    root = destination.resolve()
    members: list[tarfile.TarInfo] = []
    names: set[str] = set()
    for member in archive.getmembers():
        target = (destination / member.name).resolve()
        if not target.is_relative_to(root):
            raise SystemExit(f"unsafe archive member: {member.name}")
        if not (member.isfile() or member.isdir()):
            raise SystemExit(f"only regular files and directories are allowed: {member.name}")
        relative = target.relative_to(root).as_posix()
        if relative in names:
            raise SystemExit(f"duplicate archive member: {member.name}")
        names.add(relative)
        members.append(member)
    return members


def _validate_backup(root: Path) -> None:
    manifest_path = root / "backup-manifest.json"
    if not manifest_path.is_file():
        raise SystemExit("backup manifest missing; create a new complete backup before restoring")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("version") != 1 or not isinstance(manifest.get("files"), dict):
        raise SystemExit("unsupported backup manifest")
    files = manifest["files"]
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and p != manifest_path}
    if set(files) != actual or "app.db" not in actual:
        raise SystemExit("backup file inventory is incomplete")
    for name, metadata in files.items():
        path = root / name
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if path.stat().st_size != metadata["size"] or digest != metadata["sha256"]:
            raise SystemExit(f"backup checksum mismatch: {name}")
    with sqlite3.connect(f"{(root / 'app.db').as_uri()}?mode=ro", uri=True) as connection:
        if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise SystemExit("backup database integrity check failed")
        if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise SystemExit("backup database foreign key check failed")
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if {"design_tasks", "task_artifacts"} <= tables:
            for task_id, relative_path, size, digest in connection.execute(
                "SELECT t.public_id, a.relative_path, a.size_bytes, a.sha256 "
                "FROM task_artifacts a JOIN design_tasks t ON t.id=a.task_id"
            ):
                name = f"tasks/{task_id}/{relative_path}"
                if files.get(name) != {"size": size, "sha256": digest}:
                    raise SystemExit(f"registered task artifact missing or inconsistent: {name}")


def restore_runtime(archive_path: Path, destination: Path, *, replace: bool = False) -> Path | None:
    if destination.is_symlink():
        raise SystemExit("runtime destination must not be a symbolic link")
    destination = destination.resolve()
    project_root = Path(__file__).resolve().parents[2]
    protected = {Path.home().resolve(), project_root, Path.cwd().resolve()}
    if any(path == destination or path.is_relative_to(destination) for path in protected):
        raise SystemExit("select a dedicated runtime directory, not a home, project or parent directory")
    if destination.exists():
        if not destination.is_dir():
            raise SystemExit("runtime destination must be a directory")
        if any(destination.iterdir()):
            if not replace:
                raise SystemExit("destination is non-empty; pass --replace to preserve and replace it")
            if not (destination / "app.db").is_file():
                raise SystemExit("existing destination is not a runtime directory (app.db missing)")
    destination.parent.mkdir(parents=True, exist_ok=True)
    previous = None
    with tempfile.TemporaryDirectory(prefix=".restore-", dir=destination.parent) as temporary:
        staging = Path(temporary) / "runtime"
        staging.mkdir(mode=0o700)
        with tarfile.open(archive_path, "r:gz") as archive:
            archive.extractall(staging, members=_safe_members(archive, staging), filter="data")
        _validate_backup(staging)
        if destination.exists():
            previous = destination.with_name(f"{destination.name}.previous-{uuid.uuid4().hex}")
            destination.rename(previous)
        try:
            staging.rename(destination)
        except OSError:
            if previous is not None:
                previous.rename(destination)
            raise
    return previous


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--runtime-dir", type=Path, required=True)
    parser.add_argument("--replace", action="store_true", help="Allow replacing the selected runtime directory")
    args = parser.parse_args()
    previous = restore_runtime(args.archive, args.runtime_dir, replace=args.replace)
    print(f"runtime restored: {args.runtime_dir.resolve()}")
    if previous is not None:
        print(f"previous runtime preserved: {previous}")


if __name__ == "__main__":
    main()
