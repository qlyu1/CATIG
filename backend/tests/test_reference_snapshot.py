from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.design.models import CrisprMode
from app.resources import ReferenceRegistry, ResourceLookupError
from app.worker.pipeline_runner import pipeline_resource_requirements


def test_reference_snapshot_is_deterministic_and_contains_manifest_identities(
    reference_data_dir: Path,
) -> None:
    registry = ReferenceRegistry(reference_data_dir)
    requirements = (
        ("expression.fantom5", "human_tpm_matrix"),
        ("genome.human.hg38", "fasta"),
        ("annotation.gencode", "query_database"),
    )

    first = registry.snapshot(species="human", assembly="hg38", requirements=requirements)
    second = registry.snapshot(
        species="human",
        assembly="hg38",
        requirements=tuple(reversed(requirements)),
    )

    assert first == second
    assert first.snapshot_id.startswith("ref_")
    assert len(first.manifest_sha256) == 64
    assert [(entry.resource_id, entry.role) for entry in first.resources] == sorted(requirements)
    assert all(not Path(entry.path).is_absolute() for entry in first.resources)
    assert json.loads(first.canonical_json())["snapshot_id"] == first.snapshot_id


def test_reference_snapshot_rejects_pending_checksum(reference_data_dir: Path) -> None:
    manifest_path = reference_data_dir / "manifests" / "resources.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    genome = next(item for item in manifest["resources"] if item["id"] == "genome.human.hg38")
    fasta = next(item for item in genome["files"] if item["role"] == "fasta")
    fasta["checksum_status"] = "pending"
    fasta["sha256"] = None
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ResourceLookupError, match="checksum is not verified"):
        ReferenceRegistry(reference_data_dir).snapshot(
            species="human",
            assembly="hg38",
            requirements=(("genome.human.hg38", "fasta"),),
        )


def test_reference_snapshot_rejects_incompatible_resource(reference_data_dir: Path) -> None:
    with pytest.raises(ResourceLookupError, match="incompatible"):
        ReferenceRegistry(reference_data_dir).snapshot(
            species="mouse",
            assembly="mm10",
            requirements=(("genome.human.hg38", "fasta"),),
        )


def test_knockout_snapshot_contains_only_resources_used_by_the_pipeline() -> None:
    knockout = pipeline_resource_requirements("human", CrisprMode.CRISPR_KO)
    regulatory = pipeline_resource_requirements("human", CrisprMode.CRISPRI)

    assert ("annotation.gencode", "query_database") in knockout
    assert ("offtarget.crispritz.2-6-6", "tool_distribution") in knockout
    assert ("expression.fantom5", "query_database") not in knockout
    assert ("expression.fantom5", "human_tpm_matrix") not in knockout
    assert ("expression.fantom5", "human_tpm_matrix") in regulatory
