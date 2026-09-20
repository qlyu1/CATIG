from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from app.design.candidates import GuideCandidate
from app.design.models import DesignSpecification
from app.design.offtarget import CrispritzResources, GuideSpecificity
from app.design.pipeline import PipelineResources, run_design_pipeline
from app.resources import ReferenceRegistry
from tests.factories import valid_payload


def _pipeline_resources(registry: ReferenceRegistry, unused: Path) -> PipelineResources:
    return PipelineResources(
        gene_catalog=registry.file_for("annotation.gencode", "query_database"),
        fantom_catalog=registry.file_for("expression.fantom5", "query_database"),
        human_expression_matrix=registry.file_for("expression.fantom5", "human_tpm_matrix"),
        mouse_expression_matrix=registry.file_for("expression.fantom5", "mouse_tpm_matrix"),
        human_fasta=registry.file_for("genome.human.hg38", "fasta"),
        human_fasta_index=registry.file_for("genome.human.hg38", "fai"),
        mouse_fasta=registry.file_for("genome.mouse.mm10", "fasta"),
        mouse_fasta_index=registry.file_for("genome.mouse.mm10", "fai"),
        crispritz_binary=unused,
        crispritz_pam_definition=unused,
        crispritz_mismatch_scores=unused,
        crispritz_pam_scores=unused,
        crispritz_human_genome=unused,
        crispritz_mouse_genome=unused,
    )


def test_pipeline_outputs_are_byte_reproducible(
    tmp_path: Path,
    reference_data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ReferenceRegistry(reference_data_dir)
    specification = DesignSpecification.model_validate(valid_payload())
    snapshot_requirements = (
        ("expression.fantom5", "human_tpm_matrix"),
        ("expression.fantom5", "query_database"),
        ("genome.human.hg38", "fai"),
        ("genome.human.hg38", "fasta"),
        ("annotation.gencode", "query_database"),
    )
    first_snapshot = registry.snapshot(
        species="human",
        assembly="hg38",
        requirements=snapshot_requirements,
    )
    second_snapshot = registry.snapshot(
        species="human",
        assembly="hg38",
        requirements=tuple(reversed(snapshot_requirements)),
    )
    assert first_snapshot == second_snapshot
    assert first_snapshot.snapshot_id in first_snapshot.canonical_json()

    def run_crispritz_fixture(
        candidates: tuple[GuideCandidate, ...],
        resources: CrispritzResources,
        work_directory: Path,
        **kwargs: object,
    ) -> Path:
        del candidates, resources, kwargs
        work_directory.mkdir(parents=True)
        target_path = work_directory / "targets.txt"
        target_path.write_text("fixture\n", encoding="utf-8")
        return target_path

    def score_crispritz_fixture(
        target_path: Path,
        resources: CrispritzResources,
        expected_sequences: tuple[str, ...],
        **kwargs: object,
    ) -> dict[str, GuideSpecificity]:
        del target_path, resources, kwargs
        return {
            sequence: GuideSpecificity(
                sequence=sequence,
                site_count=0,
                exact_site_count=1,
                exact_additional_loci=0,
                mismatch_site_counts=(1, 0, 0, 0),
                cfd_risk_sum=0.0,
                cfd_specificity_score=100,
                mit_specificity_score=100,
                maximum_off_target_cfd=0.0,
                top_off_targets=(),
                passed=True,
            )
            for sequence in expected_sequences
        }

    monkeypatch.setattr("app.design.pipeline.run_crispritz", run_crispritz_fixture)
    monkeypatch.setattr("app.design.pipeline.score_crispritz_targets", score_crispritz_fixture)
    resources = _pipeline_resources(registry, tmp_path / "unused")

    first = run_design_pipeline(
        specification,
        task_id="tsk_reproducibility",
        reference_release_id="contexttss-crispr-reference-2026.09",
        resources=resources,
        output_directory=tmp_path / "first",
    )
    second = run_design_pipeline(
        specification,
        task_id="tsk_reproducibility",
        reference_release_id="contexttss-crispr-reference-2026.09",
        resources=resources,
        output_directory=tmp_path / "second",
    )

    assert first.result == second.result
    assert first.qc == second.qc
    assert [path.name for path in first.output_files] == [path.name for path in second.output_files]
    for first_path, second_path in zip(first.output_files, second.output_files, strict=True):
        assert hashlib.sha256(first_path.read_bytes()).digest() == hashlib.sha256(second_path.read_bytes()).digest()
