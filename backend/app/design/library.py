"""Bounded assessment rounds and deterministic, globally unique selection."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal

from app.design.candidates import GuideCandidate, GuideCandidateSet, RegulatoryGuideContext
from app.design.components import SelectionPolicy
from app.design.offtarget import FinalSelection, GuideSpecificity

Assessment = Callable[[tuple[GuideCandidate, ...], int], dict[str, GuideSpecificity]]


@dataclass(frozen=True)
class LibraryProgress:
    phase: Literal["searching", "selecting"]
    round_number: int
    round_genes: int
    round_sequences: int
    genes_for_assessment: int
    genes_with_scores: int


def assess_library(
    candidate_sets: tuple[GuideCandidateSet | None, ...],
    *,
    guides_per_gene: int,
    policy: SelectionPolicy,
    assess: Assessment,
    progress: Callable[[LibraryProgress], None] | None = None,
) -> tuple[tuple[FinalSelection, ...], dict[str, GuideSpecificity]]:
    # Admission is per gene; a cached sequence score never bypasses its window phase.
    admitted: list[set[str]] = [set() for _ in candidate_sets]
    scores: dict[str, GuideSpecificity] = {}
    batch_size = max(20, guides_per_gene * 5)
    gene_order = [item.target.gene_id if item else "" for item in candidate_sets]
    order = sorted(range(len(candidate_sets)), key=lambda i: gene_order[i])
    finals = tuple(
        policy.select(
            replace(item, candidates=tuple(replace(c, shortlist_rank=None) for c in item.candidates), shortlist=()),
            scores,
            guides_per_gene=guides_per_gene,
        )
        if item
        else FinalSelection((), (), ())
        for item in candidate_sets
    )
    round_number = 0
    eligible = tuple(tuple(c for c in item.candidates if c.hard_filter_pass) if item else () for item in candidate_sets)
    genes_for_assessment = sum(bool(items) for items in eligible)
    genes_with_scores: set[int] = set()
    round_genes = 0
    round_sequences = 0

    def report(phase: Literal["searching", "selecting"]) -> None:
        if progress:
            progress(
                LibraryProgress(
                    phase, round_number, round_genes, round_sequences, genes_for_assessment, len(genes_with_scores)
                )
            )

    report("selecting")
    while True:
        batch: dict[str, GuideCandidate] = {}
        changed = False
        for index in order:
            candidates = candidate_sets[index]
            if candidates is None or len(finals[index].selected) >= guides_per_gene:
                continue
            remaining = sorted(
                (c for c in candidates.candidates if c.hard_filter_pass and c.id not in admitted[index]),
                key=lambda c: c.local_rank,
            )
            standard = [
                c
                for c in remaining
                if not (
                    isinstance(c.targeting_context, RegulatoryGuideContext)
                    and c.targeting_context.window_class == "rescue"
                )
            ]
            for candidate in (standard or remaining)[:batch_size]:
                changed = True
                admitted[index].add(candidate.id)
                if candidate.sequence not in scores:
                    batch.setdefault(candidate.sequence, candidate)
        if not changed:
            return finals, scores
        round_number += 1
        round_genes = sum(
            any(c.id in admitted[index] and c.sequence in batch for c in items) for index, items in enumerate(eligible)
        )
        round_sequences = len(batch)
        report("searching" if batch else "selecting")
        if batch:
            assessed = assess(tuple(batch.values()), round_number)
            if set(batch) - assessed.keys():
                raise RuntimeError("Off-target assessment returned incomplete results")
            scores.update(assessed)
        for index, items in enumerate(eligible):
            if index not in genes_with_scores and any(c.id in admitted[index] and c.sequence in scores for c in items):
                genes_with_scores.add(index)
        reserved: set[str] = set()
        selected = list(finals)
        for index in order:
            candidates = candidate_sets[index]
            if candidates is None:
                continue
            ranked = tuple(
                replace(
                    c,
                    shortlist_rank=c.local_rank if c.id in admitted[index] else None,
                    off_target_status="pending" if c.id in admitted[index] else "not_shortlisted",
                )
                for c in candidates.candidates
            )
            selected[index] = policy.select(
                replace(
                    candidates, candidates=ranked, shortlist=tuple(c for c in ranked if c.shortlist_rank is not None)
                ),
                scores,
                guides_per_gene=guides_per_gene,
                excluded_sequences=frozenset(reserved),
            )
            reserved.update(e.candidate.sequence for e in selected[index].selected)
        finals = tuple(selected)
        report("selecting")
