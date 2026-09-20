from __future__ import annotations

import csv
import json
import sqlite3
from collections import Counter
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path
from time import monotonic, time_ns

from app.design.candidates import (
    MODE_WINDOWS,
    GuideCandidate,
    KnockoutGuideContext,
    RegulatoryGuideContext,
)
from app.design.fantom import FantomCatalog
from app.design.gene_catalog import MITOCHONDRIAL_TARGET_UNSUPPORTED, GeneCatalog, KnockoutTargetSelection
from app.design.genome import IndexedFasta
from app.design.library import assess_library
from app.design.models import (
    CrisprMode,
    DesignSpecification,
    KnockoutStrategy,
    Species,
)
from app.design.offtarget import (
    CandidateEvaluation,
    CrispritzResources,
    FinalSelection,
    GuideSpecificity,
    run_crispritz,
    score_crispritz_targets,
)
from app.design.profile import (
    CANDIDATES_PER_POSITION_BIN,
    MINIMUM_CFD_SCORE,
    MINIMUM_CUT_SPACING_BP,
    MINIMUM_MIT_SCORE,
    algorithm_profile_for,
)
from app.design.progress import ProgressCallback, ProgressReporter
from app.design.registry import MODE_REGISTRY
from app.design.regulatory_context import RegulatoryContextIndex
from app.design.results import (
    CdsEvidenceResult,
    CdsGuideContextResult,
    CodingTranscriptResult,
    DesignResultDocument,
    DesignResultSummary,
    GeneDesignResult,
    GuideResult,
    GuideSpecificityResult,
    NeighboringTssResult,
    OffTargetRunResult,
    OffTargetSiteResult,
    QcCheck,
    QcDocument,
    RegulatoryContextResult,
    SelectionAuditResult,
    TssEvidenceResult,
    TssGuideContextResult,
    TssPeakResult,
)
from app.design.strategies import ModeBuildContext, ModeTargetResult, strategy_for
from app.design.transcript_catalog import TranscriptCatalog
from app.design.tss import TssResolution, TssSite, tss_failure_code

COMMON_LIMITATIONS = (
    "CFD and MIT >=50 are operational QC gates, not validated experimental safety thresholds; "
    "unique exact matching is not a complete risk assessment.",
    "Outputs contain candidate spacers; controls and vector-specific synthesis oligos are outside this task's scope.",
    "Activity ranking uses a transparent sequence and target-position evidence model "
    "and requires experimental validation.",
    "Off-target analysis covers reference-genome mismatches through three bases; "
    "bulges and population variants are not included.",
)

REGULATORY_CONTEXT_LIMITATION = (
    "Neighboring TSS overlap uses frozen GENCODE transcript annotations and the mode's standard window; "
    "it does not measure tissue activity or the extent of regulatory effects."
)

KO_CANONICAL_LIMITATION = (
    "CRISPR-KO canonical-preferred selection uses the longest protein-coding CDS; "
    "regulatory TSS annotations are not used for CDS selection."
)


@dataclass(frozen=True)
class PipelineResources:
    gene_catalog: Path
    fantom_catalog: Path | None
    human_expression_matrix: Path | None
    mouse_expression_matrix: Path | None
    human_fasta: Path
    human_fasta_index: Path
    mouse_fasta: Path
    mouse_fasta_index: Path
    crispritz_binary: Path
    crispritz_pam_definition: Path
    crispritz_mismatch_scores: Path
    crispritz_pam_scores: Path
    crispritz_human_genome: Path
    crispritz_mouse_genome: Path


@dataclass(frozen=True)
class PipelineRun:
    result: DesignResultDocument
    qc: QcDocument
    output_files: tuple[Path, ...]


