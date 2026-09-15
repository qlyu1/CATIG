import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from app.design.candidates import MODE_WINDOWS
from app.design.models import CrisprMode, Organism
from app.design.regulatory_context import RegulatoryContextIndex
from tests.test_offtarget import candidate


@pytest.mark.parametrize("species,assembly", [("human", "hg38"), ("mouse", "mm10")])
@pytest.mark.parametrize("mode", [CrisprMode.CRISPRI, CrisprMode.CRISPRA])
@pytest.mark.parametrize("strand", ["+", "-"])
def test_transcript_window_boundaries_orientation_and_identity(tmp_path, species, assembly, mode, strand):
    database = tmp_path / "annotation.sqlite3"
    item = candidate("guide", "ACGT" * 5, 0.8, 990)
    low, high = MODE_WINDOWS[mode]["standard"]
    sign = 1 if strand == "+" else -1
    with closing(sqlite3.connect(database)) as conn:
        conn.executescript("""
            CREATE TABLE genes(species,gene_id,gene_symbol,annotation_release);
            CREATE TABLE transcripts(species,gene_id,transcript_id,chrom,start,end,strand);
        """)
        for gene, offset in [("LOW", low), ("HIGH", high), ("BEFORE", low - 1), ("AFTER", high + 1), (item.gene_id, 0)]:
            position = 1000 - sign * offset
            start, end = (position, position + 20) if strand == "+" else (position - 19, position + 1)
            conn.execute("INSERT INTO genes VALUES (?,?,?,?)", (species, gene, gene, "fixture-release"))
            conn.execute(
                "INSERT INTO transcripts VALUES (?,?,?,?,?,?,?)",
                (species, gene, gene + "-TX", "chr14", start, end, strand),
            )
        # Transcript isoforms sharing the same TSS form one evidence site.
        conn.execute(
            "INSERT INTO transcripts SELECT species,gene_id,'LOW-TX2',chrom,start,end,strand "
            "FROM transcripts WHERE gene_id='LOW'"
        )
        # Other species and contigs cannot create a positive result.
        conn.execute("INSERT INTO genes VALUES ('other','OTHER','OTHER','fixture-release')")
        conn.execute("INSERT INTO transcripts VALUES ('other','OTHER','OTHER-TX','chr14',1000,1020,'+')")
        conn.commit()
    index = RegulatoryContextIndex(database, Organism(species=species, assembly=assembly))
    overlaps = index.overlaps(item, mode)
    assert {site.gene_id: relative for site, relative in overlaps} == {"LOW": low, "HIGH": high}
    assert next(site for site, _ in overlaps if site.gene_id == "LOW").transcript_ids == ("LOW-TX", "LOW-TX2")
    assert all(site.annotation_release == "fixture-release" for site, _ in overlaps)
    assert index.overlaps(replace(item, gene_id=item.gene_id + ".2"), mode) == overlaps
    assert index.overlaps(replace(item, contig="chrEMPTY"), mode) == ()


def test_missing_annotation_does_not_look_like_no_overlap(tmp_path):
    index = RegulatoryContextIndex(tmp_path / "missing.sqlite3", Organism(species="human", assembly="hg38"))
    with pytest.raises(sqlite3.Error):
        index.overlaps(candidate("guide", "ACGT" * 5, 0.8, 100), CrisprMode.CRISPRI)
    assert not (tmp_path / "missing.sqlite3").exists()
