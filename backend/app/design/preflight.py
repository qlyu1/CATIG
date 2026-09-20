from __future__ import annotations

import sqlite3
from contextlib import ExitStack
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from app.design.bed import validate_bed_coordinates
from app.design.catalog_db import catalog_connection
from app.design.fantom import FantomCatalog
from app.design.fantom_identity import FantomIdentityConflict
from app.design.gene_catalog import MITOCHONDRIAL_TARGET_UNSUPPORTED, GeneCatalog
from app.design.models import (
    DesignInput,
    KnockoutStrategy,
    RegulatoryStrategy,
    SkippedTarget,
    Species,
    TranscriptPolicy,
)
from app.design.transcript_catalog import TranscriptCatalog
from app.design.tss import resolve_tss, tss_failure_code

FindingSeverity = Literal["blocker", "warning", "info"]
TargetReadiness = Literal["ready", "blocked"]
EvidenceKind = Literal["tss", "cds"]


@dataclass(frozen=True)
class PreflightFindingData:
    severity: FindingSeverity
    code: str
    title: str
    count: int = 1


@dataclass(frozen=True)
class TargetPreflightData:
    gene_id: str
    gene_symbol: str
    readiness: TargetReadiness
    evidence_kind: EvidenceKind
    evidence_count: int
    selected_count: int
    source: str | None = None
    context_specific: bool | None = None
    fallback_reason: str | None = None
    issue_code: str | None = None
    identity_conflicts: tuple[FantomIdentityConflict, ...] = ()


@dataclass(frozen=True)
class PreflightAnalysis:
    findings: tuple[PreflightFindingData, ...]
    targets: tuple[TargetPreflightData, ...]
    required_warning_codes: tuple[str, ...]
    skipped_targets: tuple[SkippedTarget, ...] = ()

    @property
    def blocker_count(self) -> int:
        return sum(finding.count for finding in self.findings if finding.severity == "blocker")


# Only established gene-local failures can be excluded. Resource, input and
# unexpected failures remain task-level blockers even when other genes are ready.
SKIPPABLE_TARGET_ISSUES = frozenset({
    "NO_FANTOM_PEAK", "NO_ACTIVE_TSS", "FANTOM_IDENTITY_AMBIGUOUS",
    "FANTOM_TSS_MAPPING_INVALID", "NO_USABLE_TSS_ANNOTATION", "NO_CODING_CDS",
    MITOCHONDRIAL_TARGET_UNSUPPORTED,
})


@dataclass(frozen=True)
class PreflightResourcePaths:
    gene_catalog: Path
    fantom_catalog: Path | None
    human_expression_matrix: Path | None
    mouse_expression_matrix: Path | None
    human_fasta_index: Path | None = None
    mouse_fasta_index: Path | None = None


def analyze_preflight(
    design_input: DesignInput,
    resources: PreflightResourcePaths,
) -> PreflightAnalysis:
    # Connections and metadata live for one check, never across requests or threads.
    with ExitStack() as stack:
        genes = stack.enter_context(catalog_connection(resources.gene_catalog))
        fantom = (
            stack.enter_context(catalog_connection(resources.fantom_catalog))
            if isinstance(design_input.strategy, RegulatoryStrategy) and resources.fantom_catalog is not None
            else None
        )
        return _analyze_preflight(design_input, resources, genes, fantom)


def _analyze_preflight(
    design_input: DesignInput,
    resources: PreflightResourcePaths,
    genes: sqlite3.Connection,
    fantom: sqlite3.Connection | None,
) -> PreflightAnalysis:
    excluded_ids = GeneCatalog(resources.gene_catalog, connection=genes).mitochondrial_gene_ids(design_input.organism)
    excluded = {
        target.gene_id: TargetPreflightData(
            target.gene_id, target.gene_symbol, "blocked",
            "tss" if isinstance(design_input.strategy, RegulatoryStrategy) else "cds",
            0, 0, issue_code=MITOCHONDRIAL_TARGET_UNSUPPORTED,
        )
        for target in design_input.targets if target.gene_id in excluded_ids
    }
    supported = design_input.model_copy(update={
        "targets": [target for target in design_input.targets if target.gene_id not in excluded],
    })
    targets, target_findings = (
        _analyze_supported_targets(supported, resources, genes, fantom) if supported.targets else ((), ())
    )
    by_id = {**excluded, **{target.gene_id: target for target in targets}}
    targets = tuple(by_id[target.gene_id] for target in design_input.targets)

    return _summarize_preflight(design_input, targets, target_findings)