def run_design_pipeline(
    specification: DesignSpecification,
    *,
    task_id: str,
    reference_release_id: str,
    resources: PipelineResources,
    output_directory: Path,
    threads: int = 4,
    timeout_seconds: int = 86_400,
    progress: ProgressCallback | None = None,
) -> PipelineRun:
    reporter = ProgressReporter(
        progress, genes_total=len(specification.targets), skipped_genes=len(specification.skipped_targets)
    )
    reporter.report("validation", 0.05, genes_candidates_done=0, genes_finalized=0)
    mode_definition = MODE_REGISTRY.get(specification.experiment.mode)
    requested_profile = specification.experiment.algorithm_profile
    algorithm_profile = algorithm_profile_for(requested_profile.id, requested_profile.version)
    if not mode_definition.supports(
        species=specification.organism.species,
        nuclease=specification.experiment.nuclease,
    ):
        raise ValueError("the requested design mode is incompatible with the selected organism or nuclease")
    # Executable targets are frozen by preflight. Reject bypassed/invalid specs
    # before candidate generation rather than silently changing that snapshot.
    catalog = GeneCatalog(resources.gene_catalog)
    mitochondrial_ids = catalog.mitochondrial_gene_ids(specification.organism)
    if any(target.gene_id in mitochondrial_ids for target in specification.targets):
        raise ValueError(f"{MITOCHONDRIAL_TARGET_UNSUPPORTED}: exclude mitochondrial targets through preflight")
    strategy = specification.strategy
    mode_strategy = strategy_for(mode_definition.id)
    components = MODE_REGISTRY.resolve_components(
        mode_definition.id,
        nuclease=specification.experiment.nuclease,
        profile=algorithm_profile,
    )

    output_directory = Path(output_directory).resolve()
    output_directory.mkdir(parents=True, exist_ok=False)
    reporter.report("resource_resolution", 0.12, phase="resources")
    species = specification.organism.species
    fasta_path = resources.human_fasta if species is Species.HUMAN else resources.mouse_fasta
    fasta_index = resources.human_fasta_index if species is Species.HUMAN else resources.mouse_fasta_index
    crispritz_genome = (
        resources.crispritz_human_genome if species is Species.HUMAN else resources.crispritz_mouse_genome
    )
    genome = IndexedFasta(fasta_path, fasta_index)
    crispritz = CrispritzResources(
        binary=resources.crispritz_binary,
        pam_definition=resources.crispritz_pam_definition,
        genome_directory=crispritz_genome,
        mismatch_scores=resources.crispritz_mismatch_scores,
        pam_scores=resources.crispritz_pam_scores,
    )

    fantom: FantomCatalog | None = None
    gene_catalog: GeneCatalog | None = None
    if mode_definition.strategy_kind == "regulatory":
        matrix_path = (
            resources.human_expression_matrix if species is Species.HUMAN else resources.mouse_expression_matrix
        )
        if resources.fantom_catalog is None or matrix_path is None:
            raise FileNotFoundError("regulatory design resources are unavailable")
        fantom = FantomCatalog(resources.fantom_catalog, matrix_path)
    elif mode_definition.strategy_kind == "knockout":
        gene_catalog = catalog
    else:
        raise TypeError("unsupported targeting strategy")

    gene_work: list[ModeTargetResult] = []
    reporter.report("candidate_generation", 0.15, phase="candidates")
    candidate_count = 0
    for target_index, target in enumerate(specification.targets, start=1):
        reporter.report(
            "candidate_generation",
            0.15 + 0.30 * ((target_index - 1) / len(specification.targets)),
            current_gene_id=target.gene_id,
            current_gene_symbol=target.gene_symbol,
            gene_step="evidence",
            force=target_index == 1,
        )
        mode_result = mode_strategy.build_target(
            target,
            ModeBuildContext(
                specification=specification,
                genome=genome,
                fantom=fantom,
                gene_catalog=gene_catalog,
                components=components,
                transcripts=TranscriptCatalog(resources.gene_catalog),
                on_evidence_resolved=partial(
                    reporter.report,
                    "candidate_generation",
                    0.15 + 0.30 * ((target_index - 1) / len(specification.targets)),
                    gene_step="candidates",
                ),
            ),
        )
        gene_work.append(mode_result)
        fraction = target_index / len(specification.targets)
        candidate_count += len(mode_result.candidate_set.candidates) if mode_result.candidate_set else 0
        reporter.report(
            "candidate_generation",
            0.15 + 0.30 * fraction,
            genes_processed=target_index,
            genes_candidates_done=target_index,
            last_gene_id=target.gene_id,
            last_gene_symbol=target.gene_symbol,
            current_gene_id=None,
            current_gene_symbol=None,
            candidate_count=candidate_count,
            gene_step="complete",
            force=target_index == len(specification.targets),
        )

    started = monotonic()
    reporter.report("off_target", 0.45, phase="searching", last_gene_id=None, last_gene_symbol=None, gene_step=None)

    def assessment_progress(scored: int | None = None) -> float:
        count = reporter.details.assessed_sequences if scored is None else scored
        return 0.45 + 0.33 * count / max(1, reporter.details.total_sequences or 0)

    def assess_round(candidates: tuple[GuideCandidate, ...], round_number: int) -> dict[str, GuideSpecificity]:
        remaining = timeout_seconds - (monotonic() - started)
        if remaining <= 0:
            raise TimeoutError("Off-target assessment exceeded the total time limit")
        reporter.report(
            "off_target",
            assessment_progress(),
            phase="searching",
            round_number=round_number,
            round_sequences=len(candidates),
            search_reference=None,
            search_started_at_ms=time_ns() // 1_000_000,
        )
        target_path = components.off_target_engine.search(
            candidates,
            crispritz,
            output_directory / "audit" / f"round-{round_number:04d}",
            mismatches=algorithm_profile.maximum_mismatches,
            threads=threads,
            timeout_seconds=max(1, int(remaining)),
            runner=run_crispritz,
            on_reference=lambda reference: reporter.report(
                "off_target", assessment_progress(), search_reference=reference, force=True
            ),
        )
        reporter.report("off_target", assessment_progress(), phase="scoring")
        scores = components.specificity_model.score(
            target_path,
            crispritz,
            tuple(c.sequence for c in candidates),
            mismatches=algorithm_profile.maximum_mismatches,
            scorer=score_crispritz_targets,
        )
        reporter.report(
            "off_target",
            assessment_progress(reporter.details.assessed_sequences + len(scores)),
            phase="scoring",
            assessed_sequences=reporter.details.assessed_sequences + len(scores),
        )
        return scores

    final_selections, specificity_by_sequence = assess_library(
        tuple(work.candidate_set for work in gene_work),
        guides_per_gene=specification.experiment.guides_per_gene,
        policy=components.selection_policy,
        assess=assess_round,
        progress=lambda update: reporter.report(
            "off_target",
            0.45 + 0.33 * update.assessed_sequences / max(1, update.total_sequences),
            phase=update.phase,
            round_number=update.round_number,
            round_genes=update.round_genes,
            round_sequences=update.round_sequences,
            genes_for_assessment=update.genes_for_assessment,
            genes_with_scores=update.genes_with_scores,
            total_sequences=update.total_sequences,
            total_rounds=update.total_rounds,
            assessed_sequences=update.assessed_sequences,
            force=True,
        ),
    )
    reporter.report("off_target", 0.78, force=True)

    gene_results: list[GeneDesignResult] = []
    context_index = RegulatoryContextIndex(resources.gene_catalog, specification.organism) if fantom else None
    reporter.report("final_selection", 0.80, phase="finalizing", genes_processed=0)
    all_evaluations: list[CandidateEvaluation] = []
    for target, work, final in zip(specification.targets, gene_work, final_selections, strict=True):
        reporter.report(
            "final_selection",
            0.80 + 0.10 * len(gene_results) / len(specification.targets),
            current_gene_id=target.gene_id,
            current_gene_symbol=target.gene_symbol,
            force=not gene_results,
            gene_step="finalizing",
        )
        all_evaluations.extend(final.evaluations)
        context_evidence = (
            {
                evaluation.candidate.id: _regulatory_context_result(
                    context_index,
                    evaluation.candidate,
                    specification.experiment.mode,
                )
                for evaluation in (*final.selected, *final.backups)
            }
            if context_index is not None
            else {}
        )
        gene_results.append(
            _gene_result(
                target.gene_id,
                target.gene_symbol,
                work.selection,
                final,
                requested_guides=specification.experiment.guides_per_gene,
                context_evidence=context_evidence,
                mode=specification.experiment.mode,
            )
        )
        reporter.report(
            "final_selection",
            0.80 + 0.10 * len(gene_results) / len(specification.targets),
            genes_processed=len(gene_results),
            genes_finalized=len(gene_results),
            last_gene_id=target.gene_id,
            last_gene_symbol=target.gene_symbol,
            current_gene_id=None,
            current_gene_symbol=None,
            selected_guides=reporter.details.selected_guides + len(final.selected),
            gene_step="complete",
            force=len(gene_results) == len(specification.targets),
        )

    summary = _result_summary(tuple(gene_results))
    scientific_status = (
        "failed"
        if summary.selected_guide_count == 0
        else "partial"
        if summary.failed_target_count or summary.partial_target_count
        else "complete"
    )
    result = DesignResultDocument(
        task_id=task_id,
        skipped_targets=tuple(specification.skipped_targets),
        scientific_status=scientific_status,
        algorithm_profile_id=algorithm_profile.id,
        algorithm_profile_version=algorithm_profile.version,
        components=components.ids,
        selection_rules=algorithm_profile.selection_rules(),
        tss_selection_policy=algorithm_profile.tss_selection_policy
        if specification.strategy.kind == "regulatory"
        else None,
        reference_release_id=reference_release_id,
        summary=summary,
        off_target=OffTargetRunResult(
            score_model="CFD + MIT",
            status="completed" if specificity_by_sequence else "not_run",
            maximum_mismatches=algorithm_profile.maximum_mismatches,
            searched_guide_count=len(specificity_by_sequence),
        ),
        limitations=(
            (*COMMON_LIMITATIONS, KO_CANONICAL_LIMITATION)
            if isinstance(strategy, KnockoutStrategy) and strategy.transcript_policy.value == "canonical_preferred"
            else (*COMMON_LIMITATIONS, REGULATORY_CONTEXT_LIMITATION)
            if context_index is not None
            else COMMON_LIMITATIONS
        ),
        genes=tuple(gene_results),
    )
    qc = _qc_document(task_id, result)
    reporter.report("artifacts", 0.92, phase="writing", last_gene_id=None, last_gene_symbol=None)
    output_files = _write_outputs(
        output_directory,
        specification,
        result,
        qc,
        tuple(all_evaluations),
        reporter,
    )
    reporter.report("artifacts", 0.99, phase="publishing")
    return PipelineRun(result, qc, output_files)


