from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from collections.abc import Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

from pydantic import ValidationError

from app.design.catalog_db import catalog_connection
from app.design.models import (
    Organism,
    ResolvedTarget,
    Species,
    TargetInputSource,
    TranscriptPolicy,
)

# Parentheses are part of official mouse symbols, e.g. Gt(ROSA)26Sor.
GENE_INPUT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:()-]{0,127}$")
MITOCHONDRIAL_TARGET_UNSUPPORTED = "MITOCHONDRIAL_TARGET_UNSUPPORTED"
GeneResolutionStatus = Literal["resolved", "ambiguous", "not_found", "invalid", "error"]


@dataclass(frozen=True)
class GeneResolutionResult:
    input_value: str
    status: GeneResolutionStatus
    candidates: tuple[ResolvedTarget, ...]


@dataclass(frozen=True)
class GeneLookup:
    species: Species
    matches: dict[str, list[tuple[str, str]]]

    def resolve_many(
        self, items: Sequence[tuple[str, TargetInputSource, int | None]],
    ) -> tuple[GeneResolutionResult, ...]:
        results: list[GeneResolutionResult] = []
        for value, source, source_row in items:
            if not GENE_INPUT_PATTERN.fullmatch(value.strip()):
                results.append(GeneResolutionResult(value, "invalid", ()))
                continue
            key = value.strip().lower()
            rows = sorted(self.matches.get(key, []), key=lambda row: (row[0].lower() != key, row[0]))[:20]
            try:
                candidates = tuple(
                    ResolvedTarget(
                        input_value=value, gene_id=gene_id, gene_symbol=symbol, species=self.species,
                        tax_id=9606 if self.species is Species.HUMAN else 10090, source=source, source_row=source_row,
                    )
                    for gene_id, symbol in rows
                )
            except ValidationError:
                results.append(GeneResolutionResult(value, "error", ()))
                continue
            status: GeneResolutionStatus = (
                "resolved" if len(candidates) == 1 else "ambiguous" if candidates else "not_found"
            )
            results.append(GeneResolutionResult(value, status, candidates))
        return tuple(results)


@dataclass(frozen=True)
class CdsSegment:
    contig: str
    start_0based: int
    end_0based: int
    strand: Literal["+", "-"]
    exon_number: int | None
    phase: str | None
    transcript_offset: int
    is_last_coding_exon: bool

    @property
    def length(self) -> int:
        return self.end_0based - self.start_0based


@dataclass(frozen=True)
class CodingTranscript:
    transcript_id: str
    transcript_type: str
    contig: str
    strand: Literal["+", "-"]
    cds_length: int
    segments: tuple[CdsSegment, ...]


KnockoutSelectionStatus = Literal["selected", "no_coding_cds"]
TranscriptSelectionMethod = Literal["all_coding_transcripts", "longest_cds_fallback"]


@dataclass(frozen=True)
class KnockoutTargetSelection:
    gene_id: str
    gene_symbol: str
    policy: TranscriptPolicy
    status: KnockoutSelectionStatus
    selection_method: TranscriptSelectionMethod
    annotated_transcript_count: int
    coding_transcript_count: int
    selected_transcripts: tuple[CodingTranscript, ...]