def _analyze_supported_targets(
    design_input: DesignInput,
    resources: PreflightResourcePaths,
    genes: sqlite3.Connection,
    fantom: sqlite3.Connection | None,
) -> tuple[tuple[TargetPreflightData, ...], tuple[PreflightFindingData, ...]]:
    if isinstance(design_input.strategy, RegulatoryStrategy):
        if design_input.strategy.custom_tss_bed:
            index = (
                resources.human_fasta_index
                if design_input.organism.species is Species.HUMAN
                else resources.mouse_fasta_index
            )
            code = "CUSTOM_TSS_INVALID"
            try:
                if index is None:
                    raise OSError("FASTA index is unavailable")
                with index.open() as stream:
                    lengths = {row[0]: int(row[1]) for line in stream if (row := line.split())}
                validate_bed_coordinates(design_input.strategy.custom_tss_bed, lengths)
            except (OSError, ValueError) as error:
                if isinstance(error, OSError):
                    code = "CUSTOM_TSS_REFERENCE_UNAVAILABLE"
                return (
                    tuple(
                        TargetPreflightData(t.gene_id, t.gene_symbol, "blocked", "tss", 0, 0, issue_code=code)
                        for t in design_input.targets
                    ),
                    (
                        PreflightFindingData("blocker", code, "Custom TSS BED must match the selected assembly"),
                    ),
                )
        return _analyze_regulatory(design_input, resources, genes, fantom)
    return _analyze_knockout(design_input, resources, genes)


def _summarize_preflight(
    design_input: DesignInput,
    targets: tuple[TargetPreflightData, ...],
    target_findings: tuple[PreflightFindingData, ...],
) -> PreflightAnalysis:
    scope: tuple[PreflightFindingData, ...] = (
        PreflightFindingData(
            severity="info",
            code="CFD_ASSESSMENT_SCOPE",
            title="CFD/MIT >=50 and one exact match are QC gates, not biological safety guarantees",
        ),
        PreflightFindingData(
            severity="info",
            code="CANDIDATE_OUTPUT_SCOPE",
            title="This task exports candidate spacers; vector-specific synthesis is a separate step",
        ),
        PreflightFindingData(
            severity="info",
            code="ACTIVITY_MODEL_REQUIRES_VALIDATION",
            title="Activity ranking is predictive and requires experimental validation",
        ),
        PreflightFindingData(
            severity="info",
            code="OFF_TARGET_SCOPE_LIMITED",
            title="The current off-target scope excludes bulges and population variants",
        ),
    )
    warnings: tuple[PreflightFindingData, ...] = ()
    if (
        isinstance(design_input.strategy, KnockoutStrategy)
        and design_input.strategy.transcript_policy is TranscriptPolicy.CANONICAL_PREFERRED
    ):
        warnings = (
            *warnings,
            PreflightFindingData(
                severity="warning",
                code="CANONICAL_TRANSCRIPT_FALLBACK",
                title=("CRISPR-KO canonical-preferred selection uses the longest protein-coding CDS"),
            ),
        )
    ready_count = sum(target.readiness == "ready" for target in targets)
    skipped_targets = tuple(
        SkippedTarget(gene_id=target.gene_id, gene_symbol=target.gene_symbol, issue_code=target.issue_code)
        for target in targets if target.readiness == "blocked"
        and target.issue_code is not None and target.issue_code in SKIPPABLE_TARGET_ISSUES
    )
    target_findings = tuple(finding for finding in target_findings if finding.code not in SKIPPABLE_TARGET_ISSUES)
    if skipped_targets:
        warnings += (PreflightFindingData(
            severity="warning", code="TARGETS_SKIPPED",
            title="Unsupported genes or genes without usable target evidence will be excluded",
            count=len(skipped_targets),
        ),)
    if ready_count == 0 and not any(finding.severity == "blocker" for finding in target_findings):
        target_findings += (PreflightFindingData(
            severity="blocker", code="NO_READY_TARGETS", title="No executable genes remain after preflight",
        ),)
    summary = PreflightFindingData(
        severity="info",
        code="TARGET_EVIDENCE_SUMMARY",
        title=f"Target evidence is ready for {ready_count} of {len(targets)} genes",
    )
    grouped: dict[tuple[FindingSeverity, str], PreflightFindingData] = {}
    for finding in target_findings:
        key = (finding.severity, finding.code)
        previous = grouped.get(key)
        grouped[key] = replace(previous, count=previous.count + finding.count) if previous else finding
    findings = (*(
        replace(finding, title=f"{finding.count} targets require review ({finding.code})")
        if finding.count > 1 else finding for finding in grouped.values()
    ), *warnings, *scope, summary)
    return PreflightAnalysis(
        findings=findings,
        targets=targets,
        skipped_targets=skipped_targets,
        required_warning_codes=tuple(
            dict.fromkeys(finding.code for finding in findings if finding.severity == "warning")
        ),
    )


