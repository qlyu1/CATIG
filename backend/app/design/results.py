from __future__ import annotations

import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.design.fantom_identity import FantomIdentityConflict
from app.design.models import SkippedTarget


class ResultModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TssPeakResult(ResultModel):
    peak_id: str
    source: str
    annotation_release: str
    context_specific: bool
    transcript_id: str | None = None
    refseq_transcript_id: str | None = None
    mapping_method: str | None = None
    build: str
    contig: str
    position_0based: int
    strand: Literal["+", "-"]
    median_tpm: float | None
    detection_fraction: float | None
    promoter_usage_fraction: float | None
    selected: bool


class TssEvidenceResult(ResultModel):
    kind: Literal["tss"] = "tss"
    context_id: str
    context_name: str
    evaluated_peak_count: int = Field(ge=0)
    selected_peaks: tuple[TssPeakResult, ...]
    fallback_reason: str | None = None
    selection_attempts: tuple[tuple[str, str], ...] = ()
    identity_conflicts: tuple[FantomIdentityConflict, ...] = ()


class CodingTranscriptResult(ResultModel):
    transcript_id: str
    transcript_type: Literal["protein_coding"] = "protein_coding"
    contig: str
    strand: Literal["+", "-"]
    cds_length: int = Field(gt=0)
    cds_segment_count: int = Field(gt=0)


class CdsEvidenceResult(ResultModel):
    kind: Literal["cds"] = "cds"
    transcript_policy: Literal["canonical_preferred", "all_coding_transcripts"]
    selection_method: Literal["all_coding_transcripts", "longest_cds_fallback"]
    annotated_transcript_count: int = Field(ge=0)
    coding_transcript_count: int = Field(ge=0)
    selected_transcripts: tuple[CodingTranscriptResult, ...]


TargetEvidenceResult = Annotated[
    TssEvidenceResult | CdsEvidenceResult,
    Field(discriminator="kind"),
]


class TssGuideContextResult(ResultModel):
    kind: Literal["tss"] = "tss"
    tss_peak_id: str
    tss_position_0based: int
    tss_strand: Literal["+", "-"]
    relative_to_tss_bp: int
    window_class: Literal["ideal", "standard", "rescue"]
    position_score: float = Field(ge=0, le=1)
    evidence_score: float | None = Field(ge=0, le=1)


class CdsGuideContextResult(ResultModel):
    kind: Literal["cds"] = "cds"
    transcript_ids: tuple[str, ...]
    transcript_coverage_fraction: float = Field(ge=0, le=1)
    relative_cds_position: float = Field(ge=0, le=1)
    cds_region: Literal["early", "middle", "late"]
    last_exon_fraction: float = Field(ge=0, le=1)
    position_score: float = Field(ge=0, le=1)


GuideTargetingContextResult = Annotated[
    TssGuideContextResult | CdsGuideContextResult,
    Field(discriminator="kind"),
]


class OffTargetSiteResult(ResultModel):
    contig: str
    position_0based: int
    direction: str
    target_sequence: str
    mismatches: int = Field(ge=0)
    cfd_site_score: float = Field(ge=0)
    mit_site_score: float | None = Field(default=None, ge=0, le=100)


class GuideSpecificityResult(ResultModel):
    site_count: int = Field(ge=0)
    exact_site_count: int = Field(ge=0)
    exact_additional_loci: int = Field(ge=0)
    mismatch_site_counts: tuple[int, ...]
    cfd_risk_sum: float = Field(ge=0)
    cfd_specificity_score: float = Field(ge=0, le=100)
    mit_specificity_score: float | None = Field(default=None, ge=0, le=100)
    mit_risk_sum: float | None = Field(default=None, ge=0)
    maximum_off_target_mit: float | None = Field(default=None, ge=0, le=100)
    maximum_off_target_cfd: float = Field(ge=0)
    top_off_targets: tuple[OffTargetSiteResult, ...]
    passed: bool


class NeighboringTssResult(ResultModel):
    gene_id: str
    gene_symbol: str
    transcript_ids: tuple[str, ...]
    contig: str
    position_0based: int = Field(ge=0)
    strand: Literal["+", "-"]
    annotation_release: str
    relative_to_tss_bp: int


class RegulatoryContextResult(ResultModel):
    status: Literal["assessed", "unavailable"]
    source: Literal["frozen_gencode_transcripts"] = "frozen_gencode_transcripts"
    standard_window_bp: tuple[int, int]
    overlapping_tss: tuple[NeighboringTssResult, ...]


class GuideResult(ResultModel):
    id: str
    sequence: str
    pam: str
    strand: Literal["+", "-"]
    contig: str
    protospacer_start_0based: int
    protospacer_end_0based: int
    cut_position_0based: int
    targeting_context: GuideTargetingContextResult
    gc_fraction: float = Field(ge=0, le=1)
    sequence_activity_score: float = Field(ge=0, le=1)
    local_rank_score: float = Field(ge=0, le=1)
    local_rank: int = Field(ge=1)
    shortlist_rank: int | None = Field(default=None, ge=1)
    hard_filter_pass: bool
    specificity: GuideSpecificityResult | None
    final_rank_score: float | None = Field(default=None, ge=0, le=1)
    decision: Literal["selected", "backup", "eligible", "rejected", "not_assessed"]
    selection_rank: int | None = Field(default=None, ge=1)
    backup_rank: int | None = Field(default=None, ge=1)
    reason_codes: tuple[str, ...]
    regulatory_context: RegulatoryContextResult | None = None
    position_bin_id: str | None = None
    position_bin_start_bp: int | None = None
    position_bin_end_bp: int | None = None
    position_bin_rank: int | None = None
    position_selection_round: int | None = None
    pool_exclusion_reason: str | None = None
    qc_passed: bool | None = None
    stage_b_bin_id: str | None = None
    final_selection_phase: Literal["DIVERSE_BIN", "BIN_BACKFILL", "CDS_STANDARD"] | None = None