def _regulatory_context_result(
    index: RegulatoryContextIndex,
    candidate: GuideCandidate,
    mode: CrisprMode,
) -> RegulatoryContextResult:
    window = MODE_WINDOWS[mode]["standard"]
    try:
        overlaps = index.overlaps(candidate, mode)
    except (sqlite3.Error, OSError, ValueError):
        return RegulatoryContextResult(status="unavailable", standard_window_bp=window, overlapping_tss=())
    return RegulatoryContextResult(
        status="assessed",
        standard_window_bp=window,
        overlapping_tss=tuple(
            NeighboringTssResult(
                gene_id=site.gene_id,
                gene_symbol=site.gene_symbol,
                transcript_ids=site.transcript_ids,
                contig=site.contig,
                position_0based=site.position_0based,
                strand="+" if site.strand == "+" else "-",
                annotation_release=site.annotation_release,
                relative_to_tss_bp=relative,
            )
            for site, relative in overlaps
        ),
    )


def _gene_result(
    gene_id: str,
    gene_symbol: str,
    selection: TssResolution | KnockoutTargetSelection,
    final: FinalSelection,
    *,
    requested_guides: int,
    context_evidence: dict[str, RegulatoryContextResult] | None = None,
    mode: CrisprMode | None = None,
) -> GeneDesignResult:
    selected_count = len(final.selected)
    if selected_count == requested_guides:
        status = "designed"
        failure_code = None
    elif selected_count:
        status = "partial"
        failure_code = "GUIDE_QUOTA_NOT_MET"
    else:
        status = "failed"
        if selection.status == "selected":
            failure_code = "NO_ELIGIBLE_GUIDE_AFTER_OFF_TARGET"
        elif isinstance(selection, TssResolution):
            failure_code = tss_failure_code(selection.status)
        else:
            failure_code = "NO_CODING_CDS"
    return GeneDesignResult(
        gene_id=gene_id,
        gene_symbol=gene_symbol,
        status=status,
        failure_code=failure_code,
        candidate_count=len(final.evaluations),
        eligible_candidate_count=sum(
            evaluation.decision in {"eligible", "backup", "selected"} for evaluation in final.evaluations
        ),
        shortlist_count=sum(evaluation.candidate.shortlist_rank is not None for evaluation in final.evaluations),
        selected_guide_count=selected_count,
        selection_audit=SelectionAuditResult.model_validate(asdict(final.audit)) if final.audit else None,
        position_windows=MODE_WINDOWS.get(mode, {}) if mode is not None else {},
        target_evidence=_target_evidence_result(selection),
        guides=tuple(
            _guide_result(evaluation, (context_evidence or {}).get(evaluation.candidate.id))
            for evaluation in final.evaluations
        ),
    )


