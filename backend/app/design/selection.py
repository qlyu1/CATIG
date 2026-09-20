"""Stage B global bin-aware selection, adapted from Qing Lyu's ContextTSS v1.3.0.

The heap is an incremental implementation of the reference selector's exact
offer ordering. Only the selected gene and genes sharing its spacer need an
offer refresh; no candidate/score is approximated or dropped for performance.
"""

from __future__ import annotations

import heapq
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace

from app.design.candidates import GuideCandidateSet, RegulatoryCandidateSet
from app.design.offtarget import CandidateEvaluation, FinalSelection, GuideSpecificity, SelectionAudit
from app.design.profile import MINIMUM_CFD_SCORE, MINIMUM_CUT_SPACING_BP, MINIMUM_MIT_SCORE


def evaluate_candidates(
    candidate_set: GuideCandidateSet,
    scores: dict[str, GuideSpecificity],
) -> tuple[CandidateEvaluation, ...]:
    evaluated = []
    for candidate in candidate_set.candidates:
        if not candidate.hard_filter_pass:
            evaluated.append(
                CandidateEvaluation(
                    candidate, None, None, "rejected", None, None, candidate.reason_codes, qc_passed=False
                )
            )
            continue
        if candidate.shortlist_rank is None:
            evaluated.append(
                CandidateEvaluation(
                    candidate,
                    None,
                    None,
                    "not_assessed",
                    None,
                    None,
                    (*candidate.reason_codes, candidate.pool_exclusion_reason or "CANDIDATE_POOL_LIMIT"),
                )
            )
            continue
        specificity = scores.get(candidate.sequence)
        if specificity is None:
            raise RuntimeError(f"specificity result is missing for {candidate.id}")
        failures: list[str] = []
        if specificity.exact_site_count == 0:
            failures.append("ON_TARGET_LOCUS_MISSING")
        elif specificity.exact_site_count != 1 or specificity.exact_additional_loci:
            failures.append("ADDITIONAL_EXACT_LOCUS")
        if specificity.cfd_specificity_score < MINIMUM_CFD_SCORE:
            failures.append("CFD_BELOW_THRESHOLD")
        if specificity.mit_specificity_score < MINIMUM_MIT_SCORE:
            failures.append("MIT_BELOW_THRESHOLD")
        if not specificity.passed and not failures:
            raise RuntimeError("Specificity QC result is inconsistent with its score evidence")
        bin_id = candidate.position_bin_id
        if isinstance(candidate_set, RegulatoryCandidateSet) and not bin_id:
            raise ValueError("Regulatory candidates must carry Stage A position bins")
        evaluated.append(
            CandidateEvaluation(
                candidate,
                specificity,
                round(0.75 * candidate.local_rank_score + 0.25 * specificity.cfd_specificity_score / 100, 6),
                "rejected" if failures else "eligible",
                None,
                None,
                (*candidate.reason_codes, *failures),
                qc_passed=not failures,
                stage_b_bin_id=bin_id or f"CDS:{candidate.sequence}",
            )
        )
    return tuple(evaluated)


def rank_key(item: CandidateEvaluation) -> tuple[float, float, float, int, int, str, str]:
    assert item.specificity is not None and item.final_rank_score is not None
    return (
        -item.final_rank_score,
        -item.specificity.cfd_specificity_score,
        -item.specificity.mit_specificity_score,
        item.candidate.position_bin_rank or 10**9,
        item.candidate.shortlist_rank or 10**9,
        item.candidate.sequence,
        item.candidate.id,
    )


@dataclass
class _Plan:
    gene_id: str
    regulatory: bool
    evaluations: tuple[CandidateEvaluation, ...]
    eligible: list[CandidateEvaluation]
    selected: list[CandidateEvaluation] = field(default_factory=list)
    bins: set[str] = field(default_factory=set)
    revision: int = 0