class SelectionAuditResult(ResultModel):
    selection_strategy: str
    candidate_pool_count: int = Field(ge=0)
    qc_passing_candidate_count: int = Field(ge=0)
    qc_passing_bin_count: int = Field(ge=0)
    selected_unique_bin_count: int = Field(ge=0)
    selected_bin_ids: tuple[str, ...]
    bin_coverage_fraction: float | None = Field(ge=0, le=1)
    bin_rank_2_used_count: int = Field(ge=0)
    diverse_bin_count: int = Field(ge=0)
    bin_backfill_count: int = Field(ge=0)
    cds_selected_count: int = Field(ge=0)
    unfilled_quota: int = Field(ge=0)
    exclusion_counts: tuple[tuple[str, int], ...]


class GeneDesignResult(ResultModel):
    gene_id: str
    gene_symbol: str
    status: Literal["designed", "partial", "failed"]
    failure_code: str | None
    candidate_count: int = Field(ge=0)
    eligible_candidate_count: int = Field(ge=0)
    shortlist_count: int = Field(ge=0)
    selected_guide_count: int = Field(ge=0)
    target_evidence: TargetEvidenceResult
    guides: tuple[GuideResult, ...]
    selection_audit: SelectionAuditResult | None = None
    position_windows: dict[str, tuple[int, int]] = Field(default_factory=dict)


class DesignResultSummary(ResultModel):
    target_count: int = Field(ge=1)
    designed_target_count: int = Field(ge=0)
    partial_target_count: int = Field(ge=0)
    failed_target_count: int = Field(ge=0)
    candidate_count: int = Field(ge=0)
    shortlist_count: int = Field(ge=0)
    selected_guide_count: int = Field(ge=0)
    coverage_fraction: float = Field(ge=0, le=1)
    qc_status: Literal["pass_with_limitations", "review", "fail"]


class OffTargetRunResult(ResultModel):
    status: Literal["completed", "not_run"]
    engine: Literal["CRISPRitz"] = "CRISPRitz"
    engine_version: Literal["2.6.6"] = "2.6.6"
    score_model: Literal["CFD", "CFD + MIT"] = "CFD"
    maximum_mismatches: int = Field(ge=0)
    searched_guide_count: int = Field(ge=0)
    bulges_included: Literal[False] = False
    population_variants_included: Literal[False] = False


class DesignResultDocument(ResultModel):
    schema_version: Literal["1.3", "1.4"] = "1.4"
    task_id: str
    scientific_status: Literal["complete", "partial", "failed"]
    algorithm_profile_id: str
    algorithm_profile_version: str
    tss_selection_policy: str | None = None
    # Resolved component identifiers make the selected mode auditable without
    # exposing implementation imports or requiring a second profile lookup.
    components: dict[str, str] = Field(default_factory=dict)
    selection_rules: dict[str, int | float | str] = Field(default_factory=dict)
    reference_release_id: str
    summary: DesignResultSummary
    off_target: OffTargetRunResult
    limitations: tuple[str, ...]
    genes: tuple[GeneDesignResult, ...]
    skipped_targets: tuple[SkippedTarget, ...] = ()


class QcCheck(ResultModel):
    category: Literal["input", "target", "guide", "off_target", "library", "reproducibility"]
    status: Literal["pass", "warning", "fail", "not_run"]
    code: str
    title: str


class ResultOverview(ResultModel):
    task_id: str
    summary: DesignResultSummary
    checked_target_count: int
    skipped_target_count: int
    guides_per_gene: int
    mode: str
    assembly: str
    algorithm_profile_id: str
    algorithm_profile_version: str
    reference_release_id: str
    off_target: OffTargetRunResult


class GeneResultRow(ResultModel):
    gene_id: str
    gene_symbol: str
    input_id: str
    status: Literal["designed", "partial", "failed", "skipped"]
    selected_guide_count: int
    guide_id: str | None = None
    spacer_20nt: str | None = None
    pam: str | None = None
    cfd_specificity_score: float | None = None
    mit_specificity_score: float | None = None
    source: str | None = None
    reason: str | None = None
    fallback_reason: str | None = None


class GeneResultPage(ResultModel):
    items: list[GeneResultRow]
    total: int
    page: int
    page_size: int


class QcDocument(ResultModel):
    schema_version: Literal["1.1"] = "1.1"
    task_id: str
    overall_status: Literal["pass_with_limitations", "review", "fail"]
    checks: tuple[QcCheck, ...]
    limitations: tuple[str, ...]


def load_design_result_json(value: str) -> DesignResultDocument:
    payload = json.loads(value)
    if not isinstance(payload, dict):
        raise ValueError("result document must be a JSON object")
    return DesignResultDocument.model_validate(payload)
