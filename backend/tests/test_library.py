from dataclasses import replace

import pytest

from app.design.candidates import RegulatoryCandidateSet
from app.design.components import BalancedLibrarySelectionPolicy
from app.design.library import assess_library
from app.design.models import ResolvedTarget
from app.design.offtarget import finalize_selection
from tests.test_offtarget import candidate, specificity


def gene(gene_id="G1"):
    return ResolvedTarget(input_value=gene_id, gene_id=gene_id, gene_symbol=gene_id, species="human", tax_id=9606)


def guide(index, *, rescue=False, score=0.8):
    # Synthetic identifiers and sequences; no genome or external engine used.
    sequence = format(index, "020b").replace("0", "A").replace("1", "C")
    item = candidate(f"g{index}", sequence, score, index * 50)
    return replace(
        item,
        local_rank=index + 1,
        targeting_context=replace(
            item.targeting_context,
            window_class="rescue" if rescue else "standard",
        ),
    )


def run(sets, assess, quota=1, batch_size=4096):
    return assess_library(
        tuple(sets),
        guides_per_gene=quota,
        policy=BalancedLibrarySelectionPolicy("test"),
        assess=assess,
        batch_size=batch_size,
    )


def test_all_admitted_candidates_are_assessed_before_selection():
    candidates = (*(guide(i) for i in range(21)), guide(21, rescue=True))
    calls = []

    def assess(batch, round_number):
        calls.append([c.id for c in batch])
        return {c.sequence: specificity(c.sequence, 100, exact_sites=1 if c.id == "g21" else 2) for c in batch}

    finals, scores = run([RegulatoryCandidateSet(gene(), (), candidates, ())], assess)
    assert list(map(len, calls)) == [22]
    assert finals[0].selected[0].candidate.id == "g21"
    assert len(scores) == 22


def test_rescue_in_the_frozen_pool_is_assessed_even_when_standard_fills_the_quota():
    a, b = guide(1), guide(2, rescue=True)
    batches = []

    def assess(batch, _):
        batches.append(batch)
        return {c.sequence: specificity(c.sequence, 100) for c in batch}

    finals, _ = run([RegulatoryCandidateSet(gene(), (), (a, b), ())], assess)
    assert len(batches) == 1 and batches[0] == (a, b)
    assert finals[0].selected[0].candidate == a
    assert next(e for e in finals[0].evaluations if e.candidate.id == b.id).qc_passed is True


def test_global_sequence_deduplication_refills_the_later_gene_deterministically():
    common, alternative = guide(1), guide(2, rescue=True)
    sets = [
        RegulatoryCandidateSet(gene("G2"), (), (common, alternative), ()),
        RegulatoryCandidateSet(gene("G1"), (), (common,), ()),
    ]
    seen = []

    def assess(batch, _):
        seen.extend(c.sequence for c in batch)
        return {c.sequence: specificity(c.sequence, 100) for c in batch}

    finals, _ = run(sets, assess)
    assert finals[0].selected[0].candidate.sequence == alternative.sequence
    assert finals[1].selected[0].candidate.sequence == common.sequence
    assert len(seen) == len(set(seen)) == 2
    duplicate = next(e for e in finals[0].evaluations if e.candidate.sequence == common.sequence)
    assert duplicate.decision == "eligible"
    assert duplicate.qc_passed is True
    assert "LIBRARY_DUPLICATE_SEQUENCE" in duplicate.reason_codes


def test_stage_b_uses_scores_without_a_second_rescue_priority_gate():
    standard, rescue = guide(1, score=0.1), guide(2, rescue=True, score=1)
    result = finalize_selection(
        RegulatoryCandidateSet(gene(), (), (standard, rescue), (standard, rescue)),
        {c.sequence: specificity(c.sequence, 100) for c in (standard, rescue)},
        guides_per_gene=1,
    )
    assert result.selected[0].candidate.id == rescue.id


def test_failed_filters_are_exported_but_never_assessed_or_selected():
    item = replace(guide(1), hard_filter_pass=False, reason_codes=("POLY_T",))

    def assess(*_):
        pytest.fail("Rejected sequences must never reach the engine")

    finals, scores = run([RegulatoryCandidateSet(gene(), (), (item,), ())], assess)
    assert not scores and not finals[0].selected
    assert finals[0].evaluations[0].decision == "rejected"


def test_missing_scores_or_failed_later_round_abort_the_library():
    items = tuple(guide(i) for i in range(21))
    cs = RegulatoryCandidateSet(gene(), (), items, ())
    with pytest.raises(RuntimeError, match="incomplete"):
        run([cs], lambda *_: {})

    def assess(batch, round_number):
        if round_number == 2:
            raise RuntimeError("engine failed")
        return {c.sequence: specificity(c.sequence, 100, exact_sites=2) for c in batch}

    with pytest.raises(RuntimeError, match="engine failed"):
        run([cs], assess, batch_size=20)


def test_progress_counts_shared_sequences_for_each_admitted_gene_without_changing_results():
    shared, alternative = guide(1), guide(2, rescue=True)
    sets = (
        RegulatoryCandidateSet(gene("G2"), (), (shared, alternative), ()),
        RegulatoryCandidateSet(gene("G1"), (), (shared,), ()),
        RegulatoryCandidateSet(gene("G3"), (), (replace(guide(3), hard_filter_pass=False),), ()),
        None,
    )
    events = []

    def assess(batch, _):
        return {c.sequence: specificity(c.sequence, 100) for c in batch}

    observed = assess_library(
        sets, guides_per_gene=1, policy=BalancedLibrarySelectionPolicy("test"), assess=assess, progress=events.append
    )
    assert observed == run(sets, assess)
    assert events[0].genes_for_assessment == 2
    searches = [event for event in events if event.phase == "searching"]
    assert [(e.round_genes, e.round_sequences) for e in searches] == [(2, 2)]
    assert searches[0].genes_with_scores == 0
    assert searches[0].total_rounds == 1
    assert searches[0].total_sequences == 2
    assert events[-1].genes_with_scores == 2


def test_progress_with_no_assessable_candidates_or_an_incomplete_response():
    events = []
    empty = RegulatoryCandidateSet(gene(), (), (), ())
    assess_library(
        (empty, None),
        guides_per_gene=1,
        policy=BalancedLibrarySelectionPolicy("test"),
        assess=lambda *_: pytest.fail("No search needed"),
        progress=events.append,
    )
    assert events[-1].genes_for_assessment == events[-1].genes_with_scores == 0
    item = RegulatoryCandidateSet(gene(), (), (guide(1),), ())
    events.clear()
    with pytest.raises(RuntimeError, match="incomplete"):
        assess_library(
            (item,),
            guides_per_gene=1,
            policy=BalancedLibrarySelectionPolicy("test"),
            assess=lambda *_: {},
            progress=events.append,
        )
    assert all(event.genes_with_scores == 0 for event in events)
