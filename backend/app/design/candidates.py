from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, replace
from typing import Literal

from app.design.activity import ActivityModel, activity_model_for
from app.design.fantom import TssPeak
from app.design.gene_catalog import CodingTranscript, KnockoutTargetSelection
from app.design.genome import IndexedFasta, reverse_complement
from app.design.models import CrisprMode, ResolvedTarget
from app.design.nuclease import SPCAS9_NGG, NucleaseProfile
from app.design.profile import (
    ACTIVITY_MODEL_CRISPRA,
    ACTIVITY_MODEL_CRISPRI,
    ACTIVITY_MODEL_KO,
    CANDIDATES_PER_GENE,
    CANDIDATES_PER_POSITION_BIN,
    POSITION_BIN_WIDTH_BP,
)
from app.design.tss import TssSite

GuideStrand = Literal["+", "-"]
WindowClass = Literal["ideal", "standard", "rescue"]
CdsRegion = Literal["early", "middle", "late"]
OffTargetStatus = Literal["pending", "not_shortlisted"]

FORBIDDEN_MOTIFS = ("GGTCTC", "GAGACC", "CGTCTC", "GAGACG")
MODE_WINDOWS: dict[CrisprMode, dict[str, tuple[int, int]]] = {
    CrisprMode.CRISPRI: {
        "standard": (-50, 300),
        "ideal": (50, 100),
        "rescue": (-100, 350),
    },
    CrisprMode.CRISPRA: {
        "standard": (-400, -50),
        "ideal": (-350, -100),
        "rescue": (-500, -50),
    },
}


@dataclass(frozen=True)
class GuideLocus:
    sequence: str
    pam: str
    strand: GuideStrand
    contig: str
    protospacer_start_0based: int
    protospacer_end_0based: int
    cut_position_0based: int


@dataclass(frozen=True)
class RegulatoryGuideContext:
    kind: Literal["tss"]
    tss_peak_id: str
    tss_position_0based: int
    tss_strand: GuideStrand
    relative_to_tss_bp: int
    window_class: WindowClass
    position_score: float
    evidence_score: float | None


@dataclass(frozen=True)
class KnockoutGuideContext:
    kind: Literal["cds"]
    transcript_ids: tuple[str, ...]
    transcript_coverage_fraction: float
    relative_cds_position: float
    cds_region: CdsRegion
    last_exon_fraction: float
    position_score: float


GuideTargetingContext = RegulatoryGuideContext | KnockoutGuideContext


@dataclass(frozen=True)
class GuideCandidate:
    id: str
    gene_id: str
    gene_symbol: str
    sequence: str
    pam: str
    strand: GuideStrand
    contig: str
    protospacer_start_0based: int
    protospacer_end_0based: int
    cut_position_0based: int
    targeting_context: GuideTargetingContext
    gc_fraction: float
    sequence_activity_score: float
    local_rank_score: float
    hard_filter_pass: bool
    reason_codes: tuple[str, ...]
    local_rank: int
    shortlist_rank: int | None
    off_target_status: OffTargetStatus
    position_bin_id: str | None = None
    position_bin_start_bp: int | None = None
    position_bin_end_bp: int | None = None
    position_bin_rank: int | None = None
    position_selection_round: int | None = None
    pool_exclusion_reason: str | None = None


@dataclass(frozen=True)
class RegulatoryCandidateSet:
    target: ResolvedTarget
    tss_peaks: tuple[TssSite, ...]
    candidates: tuple[GuideCandidate, ...]
    shortlist: tuple[GuideCandidate, ...]


@dataclass(frozen=True)
class KnockoutCandidateSet:
    target: ResolvedTarget
    selection: KnockoutTargetSelection
    candidates: tuple[GuideCandidate, ...]
    shortlist: tuple[GuideCandidate, ...]


GuideCandidateSet = RegulatoryCandidateSet | KnockoutCandidateSet