def select_library(
    candidate_sets: tuple[GuideCandidateSet | None, ...],
    scores: dict[str, GuideSpecificity],
    *,
    guides_per_gene: int,
    minimum_spacing: int = MINIMUM_CUT_SPACING_BP,
    excluded_sequences: frozenset[str] = frozenset(),
) -> tuple[FinalSelection, ...]:
    if guides_per_gene < 1 or minimum_spacing < 0:
        raise ValueError("Invalid library quota or spacing")
    plans: dict[int, _Plan] = {}
    owners: dict[str, set[int]] = defaultdict(set)
    for index, candidates in enumerate(candidate_sets):
        if candidates is None:
            continue
        evaluations = evaluate_candidates(candidates, scores)
        eligible = sorted((e for e in evaluations if e.qc_passed), key=rank_key)
        plans[index] = _Plan(
            candidates.target.gene_id, isinstance(candidates, RegulatoryCandidateSet), evaluations, eligible
        )
        for item in eligible:
            owners[item.candidate.sequence].add(index)
    if len({p.gene_id for p in plans.values()}) != len(plans):
        raise ValueError("Library targets must have unique gene IDs")
    used = set(excluded_sequences)

    def spacing_conflict(item: CandidateEvaluation, plan: _Plan) -> bool:
        return any(
            item.candidate.contig == previous.candidate.contig
            and abs(item.candidate.cut_position_0based - previous.candidate.cut_position_0based) < minimum_spacing
            for previous in plan.selected
        )

    def run_phase(phase: str) -> None:
        # Stable order: selected count, currently viable count, candidate rank, gene ID.
        heap: list[tuple[int, int, tuple[float, float, float, int, int, str, str], str, int, int]] = []
        offers: dict[int, CandidateEvaluation] = {}

        def refresh(index: int) -> None:
            plan = plans[index]
            plan.revision += 1
            if len(plan.selected) >= guides_per_gene:
                return
            viable = [
                e
                for e in plan.eligible
                if e.candidate.sequence not in used
                and not spacing_conflict(e, plan)
                and (phase != "DIVERSE_BIN" or e.stage_b_bin_id not in plan.bins)
            ]
            if viable:
                offers[index] = viable[0]
                heapq.heappush(
                    heap, (len(plan.selected), len(viable), rank_key(viable[0]), plan.gene_id, index, plan.revision)
                )

        for index in plans:
            refresh(index)
        while heap:
            *_, index, revision = heapq.heappop(heap)
            plan = plans[index]
            if plan.revision != revision:
                continue
            item = offers[index]
            assert item.stage_b_bin_id is not None
            plan.selected.append(
                replace(
                    item,
                    decision="selected",
                    selection_rank=len(plan.selected) + 1,
                    final_selection_phase=phase if plan.regulatory else "CDS_STANDARD",
                )
            )
            plan.bins.add(item.stage_b_bin_id)
            used.add(item.candidate.sequence)
            for affected in owners[item.candidate.sequence] | {index}:
                refresh(affected)

    for phase in ("DIVERSE_BIN", "BIN_BACKFILL"):
        run_phase(phase)

    results = []
    for index in range(len(candidate_sets)):
        if index not in plans:
            results.append(FinalSelection((), (), ()))
            continue
        plan = plans[index]
        selected = {e.candidate.id: e for e in plan.selected}
        final: dict[str, CandidateEvaluation] = {e.candidate.id: e for e in plan.evaluations}
        backups = 0
        for item in plan.eligible:
            if item.candidate.id in selected:
                final[item.candidate.id] = selected[item.candidate.id]
                continue
            reasons = []
            if item.candidate.sequence in used:
                reasons.append("LIBRARY_DUPLICATE_SEQUENCE")
            if spacing_conflict(item, plan):
                reasons.append("MINIMUM_SPACING_CONFLICT")
            if not reasons:
                reasons.append("QUOTA_FILLED")
            # Backups are optional replacements, never implied to be additive to the library.
            is_backup = item.candidate.sequence not in used and backups < guides_per_gene
            if is_backup:
                backups += 1
            final[item.candidate.id] = replace(
                item,
                decision="backup" if is_backup else "eligible",
                backup_rank=backups if is_backup else None,
                reason_codes=(*item.reason_codes, *reasons),
            )
        evaluations = tuple(final[e.candidate.id] for e in plan.evaluations)
        available_bins = {e.stage_b_bin_id for e in plan.eligible}
        audit = SelectionAudit(
            candidate_pool_count=sum(e.candidate.shortlist_rank is not None for e in evaluations),
            qc_passing_candidate_count=len(plan.eligible),
            qc_passing_bin_count=len(available_bins) if plan.regulatory else 0,
            selected_unique_bin_count=len(plan.bins) if plan.regulatory else 0,
            selected_bin_ids=tuple(sorted(plan.bins)) if plan.regulatory else (),
            bin_coverage_fraction=len(plan.bins) / len(available_bins) if plan.regulatory and available_bins else None,
            bin_rank_2_used_count=sum((e.candidate.position_bin_rank or 0) >= 2 for e in plan.selected),
            diverse_bin_count=sum(e.final_selection_phase == "DIVERSE_BIN" for e in plan.selected),
            bin_backfill_count=sum(e.final_selection_phase == "BIN_BACKFILL" for e in plan.selected),
            cds_selected_count=sum(e.final_selection_phase == "CDS_STANDARD" for e in plan.selected),
            unfilled_quota=max(0, guides_per_gene - len(plan.selected)),
            exclusion_counts=tuple(
                sorted(
                    Counter(code for e in evaluations if e.decision != "selected" for code in e.reason_codes).items()
                )
            ),
        )
        results.append(
            FinalSelection(
                evaluations,
                tuple(plan.selected),
                tuple(sorted((e for e in evaluations if e.decision == "backup"), key=lambda e: e.backup_rank or 0)),
                audit,
            )
        )
    return tuple(results)
