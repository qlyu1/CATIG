"""Scientific boundary tests for the 0.7.0 candidate pool and global selector."""

from collections import Counter
from dataclasses import replace
from itertools import permutations
from random import Random

import pytest

from app.design.candidates import RegulatoryCandidateSet, _rank_and_shortlist
from app.design.models import CrisprMode
from app.design.offtarget import OffTargetSite, _summarize_specificity, mit_site_score
from app.design.selection import evaluate_candidates, rank_key, select_library
from tests.test_library import gene, guide
from tests.test_offtarget import specificity


def positioned(index, relative, *, rescue=False, score=0.8, peak="p1"):
    item = guide(index, rescue=rescue, score=score)
    return replace(
        item, targeting_context=replace(item.targeting_context, relative_to_tss_bp=relative, tss_peak_id=peak)
    )


def pool(items, mode=CrisprMode.CRISPRI):
    return _rank_and_shortlist(list(items), guides_per_gene=6, mode=mode)


def test_stage_a_round_robin_matches_reference_and_deduplicates_spacers():
    items = [
        positioned(1, 52, score=0.99),
        positioned(2, 66, score=0.98),
        positioned(3, 70, score=0.95),
        positioned(4, 90, score=0.9),
    ]
    _, selected = pool(items)
    assert [c.id for c in selected] == ["g1", "g3", "g4", "g2"]
    assert [c.position_bin_rank for c in selected] == [1, 1, 1, 2]
    assert (selected[0].position_bin_start_bp, selected[0].position_bin_end_bp) == (50, 69)
    duplicate = replace(items[0], id="another-locus", local_rank_score=0.1)
    all_items, selected = pool([*items, duplicate])
    assert len(selected) == 4
    assert next(c for c in all_items if c.id == duplicate.id).pool_exclusion_reason == "DUPLICATE_SPACER_IN_GENE"


def test_bin_cap_is_shared_across_standard_rescue_boundary():
    all_items, selected = pool(
        [positioned(1, 290), positioned(2, 295), positioned(3, 301, rescue=True), positioned(4, 305, rescue=True)]
    )
    assert [c.id for c in selected] == ["g1", "g2"]
    assert Counter(c.position_bin_id for c in selected) == {"p1:290:309": 2}
    assert all(c.pool_exclusion_reason == "POSITION_BIN_LIMIT" for c in all_items if c.shortlist_rank is None)


@pytest.mark.parametrize(
    ("mode", "position", "expected"),
    [
        (CrisprMode.CRISPRI, -51, (-70, -51)),
        (CrisprMode.CRISPRI, -50, (-50, -31)),
        (CrisprMode.CRISPRA, -401, (-420, -401)),
        (CrisprMode.CRISPRA, -400, (-400, -381)),
    ],
)
def test_mode_anchors_and_negative_boundaries(mode, position, expected):
    _, selected = pool([positioned(1, position)], mode)
    assert (selected[0].position_bin_start_bp, selected[0].position_bin_end_bp) == expected


def test_pool_limit_rescue_priority_and_multiple_tss_identity():
    items = [positioned(i, i * 20, peak=f"p{i // 10}") for i in range(1, 42)]
    all_items, selected = pool([*items, positioned(50, -90, rescue=True, score=1)])
    assert len(selected) == 40
    assert all(c.targeting_context.window_class != "rescue" for c in selected)
    assert next(c for c in all_items if c.id == "g50").pool_exclusion_reason == "CANDIDATE_POOL_LIMIT"
    _, selected = pool([positioned(1, 50, peak="p1"), positioned(2, 50, peak="p2")])
    assert len({c.position_bin_id for c in selected}) == 2


def test_distinct_bins_before_backfill_while_spacing_remains_hard():
    a, b, c = guide(1, score=0.99), guide(2, score=0.98), guide(3, score=0.8)
    b = replace(b, position_bin_id=a.position_bin_id, position_bin_rank=2)
    cs = RegulatoryCandidateSet(gene(), (), (a, b, c), (a, b, c))
    scores = {item.sequence: specificity(item.sequence, 90) for item in (a, b, c)}
    final = select_library((cs,), scores, guides_per_gene=3)[0]
    assert [e.candidate.id for e in final.selected] == [a.id, c.id, b.id]
    assert [e.final_selection_phase for e in final.selected] == ["DIVERSE_BIN", "DIVERSE_BIN", "BIN_BACKFILL"]
    assert final.audit.bin_backfill_count == 1
    assert final.audit.selected_unique_bin_count == 2
    close = replace(c, cut_position_0based=a.cut_position_0based + 19)
    cs = replace(cs, candidates=(a, b, close))
    final = select_library((cs,), scores, guides_per_gene=3)[0]
    assert len(final.selected) == 2
    assert "MINIMUM_SPACING_CONFLICT" in next(e for e in final.evaluations if e.candidate.id == c.id).reason_codes


def test_shared_spacer_goes_to_scarcer_gene_independent_of_input_order():
    common, alternative = guide(1), guide(2)
    sets = (
        RegulatoryCandidateSet(gene("A_RICH"), (), (common, alternative), ()),
        RegulatoryCandidateSet(gene("Z_SCARCE"), (), (common,), ()),
    )
    scores = {c.sequence: specificity(c.sequence, 90) for c in (common, alternative)}
    for ordering in permutations(sets):
        results = select_library(ordering, scores, guides_per_gene=1)
        by_gene = {
            cs.target.gene_id: result.selected[0].candidate.id for cs, result in zip(ordering, results, strict=True)
        }
        assert by_gene == {"A_RICH": alternative.id, "Z_SCARCE": common.id}


