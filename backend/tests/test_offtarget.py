from __future__ import annotations

import math
import pickle
import random
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from app.design.candidates import (
    GuideCandidate,
    RegulatoryCandidateSet,
    RegulatoryGuideContext,
)
from app.design.fantom import TssPeak
from app.design.models import ResolvedTarget, Species
from app.design.offtarget import (
    CrispritzResources,
    GuideSpecificity,
    OffTargetSite,
    cfd_site_score,
    finalize_selection,
    run_crispritz,
    score_crispritz_targets,
)


def write_score_resources(tmp_path: Path) -> CrispritzResources:
    mismatch_path = tmp_path / "mismatch.pkl"
    pam_path = tmp_path / "pam.pkl"
    with mismatch_path.open("wb") as handle:
        pickle.dump({"rA:dG,1": 0.5}, handle)
    with pam_path.open("wb") as handle:
        pickle.dump({"GG": 1.0}, handle)
    return CrispritzResources(
        binary=tmp_path / "unused-binary",
        pam_definition=tmp_path / "unused-pam",
        genome_directory=tmp_path / "unused-genome",
        mismatch_scores=mismatch_path,
        pam_scores=pam_path,
    )


def candidate(candidate_id: str, sequence: str, local_score: float, position: int) -> GuideCandidate:
    return GuideCandidate(
        id=candidate_id,
        gene_id="ENSG00000092054",
        gene_symbol="MYH7",
        sequence=sequence,
        pam="AGG",
        strand="+",
        contig="chr14",
        protospacer_start_0based=position,
        protospacer_end_0based=position + 20,
        cut_position_0based=position + 17,
        targeting_context=RegulatoryGuideContext(
            kind="tss",
            tss_peak_id="p1",
            tss_position_0based=100,
            tss_strand="+",
            relative_to_tss_bp=position - 90,
            window_class="ideal",
            position_score=1.0,
            evidence_score=1.0,
        ),
        gc_fraction=0.5,
        sequence_activity_score=0.8,
        local_rank_score=local_score,
        hard_filter_pass=True,
        reason_codes=(),
        local_rank=1,
        shortlist_rank=1,
        off_target_status="pending",
        position_bin_id=f"p1:{-50 + ((position - 40) // 20) * 20}:{-31 + ((position - 40) // 20) * 20}",
        position_bin_start_bp=-50 + ((position - 40) // 20) * 20,
        position_bin_end_bp=-31 + ((position - 40) // 20) * 20,
        position_bin_rank=1,
    )


def specificity(
    sequence: str,
    score: int,
    *,
    exact_sites: int = 1,
) -> GuideSpecificity:
    return GuideSpecificity(
        sequence=sequence,
        site_count=max(0, exact_sites - 1),
        exact_site_count=exact_sites,
        exact_additional_loci=max(0, exact_sites - 1),
        mismatch_site_counts=(exact_sites, 0, 0, 0),
        cfd_risk_sum=float(max(0, exact_sites - 1)),
        cfd_specificity_score=score,
        maximum_off_target_cfd=0.0,
        top_off_targets=(),
        passed=exact_sites == 1,
        mit_specificity_score=100,
    )


def test_cfd_scoring_and_target_summary_exclude_the_intended_site_from_risk(tmp_path: Path) -> None:
    resources = write_score_resources(tmp_path)
    guide = "A" * 20
    assert cfd_site_score(guide, guide, "GG", {}, {"GG": 1.0}) == 1.0
    assert cfd_site_score(guide, f"C{'A' * 19}", "GG", {"rA:dG,1": 0.5}, {"GG": 1.0}) == 0.5

    target_path = tmp_path / "targets.txt"
    target_path.write_text(
        "crRNA\tDNA\tChromosome\tPosition\tDirection\tMismatches\n"
        f"{guide}NNN\t{guide}AGG\tchr14\t100\t+\t0\n"
        f"{guide}NNN\t{guide}AGG\tchr2\t200\t+\t0\n"
        f"{guide}NNN\tC{'A' * 19}AGG\tchr3\t300\t-\t1\n",
        encoding="utf-8",
    )

    summary = score_crispritz_targets(target_path, resources, (guide,))[guide]

    assert summary.exact_site_count == 2
    assert summary.exact_additional_loci == 1
    assert summary.cfd_risk_sum == 1.5
    assert summary.maximum_off_target_cfd == 0.5
    assert summary.cfd_specificity_score == 40
    assert summary.mit_specificity_score == pytest.approx(100 / 3)
    assert summary.passed is False


def test_empty_crispritz_output_is_a_failed_specificity_summary(tmp_path: Path) -> None:
    resources = write_score_resources(tmp_path)
    target_path = tmp_path / "empty.targets.txt"
    target_path.write_text(
        "crRNA\tDNA\tChromosome\tPosition\tDirection\tMismatches\n",
        encoding="utf-8",
    )

    summary = score_crispritz_targets(target_path, resources, ("A" * 20,))["A" * 20]

    assert summary.site_count == 0
    assert summary.exact_site_count == 0
    assert summary.passed is False


def test_specificity_is_independent_of_parallel_hit_order() -> None:
    from app.design.offtarget import OffTargetSite, _summarize_specificity

    site = OffTargetSite("chr1", 100, "+", "A" * 20 + "AGG", 1, 1.0)
    reverse = replace(site, direction="-")
    tiny = replace(site, cfd_site_score=0.00000001)
    sites = [site] * 25000 + [reverse] * 25000 + [tiny] * 50000
    forward = _summarize_specificity("A" * 20, sites, mismatches=3)
    backward = _summarize_specificity("A" * 20, list(reversed(sites)), mismatches=3)
    assert forward == backward
    assert forward.cfd_risk_sum == 50000.0005


@pytest.mark.parametrize("exact_count", [0, 1, 2])
def test_streaming_specificity_matches_full_memory_reference(exact_count: int) -> None:
    from app.design.offtarget import _SpecificityAccumulator

    rng = random.Random(17)
    sites = [OffTargetSite("chr1", i, "+", "A" * 20 + "AGG", 0, 1, 100) for i in range(exact_count)]
    for i in range(5000):
        sites.append(OffTargetSite(
            f"chr{i % 4}", i, "+" if i % 2 else "-", "C" + "A" * 19 + "AGG", i % 3 + 1,
            rng.choice([1.0, 0.5, 1e-8, 1e-20, 0.0]), rng.choice([100.0, 0.01, 1e-18, 0.0]),
        ))
    # Duplicate hits are deliberately counted, just as in the reference implementation.
    sites.extend(sites[-10:])
    expected = _reference_specificity("A" * 20, sites, mismatches=3)
    for ordered in (sites, list(reversed(sites)), rng.sample(sites, len(sites))):
        accumulator = _SpecificityAccumulator(3)
        for site in ordered:
            accumulator.add(site)
            assert len(accumulator.top) <= 10
            assert len(accumulator.cfd.partials) < 32
            assert len(accumulator.mit.partials) < 32
        assert accumulator.finish("A" * 20) == expected


def test_streaming_reader_scores_last_hit_and_explicit_limits_fail_closed(tmp_path: Path) -> None:
    resources = write_score_resources(tmp_path)
    guide = "A" * 20
    path = tmp_path / "large.targets.txt"
    header = "crRNA\tDNA\tChromosome\tPosition\tDirection\tMismatches\n"
    rows = [f"{guide}NNN\tC{'A' * 19}AGG\tchr1\t{i}\t+\t1\n" for i in range(20000)]
    # The exact on-target record comes last, after far more than ten display records.
    path.write_text(header + "".join(rows) + f"{guide}NNN\t{guide}AGG\tchr2\t1\t+\t0\n")
    summary = score_crispritz_targets(path, resources, (guide,))[guide]
    sites = [OffTargetSite("chr1", i, "+", "C" + "A" * 19 + "AGG", 1, 0.5, 100) for i in range(20000)]
    sites.append(OffTargetSite("chr2", 1, "+", guide + "AGG", 0, 1, 100))
    assert summary == _reference_specificity(guide, sites, mismatches=3)
    assert len(summary.top_off_targets) == 10 and summary.site_count == 20000
    with pytest.raises(RuntimeError, match="row limit"):
        score_crispritz_targets(path, resources, (guide,), maximum_rows=100)
    with pytest.raises(RuntimeError, match="size limit"):
        score_crispritz_targets(path, resources, (guide,), maximum_file_bytes=100)
    with path.open("a") as stream:
        stream.write(f"{guide}NNN\t{guide}AGG\tchr2\n")
    with pytest.raises(RuntimeError, match="incomplete or malformed row"):
        score_crispritz_targets(path, resources, (guide,))


def _reference_specificity(sequence: str, sites: list[OffTargetSite], *, mismatches: int) -> GuideSpecificity:
    """Frozen pre-streaming formula: independent full-memory differential oracle."""
    exact = sum(site.mismatches == 0 for site in sites)
    cfd_intended = max((s.cfd_site_score for s in sites if s.mismatches == 0), default=0.0)
    mit_intended = max((s.mit_site_score for s in sites if s.mismatches == 0), default=0.0)
    cfd_risk = max(0.0, math.fsum(s.cfd_site_score for s in sites) - cfd_intended)
    mit_risk = max(0.0, (math.fsum(s.mit_site_score for s in sites) - mit_intended) / 100.0)
    cfd = 100.0 / (1.0 + cfd_risk)
    mit = 100.0 / (1.0 + mit_risk)
    off_targets = sorted((s for s in sites if s.mismatches > 0), key=lambda s: (
        -s.cfd_site_score, s.contig, s.position_0based, s.direction, s.target_sequence, s.mismatches,
    ))
    return GuideSpecificity(
        sequence=sequence, site_count=max(0, len(sites) - bool(exact)), exact_site_count=exact,
        exact_additional_loci=max(0, exact - 1),
        mismatch_site_counts=tuple(sum(s.mismatches == n for s in sites) for n in range(mismatches + 1)),
        cfd_risk_sum=cfd_risk, cfd_specificity_score=cfd,
        maximum_off_target_cfd=off_targets[0].cfd_site_score if off_targets else 0.0,
        top_off_targets=tuple(off_targets[:10]), passed=exact == 1 and cfd >= 50 and mit >= 50,
        mit_risk_sum=mit_risk, mit_specificity_score=mit,
        maximum_off_target_mit=max((s.mit_site_score for s in off_targets), default=0.0),
    )


@pytest.mark.parametrize(
    ("contents", "message"),
    [
        ("crRNA\tDNA\n", "unsupported schema"),
        (
            "crRNA\tDNA\tChromosome\tPosition\tDirection\tMismatches\n" + "A" * 20 + "NNN\tACGT\tchr1\t1\t+\t0\n",
            "invalid target sequence",
        ),
    ],
)
def test_crispritz_output_validation_rejects_corrupt_or_truncated_rows(
    tmp_path: Path,
    contents: str,
    message: str,
) -> None:
    resources = write_score_resources(tmp_path)
    target_path = tmp_path / "invalid.targets.txt"
    target_path.write_text(contents, encoding="utf-8")

    with pytest.raises(RuntimeError, match=message):
        score_crispritz_targets(target_path, resources, ("A" * 20,))


def _write_run_resources(tmp_path: Path) -> CrispritzResources:
    binary = tmp_path / "crispritz"
    binary.write_text("#!/bin/sh\nexit 0\n", encoding="ascii")
    binary.chmod(0o755)
    pam = tmp_path / "pam.txt"
    pam.write_text("NGG\n", encoding="ascii")
    genome = tmp_path / "genome"
    genome.mkdir()
    (genome / "chr.fa").write_text(">chr\nACGT\n", encoding="ascii")
    mismatch = tmp_path / "mismatch.pkl"
    pam_scores = tmp_path / "pam.pkl"
    with mismatch.open("wb") as handle:
        pickle.dump({}, handle)
    with pam_scores.open("wb") as handle:
        pickle.dump({}, handle)
    return CrispritzResources(binary, pam, genome, mismatch, pam_scores)


def test_crispritz_process_timeout_and_failure_are_explicit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resources = _write_run_resources(tmp_path)
    candidate_item = candidate("gde_process", "A" * 20, 0.9, 100)

    def timeout(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise subprocess.TimeoutExpired("crispritz", 1)

    monkeypatch.setattr("app.design.offtarget._run_logged_command", timeout)
    with pytest.raises(RuntimeError, match="exceeded its execution timeout"):
        run_crispritz((candidate_item,), resources, tmp_path / "timeout", timeout_seconds=1)

    monkeypatch.setattr("app.design.offtarget._run_logged_command", lambda *args, **kwargs: 7)
    with pytest.raises(RuntimeError, match="exited with code 7"):
        run_crispritz((candidate_item,), resources, tmp_path / "failed")


def test_crispritz_missing_target_file_is_explicit(tmp_path: Path) -> None:
    resources = _write_run_resources(tmp_path)
    candidate_item = candidate("gde_missing", "A" * 20, 0.9, 100)

    with pytest.raises(RuntimeError, match="without a target file"):
        run_crispritz((candidate_item,), resources, tmp_path / "missing")


def test_native_tool_output_is_drained_into_a_bounded_tail(tmp_path: Path) -> None:
    import sys

    from app.design.offtarget import _run_logged_command

    log = tmp_path / "tool.log"
    code = "import os; os.write(1, b'x' * 200000); os.write(2, b'last-error'); raise SystemExit(7)"
    assert _run_logged_command([sys.executable, "-c", code], tmp_path, log, 5) == 7
    assert log.stat().st_size <= 32 * 1024
    assert log.read_bytes().endswith(b"last-error")


def test_silent_native_tool_is_terminated_on_timeout(tmp_path: Path) -> None:
    import sys

    from app.design.offtarget import _run_logged_command

    with pytest.raises(subprocess.TimeoutExpired):
        _run_logged_command([sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, tmp_path / "tool.log", 0.1)


def test_native_search_reports_only_safe_reference_names_from_split_output(tmp_path: Path) -> None:
    import sys

    from app.design.offtarget import _run_logged_command

    references = []
    code = (
        "import os, time; "
        "os.write(1, b'x' * 200000 + b'\\nunknown progress\\nANALYZING CHRO'); "
        "time.sleep(0.03); "
        "os.write(1, b'MOSOME chr1 (Total progress: 4.3%)\\n'); "
        "os.write(1, b'ANALYZING CHROMOSOME /private/path (Total progress: 50.0%)\\n'); "
        "os.write(1, b'ANALYZING CHROMOSOME chrY (Total progress: 100.0%)\\r\\n')"
    )
    log = tmp_path / "search.log"
    assert _run_logged_command([sys.executable, "-c", code], tmp_path, log, 5, on_reference=references.append) == 0
    assert references == ["chr1", "chrY"]  # The final reference is starting, not finished.
    assert log.stat().st_size <= 32 * 1024


def test_final_selection_happens_after_specificity_and_rejects_duplicate_loci() -> None:
    first = candidate("gde_first", "A" * 20, 0.95, 100)
    second = replace(candidate("gde_second", "C" * 20, 0.85, 140), local_rank=2, shortlist_rank=2)
    third = replace(candidate("gde_third", "G" * 20, 0.75, 180), local_rank=3, shortlist_rank=3)
    target = ResolvedTarget(
        input_value="MYH7",
        gene_id="ENSG00000092054",
        gene_symbol="MYH7",
        species=Species.HUMAN,
        tax_id=9606,
    )
    tss = TssPeak(
        peak_id="p1",
        source_build="hg19",
        source_chrom="chr14",
        source_start_0based=100,
        source_end_0based=101,
        source_strand="+",
        design_build="hg38",
        design_chrom="chr14",
        design_start_0based=100,
        design_end_0based=101,
        design_strand="+",
        liftover_status="unique_mapped",
        median_tpm=10.0,
        mean_tpm=10.0,
        maximum_tpm=10.0,
        detection_fraction=1.0,
        active=True,
    )
    candidate_set = RegulatoryCandidateSet(target, (tss,), (first, second, third), (first, second, third))

    result = finalize_selection(
        candidate_set,
        {
            first.sequence: specificity(first.sequence, 100, exact_sites=2),
            second.sequence: specificity(second.sequence, 90),
            third.sequence: specificity(third.sequence, 100),
        },
        guides_per_gene=1,
    )

    assert result.selected[0].candidate.id == "gde_second"
    rejected = next(item for item in result.evaluations if item.candidate.id == "gde_first")
    assert rejected.decision == "rejected"
    assert rejected.reason_codes == ("ADDITIONAL_EXACT_LOCUS",)
    assert result.backups[0].candidate.id == "gde_third"

    quota_result = finalize_selection(
        candidate_set,
        {
            first.sequence: specificity(first.sequence, 100),
            second.sequence: specificity(second.sequence, 90),
            third.sequence: specificity(third.sequence, 80),
        },
        guides_per_gene=4,
    )
    assert len(quota_result.selected) == 3
    assert len(quota_result.selected) < 4
