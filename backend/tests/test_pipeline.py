from __future__ import annotations

import json
import sqlite3
from functools import partial
from pathlib import Path

import pytest

from app.design.candidates import GuideCandidate
from app.design.models import DesignSpecification
from app.design.offtarget import CrispritzResources, GuideSpecificity
from app.design.pipeline import PipelineResources, run_design_pipeline
from app.design.progress import ProgressDetails
from app.design.results import load_design_result_json
from app.resources import ReferenceRegistry
from tests.factories import valid_payload


@pytest.mark.parametrize('mode', ['CRISPRi', 'CRISPRa'])
def test_pipeline_keeps_low_activity_failure_without_generating_or_assessing_guides(
    reference_data_dir, tmp_path, monkeypatch, mode,
):
    from dataclasses import fields

    from app.design.transcript_catalog import TranscriptCatalog
    from tests.test_tss import install_catalog

    registry = ReferenceRegistry(reference_data_dir)
    database = registry.file_for('annotation.gencode', 'query_database')
    install_catalog(database)
    paths = {field.name: tmp_path / 'unused' for field in fields(PipelineResources)}
    paths.update(
        gene_catalog=database,
        fantom_catalog=registry.file_for('expression.fantom5', 'query_database'),
        human_expression_matrix=registry.file_for('expression.fantom5', 'human_tpm_matrix'),
        human_fasta=registry.file_for('genome.human.hg38', 'fasta'),
        human_fasta_index=registry.file_for('genome.human.hg38', 'fai'),
    )

    def unexpected_work(*args, **kwargs):
        pytest.fail('Low activity must not trigger generic TSS lookup, candidate generation or off-target search')

    monkeypatch.setattr(TranscriptCatalog, 'select', unexpected_work)
    monkeypatch.setattr('app.design.pipeline.run_crispritz', unexpected_work)
    monkeypatch.setattr('app.design.candidates.sequence_quality', unexpected_work)
    payload = valid_payload()
    payload['experiment']['mode'] = mode
    payload['strategy'].update(minimum_tpm=10000.0, allow_tss_fallback=True)
    run = run_design_pipeline(
        DesignSpecification.model_validate(payload), task_id='tsk_inactive_0123456789',
        reference_release_id='test', resources=PipelineResources(**paths), output_directory=tmp_path / 'output',
    )
    gene = run.result.genes[0]
    assert gene.failure_code == 'NO_ACTIVE_TSS'
    assert gene.candidate_count == gene.selected_guide_count == 0
    assert gene.target_evidence.fallback_reason is None
    assert gene.target_evidence.selection_attempts == (('fantom5', 'no_active_tss'),)
    assert run.result.off_target.status == 'not_run'
    assert run.result.tss_selection_policy == 'fantom-annotation-missing-fallback-v4'