def _target_evidence_result(
    selection: TssResolution | KnockoutTargetSelection,
) -> TssEvidenceResult | CdsEvidenceResult:
    if isinstance(selection, TssResolution):
        return TssEvidenceResult(
            context_id=selection.context_id,
            context_name=selection.context_name,
            evaluated_peak_count=selection.evidence_count,
            fallback_reason=selection.fallback_reason,
            selection_attempts=selection.attempts,
            identity_conflicts=selection.identity_conflicts,
            selected_peaks=tuple(_tss_peak_result(peak) for peak in selection.selected_sites),
        )
    return CdsEvidenceResult(
        transcript_policy=selection.policy.value,
        selection_method=selection.selection_method,
        annotated_transcript_count=selection.annotated_transcript_count,
        coding_transcript_count=selection.coding_transcript_count,
        selected_transcripts=tuple(
            CodingTranscriptResult(
                transcript_id=transcript.transcript_id,
                contig=transcript.contig,
                strand=transcript.strand,
                cds_length=transcript.cds_length,
                cds_segment_count=len(transcript.segments),
            )
            for transcript in selection.selected_transcripts
        ),
    )


def _tss_peak_result(peak: TssSite) -> TssPeakResult:
    return TssPeakResult(
        peak_id=peak.evidence_id,
        source=peak.source,
        annotation_release=peak.annotation_release,
        context_specific=peak.context_specific,
        transcript_id=peak.transcript_id,
        refseq_transcript_id=peak.refseq_transcript_id,
        mapping_method=peak.mapping_method,
        build=peak.assembly,
        contig=peak.contig,
        position_0based=peak.position_0based,
        strand="+" if peak.strand == "+" else "-",
        median_tpm=peak.median_tpm,
        detection_fraction=peak.detection_fraction,
        promoter_usage_fraction=peak.promoter_usage_fraction,
        selected=True,
    )


