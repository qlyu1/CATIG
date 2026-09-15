from __future__ import annotations

from pathlib import Path

from app.design.candidates import (
    KnockoutGuideContext,
    build_knockout_shortlist,
    build_regulatory_shortlist,
    enumerate_spcas9_ngg,
    sequence_quality,
)
from app.design.fantom import TssPeak
from app.design.gene_catalog import CdsSegment, CodingTranscript, KnockoutTargetSelection
from app.design.genome import IndexedFasta, reverse_complement
from app.design.models import CrisprMode, ResolvedTarget, Species, TranscriptPolicy


def write_indexed_fasta(tmp_path: Path, sequence: str) -> IndexedFasta:
    fasta_path = tmp_path / "genome.fa"
    header = ">chrTest\n"
    fasta_path.write_text(f"{header}{sequence}\n", encoding="ascii")
    index_path = tmp_path / "genome.fa.fai"
    index_path.write_text(
        f"chrTest\t{len(sequence)}\t{len(header)}\t{len(sequence)}\t{len(sequence) + 1}\n",
        encoding="ascii",
    )
    return IndexedFasta(fasta_path, index_path)


def test_indexed_fasta_and_ngg_enumeration_cover_both_strands(tmp_path: Path) -> None:
    plus_guide = "ACGTACGTACGTACGTACGT"
    minus_template = "TGCATGCATGCATGCATGCA"
    sequence = f"AAAA{plus_guide}AGGAAAACCA{minus_template}AAAA"
    genome = write_indexed_fasta(tmp_path, sequence)

    loci = enumerate_spcas9_ngg(genome, "chrTest", 0, len(sequence))

    assert genome.fetch("chrTest", 4, 24) == plus_guide
    assert any(locus.sequence == plus_guide and locus.strand == "+" for locus in loci)
    assert any(locus.sequence == reverse_complement(minus_template) and locus.strand == "-" for locus in loci)


def test_regulatory_shortlist_stops_before_final_selection(tmp_path: Path) -> None:
    sequence = "AAAA" + "ACGTACGTACGTACGTACGTAGG" * 4 + "AAAA"
    genome = write_indexed_fasta(tmp_path, sequence)
    target = ResolvedTarget(
        input_value="MYH7",
        gene_id="ENSG00000092054",
        gene_symbol="MYH7",
        species=Species.HUMAN,
        tax_id=9606,
    )
    tss_peak = TssPeak(
        peak_id="p1",
        source_build="hg19",
        source_chrom="chrTest",
        source_start_0based=30,
        source_end_0based=31,
        source_strand="+",
        design_build="hg38",
        design_chrom="chrTest",
        design_start_0based=30,
        design_end_0based=31,
        design_strand="+",
        liftover_status="unique_mapped",
        median_tpm=100.0,
        mean_tpm=100.0,
        maximum_tpm=100.0,
        detection_fraction=1.0,
        active=True,
        active_rank=1,
        promoter_usage_fraction=1.0,
        selected=True,
    )

    result = build_regulatory_shortlist(
        genome,
        assembly="hg38",
        mode=CrisprMode.CRISPRI,
        target=target,
        tss_peak=tss_peak,
        guides_per_gene=2,
    )

    assert result.candidates
    assert result.shortlist
    assert all(candidate.off_target_status == "pending" for candidate in result.shortlist)
    assert all(candidate.shortlist_rank is not None for candidate in result.shortlist)
    assert all(not hasattr(candidate, "selected") for candidate in result.candidates)
    assert [candidate.local_rank for candidate in result.candidates] == list(range(1, len(result.candidates) + 1))


def test_sequence_quality_returns_stable_reason_codes() -> None:
    passed, reasons, score = sequence_quality("TTTTAAAAAAAAAAAAAAAA")

    assert passed is False
    assert reasons == ("GC_OUTSIDE_30_75", "POLY_T", "HOMOPOLYMER_5")
    assert 0.0 <= score <= 1.0


def test_knockout_shortlist_respects_transcription_direction_and_last_exon(
    tmp_path: Path,
) -> None:
    guide = "ACGTACGTACGTACGTACGT"
    sequence = "A" * 20 + guide + "AGG" + "A" * 30 + guide + "AGG" + "A" * 30
    genome = write_indexed_fasta(tmp_path, sequence)
    target = ResolvedTarget(
        input_value="TEST",
        gene_id="ENSG_TEST",
        gene_symbol="TEST",
        species=Species.HUMAN,
        tax_id=9606,
    )

    def selection(strand: str) -> KnockoutTargetSelection:
        coordinates = ((10, 60), (70, 120))
        ordered = coordinates if strand == "+" else tuple(reversed(coordinates))
        offset = 0
        segments = []
        for index, (start, end) in enumerate(ordered):
            segments.append(
                CdsSegment(
                    contig="chrTest",
                    start_0based=start,
                    end_0based=end,
                    strand=strand,  # type: ignore[arg-type]
                    exon_number=index + 1,
                    phase="0",
                    transcript_offset=offset,
                    is_last_coding_exon=index == 1,
                )
            )
            offset += end - start
        transcript = CodingTranscript(
            transcript_id=f"ENST_{strand}",
            transcript_type="protein_coding",
            contig="chrTest",
            strand=strand,  # type: ignore[arg-type]
            cds_length=offset,
            segments=tuple(segments),
        )
        return KnockoutTargetSelection(
            gene_id=target.gene_id,
            gene_symbol=target.gene_symbol,
            policy=TranscriptPolicy.CANONICAL_PREFERRED,
            status="selected",
            selection_method="longest_cds_fallback",
            annotated_transcript_count=1,
            coding_transcript_count=1,
            selected_transcripts=(transcript,),
        )

    plus = build_knockout_shortlist(
        genome,
        assembly="hg38",
        target=target,
        selection=selection("+"),
        guides_per_gene=1,
        avoid_last_exon=True,
    )
    minus = build_knockout_shortlist(
        genome,
        assembly="hg38",
        target=target,
        selection=selection("-"),
        guides_per_gene=1,
        avoid_last_exon=True,
    )

    plus_contexts = [
        candidate.targeting_context
        for candidate in plus.candidates
        if isinstance(candidate.targeting_context, KnockoutGuideContext)
    ]
    minus_contexts = [
        candidate.targeting_context
        for candidate in minus.candidates
        if isinstance(candidate.targeting_context, KnockoutGuideContext)
    ]
    assert any(context.cds_region == "early" for context in plus_contexts)
    assert any(context.cds_region == "early" for context in minus_contexts)
    assert any("LAST_EXON_ONLY" in candidate.reason_codes for candidate in plus.candidates)
    assert any("LAST_EXON_ONLY" in candidate.reason_codes for candidate in minus.candidates)
    assert all("LAST_EXON_ONLY" not in candidate.reason_codes for candidate in (*plus.shortlist, *minus.shortlist))