class GeneCatalog:
    """Exact, species-scoped identifier lookup backed by the local GENCODE catalog."""

    def __init__(self, database_path: Path, *, connection: sqlite3.Connection | None = None):
        self._shared_connection = connection
        self.database_path = Path(database_path).resolve()
        if not self.database_path.is_file():
            raise FileNotFoundError(f"gene catalog is unavailable: {self.database_path}")

    def resolve(
        self,
        value: str,
        *,
        species: Species,
        source: TargetInputSource,
        source_row: int | None,
    ) -> GeneResolutionResult:
        return self.resolve_many([(value, source, source_row)], species=species)[0]

    def resolve_many(
        self,
        items: Sequence[tuple[str, TargetInputSource, int | None]],
        *,
        species: Species,
    ) -> tuple[GeneResolutionResult, ...]:
        return self.load_lookup(species).resolve_many(items)

    def load_lookup(self, species: Species) -> GeneLookup:
        """A request-scoped lookup, reused for local and protein-name matching."""
        matches: dict[str, list[tuple[str, str]]] = defaultdict(list)
        with self._connection() as connection:
            for row in connection.execute(
                "SELECT gene_id, gene_symbol FROM genes WHERE species = ?", (species.value,),
            ):
                gene_id, symbol = str(row["gene_id"]), str(row["gene_symbol"])
                for key in {gene_id.lower(), symbol.lower()}:
                    matches[key].append((gene_id, symbol))
        return GeneLookup(species, matches)

    def mitochondrial_gene_ids(self, organism: Organism) -> frozenset[str]:
        """Use the pinned assembly's gene contigs, never symbol/function prefixes.

        One species-scoped query per request also covers noncoding mitochondrial
        genes. Nuclear mitochondrial genes and NUMTs remain nuclear targets.
        """
        accession = {"hg38": "nc_012920", "mm10": "nc_005089"}[organism.assembly.value]
        aliases = ("chrm", "chrmt", "m", "mt", accession, f"{accession}.1")
        with self._connection() as connection:
            return frozenset(str(row["gene_id"]) for row in connection.execute(
                "SELECT gene_id FROM genes WHERE species = ? AND lower(trim(chrom)) IN (?,?,?,?,?,?)",
                (organism.species.value, *aliases),
            ))

    def select_knockout_transcripts(
        self,
        target: ResolvedTarget,
        *,
        species: Species,
        policy: TranscriptPolicy,
    ) -> KnockoutTargetSelection:
        """Select protein-coding transcript CDS in stable transcript order.

        The current compact catalog does not carry MANE or GENCODE canonical tags. The
        canonical-preferred policy therefore uses the longest CDS with transcript ID as
        a deterministic tie-breaker and records that fallback in the returned evidence.
        """

        with self._connection() as connection:
            annotated_transcript_count = int(
                connection.execute(
                    """
                    SELECT COUNT(*)
                    FROM transcripts
                    WHERE species = ?
                      AND gene_symbol = ? COLLATE NOCASE
                      AND gene_id = ?
                    """,
                    (species.value, target.gene_symbol, target.gene_id),
                ).fetchone()[0]
            )
            rows = connection.execute(
                """
                SELECT
                    c.transcript_id,
                    t.transcript_type,
                    c.chrom,
                    c.start,
                    c.end,
                    c.strand,
                    c.exon_number,
                    c.phase
                FROM cds AS c
                JOIN transcripts AS t
                  ON t.species = c.species AND t.transcript_id = c.transcript_id
                WHERE c.species = ?
                  AND c.gene_symbol = ? COLLATE NOCASE
                  AND c.gene_id = ?
                  AND t.transcript_type = 'protein_coding'
                ORDER BY c.transcript_id, c.start, c.end
                """,
                (species.value, target.gene_symbol, target.gene_id),
            ).fetchall()

        grouped: dict[str, list[sqlite3.Row]] = defaultdict(list)
        for row in rows:
            grouped[str(row["transcript_id"])].append(row)
        transcripts = tuple(
            self._coding_transcript(transcript_id, transcript_rows)
            for transcript_id, transcript_rows in grouped.items()
        )
        ranked = tuple(sorted(transcripts, key=lambda item: (-item.cds_length, item.transcript_id)))
        method: TranscriptSelectionMethod = (
            "all_coding_transcripts" if policy is TranscriptPolicy.ALL_CODING else "longest_cds_fallback"
        )
        selected = ranked if policy is TranscriptPolicy.ALL_CODING else ranked[:1]
        return KnockoutTargetSelection(
            gene_id=target.gene_id,
            gene_symbol=target.gene_symbol,
            policy=policy,
            status="selected" if selected else "no_coding_cds",
            selection_method=method,
            annotated_transcript_count=annotated_transcript_count,
            coding_transcript_count=len(ranked),
            selected_transcripts=selected,
        )

    @staticmethod
    def _coding_transcript(
        transcript_id: str,
        rows: list[sqlite3.Row],
    ) -> CodingTranscript:
        raw_strand = str(rows[0]["strand"])
        if raw_strand not in {"+", "-"}:
            raise ValueError(f"transcript {transcript_id} has an invalid strand")
        strand = cast(Literal["+", "-"], raw_strand)
        ordered_rows = sorted(
            rows,
            key=lambda row: (int(row["start"]), int(row["end"])),
            reverse=strand == "-",
        )
        segments: list[CdsSegment] = []
        offset = 0
        for index, row in enumerate(ordered_rows):
            start = int(row["start"])
            end = int(row["end"])
            if start < 0 or end <= start:
                raise ValueError(f"transcript {transcript_id} has invalid CDS coordinates")
            segment = CdsSegment(
                contig=str(row["chrom"]),
                start_0based=start,
                end_0based=end,
                strand=strand,
                exon_number=(int(row["exon_number"]) if row["exon_number"] is not None else None),
                phase=str(row["phase"]) if row["phase"] is not None else None,
                transcript_offset=offset,
                is_last_coding_exon=index == len(ordered_rows) - 1,
            )
            segments.append(segment)
            offset += segment.length
        return CodingTranscript(
            transcript_id=transcript_id,
            transcript_type=str(rows[0]["transcript_type"]),
            contig=str(rows[0]["chrom"]),
            strand=strand,
            cds_length=offset,
            segments=tuple(segments),
        )

    def _connection(self) -> AbstractContextManager[sqlite3.Connection]:
        return catalog_connection(self.database_path, self._shared_connection)