@pytest.mark.parametrize(
    ("cfd", "mit", "exact", "reason"),
    [
        (49.999999, 100, 1, "CFD_BELOW_THRESHOLD"),
        (100, 49.999999, 1, "MIT_BELOW_THRESHOLD"),
        (100, 100, 0, "ON_TARGET_LOCUS_MISSING"),
        (100, 100, 2, "ADDITIONAL_EXACT_LOCUS"),
        (50, 50, 1, None),
    ],
)
def test_qc_gates_use_unrounded_scores(cfd, mit, exact, reason):
    item = guide(1)
    scores = {item.sequence: replace(specificity(item.sequence, cfd, exact_sites=exact), mit_specificity_score=mit)}
    final = select_library((RegulatoryCandidateSet(gene(), (), (item,), ()),), scores, guides_per_gene=1)[0]
    assert len(final.selected) == (0 if reason else 1)
    if reason:
        assert reason in final.evaluations[0].reason_codes


def test_cfd_mit_aggregation_and_position_penalties():
    seq = "A" * 20
    assert mit_site_score(seq, seq) == 100
    assert mit_site_score(seq.lower(), seq[:-1] + "R") == pytest.approx(41.7)
    assert mit_site_score(seq, "A" * 19 + "C") == pytest.approx(41.7)
    assert mit_site_score(seq, "C" + "A" * 18 + "C") == pytest.approx(10.425)
    sites = [OffTargetSite("chr1", 0, "+", seq + "AGG", 0, 1, 100)]
    sites += [OffTargetSite("chr1", i * 100, "+", seq + "AGG", 1, 0.5, 50) for i in (1, 2, 3)]
    summary = _summarize_specificity(seq, sites, mismatches=3)
    assert summary.cfd_specificity_score == summary.mit_specificity_score == 40
    assert summary.passed is False
    assert summary == _summarize_specificity(seq, list(reversed(sites)), mismatches=3)


def reference_selection(sets, scores, quota):
    """Straight scan specification of Stage B offers; independent of heap invalidation."""
    pools = {
        cs.target.gene_id: sorted((e for e in evaluate_candidates(cs, scores) if e.qc_passed), key=rank_key)
        for cs in sets
    }
    chosen = {key: [] for key in pools}
    bins = {key: set() for key in pools}
    used = set()
    for phase in ("DIVERSE_BIN", "BIN_BACKFILL"):
        while True:
            offers = []
            for key, items in pools.items():
                if len(chosen[key]) >= quota:
                    continue
                viable = [
                    e
                    for e in items
                    if e.candidate.sequence not in used
                    and (phase != "DIVERSE_BIN" or e.stage_b_bin_id not in bins[key])
                    and all(
                        e.candidate.contig != prev.candidate.contig
                        or abs(e.candidate.cut_position_0based - prev.candidate.cut_position_0based) >= 20
                        for prev in chosen[key]
                    )
                ]
                if viable:
                    offers.append((len(chosen[key]), len(viable), rank_key(viable[0]), key, viable[0]))
            if not offers:
                break
            *_, key, best = min(offers, key=lambda item: item[:4])
            chosen[key].append(best)
            bins[key].add(best.stage_b_bin_id)
            used.add(best.candidate.sequence)
    return {key: [e.candidate.id for e in items] for key, items in chosen.items()}


@pytest.mark.parametrize("seed", range(20))
def test_incremental_selector_matches_full_scan_reference(seed):
    rng = Random(seed)
    sets, scores = [], {}
    for index in range(12):
        items = []
        for number in rng.sample(range(30), rng.randint(1, 12)):
            item = replace(guide(number, score=rng.random()), position_bin_id=f"p{index}:{number // 3}")
            items.append(item)
            scores[item.sequence] = specificity(item.sequence, 90)
        sets.append(RegulatoryCandidateSet(gene(f"G{index}"), (), tuple(items), ()))
    expected = reference_selection(sets, scores, 4)
    rng.shuffle(sets)
    actual = select_library(tuple(sets), scores, guides_per_gene=4)
    assert {
        cs.target.gene_id: [e.candidate.id for e in result.selected] for cs, result in zip(sets, actual, strict=True)
    } == expected


def test_thousand_gene_selection_retains_quota_spacing_and_unique_spacers():
    sets, scores = [], {}
    for index in range(1000):
        items = tuple(
            replace(guide(index * 40 + number), gene_id=f"G{index}", position_bin_id=f"p{index}:{number // 2}")
            for number in range(40)
        )
        sets.append(RegulatoryCandidateSet(gene(f"G{index}"), (), items, ()))
        scores.update({item.sequence: specificity(item.sequence, 90) for item in items})
    results = select_library(tuple(sets), scores, guides_per_gene=6)
    assert all(len(result.selected) == 6 for result in results)
    assert all(result.audit.selected_unique_bin_count == 6 for result in results)
    assert len({e.candidate.sequence for result in results for e in result.selected}) == 6000


def test_small_risk_increment_below_threshold_is_not_rounded_away():
    seq = "A" * 20
    sites = [
        OffTargetSite("chr1", 0, "+", seq + "AGG", 0, 1.0, 100.0),
        OffTargetSite("chr1", 100, "+", seq + "AGG", 1, 1.0, 100.0),
        OffTargetSite("chr1", 200, "+", seq + "AGG", 1, 1e-9, 1e-7),
    ]
    result = _summarize_specificity(seq, sites, mismatches=3)
    assert result.cfd_specificity_score < 50
    assert result.cfd_specificity_score == 100 / (1 + result.cfd_risk_sum)
    assert result.mit_specificity_score < 50
    assert not result.passed