def _analyze_regulatory(
    design_input: DesignInput,
    resources: PreflightResourcePaths,
    genes: sqlite3.Connection,
    fantom: sqlite3.Connection | None,
) -> tuple[tuple[TargetPreflightData, ...], tuple[PreflightFindingData, ...]]:
    strategy = design_input.strategy
    if not isinstance(strategy, RegulatoryStrategy):
        raise TypeError("regulatory preflight requires a regulatory strategy")
    species = design_input.organism.species
    matrix_path = resources.human_expression_matrix if species is Species.HUMAN else resources.mouse_expression_matrix
    if resources.fantom_catalog is None or matrix_path is None:
        raise FileNotFoundError("regulatory preflight resources are unavailable")
    catalog = FantomCatalog(
        resources.fantom_catalog,
        matrix_path,
        connection=fantom,
    )
    transcripts = TranscriptCatalog(resources.gene_catalog, connection=genes)
    targets: list[TargetPreflightData] = []
    findings: list[PreflightFindingData] = []
    for target in design_input.targets:
        try:
            selection = resolve_tss(
                target,
                design_input.organism,
                strategy,
                catalog,
                transcripts,
            )
        except LookupError:
            findings = [
                PreflightFindingData(
                    severity="blocker",
                    code="EXPRESSION_CONTEXT_NOT_FOUND",
                    title=f"The selected expression context is unavailable for {species.value}",
                )
            ]
            targets = [
                TargetPreflightData(
                    gene_id=item.gene_id,
                    gene_symbol=item.gene_symbol,
                    readiness="blocked",
                    evidence_kind="tss",
                    evidence_count=0,
                    selected_count=0,
                    issue_code="EXPRESSION_CONTEXT_NOT_FOUND",
                )
                for item in design_input.targets
            ]
            break

        readiness: TargetReadiness = "ready" if selection.status == "selected" else "blocked"
        targets.append(
            TargetPreflightData(
                gene_id=target.gene_id,
                gene_symbol=target.gene_symbol,
                readiness=readiness,
                evidence_kind="tss",
                evidence_count=selection.evidence_count,
                selected_count=len(selection.selected_sites),
                source=selection.selected_sites[0].source if selection.selected_sites else None,
                context_specific=selection.selected_sites[0].context_specific if selection.selected_sites else None,
                fallback_reason=selection.fallback_reason,
                issue_code=tss_failure_code(selection.status) if readiness == "blocked" else None,
                identity_conflicts=selection.identity_conflicts,
            )
        )
        if selection.status != "selected":
            code = tss_failure_code(selection.status)
            findings.append(
                PreflightFindingData(
                    severity="blocker",
                    code=code,
                    title=f"{target.gene_symbol} has no usable active TSS in the selected context",
                )
            )
        elif selection.fallback_reason:
            findings.append(
                PreflightFindingData(
                    severity="warning",
                    code="GENERIC_TSS_FALLBACK",
                    title=f"{target.gene_symbol} uses generic transcript annotation without tissue activity evidence",
                )
            )
    return tuple(targets), tuple(findings)


def _analyze_knockout(
    design_input: DesignInput,
    resources: PreflightResourcePaths,
    genes: sqlite3.Connection,
) -> tuple[tuple[TargetPreflightData, ...], tuple[PreflightFindingData, ...]]:
    strategy = design_input.strategy
    if not isinstance(strategy, KnockoutStrategy):
        raise TypeError("knockout preflight requires a knockout strategy")
    catalog = GeneCatalog(resources.gene_catalog, connection=genes)
    targets: list[TargetPreflightData] = []
    findings: list[PreflightFindingData] = []
    for target in design_input.targets:
        selection = catalog.select_knockout_transcripts(
            target,
            species=design_input.organism.species,
            policy=strategy.transcript_policy,
        )
        readiness: TargetReadiness = "ready" if selection.status == "selected" else "blocked"
        targets.append(
            TargetPreflightData(
                gene_id=target.gene_id,
                gene_symbol=target.gene_symbol,
                readiness=readiness,
                evidence_kind="cds",
                evidence_count=selection.coding_transcript_count,
                selected_count=len(selection.selected_transcripts),
                issue_code="NO_CODING_CDS" if readiness == "blocked" else None,
            )
        )
        if selection.status != "selected":
            findings.append(
                PreflightFindingData(
                    severity="blocker",
                    code="NO_CODING_CDS",
                    title=f"{target.gene_symbol} has no coding CDS in the pinned GENCODE release",
                )
            )
    return tuple(targets), tuple(findings)