def _guide_result(
    evaluation: CandidateEvaluation,
    regulatory_context: RegulatoryContextResult | None = None,
) -> GuideResult:
    candidate = evaluation.candidate
    specificity = evaluation.specificity
    specificity_result = (
        GuideSpecificityResult(
            site_count=specificity.site_count,
            exact_site_count=specificity.exact_site_count,
            exact_additional_loci=specificity.exact_additional_loci,
            mismatch_site_counts=specificity.mismatch_site_counts,
            cfd_risk_sum=specificity.cfd_risk_sum,
            cfd_specificity_score=specificity.cfd_specificity_score,
            mit_specificity_score=specificity.mit_specificity_score,
            mit_risk_sum=specificity.mit_risk_sum,
            maximum_off_target_mit=specificity.maximum_off_target_mit,
            maximum_off_target_cfd=specificity.maximum_off_target_cfd,
            top_off_targets=tuple(
                OffTargetSiteResult(
                    contig=site.contig,
                    position_0based=site.position_0based,
                    direction=site.direction,
                    target_sequence=site.target_sequence,
                    mismatches=site.mismatches,
                    cfd_site_score=site.cfd_site_score,
                    mit_site_score=site.mit_site_score,
                )
                for site in specificity.top_off_targets
            ),
            passed=specificity.passed,
        )
        if specificity is not None
        else None
    )
    context = candidate.targeting_context
    targeting_context = (
        TssGuideContextResult(
            tss_peak_id=context.tss_peak_id,
            tss_position_0based=context.tss_position_0based,
            tss_strand=context.tss_strand,
            relative_to_tss_bp=context.relative_to_tss_bp,
            window_class=context.window_class,
            position_score=context.position_score,
            evidence_score=context.evidence_score,
        )
        if isinstance(context, RegulatoryGuideContext)
        else CdsGuideContextResult(
            transcript_ids=context.transcript_ids,
            transcript_coverage_fraction=context.transcript_coverage_fraction,
            relative_cds_position=context.relative_cds_position,
            cds_region=context.cds_region,
            last_exon_fraction=context.last_exon_fraction,
            position_score=context.position_score,
        )
    )
    return GuideResult(
        id=candidate.id,
        sequence=candidate.sequence,
        pam=candidate.pam,
        strand=candidate.strand,
        contig=candidate.contig,
        protospacer_start_0based=candidate.protospacer_start_0based,
        protospacer_end_0based=candidate.protospacer_end_0based,
        cut_position_0based=candidate.cut_position_0based,
        targeting_context=targeting_context,
        gc_fraction=candidate.gc_fraction,
        sequence_activity_score=candidate.sequence_activity_score,
        local_rank_score=candidate.local_rank_score,
        local_rank=candidate.local_rank,
        shortlist_rank=candidate.shortlist_rank,
        hard_filter_pass=candidate.hard_filter_pass,
        specificity=specificity_result,
        final_rank_score=evaluation.final_rank_score,
        decision=evaluation.decision,
        selection_rank=evaluation.selection_rank,
        backup_rank=evaluation.backup_rank,
        reason_codes=evaluation.reason_codes,
        regulatory_context=regulatory_context,
        position_bin_id=candidate.position_bin_id,
        position_bin_start_bp=candidate.position_bin_start_bp,
        position_bin_end_bp=candidate.position_bin_end_bp,
        position_bin_rank=candidate.position_bin_rank,
        position_selection_round=candidate.position_selection_round,
        pool_exclusion_reason=candidate.pool_exclusion_reason,
        qc_passed=evaluation.qc_passed,
        stage_b_bin_id=evaluation.stage_b_bin_id,
        final_selection_phase=evaluation.final_selection_phase,
    )


