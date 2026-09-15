"""Annotate overlap with other genes' TSS windows; this is not an effect predictor."""

import sqlite3
from bisect import bisect_left, bisect_right
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from app.design.candidates import MODE_WINDOWS, GuideCandidate
from app.design.models import CrisprMode, Organism


@dataclass(frozen=True)
class NeighboringTss:
    gene_id: str
    gene_symbol: str
    transcript_ids: tuple[str, ...]
    contig: str
    position_0based: int
    strand: str
    annotation_release: str


class RegulatoryContextIndex:
    """Task-local sorted annotation index, loaded once per requested contig."""

    def __init__(self, database_path: Path, organism: Organism):
        self.database_path = database_path
        self.species = organism.species.value
        self._contigs: dict[str, tuple[list[int], tuple[NeighboringTss, ...]]] = {}

    def _load(self, contig: str) -> tuple[list[int], tuple[NeighboringTss, ...]]:
        if contig in self._contigs:
            return self._contigs[contig]
        grouped: dict[tuple[str, str, int, str, str], set[str]] = defaultdict(set)
        with closing(sqlite3.connect(f"{self.database_path.resolve().as_uri()}?mode=ro", uri=True)) as connection:
            if not connection.execute("SELECT 1 FROM transcripts WHERE species=? LIMIT 1", (self.species,)).fetchone():
                raise ValueError("Transcript context annotation is unavailable for this species")
            for gene, symbol, transcript, start, end, strand, release in connection.execute(
                "SELECT t.gene_id,g.gene_symbol,t.transcript_id,t.start,t.end,t.strand,g.annotation_release "
                "FROM transcripts t JOIN genes g ON g.species=t.species AND g.gene_id=t.gene_id "
                "WHERE t.species=? AND t.chrom=?",
                (self.species, contig),
            ):
                if strand not in ("+", "-") or start < 0 or end <= start:
                    raise ValueError("Transcript context annotation contains invalid coordinates")
                position = start if strand == "+" else end - 1
                grouped[(gene, symbol, position, strand, release)].add(transcript)
        sites = tuple(
            sorted(
                (
                    NeighboringTss(gene, symbol, tuple(sorted(ids)), contig, pos, strand, release)
                    for (gene, symbol, pos, strand, release), ids in grouped.items()
                ),
                key=lambda site: (site.position_0based, site.gene_id, site.strand, site.transcript_ids),
            )
        )
        value = ([site.position_0based for site in sites], sites)
        self._contigs[contig] = value
        return value

    def overlaps(self, candidate: GuideCandidate, mode: CrisprMode) -> tuple[tuple[NeighboringTss, int], ...]:
        low, high = MODE_WINDOWS[mode]["standard"]
        center = (candidate.protospacer_start_0based + candidate.protospacer_end_0based) // 2
        positions, sites = self._load(candidate.contig)
        # Union of possible TSS positions on both strands; exact orientation
        # is checked below using the same midpoint convention as enumeration.
        start = center + min(-high, low)
        end = center + max(-low, high)
        overlaps = []
        for index in range(bisect_left(positions, start), bisect_right(positions, end)):
            site = sites[index]
            if site.gene_id.split(".")[0] == candidate.gene_id.split(".")[0]:
                continue
            relative = (center - site.position_0based) * (1 if site.strand == "+" else -1)
            if low <= relative <= high:
                overlaps.append((site, relative))
        return tuple(overlaps)