def enumerate_spcas9_ngg(
    genome: IndexedFasta,
    contig: str,
    start_0based: int,
    end_0based: int,
    nuclease_profile: NucleaseProfile = SPCAS9_NGG,
) -> tuple[GuideLocus, ...]:
    if nuclease_profile.pam != "NGG" or nuclease_profile.pam_length != 3:
        raise ValueError("the NGG enumerator only supports a three-base NGG PAM")
    fetch_start = max(0, start_0based)
    sequence = genome.fetch(contig, fetch_start, end_0based)
    loci: list[GuideLocus] = []
    for offset in range(max(0, len(sequence) - nuclease_profile.window_length + 1)):
        window = sequence[offset : offset + nuclease_profile.window_length]
        if len(window) != nuclease_profile.window_length or "N" in window:
            continue

        plus_pam = window[nuclease_profile.spacer_length : nuclease_profile.window_length]
        if plus_pam.endswith("GG"):
            loci.append(
                GuideLocus(
                    sequence=window[: nuclease_profile.spacer_length],
                    pam=plus_pam,
                    strand="+",
                    contig=contig,
                    protospacer_start_0based=fetch_start + offset,
                    protospacer_end_0based=fetch_start + offset + nuclease_profile.spacer_length,
                    cut_position_0based=fetch_start + offset + nuclease_profile.plus_cut_offset,
                )
            )

        minus_pam_dna = window[: nuclease_profile.pam_length]
        if minus_pam_dna.startswith("CC"):
            loci.append(
                GuideLocus(
                    sequence=reverse_complement(window[nuclease_profile.pam_length : nuclease_profile.window_length]),
                    pam=reverse_complement(minus_pam_dna),
                    strand="-",
                    contig=contig,
                    protospacer_start_0based=fetch_start + offset + nuclease_profile.pam_length,
                    protospacer_end_0based=fetch_start + offset + nuclease_profile.window_length,
                    cut_position_0based=fetch_start + offset + nuclease_profile.minus_cut_offset,
                )
            )
    return tuple(loci)


def build_regulatory_shortlist(
    genome: IndexedFasta,
    *,
    assembly: str,
    mode: CrisprMode,
    target: ResolvedTarget,
    tss_peak: TssPeak | TssSite,
    guides_per_gene: int,
    nuclease_profile: NucleaseProfile = SPCAS9_NGG,
    activity_model: ActivityModel | None = None,
) -> RegulatoryCandidateSet:
    if mode not in MODE_WINDOWS:
        raise ValueError("regulatory candidate generation requires CRISPRi or CRISPRa")
    windows = MODE_WINDOWS[mode]
    site = TssSite.from_fantom(tss_peak) if isinstance(tss_peak, TssPeak) else tss_peak
    anchor = site.position_0based
    target_sign = 1 if site.strand == "+" else -1
    rescue_start, rescue_end = windows["rescue"]
    genomic_bounds = (anchor + target_sign * rescue_start, anchor + target_sign * rescue_end)
    region_start = min(genomic_bounds) - 30
    region_end = max(genomic_bounds) + 31
    resolved_activity_model = activity_model or activity_model_for(
        ACTIVITY_MODEL_CRISPRI if mode is CrisprMode.CRISPRI else ACTIVITY_MODEL_CRISPRA
    )

    candidates: list[GuideCandidate] = []
    for locus in enumerate_spcas9_ngg(
        genome,
        site.contig,
        region_start,
        region_end,
        nuclease_profile,
    ):
        center = (locus.protospacer_start_0based + locus.protospacer_end_0based) // 2
        relative = (center - anchor) * target_sign
        if not rescue_start <= relative <= rescue_end:
            continue
        filter_pass, reason_codes, sequence_score = sequence_quality(locus.sequence)
        window_class = _window_class(relative, windows)
        position_score = _position_score(relative, windows["ideal"], windows["rescue"])
        tss_evidence_score = min(
            1.0,
            math.log1p(site.median_tpm or 0.0) / math.log(101),
        )
        local_score = resolved_activity_model.regulatory_score(
            position_score=position_score,
            sequence_score=sequence_score,
            evidence_score=tss_evidence_score,
        )
        candidates.append(
            GuideCandidate(
                id=_candidate_id(assembly, locus),
                gene_id=target.gene_id,
                gene_symbol=target.gene_symbol,
                sequence=locus.sequence,
                pam=locus.pam,
                strand=locus.strand,
                contig=locus.contig,
                protospacer_start_0based=locus.protospacer_start_0based,
                protospacer_end_0based=locus.protospacer_end_0based,
                cut_position_0based=locus.cut_position_0based,
                targeting_context=RegulatoryGuideContext(
                    kind="tss",
                    tss_peak_id=site.evidence_id,
                    tss_position_0based=anchor,
                    tss_strand="+" if site.strand == "+" else "-",
                    relative_to_tss_bp=relative,
                    window_class=window_class,
                    position_score=round(position_score, 6),
                    evidence_score=round(tss_evidence_score, 6) if site.median_tpm is not None else None,
                ),
                gc_fraction=round(gc_fraction(locus.sequence), 6),
                sequence_activity_score=round(sequence_score, 6),
                local_rank_score=round(local_score, 6),
                hard_filter_pass=filter_pass,
                reason_codes=reason_codes,
                local_rank=0,
                shortlist_rank=None,
                off_target_status="not_shortlisted",
            )
        )

    finalized, shortlist = _rank_and_shortlist(candidates, guides_per_gene=guides_per_gene, mode=mode)
    return RegulatoryCandidateSet(target, (site,), finalized, shortlist)


