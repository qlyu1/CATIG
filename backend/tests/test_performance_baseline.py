from __future__ import annotations

import time
from pathlib import Path

from app.design.candidates import build_regulatory_shortlist
from app.design.fantom import TssPeak
from app.design.genome import IndexedFasta
from app.design.models import CrisprMode, ResolvedTarget, Species


def test_small_fixture_candidate_generation_stays_within_baseline(tmp_path: Path) -> None:
    sequence = "ACGTACGTACGTACGTACGTAGG" * 120
    header = ">chrTest\n"
    fasta_path = tmp_path / "genome.fa"
    fasta_path.write_text(f"{header}{sequence}\n", encoding="ascii")
    index_path = tmp_path / "genome.fa.fai"
    index_path.write_text(
        f"chrTest\t{len(sequence)}\t{len(header)}\t{len(sequence)}\t{len(sequence) + 1}\n",
        encoding="ascii",
    )
    genome = IndexedFasta(fasta_path, index_path)
    target = ResolvedTarget(
        input_value="MYH7",
        gene_id="ENSG00000092054",
        gene_symbol="MYH7",
        species=Species.HUMAN,
        tax_id=9606,
    )
    peak = TssPeak(
        peak_id="performance-p1",
        source_build="hg19",
        source_chrom="chrTest",
        source_start_0based=1_000,
        source_end_0based=1_001,
        source_strand="+",
        design_build="hg38",
        design_chrom="chrTest",
        design_start_0based=1_000,
        design_end_0based=1_001,
        design_strand="+",
        liftover_status="unique_mapped",
        median_tpm=50.0,
        mean_tpm=50.0,
        maximum_tpm=50.0,
        detection_fraction=1.0,
        active=True,
        selected=True,
    )

    started = time.perf_counter()
    result = build_regulatory_shortlist(
        genome,
        assembly="hg38",
        mode=CrisprMode.CRISPRI,
        target=target,
        tss_peak=peak,
        guides_per_gene=6,
    )
    elapsed = time.perf_counter() - started

    assert result.candidates
    assert result.shortlist
    # This is a deliberately generous CI guard for the small fixture, not a production SLA.
    assert elapsed < 5.0
    assert fasta_path.stat().st_size < 10_000
