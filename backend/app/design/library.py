"""Assess every frozen Stage A pool, deduplicating sequences across the task."""

from collections.abc import Callable
from dataclasses import dataclass
from math import ceil
from typing import Literal

from app.design.candidates import GuideCandidate, GuideCandidateSet
from app.design.components import SelectionPolicy
from app.design.offtarget import FinalSelection, GuideSpecificity

Assessment = Callable[[tuple[GuideCandidate, ...], int], dict[str, GuideSpecificity]]
# Bound hit parsing/memory independently from the 40-candidate per-gene pool.
ASSESSMENT_BATCH_SIZE = 4096


@dataclass(frozen=True)
class LibraryProgress:
    phase: Literal["searching", "selecting"]
    round_number: int
    round_genes: int
    round_sequences: int
    genes_for_assessment: int
    genes_with_scores: int
    total_rounds: int = 0
    total_sequences: int = 0
    assessed_sequences: int = 0


def assess_library(
    candidate_sets: tuple[GuideCandidateSet | None, ...],
    *,
    guides_per_gene: int,
    policy: SelectionPolicy,
    assess: Assessment,
    progress: Callable[[LibraryProgress], None] | None = None,
    batch_size: int = ASSESSMENT_BATCH_SIZE,
) -> tuple[tuple[FinalSelection, ...], dict[str, GuideSpecificity]]:
    if batch_size < 1:
        raise ValueError("Assessment batch size must be positive")
    pools = [
        tuple(c for c in item.candidates if c.hard_filter_pass and c.shortlist_rank is not None) if item else ()
        for item in candidate_sets
    ]
    unique: dict[str, GuideCandidate] = {}
    order = sorted(range(len(candidate_sets)), key=lambda i: pools[i][0].gene_id if pools[i] else "")
    for index in order:
        for candidate in sorted(pools[index], key=lambda c: (c.shortlist_rank or 0, c.id)):
            unique.setdefault(candidate.sequence, candidate)
    pending = tuple(unique.values())
    total_rounds = ceil(len(pending) / batch_size)
    scores: dict[str, GuideSpecificity] = {}
    gene_sequences = [set(c.sequence for c in pool) for pool in pools]
    genes_for_assessment = sum(bool(pool) for pool in pools)

    def report(phase: Literal["searching", "selecting"], number: int, batch: tuple[GuideCandidate, ...]) -> None:
        if progress:
            sequences = {c.sequence for c in batch}
            progress(
                LibraryProgress(
                    phase,
                    number,
                    sum(bool(ids & sequences) for ids in gene_sequences),
                    len(batch),
                    genes_for_assessment,
                    sum(bool(ids) and ids.issubset(scores) for ids in gene_sequences),
                    total_rounds,
                    len(pending),
                    len(scores),
                )
            )

    for offset in range(0, len(pending), batch_size):
        batch = pending[offset : offset + batch_size]
        number = offset // batch_size + 1
        report("searching", number, batch)
        assessed = assess(batch, number)
        if {c.sequence for c in batch} != assessed.keys():
            raise RuntimeError("Off-target assessment returned incomplete or unexpected results")
        scores.update(assessed)
    report("selecting", total_rounds, ())
    finals = policy.select_library(candidate_sets, scores, guides_per_gene=guides_per_gene)
    return finals, scores