def merge_regulatory_candidate_sets(
    candidate_sets: tuple[RegulatoryCandidateSet, ...],
    *,
    guides_per_gene: int,
    mode: CrisprMode = CrisprMode.CRISPRI,
) -> RegulatoryCandidateSet:
    if not candidate_sets:
        raise ValueError("at least one regulatory candidate set is required")
    target = candidate_sets[0].target
    if any(candidate_set.target.gene_id != target.gene_id for candidate_set in candidate_sets):
        raise ValueError("candidate sets must belong to one resolved target")

    best_by_id: dict[str, GuideCandidate] = {}
    for candidate_set in candidate_sets:
        for candidate in candidate_set.candidates:
            existing = best_by_id.get(candidate.id)
            if existing is None or _pool_rank_key(candidate) < _pool_rank_key(existing):
                best_by_id[candidate.id] = candidate
    finalized, shortlist = _rank_and_shortlist(
        list(best_by_id.values()),
        guides_per_gene=guides_per_gene,
        mode=mode,
    )
    peaks = tuple(peak for candidate_set in candidate_sets for peak in candidate_set.tss_peaks)
    return RegulatoryCandidateSet(target, peaks, finalized, shortlist)


def build_knockout_shortlist(
    genome: IndexedFasta,
    *,
    assembly: str,
    target: ResolvedTarget,
    selection: KnockoutTargetSelection,
    guides_per_gene: int,
    avoid_last_exon: bool,
    nuclease_profile: NucleaseProfile = SPCAS9_NGG,
    activity_model: ActivityModel | None = None,
) -> KnockoutCandidateSet:
    selected_transcripts = selection.selected_transcripts
    if not selected_transcripts:
        return KnockoutCandidateSet(target, selection, (), ())

    interval_keys = sorted(
        {
            (segment.contig, segment.start_0based, segment.end_0based)
            for transcript in selected_transcripts
            for segment in transcript.segments
        }
    )
    locus_by_id: dict[str, GuideLocus] = {}
    for contig, start, end in interval_keys:
        for locus in enumerate_spcas9_ngg(genome, contig, start, end, nuclease_profile):
            if locus.protospacer_start_0based < start or locus.protospacer_end_0based > end:
                continue
            locus_by_id[_candidate_id(assembly, locus)] = locus

    resolved_activity_model = activity_model or activity_model_for(ACTIVITY_MODEL_KO)
    candidates = [
        _knockout_candidate(
            assembly=assembly,
            target=target,
            locus=locus,
            transcripts=selected_transcripts,
            avoid_last_exon=avoid_last_exon,
            activity_model=resolved_activity_model,
        )
        for locus in locus_by_id.values()
    ]
    finalized, shortlist = _rank_and_shortlist(candidates, guides_per_gene=guides_per_gene)
    return KnockoutCandidateSet(target, selection, finalized, shortlist)


