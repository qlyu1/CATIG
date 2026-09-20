#!/usr/bin/env python3
"""Verify the Vivo-sgRNA v2 reference-data manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REFERENCE_ROOT = PROJECT_ROOT / "reference-data"
DEFAULT_MANIFEST = DEFAULT_REFERENCE_ROOT / "manifests" / "resources.json"
DEFAULT_SMALL_FILE_LIMIT = 16 * 1024 * 1024


def sha256_file(file_path: Path) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_tree(directory: Path) -> str:
    digest = hashlib.sha256()
    files = sorted(
        (candidate for candidate in directory.rglob("*") if candidate.is_file()),
        key=lambda candidate: candidate.relative_to(directory).as_posix(),
    )
    for file_path in files:
        relative = file_path.relative_to(directory).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(sha256_file(file_path).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def directory_metadata(directory: Path) -> tuple[int, int]:
    files = [candidate for candidate in directory.rglob("*") if candidate.is_file()]
    return len(files), sum(candidate.stat().st_size for candidate in files)


def safe_resource_path(reference_root: Path, relative_value: Any) -> Path:
    if not isinstance(relative_value, str) or not relative_value:
        raise ValueError("resource path must be a non-empty string")
    relative = Path(relative_value)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"resource path must be relative and contained: {relative_value}")
    root = reference_root.resolve()
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError(f"resource path escapes reference root: {relative_value}")
    return candidate


def verify_manifest(
    manifest: dict[str, Any],
    reference_root: Path,
    *,
    deep: bool = False,
    require_complete: bool = False,
    small_file_limit: int = DEFAULT_SMALL_FILE_LIMIT,
) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    skipped_checksums: list[str] = []
    pending_checksums: list[str] = []
    seen_resource_ids: set[str] = set()
    seen_paths: set[str] = set()

    if manifest.get("schema_version") != 1:
        issues.append({"path": "$", "code": "UNSUPPORTED_SCHEMA_VERSION"})

    resources = manifest.get("resources")
    if not isinstance(resources, list) or not resources:
        issues.append({"path": "$.resources", "code": "RESOURCES_REQUIRED"})
        resources = []

    for resource_index, resource in enumerate(resources):
        resource_location = f"$.resources[{resource_index}]"
        if not isinstance(resource, dict):
            issues.append({"path": resource_location, "code": "RESOURCE_OBJECT_REQUIRED"})
            continue
        resource_id = resource.get("id")
        if not isinstance(resource_id, str) or not resource_id:
            issues.append({"path": resource_location, "code": "RESOURCE_ID_REQUIRED"})
        elif resource_id in seen_resource_ids:
            issues.append({"path": resource_location, "code": "RESOURCE_ID_DUPLICATE"})
        else:
            seen_resource_ids.add(resource_id)

        files = resource.get("files")
        if not isinstance(files, list) or not files:
            issues.append({"path": resource_location, "code": "RESOURCE_FILES_REQUIRED"})
            continue

        for file_index, entry in enumerate(files):
            entry_location = f"{resource_location}.files[{file_index}]"
            if not isinstance(entry, dict):
                issues.append({"path": entry_location, "code": "FILE_OBJECT_REQUIRED"})
                continue
            relative_value = entry.get("path")
            if isinstance(relative_value, str):
                if relative_value in seen_paths:
                    issues.append({"path": relative_value, "code": "RESOURCE_PATH_DUPLICATE"})
                seen_paths.add(relative_value)
            try:
                resource_path = safe_resource_path(reference_root, relative_value)
            except ValueError:
                issues.append({"path": str(relative_value), "code": "RESOURCE_PATH_UNSAFE"})
                continue

            if not resource_path.exists():
                issues.append({"path": str(relative_value), "code": "RESOURCE_MISSING"})
                continue

            entry_type = entry.get("entry_type")
            if entry_type == "file":
                if not resource_path.is_file():
                    issues.append({"path": str(relative_value), "code": "RESOURCE_TYPE_MISMATCH"})
                    continue
                current_count = None
                current_size = resource_path.stat().st_size
            elif entry_type == "directory":
                if not resource_path.is_dir():
                    issues.append({"path": str(relative_value), "code": "RESOURCE_TYPE_MISMATCH"})
                    continue
                current_count, current_size = directory_metadata(resource_path)
                if entry.get("file_count") != current_count:
                    issues.append({"path": str(relative_value), "code": "RESOURCE_FILE_COUNT_MISMATCH"})
            else:
                issues.append({"path": str(relative_value), "code": "RESOURCE_ENTRY_TYPE_INVALID"})
                continue

            if entry.get("size") != current_size:
                issues.append({"path": str(relative_value), "code": "RESOURCE_SIZE_MISMATCH"})

            checksum_status = entry.get("checksum_status")
            checksum = entry.get("sha256")
            if checksum_status == "pending":
                pending_checksums.append(str(relative_value))
                if require_complete:
                    issues.append({"path": str(relative_value), "code": "RESOURCE_CHECKSUM_PENDING"})
                continue
            if checksum_status != "verified" or not isinstance(checksum, str) or len(checksum) != 64:
                issues.append({"path": str(relative_value), "code": "RESOURCE_CHECKSUM_INVALID"})
                continue

            should_hash = deep or (entry_type == "file" and current_size <= small_file_limit)
            if not should_hash:
                skipped_checksums.append(str(relative_value))
                continue
            actual = sha256_tree(resource_path) if entry_type == "directory" else sha256_file(resource_path)
            if actual != checksum:
                issues.append({"path": str(relative_value), "code": "RESOURCE_CHECKSUM_MISMATCH"})

    identifier_resource = next((item for item in resources if isinstance(item, dict)
                                and item.get('id') == 'annotation.identifiers'), None)
    if identifier_resource:
        try:
            index = next(item for item in identifier_resource['files'] if item['role'] == 'query_database')
            annotation = next(entry for resource in resources if resource['id'] == 'annotation.gencode'
                              for entry in resource['files'] if entry['role'] == 'query_database')
            path = safe_resource_path(reference_root, index['path'])
            with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as connection:
                metadata = {key: json.loads(value) for key, value in connection.execute('SELECT key,value FROM metadata')}
                if metadata.get('schema_version') != 1 or metadata.get('annotation_sha256') != annotation['sha256']:
                    issues.append({'path': index['path'], 'code': 'IDENTIFIER_ANNOTATION_MISMATCH'})
                if deep and connection.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    issues.append({'path': index['path'], 'code': 'IDENTIFIER_DATABASE_INVALID'})
        except (OSError, sqlite3.Error, ValueError, KeyError, StopIteration):
            issues.append({'path': 'annotation.identifiers', 'code': 'IDENTIFIER_DATABASE_INVALID'})

    return {
        "valid": not issues,
        "release_id": manifest.get("release_id"),
        "deep": deep,
        "require_complete": require_complete,
        "resource_count": len(resources),
        "declared_path_count": len(seen_paths),
        "issues": issues,
        "pending_checksums": pending_checksums,
        "skipped_checksums": skipped_checksums,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-root", type=Path, default=DEFAULT_REFERENCE_ROOT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--deep", action="store_true", help="hash every verified resource")
    parser.add_argument("--require-complete", action="store_true", help="fail when any checksum is pending")
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    report = verify_manifest(
        manifest,
        args.reference_root,
        deep=args.deep,
        require_complete=args.require_complete,
    )
    print(json.dumps(report, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
