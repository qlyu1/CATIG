from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.design.candidates import (
    RegulatoryGuideContext,
    build_regulatory_shortlist,
    merge_regulatory_candidate_sets,
)
from app.design.fantom import TssPeak
from app.design.genome import IndexedFasta
from app.design.models import CrisprMode, DesignSpecification, ResolvedTarget, Species
from app.design.offtarget import CrispritzResources, GuideSpecificity
from app.design.pipeline import PipelineResources, run_design_pipeline
from app.resources import ReferenceRegistry
from tests.factories import valid_payload

GOLDEN_PATH = Path(__file__).parent / "fixtures" / "golden_profiles.json"


def _golden_cases() -> list[dict[str, object]]:
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))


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


@pytest.mark.parametrize("case", _golden_cases(), ids=lambda case: str(case["id"]))
def test_golden_profiles_cover_supported_species_modes(
    case: dict[str, object],
    tmp_path: Path,
    reference_data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ReferenceRegistry(reference_data_dir)
    payload = valid_payload()
    payload["organism"] = {"species": case["species"], "assembly": case["assembly"]}
    payload["experiment"] = {"mode": case["mode"], "guides_per_gene": 1}
    payload["targets"] = [
        {
            "input_value": case["gene_symbol"],
            "gene_id": case["gene_id"],
            "gene_symbol": case["gene_symbol"],
            "species": case["species"],
            "tax_id": 9606 if case["species"] == "human" else 10090,
        }
    ]
    if case["strategy"] == "regulatory":
        payload["strategy"] = {"kind": "regulatory", "context_id": case["context_id"]}
    else:
        payload["strategy"] = {
            "kind": "knockout",
            "transcript_policy": "canonical_preferred",
            "target_region": "coding_sequence",
            "avoid_last_exon": True,
        }
    specification = DesignSpecification.model_validate(payload)

    def run_crispritz_fixture(
        candidates: tuple[object, ...],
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

    run = run_design_pipeline(
        specification,
        task_id=f"tsk_{case['id']}",
        reference_release_id="contexttss-crispr-reference-2026.09",
        resources=_pipeline_resources(registry, tmp_path / "unused"),
        output_directory=tmp_path / str(case["id"]),
    )

    gene = run.result.genes[0]
    assert gene.target_evidence.kind == case["expected_context"]
    assert gene.candidate_count >= int(str(case["minimum_candidates"]))
    assert gene.selected_guide_count == 1
    assert run.result.scientific_status == "complete"


def _indexed_fixture(tmp_path: Path) -> IndexedFasta:
    sequence = "ACGTACGTACGTACGTACGTAGG" * 45
    fasta = tmp_path / "genome.fa"
    header = ">chrTest\n"
    fasta.write_text(f"{header}{sequence}\n", encoding="ascii")
    index = tmp_path / "genome.fa.fai"
    index.write_text(
        f"chrTest\t{len(sequence)}\t{len(header)}\t{len(sequence)}\t{len(sequence) + 1}\n",
        encoding="ascii",
    )
    return IndexedFasta(fasta, index)


def _peak(peak_id: str, position: int, strand: str = "+") -> TssPeak:
    return TssPeak(
        peak_id=peak_id,
        source_build="hg19",
        source_chrom="chrTest",
        source_start_0based=position,
        source_end_0based=position + 1,
        source_strand=strand,
        design_build="hg38",
        design_chrom="chrTest",
        design_start_0based=position,
        design_end_0based=position + 1,
        design_strand=strand,
        liftover_status="unique_mapped",
        median_tpm=50.0,
        mean_tpm=50.0,
        maximum_tpm=50.0,
        detection_fraction=1.0,
        active=True,
        selected=True,
    )


def test_multi_tss_merge_has_stable_candidate_order(tmp_path: Path) -> None:
    genome = _indexed_fixture(tmp_path)
    target = ResolvedTarget(
        input_value="MYH7",
        gene_id="ENSG00000092054",
        gene_symbol="MYH7",
        species=Species.HUMAN,
        tax_id=9606,
    )
    first = build_regulatory_shortlist(
        genome,
        assembly="hg38",
        mode=CrisprMode.CRISPRI,
        target=target,
        tss_peak=_peak("p1", 300),
        guides_per_gene=2,
    )
    second = build_regulatory_shortlist(
        genome,
        assembly="hg38",
        mode=CrisprMode.CRISPRI,
        target=target,
        tss_peak=_peak("p2", 700, "-"),
        guides_per_gene=2,
    )

    merged = merge_regulatory_candidate_sets((first, second), guides_per_gene=2)
    reversed_merge = merge_regulatory_candidate_sets((second, first), guides_per_gene=2)

    assert tuple(peak.evidence_id for peak in merged.tss_peaks) == ("p1", "p2")
    assert {
        context.tss_peak_id
        for candidate in merged.candidates
        if isinstance(context := candidate.targeting_context, RegulatoryGuideContext)
    } == {"p1", "p2"}
    assert tuple(candidate.id for candidate in merged.candidates) == tuple(
        candidate.id for candidate in reversed_merge.candidates
    )
    assert [candidate.local_rank for candidate in merged.candidates] == list(range(1, len(merged.candidates) + 1))