def _knockout_candidate(
    *,
    assembly: str,
    target: ResolvedTarget,
    locus: GuideLocus,
    transcripts: tuple[CodingTranscript, ...],
    avoid_last_exon: bool,
    activity_model: ActivityModel,
) -> GuideCandidate:
    covered_transcripts: list[str] = []
    relative_positions: list[float] = []
    last_exon_flags: list[bool] = []
    for transcript in transcripts:
        for segment in transcript.segments:
            if (
                segment.contig != locus.contig
                or locus.protospacer_start_0based < segment.start_0based
                or locus.protospacer_end_0based > segment.end_0based
            ):
                continue
            cut_offset = (
                locus.cut_position_0based - segment.start_0based
                if transcript.strand == "+"
                else segment.end_0based - 1 - locus.cut_position_0based
            )
            covered_transcripts.append(transcript.transcript_id)
            relative_positions.append((segment.transcript_offset + cut_offset) / max(1, transcript.cds_length))
            last_exon_flags.append(segment.is_last_coding_exon)
            break
    if not covered_transcripts:
        raise ValueError("knockout candidate does not overlap a selected CDS")

    relative_position = _median(relative_positions)
    coverage = len(covered_transcripts) / len(transcripts)
    last_exon_fraction = sum(last_exon_flags) / len(last_exon_flags)
    region: CdsRegion = "early" if relative_position <= 0.35 else "middle" if relative_position <= 0.65 else "late"
    filter_pass, sequence_reasons, sequence_score = sequence_quality(locus.sequence)
    reasons = list(sequence_reasons)
    if last_exon_fraction > 0:
        reasons.append("LAST_EXON_ONLY" if last_exon_fraction == 1.0 else "LAST_EXON_PARTIAL")
    if avoid_last_exon and last_exon_fraction == 1.0:
        filter_pass = False
    position_score = max(0.0, 1.0 - relative_position)
    local_score = activity_model.knockout_score(
        sequence_score=sequence_score,
        coverage_fraction=coverage,
        position_score=position_score,
    )
    return GuideCandidate(
        id=_candidate_id(assembly, locus),
        gene_id=target.gene_id,
        gene_symbol=target.gene_symbol,
        sequence=locus.sequence,
        pam=locus.pam,
        strand=locus.strand,
        contig=locus.contig,
        protospacer_start_0based=locus.protospacer_start_0based,
        protospacer_end_0based=locus.protospacer_end_0based,
        cut_position_0based=locus.cut_position_0based,
        targeting_context=KnockoutGuideContext(
            kind="cds",
            transcript_ids=tuple(sorted(covered_transcripts)),
            transcript_coverage_fraction=round(coverage, 6),
            relative_cds_position=round(relative_position, 6),
            cds_region=region,
            last_exon_fraction=round(last_exon_fraction, 6),
            position_score=round(position_score, 6),
        ),
        gc_fraction=round(gc_fraction(locus.sequence), 6),
        sequence_activity_score=round(sequence_score, 6),
        local_rank_score=round(local_score, 6),
        hard_filter_pass=filter_pass,
        reason_codes=tuple(reasons),
        local_rank=0,
        shortlist_rank=None,
        off_target_status="not_shortlisted",
    )