def _result_summary(genes: tuple[GeneDesignResult, ...]) -> DesignResultSummary:
    designed = sum(gene.status == "designed" for gene in genes)
    partial = sum(gene.status == "partial" for gene in genes)
    failed = sum(gene.status == "failed" for gene in genes)
    covered = designed + partial
    context_review = any(
        guide.regulatory_context is not None
        and (guide.regulatory_context.status == "unavailable" or guide.regulatory_context.overlapping_tss)
        for gene in genes
        for guide in gene.guides
        if guide.decision == "selected"
    )
    qc_status = "fail" if not covered else "review" if partial or failed or context_review else "pass_with_limitations"
    return DesignResultSummary(
        target_count=len(genes),
        designed_target_count=designed,
        partial_target_count=partial,
        failed_target_count=failed,
        candidate_count=sum(gene.candidate_count for gene in genes),
        shortlist_count=sum(gene.shortlist_count for gene in genes),
        selected_guide_count=sum(gene.selected_guide_count for gene in genes),
        coverage_fraction=covered / len(genes),
        qc_status=qc_status,
    )


def _qc_document(task_id: str, result: DesignResultDocument) -> QcDocument:
    summary = result.summary
    library_status = (
        "fail"
        if summary.selected_guide_count == 0
        else "warning"
        if summary.partial_target_count or summary.failed_target_count
        else "pass"
    )
    contexts = [
        guide.regulatory_context
        for gene in result.genes
        for guide in gene.guides
        if guide.decision == "selected" and guide.targeting_context.kind == "tss"
    ]
    context_checks: tuple[QcCheck, ...] = ()
    if contexts:
        unavailable = any(item is None or item.status == "unavailable" for item in contexts)
        overlap = any(item is not None and item.overlapping_tss for item in contexts)
        context_checks = (
            QcCheck(
                category="target",
                status="warning" if unavailable or overlap else "pass",
                code="REGULATORY_CONTEXT_UNAVAILABLE"
                if unavailable
                else "REGULATORY_WINDOW_OVERLAP"
                if overlap
                else "REGULATORY_CONTEXT_ASSESSED",
                title="Selected guides were checked against other genes' annotated TSS windows"
                if not unavailable
                else "Neighboring TSS annotation could not be evaluated for every selected guide",
            ),
        )
    missing_evidence = any(
        not (
            gene.target_evidence.selected_peaks
            if isinstance(gene.target_evidence, TssEvidenceResult)
            else gene.target_evidence.selected_transcripts
        )
        for gene in result.genes
    )
    selected = [guide for gene in result.genes for guide in gene.guides if guide.decision == "selected"]
    unique = len({guide.sequence for guide in selected}) == len(selected)
    score_gates = all(
        guide.qc_passed is True
        and guide.specificity is not None
        and guide.specificity.cfd_specificity_score >= MINIMUM_CFD_SCORE
        and guide.specificity.mit_specificity_score is not None
        and guide.specificity.mit_specificity_score >= MINIMUM_MIT_SCORE
        for guide in selected
    )
    exact_gates = all(guide.specificity is not None and guide.specificity.exact_site_count == 1 for guide in selected)
    spacing = True
    bin_cap = True
    has_bins = False
    for gene in result.genes:
        chosen = [guide for guide in gene.guides if guide.decision == "selected"]
        spacing &= all(
            a.contig != b.contig or abs(a.cut_position_0based - b.cut_position_0based) >= MINIMUM_CUT_SPACING_BP
            for index, a in enumerate(chosen)
            for b in chosen[index + 1 :]
        )
        counts = Counter(
            guide.position_bin_id
            for guide in gene.guides
            if guide.shortlist_rank is not None and guide.position_bin_id is not None
        )
        bin_cap &= all(count <= CANDIDATES_PER_POSITION_BIN for count in counts.values())
        has_bins |= bool(counts)
    invariants = (
        ("off_target", "SPECIFICITY_THRESHOLDS_PASSED", score_gates, "Selected guides meet CFD and MIT >=50"),
        ("off_target", "EXACT_LOCUS_UNIQUE", exact_gates, "Selected guides have one exact genomic match"),
        ("library", "CUT_SPACING_PASSED", spacing, "Selected cut sites are at least 20 bp apart within each gene"),
        ("library", "LIBRARY_SPACERS_UNIQUE", unique, "Final library spacers are globally unique"),
    )
    return QcDocument(
        task_id=task_id,
        overall_status=summary.qc_status if score_gates and exact_gates and spacing and unique and bin_cap else "fail",
        checks=(
            QcCheck(
                category="input",
                status="pass",
                code="SPECIFICATION_VALID",
                title="The versioned specification passed validation",
            ),
            QcCheck(
                category="target",
                status="fail" if missing_evidence else "pass",
                code="TARGET_EVIDENCE_EVALUATED",
                title="Target evidence and annotation sources were evaluated for every gene",
            ),
            QcCheck(
                category="guide",
                status="pass" if summary.candidate_count else "not_run",
                code="GUIDE_FILTERS_APPLIED",
                title="Sequence and position filters were applied before specificity assessment",
            ),
            QcCheck(
                category="off_target",
                status="pass" if result.off_target.status == "completed" else "not_run",
                code="CRISPRITZ_CFD_MIT_COMPLETE"
                if result.off_target.status == "completed"
                else "CRISPRITZ_CFD_NOT_RUN",
                title="Every Stage A pool sequence completed CRISPRitz, CFD and MIT scoring"
                if result.off_target.status == "completed"
                else "No eligible sequence entered off-target assessment",
            ),
            *context_checks,
            *(
                QcCheck(
                    category=category,
                    status=("pass" if passed else "fail") if selected else "not_run",
                    code=code,
                    title=title,
                )
                for category, code, passed, title in invariants
            ),
            QcCheck(
                category="guide",
                status=("pass" if bin_cap else "fail") if has_bins else "not_run",
                code="POSITION_BIN_CAP_PASSED",
                title="Stage A position bins contain no more than two admitted candidates",
            ),
            QcCheck(
                category="library",
                status=library_status,
                code="FINAL_SELECTION_COMPLETE",
                title="Final selection was performed after specificity assessment",
            ),
            QcCheck(
                category="reproducibility",
                status="pass",
                code="VERSIONS_PINNED",
                title="Algorithm and reference releases are pinned in the result",
            ),
        ),
        limitations=result.limitations,
    )


