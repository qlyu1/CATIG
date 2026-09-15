"""One evidence-selection path shared by preflight and regulatory execution."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

from app.design.fantom import FantomCatalog, TssPeak
from app.design.fantom_identity import FantomIdentityConflict
from app.design.models import Organism, RegulatoryStrategy, ResolvedTarget, TssPolicy
from app.design.transcript_catalog import FantomIdentityAmbiguous, TranscriptCatalog, TranscriptCatalogUnavailable

TssSource = Literal["fantom5", "mane_select", "refseq_select", "gencode_canonical", "ensembl_canonical", "user_defined"]


@dataclass(frozen=True)
class TssSite:
    evidence_id: str
    source: str
    annotation_release: str
    assembly: str
    contig: str
    position_0based: int
    strand: str
    context_specific: bool
    median_tpm: float | None = None
    detection_fraction: float | None = None
    promoter_usage_fraction: float | None = None
    transcript_id: str | None = None
    refseq_transcript_id: str | None = None
    mapping_method: str | None = None

    @classmethod
    def from_fantom(cls, peak: TssPeak, *, custom: bool = False) -> TssSite:
        return cls(
            evidence_id=peak.peak_id,
            source="user_defined" if custom else "fantom5",
            annotation_release="user_input" if custom else "phase1and2-combined",
            assembly=peak.design_build,
            contig=peak.design_chrom,
            position_0based=peak.design_start_0based,
            strand=peak.design_strand,
            context_specific=not custom,
            median_tpm=None if custom else peak.median_tpm,
            detection_fraction=None if custom else peak.detection_fraction,
            promoter_usage_fraction=None if custom else peak.promoter_usage_fraction,
            mapping_method=peak.liftover_status,
        )


@dataclass(frozen=True)
class TssResolution:
    status: str
    context_id: str
    context_name: str
    evidence_count: int
    selected_sites: tuple[TssSite, ...]
    fallback_reason: str | None = None
    attempts: tuple[tuple[str, str], ...] = ()
    identity_conflicts: tuple[FantomIdentityConflict, ...] = ()


def resolve_tss(
    target: ResolvedTarget,
    organism: Organism,
    strategy: RegulatoryStrategy,
    fantom: FantomCatalog,
    transcripts: TranscriptCatalog | None,
) -> TssResolution:
    peak_ids = None
    identity_attempts: tuple[tuple[str, str], ...] = ()
    identity_conflicts: tuple[FantomIdentityConflict, ...] = ()
    identity_ambiguous = False
    if strategy.tss_policy is not TssPolicy.USER_DEFINED:
        try:
            if transcripts is None:
                raise TranscriptCatalogUnavailable("FANTOM gene identity catalog is unavailable")
            identity = transcripts.fantom_identity(target)
            peak_ids = identity.peak_ids
            if identity.ambiguous_count:
                identity_attempts += (("fantom_identity", f"ambiguous_peaks_excluded:{identity.ambiguous_count}"),)
            if identity.rejected_count:
                identity_attempts += (("fantom_identity", f"wrong_gene_peaks_excluded:{identity.rejected_count}"),)
        except FantomIdentityAmbiguous as error:
            identity_ambiguous = True
            identity_conflicts = error.conflicts
            # Validate the context/sample selection without evaluating ambiguous peaks.
            peak_ids = ()
        except TranscriptCatalogUnavailable:
            return TssResolution(
                status="identity_data_unavailable",
                context_id=strategy.context_id,
                context_name="",
                evidence_count=0,
                selected_sites=(),
            )
    selection = fantom.select_tss(
        organism.species,
        target.gene_symbol,
        strategy.context_id,
        policy=strategy.tss_policy,
        minimum_tpm=strategy.minimum_cage_activity
        if strategy.minimum_cage_activity is not None
        else strategy.minimum_tpm,
        minimum_detection_fraction=strategy.minimum_detection_fraction,
        data_source=strategy.data_source,
        matched_sample_ids=tuple(strategy.matched_sample_ids),
        include_alternative_tss=strategy.include_alternative_tss,
        custom_tss_bed=strategy.custom_tss_bed,
        peak_ids=peak_ids,
    )
    custom = strategy.tss_policy is TssPolicy.USER_DEFINED
    status = "identity_ambiguous" if identity_ambiguous else selection.status
    attempts = (*identity_attempts, ("user_defined" if custom else "fantom5", status))
    result = TssResolution(
        status=status,
        context_id=selection.context.context_id,
        context_name=selection.context.display_name,
        evidence_count=len(selection.peaks),
        selected_sites=tuple(TssSite.from_fantom(peak, custom=custom) for peak in selection.selected_peaks),
        attempts=attempts,
        identity_conflicts=identity_conflicts,
    )
    fallback_reason = {
        "no_annotated_peak": "FANTOM_ANNOTATION_MISSING",
        "no_active_tss": "FANTOM_ACTIVITY_INSUFFICIENT",
        "identity_ambiguous": "FANTOM_IDENTITY_AMBIGUOUS",
        "invalid_tss_mapping": "FANTOM_TSS_MAPPING_INVALID",
    }.get(status)
    # Generic TSS uses the resolved gene ID independently of discarded FANTOM
    # evidence. Resource/input errors and invalid expression data remain blockers.
    if custom or fallback_reason is None or not strategy.allow_tss_fallback:
        return result
    result = replace(result, fallback_reason=fallback_reason)
    try:
        if transcripts is None:
            raise TranscriptCatalogUnavailable("Transcript TSS catalog was not initialized")
        lookup = transcripts.select(organism, target)
    except TranscriptCatalogUnavailable:
        return replace(result, status="fallback_data_unavailable", evidence_count=0)
    record = lookup.record
    if record is None:
        return replace(
            result,
            status="no_usable_annotation",
            evidence_count=0,
            attempts=attempts + lookup.attempts,
        )
    site = TssSite(
        evidence_id=f"{record.source}:{record.transcript_id}",
        source=record.source,
        annotation_release=record.release,
        assembly=record.assembly,
        contig=record.contig,
        position_0based=record.position_0based,
        strand=record.strand,
        context_specific=False,
        transcript_id=record.transcript_id,
        refseq_transcript_id=record.refseq_transcript_id,
        mapping_method=record.mapping_method,
    )
    return replace(
        result,
        status="selected",
        evidence_count=1,
        selected_sites=(site,),
        attempts=attempts + lookup.attempts,
    )


def tss_failure_code(status: str) -> str:
    return {
        "no_annotated_peak": "NO_FANTOM_PEAK",
        "no_active_tss": "NO_ACTIVE_TSS",
        "invalid_tss_mapping": "FANTOM_TSS_MAPPING_INVALID",
        "invalid_expression_evidence": "FANTOM_EXPRESSION_EVIDENCE_INVALID",
        "fallback_data_unavailable": "TSS_FALLBACK_DATA_UNAVAILABLE",
        "no_usable_annotation": "NO_USABLE_TSS_ANNOTATION",
        "identity_ambiguous": "FANTOM_IDENTITY_AMBIGUOUS",
        "identity_data_unavailable": "FANTOM_IDENTITY_DATA_UNAVAILABLE",
    }.get(status, "TSS_SELECTION_FAILED")
