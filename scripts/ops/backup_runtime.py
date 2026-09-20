#!/usr/bin/env python3
"""Create a portable runtime backup without traversing reference-data payloads."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-dir", type=Path, default=Path("runtime"))
    parser.add_argument("--reference-data-dir", type=Path, default=Path("reference-data"))
    parser.add_argument("--output", type=Path, required=True, help="Destination .tar.gz archive")
    args = parser.parse_args()

    runtime = args.runtime_dir.resolve()
    database = runtime / "app.db"
    if not database.is_file():
        raise SystemExit(f"database not found: {database}")
    output = args.output.absolute()
    if output.exists():
        raise SystemExit("backup output already exists; select a new filename")
    if output.resolve().is_relative_to(runtime):
        raise SystemExit("backup output must be outside runtime")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vivo-sgrna-backup-") as temporary:
        staging = Path(temporary)
        backup_db = staging / "app.db"
        source = sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)
        destination = sqlite3.connect(backup_db)
        try:
            source.backup(destination)
        finally:
            destination.close()
            source.close()
        for name in ("tasks", "task-deletions"):
            directory = runtime / name
            if directory.exists() or directory.is_symlink():
                if directory.is_symlink() or any(path.is_symlink() for path in directory.rglob("*")):
                    raise SystemExit("task backups require regular files and directories, not symbolic links")
                shutil.copytree(directory, staging / name, symlinks=False)
        manifest = args.reference_data_dir.resolve() / "manifests" / "resources.json"
        if manifest.is_file():
            manifest_destination = staging / "reference-data" / "manifests"
            manifest_destination.mkdir(parents=True)
            shutil.copy2(manifest, manifest_destination / "resources.json")
        files = {}
        for path in staging.rglob("*"):
            if path.is_file():
                with path.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                files[path.relative_to(staging).as_posix()] = {"size": path.stat().st_size, "sha256": digest}
        (staging / "backup-manifest.json").write_text(
            json.dumps({"version": 1, "files": files}, indent=2), encoding="utf-8"
        )
        with tempfile.TemporaryDirectory(prefix=".backup-", dir=output.parent) as archive_dir:
            pending = Path(archive_dir) / "runtime.tar.gz"
            with tarfile.open(pending, "w:gz") as archive:
                for item in staging.iterdir():
                    archive.add(item, arcname=item.name, recursive=True)
            pending.chmod(0o600)
            # Exclusive publication: an existing backup is never overwritten.
            os.link(pending, output)
    print(f"backup written: {output}")


if __name__ == "__main__":
    main()