def _write_outputs(
    output_directory: Path,
    specification: DesignSpecification,
    result: DesignResultDocument,
    qc: QcDocument,
    evaluations: tuple[CandidateEvaluation, ...],
    reporter: ProgressReporter,
) -> tuple[Path, ...]:
    specification_path = output_directory / "specification.json"
    result_path = output_directory / "result.json"
    qc_path = output_directory / "qc_report.json"
    selected_path = output_directory / "selected_library.csv"
    candidates_path = output_directory / "all_candidates.csv"
    specification_path.write_text(
        specification.model_dump_json(indent=2) + "\n",
        encoding="utf-8",
    )
    result_path.write_text(result.model_dump_json(indent=2) + "\n", encoding="utf-8")
    qc_path.write_text(qc.model_dump_json(indent=2) + "\n", encoding="utf-8")

    fields = [
        "guide_id",
        "gene_id",
        "gene_symbol",
        "sequence",
        "pam",
        "strand",
        "contig",
        "protospacer_start_0based",
        "target_kind",
        "tss_source",
        "tss_annotation_release",
        "tss_context_specific",
        "tss_transcript_id",
        "tss_refseq_transcript_id",
        "tss_mapping_method",
        "tss_fallback_reason",
        "tss_median_tpm",
        "tss_evidence_score",
        "relative_to_tss_bp",
        "transcript_ids",
        "transcript_coverage_fraction",
        "relative_cds_position",
        "cds_region",
        "last_exon_fraction",
        "local_rank_score",
        "cfd_specificity_score",
        "mit_specificity_score",
        "mit_risk_sum",
        "maximum_off_target_mit",
        "candidate_pool_rank",
        "position_bin_id",
        "position_bin_start_bp",
        "position_bin_end_bp",
        "position_bin_rank",
        "position_selection_round",
        "pool_exclusion_reason",
        "qc_passed",
        "stage_b_bin_id",
        "final_selection_phase",
        "exact_site_count",
        "maximum_off_target_cfd",
        "cfd_risk_sum",
        "regulatory_context_status",
        "overlapping_tss_json",
        "final_rank_score",
        "decision",
        "selection_rank",
        "backup_rank",
        "reason_codes",
    ]
    evidence = {
        (gene.gene_id, site.peak_id): (site, gene.target_evidence.fallback_reason)
        for gene in result.genes
        if isinstance(gene.target_evidence, TssEvidenceResult)
        for site in gene.target_evidence.selected_peaks
    }
    contexts = {(gene.gene_id, guide.id): guide.regulatory_context for gene in result.genes for guide in gene.guides}
    with candidates_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for evaluation in evaluations:
            writer.writerow(
                _evaluation_row(
                    evaluation, evidence, contexts.get((evaluation.candidate.gene_id, evaluation.candidate.id))
                )
            )
    with selected_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for evaluation in evaluations:
            if evaluation.decision == "selected":
                writer.writerow(
                    _evaluation_row(
                        evaluation, evidence, contexts.get((evaluation.candidate.gene_id, evaluation.candidate.id))
                    )
                )
    from app.design.result_index import write_result_csv, write_result_index

    reporter.report("artifacts", 0.96, phase="indexing")
    index_path = output_directory / "result_index.sqlite3"
    summary_path = output_directory / "gene_summary.csv"
    details_path = output_directory / "guide_details.csv"
    write_result_index(index_path, specification, result)
    write_result_csv(index_path, summary_path, kind="genes")
    write_result_csv(index_path, details_path, kind="guides")
    return (
        specification_path,
        result_path,
        qc_path,
        selected_path,
        candidates_path,
        index_path,
        summary_path,
        details_path,
    )