def _rank_and_shortlist(
    candidates: list[GuideCandidate],
    *,
    guides_per_gene: int,
    mode: CrisprMode | None = None,
) -> tuple[tuple[GuideCandidate, ...], tuple[GuideCandidate, ...]]:
    # Stage A uses a fixed replacement pool, independent of the final quota.
    # Keep every enumerated locus for audit, including pool exclusions.
    ranked = tuple(
        replace(candidate, local_rank=rank)
        for rank, candidate in enumerate(sorted(candidates, key=_local_rank_key), start=1)
    )
    annotated: list[GuideCandidate] = []
    for candidate in ranked:
        context = candidate.targeting_context
        if isinstance(context, RegulatoryGuideContext):
            if mode not in MODE_WINDOWS:
                raise ValueError("TSS candidate pools require an explicit regulatory mode")
            anchor = MODE_WINDOWS[mode]["standard"][0]
            start = anchor + ((context.relative_to_tss_bp - anchor) // POSITION_BIN_WIDTH_BP) * POSITION_BIN_WIDTH_BP
            candidate = replace(
                candidate,
                position_bin_id=f"{context.tss_peak_id}:{start}:{start + POSITION_BIN_WIDTH_BP - 1}",
                position_bin_start_bp=start,
                position_bin_end_bp=start + POSITION_BIN_WIDTH_BP - 1,
            )
        # Rebuild pool membership after merging TSSs; no per-TSS cap can leak through.
        annotated.append(
            replace(candidate, position_bin_rank=None, position_selection_round=None, pool_exclusion_reason=None)
        )
    eligible = [candidate for candidate in annotated if candidate.hard_filter_pass]
    unique: dict[str, GuideCandidate] = {}
    for candidate in sorted(eligible, key=_pool_rank_key):
        unique.setdefault(candidate.sequence, candidate)
    unique_ids = {candidate.id for candidate in unique.values()}
    pool: list[GuideCandidate] = []
    bin_used: dict[str, int] = {}
    if mode in MODE_WINDOWS:
        for rescue in (False, True):
            bins: dict[str, list[GuideCandidate]] = {}
            for candidate in unique.values():
                context = candidate.targeting_context
                if isinstance(context, RegulatoryGuideContext) and (context.window_class == "rescue") == rescue:
                    assert candidate.position_bin_id is not None
                    bins.setdefault(candidate.position_bin_id, []).append(candidate)
            groups = sorted(bins.values(), key=lambda group: (_pool_rank_key(group[0]), group[0].position_bin_id))
            for round_number in range(1, CANDIDATES_PER_POSITION_BIN + 1):
                for group in groups:
                    if len(pool) >= CANDIDATES_PER_GENE:
                        break
                    if len(group) < round_number:
                        continue
                    candidate = group[round_number - 1]
                    assert candidate.position_bin_id is not None
                    used = bin_used.get(candidate.position_bin_id, 0)
                    if used >= CANDIDATES_PER_POSITION_BIN:
                        continue
                    bin_used[candidate.position_bin_id] = used + 1
                    pool.append(replace(candidate, position_bin_rank=used + 1, position_selection_round=round_number))
    else:
        pool = list(unique.values())[:CANDIDATES_PER_GENE]
    pool_by_id = {
        candidate.id: replace(candidate, shortlist_rank=rank, off_target_status="pending")
        for rank, candidate in enumerate(pool, start=1)
    }
    finalized = tuple(
        pool_by_id.get(candidate.id)
        or replace(
            candidate,
            shortlist_rank=None,
            off_target_status="not_shortlisted",
            pool_exclusion_reason=(
                "SEQUENCE_FILTER_FAILED"
                if not candidate.hard_filter_pass
                else "DUPLICATE_SPACER_IN_GENE"
                if candidate.id not in unique_ids
                else "POSITION_BIN_LIMIT"
                if candidate.position_bin_id is not None
                and bin_used.get(candidate.position_bin_id, 0) >= CANDIDATES_PER_POSITION_BIN
                else "CANDIDATE_POOL_LIMIT"
            ),
        )
        for candidate in annotated
    )
    shortlist = tuple(pool_by_id.values())
    return finalized, shortlist


def _pool_rank_key(candidate: GuideCandidate) -> tuple[int, float, float, str, str, str]:
    context = candidate.targeting_context
    if isinstance(context, RegulatoryGuideContext):
        return (
            {"ideal": 0, "standard": 1, "rescue": 2}[context.window_class],
            -candidate.local_rank_score,
            abs(context.relative_to_tss_bp),
            context.tss_peak_id,
            candidate.sequence,
            candidate.id,
        )
    # Preserve v2's CDS ranking; only the replacement pool is bounded here.
    return (candidate.local_rank, 0.0, 0.0, "", candidate.sequence, candidate.id)


def sequence_quality(sequence: str) -> tuple[bool, tuple[str, ...], float]:
    normalized = sequence.upper()
    if len(normalized) != 20 or set(normalized) - set("ACGT"):
        raise ValueError("guide sequence must contain exactly 20 A/C/G/T bases")
    gc = gc_fraction(normalized)
    reasons: list[str] = []
    if not 0.30 <= gc <= 0.75:
        reasons.append("GC_OUTSIDE_30_75")
    if "TTTT" in normalized:
        reasons.append("POLY_T")
    if any(base * 5 in normalized for base in "ACGT"):
        reasons.append("HOMOPOLYMER_5")
    if any(motif in normalized or reverse_complement(motif) in normalized for motif in FORBIDDEN_MOTIFS):
        reasons.append("TYPE_IIS_SITE")
    gc_score = max(0.0, 1.0 - abs(gc - 0.50) / 0.30)
    diversity = len({normalized[index : index + 2] for index in range(19)}) / 16.0
    score = max(0.0, min(1.0, 0.72 * gc_score + 0.28 * diversity))
    return not reasons, tuple(reasons), score


def gc_fraction(sequence: str) -> float:
    return (sequence.count("G") + sequence.count("C")) / len(sequence)


def _candidate_id(assembly: str, locus: GuideLocus) -> str:
    identity = f"{assembly}:{locus.contig}:{locus.protospacer_start_0based}:{locus.strand}:{locus.sequence}:{locus.pam}"
    digest = hashlib.sha256(identity.encode("ascii")).hexdigest()[:20]
    return f"gde_{digest}"


def _window_class(
    relative: int,
    windows: dict[str, tuple[int, int]],
) -> WindowClass:
    if windows["ideal"][0] <= relative <= windows["ideal"][1]:
        return "ideal"
    if windows["standard"][0] <= relative <= windows["standard"][1]:
        return "standard"
    return "rescue"


def _position_score(relative: int, ideal: tuple[int, int], rescue: tuple[int, int]) -> float:
    if ideal[0] <= relative <= ideal[1]:
        return 1.0
    nearest = ideal[0] if relative < ideal[0] else ideal[1]
    boundary = rescue[0] if relative < ideal[0] else rescue[1]
    span = max(1, abs(boundary - nearest))
    return max(0.0, 1.0 - abs(relative - nearest) / span)


def _local_rank_key(candidate: GuideCandidate) -> tuple[bool, int, float, float, str]:
    context = candidate.targeting_context
    if isinstance(context, RegulatoryGuideContext):
        region_priority = {"ideal": 0, "standard": 1, "rescue": 2}[context.window_class]
        position_priority = float(abs(context.relative_to_tss_bp))
    else:
        region_priority = {"early": 0, "middle": 1, "late": 2}[context.cds_region]
        position_priority = context.relative_cds_position
    return (
        not candidate.hard_filter_pass,
        region_priority,
        -candidate.local_rank_score,
        position_priority,
        candidate.id,
    )


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2