@pytest.mark.parametrize("generic_fallback", [None, "FANTOM_ANNOTATION_MISSING"])
@pytest.mark.parametrize("context_case", ["clear", "overlap", "unavailable"])
@pytest.mark.parametrize("batch_size", [1, 4096])
def test_real_pipeline_orders_specificity_before_selection_and_writes_outputs(
    tmp_path: Path,
    reference_data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    generic_fallback: str | None,
    context_case: str,
    batch_size: int,
) -> None:
    from app.design import pipeline

    monkeypatch.setattr(pipeline, "assess_library", partial(pipeline.assess_library, batch_size=batch_size))
    registry = ReferenceRegistry(reference_data_dir)
    if generic_fallback:
        from tests.test_tss import install_catalog

        install_catalog(registry.file_for("annotation.gencode", "query_database"))
        if generic_fallback == "FANTOM_ANNOTATION_MISSING":
            with sqlite3.connect(registry.file_for("expression.fantom5", "query_database")) as connection:
                connection.execute("DELETE FROM peaks")
    with sqlite3.connect(registry.file_for("annotation.gencode", "query_database")) as connection:
        if context_case == "unavailable":
            connection.execute("DROP TABLE transcripts")
        elif context_case == "overlap":
            connection.execute(
                "INSERT INTO genes VALUES ('human','G_OTHER','OTHER','protein_coding','chr14',50,450,'+','test')"
            )
            connection.execute(
                "INSERT INTO transcripts VALUES ('human','TX_OTHER','G_OTHER','OTHER',"
                "'protein_coding','chr14',50,450,'+')"
            )
    payload = valid_payload()
    payload["skipped_targets"] = [
        {"gene_id": "ENSG00000999999", "gene_symbol": "SKIPPED", "issue_code": "NO_ACTIVE_TSS"}
    ]
    specification = DesignSpecification.model_validate(payload)
    events: list[tuple[str, float]] = []
    counters: list[ProgressDetails] = []

    def record_progress(stage: str, value: float, details: ProgressDetails) -> None:
        events.append((stage, value))
        counters.append(details)

    def fake_run_crispritz(
        candidates: tuple[GuideCandidate, ...],
        resources: CrispritzResources,
        work_directory: Path,
        **kwargs: object,
    ) -> Path:
        del candidates, resources
        assert events[-1][0] == "off_target"
        kwargs["on_reference"]("chr14")
        assert counters[-1].search_reference == "chr14"
        assert counters[-1].search_started_at_ms is not None
        work_directory.mkdir(parents=True)
        target_path = work_directory / "targets.txt"
        target_path.write_text("test\n", encoding="utf-8")
        return target_path

    def fake_score_crispritz_targets(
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

    monkeypatch.setattr("app.design.pipeline.run_crispritz", fake_run_crispritz)
    monkeypatch.setattr(
        "app.design.pipeline.score_crispritz_targets",
        fake_score_crispritz_targets,
    )
    unused = tmp_path / "unused"
    resources = PipelineResources(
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

    run = run_design_pipeline(
        specification,
        task_id="tsk_0123456789abcdef",
        reference_release_id="contexttss-crispr-reference-2026.09",
        resources=resources,
        output_directory=tmp_path / "output",
        progress=record_progress,
    )
    result_json = json.loads((tmp_path / "output" / "result.json").read_text())
    assert result_json["skipped_targets"] == payload["skipped_targets"]
    assert result_json["selection_rules"]["minimum_mit_score"] == 50
    assert result_json["selection_rules"]["candidates_per_gene"] == 40
    assert result_json["off_target"]["score_model"] == "CFD + MIT"
    for gene_result in run.result.genes:
        assert gene_result.position_windows["standard"] == (-50, 300)
        assert gene_result.selection_audit is not None
        assert gene_result.selection_audit.candidate_pool_count == gene_result.shortlist_count
        for guide_result in gene_result.guides:
            if guide_result.shortlist_rank is not None:
                assert guide_result.specificity is not None
                assert guide_result.qc_passed is not None
            if guide_result.decision == "selected":
                assert guide_result.final_selection_phase in {"DIVERSE_BIN", "BIN_BACKFILL"}
    assert all(gene["gene_id"] != "ENSG00000999999" for gene in result_json["genes"])

    assert list(dict.fromkeys(stage for stage, _ in events)) == [
        "validation",
        "resource_resolution",
        "candidate_generation",
        "off_target",
        "final_selection",
        "artifacts",
    ]
    assert [value for _, value in events] == sorted(value for _, value in events)
    assert events[-1] == ("artifacts", 0.99)
    assert all(item.genes_total == len(specification.targets) and item.skipped_genes == 1 for item in counters)
    assert any(item.phase == "candidates" and item.genes_processed == len(specification.targets) for item in counters)
    assert counters[-1].phase == "publishing"
    assert any(
        item.current_gene_id == specification.targets[0].gene_id and item.genes_processed == 0 for item in counters
    )
    assert counters[-1].current_gene_id is None
    assert counters[-1].genes_candidates_done == len(specification.targets)
    assert counters[-1].genes_finalized == len(specification.targets)
    assert all(
        item.genes_candidates_done == len(specification.targets) for item in counters if item.phase == "finalizing"
    )
    first_gene_steps = [item.gene_step for item in counters if item.current_gene_id == specification.targets[0].gene_id]
    assert first_gene_steps[:2] == ["evidence", "candidates"]
    assert counters[-1].genes_processed == len(specification.targets)
    assert counters[-1].selected_guides == run.result.summary.selected_guide_count
    assert counters[-1].candidate_count == run.result.summary.candidate_count
    assert counters[-1].assessed_sequences == run.result.off_target.searched_guide_count
    assert counters[-1].assessed_sequences == counters[-1].total_sequences
    assert counters[-1].round_number == counters[-1].total_rounds
    if run.result.off_target.searched_guide_count:
        phases = [item.phase for item in counters]
        assert phases.index("searching") < phases.index("scoring") < phases.index("finalizing")

    def failed_search(*args: object, **kwargs: object) -> Path:
        raise RuntimeError("synthetic CRISPRitz failure")

    monkeypatch.setattr("app.design.pipeline.run_crispritz", failed_search)
    events.clear()
    with pytest.raises(RuntimeError, match="CRISPRitz"):
        run_design_pipeline(
            specification,
            task_id="tsk_0123456789abcdef",
            reference_release_id="contexttss-crispr-reference-2026.09",
            resources=resources,
            output_directory=tmp_path / "failed-output",
            progress=lambda stage, value, details: events.append((stage, value)),
        )
    assert events[-1][0] == "off_target"

    # With no eligible sequences, the failing engine must not be invoked and
    # neither its status nor its QC check may claim completion.
    monkeypatch.setattr("app.design.candidates.sequence_quality", lambda _: (False, ("POLY_T",), 0.0))
    no_candidates = run_design_pipeline(
        specification,
        task_id="tsk_empty_0123456789",
        reference_release_id="contexttss-crispr-reference-2026.09",
        resources=resources,
        output_directory=tmp_path / "empty-output",
    )
    assert no_candidates.result.off_target.status == "not_run"
    checks = {check.code: check.status for check in no_candidates.qc.checks}
    assert checks["CRISPRITZ_CFD_NOT_RUN"] == "not_run"
    assert checks["TARGET_EVIDENCE_EVALUATED"] == "pass"
    assert "CRISPRITZ_CFD_COMPLETE" not in checks
    assert "LIBRARY_FINISHING_NOT_CONFIGURED" not in checks

    import csv

    evidence = run.result.genes[0].target_evidence
    assert evidence.kind == "tss"
    assert evidence.selected_peaks[0].source == ("mane_select" if generic_fallback else "fantom5")
    with (tmp_path / "output/selected_library.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    assert rows and all(row["tss_source"] == evidence.selected_peaks[0].source for row in rows)
    context_status = "unavailable" if context_case == "unavailable" else "assessed"
    assert all(row["regulatory_context_status"] == context_status for row in rows)
    if context_case == "clear":
        assert all(json.loads(row["overlapping_tss_json"]) == [] for row in rows)
    elif context_case == "overlap":
        assert any(
            json.loads(row["overlapping_tss_json"])[0]["gene_id"] == "G_OTHER"
            for row in rows
            if json.loads(row["overlapping_tss_json"])
        )
        assert any(check.code == "REGULATORY_WINDOW_OVERLAP" and check.status == "warning" for check in run.qc.checks)
    else:
        assert all(row["overlapping_tss_json"] == "" for row in rows)
        assert any(check.code == "REGULATORY_CONTEXT_UNAVAILABLE" for check in run.qc.checks)
    assert run.result.off_target.status == "completed"
    assert all(
        guide.regulatory_context is not None and guide.regulatory_context.status == context_status
        for guide in run.result.genes[0].guides
        if guide.decision == "selected"
    )
    if generic_fallback:
        assert evidence.fallback_reason == generic_fallback
        assert evidence.selected_peaks[0].median_tpm is None
        assert all(row["tss_median_tpm"] == row["tss_evidence_score"] == "" for row in rows)
        assert all(row["tss_annotation_release"] == "test-release" for row in rows)
    # The tiny genome repeats one motif. Distinct loci of the same spacer must
    # no longer inflate library size to the requested six guides.
    assert run.result.scientific_status == "partial"
    assert 0 < run.result.summary.selected_guide_count < 6
    assert len(rows) == len({row["sequence"] for row in rows})
    assert run.result.components["activity_model"] == "crispri-tss-position-proxy-v1"
    assert run.result.components["off_target_engine"] == "crispritz-2.6.6-seed-v1"
    assert all(
        guide.specificity is not None
        for gene in run.result.genes
        for guide in gene.guides
        if guide.decision == "selected"
    )
    assert {path.name for path in run.output_files} == {
        "specification.json",
        "result.json",
        "qc_report.json",
        "selected_library.csv",
        "all_candidates.csv",
        "result_index.sqlite3",
        "gene_summary.csv",
        "guide_details.csv",
    }

    from app.design.result_index import read_gene_detail, read_gene_page, read_overview, write_result_csv

    index = tmp_path / "output/result_index.sqlite3"
    overview = read_overview(index)
    assert overview.checked_target_count == 2 and overview.skipped_target_count == 1
    page = read_gene_page(index, query="", status="all", page=1, page_size=1)
    assert page.total == 2 and len(page.items) == 1
    first = min(
        (guide for guide in run.result.genes[0].guides if guide.decision == "selected"), key=lambda g: g.selection_rank
    )
    assert page.items[0].spacer_20nt == first.sequence
    skipped = read_gene_page(index, query="skipped", status="skipped", page=1, page_size=20)
    assert skipped.total == 1 and skipped.items[0].reason == "NO_ACTIVE_TSS"
    assert read_gene_detail(index, skipped.items[0].gene_id) is None
    detail = read_gene_detail(index, page.items[0].gene_id)
    assert all(guide.decision in {"selected", "backup"} for guide in detail.guides)
    with (tmp_path / "output/gene_summary.csv").open(encoding="utf-8-sig") as handle:
        summary_rows = list(csv.DictReader(handle))
    assert len(summary_rows) == 2 and summary_rows[1]["spacer_20nt"] == ""
    assert summary_rows[0]["spacer_20nt"] == first.sequence
    with (tmp_path / "output/guide_details.csv").open(encoding="utf-8-sig") as handle:
        detail_rows = list(csv.DictReader(handle))
    assert len(detail_rows) == run.result.summary.selected_guide_count
    assert all(row["decision"] == "selected" and row["strand"] in {"+", "-"} for row in detail_rows)
    assert all(row["tss_fallback_reason"] == (generic_fallback or "") for row in detail_rows)
    assert "mit_score" not in detail_rows[0]
    write_result_csv(index, tmp_path / "backups.csv", kind="guides", include_backups=True)
    with (tmp_path / "backups.csv").open(encoding="utf-8-sig") as handle:
        backup_rows = list(csv.DictReader(handle))
    assert len(backup_rows) == len(detail.guides)

    legacy = run.result.model_dump(mode="json")
    legacy["schema_version"] = "1.0"
    for gene in legacy["genes"]:
        evidence = gene.pop("target_evidence")
        evidence.pop("kind")
        gene["tss_evidence"] = evidence
        for guide in gene["guides"]:
            context = guide.pop("targeting_context")
            context.pop("kind")
            context["tss_evidence_score"] = context.pop("evidence_score")
            guide.update(context)
            guide.pop("backup_rank")
    with pytest.raises(ValueError):
        load_design_result_json(json.dumps(legacy))


def test_knockout_pipeline_uses_cds_evidence_before_specificity(
    tmp_path: Path,
    reference_data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ReferenceRegistry(reference_data_dir)
    payload = valid_payload()
    payload["project"] = {"name": "Cardiac knockout"}
    payload["experiment"] = {"mode": "CRISPR-KO", "guides_per_gene": 2}
    payload["strategy"] = {
        "kind": "knockout",
        "transcript_policy": "canonical_preferred",
        "target_region": "coding_sequence",
        "avoid_last_exon": True,
    }
    specification = DesignSpecification.model_validate(payload)

    def fake_run_crispritz(
        candidates: tuple[GuideCandidate, ...],
        resources: CrispritzResources,
        work_directory: Path,
        **kwargs: object,
    ) -> Path:
        del candidates, resources, kwargs
        work_directory.mkdir(parents=True)
        target_path = work_directory / "targets.txt"
        target_path.write_text("test\n", encoding="utf-8")
        return target_path

    def fake_score_crispritz_targets(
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

    monkeypatch.setattr("app.design.pipeline.run_crispritz", fake_run_crispritz)
    monkeypatch.setattr(
        "app.design.pipeline.score_crispritz_targets",
        fake_score_crispritz_targets,
    )
    unused = tmp_path / "unused"
    resources = PipelineResources(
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

    run = run_design_pipeline(
        specification,
        task_id="tsk_ko0123456789abcdef",
        reference_release_id="contexttss-crispr-reference-2026.09",
        resources=resources,
        output_directory=tmp_path / "ko-output",
    )

    gene = run.result.genes[0]
    assert run.result.schema_version == "1.4"
    assert gene.target_evidence.kind == "cds"
    assert gene.target_evidence.selection_method == "longest_cds_fallback"
    assert gene.selected_guide_count == 1
    assert gene.status == "partial"
    assert all(guide.targeting_context.kind == "cds" for guide in gene.guides if guide.decision == "selected")
    assert all(guide.regulatory_context is None for guide in gene.guides)
    assert not any(check.code.startswith("REGULATORY_") for check in run.qc.checks)