def _evaluation_row(
    evaluation: CandidateEvaluation,
    evidence: dict[tuple[str, str], tuple[TssPeakResult, str | None]] | None = None,
    regulatory_context: RegulatoryContextResult | None = None,
) -> dict[str, object]:
    candidate = evaluation.candidate
    context = candidate.targeting_context
    regulatory = context if isinstance(context, RegulatoryGuideContext) else None
    knockout = context if isinstance(context, KnockoutGuideContext) else None
    item = (evidence or {}).get((candidate.gene_id, regulatory.tss_peak_id)) if regulatory else None
    site, fallback_reason = item if item else (None, None)
    return {
        "guide_id": candidate.id,
        "gene_id": candidate.gene_id,
        "gene_symbol": candidate.gene_symbol,
        "sequence": candidate.sequence,
        "pam": candidate.pam,
        "strand": candidate.strand,
        "contig": candidate.contig,
        "protospacer_start_0based": candidate.protospacer_start_0based,
        "target_kind": context.kind,
        "tss_source": site.source if site else "",
        "tss_annotation_release": site.annotation_release if site else "",
        "tss_context_specific": site.context_specific if site else "",
        "tss_transcript_id": site.transcript_id if site else "",
        "tss_refseq_transcript_id": site.refseq_transcript_id if site else "",
        "tss_mapping_method": site.mapping_method if site else "",
        "tss_fallback_reason": fallback_reason or "",
        "tss_median_tpm": site.median_tpm if site else "",
        "tss_evidence_score": regulatory.evidence_score if regulatory else "",
        "relative_to_tss_bp": regulatory.relative_to_tss_bp if regulatory else "",
        "transcript_ids": ";".join(knockout.transcript_ids) if knockout else "",
        "transcript_coverage_fraction": (knockout.transcript_coverage_fraction if knockout else ""),
        "relative_cds_position": knockout.relative_cds_position if knockout else "",
        "cds_region": knockout.cds_region if knockout else "",
        "last_exon_fraction": knockout.last_exon_fraction if knockout else "",
        "local_rank_score": candidate.local_rank_score,
        "cfd_specificity_score": (evaluation.specificity.cfd_specificity_score if evaluation.specificity else ""),
        "mit_specificity_score": evaluation.specificity.mit_specificity_score if evaluation.specificity else "",
        "mit_risk_sum": evaluation.specificity.mit_risk_sum if evaluation.specificity else "",
        "maximum_off_target_mit": evaluation.specificity.maximum_off_target_mit if evaluation.specificity else "",
        "candidate_pool_rank": candidate.shortlist_rank or "",
        "position_bin_id": candidate.position_bin_id or "",
        "position_bin_start_bp": candidate.position_bin_start_bp if candidate.position_bin_start_bp is not None else "",
        "position_bin_end_bp": candidate.position_bin_end_bp if candidate.position_bin_end_bp is not None else "",
        "position_bin_rank": candidate.position_bin_rank or "",
        "position_selection_round": candidate.position_selection_round or "",
        "pool_exclusion_reason": candidate.pool_exclusion_reason or "",
        "qc_passed": evaluation.qc_passed if evaluation.qc_passed is not None else "",
        "stage_b_bin_id": evaluation.stage_b_bin_id or "",
        "final_selection_phase": evaluation.final_selection_phase or "",
        "exact_site_count": evaluation.specificity.exact_site_count if evaluation.specificity else "",
        "maximum_off_target_cfd": evaluation.specificity.maximum_off_target_cfd if evaluation.specificity else "",
        "cfd_risk_sum": evaluation.specificity.cfd_risk_sum if evaluation.specificity else "",
        "regulatory_context_status": regulatory_context.status
        if regulatory_context
        else "not_assessed"
        if regulatory
        else "not_applicable",
        "overlapping_tss_json": json.dumps(
            [site.model_dump(mode="json") for site in regulatory_context.overlapping_tss],
            ensure_ascii=False,
        )
        if regulatory_context and regulatory_context.status == "assessed"
        else "",
        "final_rank_score": evaluation.final_rank_score if evaluation.final_rank_score is not None else "",
        "decision": evaluation.decision,
        "selection_rank": evaluation.selection_rank or "",
        "backup_rank": evaluation.backup_rank or "",
        "reason_codes": ";".join(evaluation.reason_codes),
    }
