from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from app.db import DesignTaskRecord, TaskArtifactRecord
from app.resources import ReferenceRegistry
from app.tasks.artifacts import (
    ArtifactError,
    ArtifactFile,
    ArtifactPayload,
    publish_artifact_files,
    publish_artifacts,
    resolve_artifact_path,
)


def test_artifacts_are_published_atomically_and_verified(tmp_path: Path) -> None:
    task = DesignTaskRecord(public_id="tsk_0123456789abcdef")
    registrations = publish_artifacts(
        tmp_path,
        task,
        (
            ArtifactPayload(
                artifact_key="result",
                category="result",
                filename="result.json",
                media_type="application/json",
                content=b'{"schema_version":"1.0"}\n',
            ),
        ),
    )

    registration = registrations[0]
    artifact = TaskArtifactRecord(
        public_id=registration.public_id,
        task_id=1,
        artifact_key=registration.artifact_key,
        category=registration.category,
        filename=registration.filename,
        relative_path=registration.relative_path,
        media_type=registration.media_type,
        size_bytes=registration.size_bytes,
        sha256=registration.sha256,
        created_at_ms=registration.created_at_ms,
    )
    artifact_path = resolve_artifact_path(tmp_path, task, artifact)

    assert artifact_path.read_bytes() == b'{"schema_version":"1.0"}\n'
    assert not tuple(artifact_path.parent.parent.glob(".artifacts-*"))

    artifact_path.write_bytes(b'{"schema_version":"2.0"}\n')
    with pytest.raises(ArtifactError, match="metadata"):
        resolve_artifact_path(tmp_path, task, artifact)


@pytest.mark.parametrize(
    ("artifact_key", "filename"),
    [
        ("Result", "result.json"),
        ("result", "../result.json"),
    ],
)
def test_artifact_payload_rejects_unsafe_identifiers(
    tmp_path: Path,
    artifact_key: str,
    filename: str,
) -> None:
    task = DesignTaskRecord(public_id="tsk_0123456789abcdef")

    with pytest.raises(ArtifactError):
        publish_artifacts(
            tmp_path,
            task,
            (
                ArtifactPayload(
                    artifact_key=artifact_key,
                    category="result",
                    filename=filename,
                    media_type="application/json",
                    content=b"{}\n",
                ),
            ),
        )


def test_run_manifest_binds_specification_profile_and_reference_snapshot(
    tmp_path: Path,
    reference_data_dir: Path,
) -> None:
    registry = ReferenceRegistry(reference_data_dir)
    snapshot = registry.snapshot(
        species="human",
        assembly="hg38",
        requirements=(("genome.human.hg38", "fasta"),),
    )
    source = tmp_path / "result.json"
    source.write_text('{"scientific_status":"complete"}\n', encoding="utf-8")
    task = DesignTaskRecord(
        public_id="tsk_0123456789abcdef",
        specification_checksum="a" * 64,
        profile_id="contexttss-crispr-v2",
        profile_version="0.2.0",
        reference_release_id="contexttss-crispr-reference-2026.09",
    )

    registrations = publish_artifact_files(
        tmp_path,
        task,
        (
            ArtifactFile(
                artifact_key="result",
                category="result",
                filename="result.json",
                media_type="application/json",
                source_path=source,
            ),
        ),
        reference_snapshot=snapshot,
    )
    manifest_registration = next(item for item in registrations if item.artifact_key == "run_manifest")
    manifest = (tmp_path / "tasks" / task.public_id / manifest_registration.relative_path).read_text(encoding="utf-8")
    payload = json.loads(manifest)

    assert payload["run_identity"]["inputs"] == {
        "algorithm_profile": {"id": "contexttss-crispr-v2", "version": "0.2.0"},
        "pipeline": "contexttss-crispr-v2",
        "reference_release_id": "contexttss-crispr-reference-2026.09",
        "reference_snapshot_id": snapshot.snapshot_id,
        "specification_checksum": "a" * 64,
    }
    expected_identity = hashlib.sha256(
        json.dumps(
            payload["run_identity"]["inputs"],
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    assert payload["run_identity"]["sha256"] == expected_identity
    assert payload["runtime"]["crispritz_version"] == "2.6.6"
