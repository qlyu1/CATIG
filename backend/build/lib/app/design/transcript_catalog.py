"""Read-only, assembly-specific transcript TSS evidence built with the references."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from app.design.catalog_db import catalog_connection
from app.design.fantom_identity import FantomIdentityConflict, describe_identity_conflicts
from app.design.models import Organism, ResolvedTarget


class TranscriptCatalogUnavailable(RuntimeError):
    """Reference preparation has not supplied the required annotation source."""


class FantomIdentityAmbiguous(ValueError):
    """A peak's stable identifiers resolve to conflicting genes."""

    def __init__(self, conflicts: tuple[FantomIdentityConflict, ...]):
        super().__init__("Conflicting FANTOM gene associations require review")
        self.conflicts = conflicts


@dataclass(frozen=True)
class FantomIdentityLookup:
    peak_ids: tuple[str, ...]
    ambiguous_count: int
    rejected_count: int


@dataclass(frozen=True)
class TranscriptTss:
    source: str
    release: str
    gene_id: str
    transcript_id: str
    refseq_transcript_id: str | None
    assembly: str
    contig: str
    position_0based: int
    strand: str
    mapping_method: str


@dataclass(frozen=True)
class TranscriptLookup:
    record: TranscriptTss | None
    attempts: tuple[tuple[str, str], ...]


class TranscriptCatalog:
    def __init__(self, database_path: Path, *, connection: sqlite3.Connection | None = None):
        self.database_path = database_path
        self._shared_connection = connection
        self._tables: set[str] | None = None
        self._sources: dict[tuple[str, str, str], sqlite3.Row | None] = {}

    def fantom_identity(self, target: ResolvedTarget) -> FantomIdentityLookup:
        try:
            with catalog_connection(self.database_path, self._shared_connection) as connection:
                rows = connection.execute(
                    "SELECT peak_id,status FROM fantom_gene_peaks WHERE species=? AND gene_id=? ORDER BY peak_id",
                    (target.species.value, target.gene_id.split(".")[0]),
                ).fetchall()
                if any(status not in {"ready", "ambiguous", "rejected"} for _, status in rows):
                    raise TranscriptCatalogUnavailable("Unexpected FANTOM identity status")
                ready = tuple(peak for peak, status in rows if status == "ready")
                ambiguous = sum(status == "ambiguous" for _, status in rows)
                rejected = sum(status == "rejected" for _, status in rows)
                if not ready and ambiguous:
                    raise FantomIdentityAmbiguous(describe_identity_conflicts(
                        connection, target.species.value, target.gene_id.split(".")[0], ambiguous,
                    ))
        except (sqlite3.Error, OSError) as error:
            raise TranscriptCatalogUnavailable("Rebuild references with the FANTOM identity bridge") from error
        return FantomIdentityLookup(ready, ambiguous, rejected)

    def select(self, organism: Organism, target: ResolvedTarget) -> TranscriptLookup:
        try:
            return self._select(organism, target)
        except (sqlite3.Error, OSError) as error:
            raise TranscriptCatalogUnavailable("Transcript annotation database is unavailable") from error

    def _select(self, organism: Organism, target: ResolvedTarget) -> TranscriptLookup:
        primary = "mane_select" if organism.species.value == "human" else "refseq_select"
        canonical = "gencode_canonical" if organism.species.value == "human" else "ensembl_canonical"
        attempts: list[tuple[str, str]] = []
        with catalog_connection(self.database_path, self._shared_connection) as connection:
            tables = self._tables
            if tables is None:
                tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if self._shared_connection is not None:
                    self._tables = tables
            if not {"transcript_tss", "transcript_tss_sources"}.issubset(tables):
                raise TranscriptCatalogUnavailable("Rebuild reference data with transcript TSS sources")
            for source in (primary, canonical):
                key = (organism.species.value, source, organism.assembly.value)
                if key in self._sources:
                    metadata = self._sources[key]
                else:
                    metadata = connection.execute(
                        "SELECT * FROM transcript_tss_sources WHERE species=? AND source=? AND assembly=?", key,
                    ).fetchone()
                    if self._shared_connection is not None:
                        self._sources[key] = metadata
                if metadata is None or metadata["status"] != "ready":
                    raise TranscriptCatalogUnavailable(f"Transcript source is unavailable: {source}")
                rows = connection.execute(
                    "SELECT * FROM transcript_tss WHERE species=? AND assembly=? AND source=? AND gene_id=? "
                    "ORDER BY transcript_id",
                    (organism.species.value, organism.assembly.value, source, target.gene_id.split(".")[0]),
                ).fetchall()
                if not rows:
                    attempts.append((source, "not_annotated"))
                    continue
                if len(rows) != 1:
                    attempts.append((source, "ambiguous"))
                    continue
                row = rows[0]
                if row["status"] != "ready":
                    attempts.append((source, row["status"]))
                    continue
                attempts.append((source, "selected"))
                return TranscriptLookup(
                    TranscriptTss(
                        source=source,
                        release=metadata["release"],
                        gene_id=row["gene_id"],
                        transcript_id=row["transcript_id"],
                        refseq_transcript_id=row["refseq_transcript_id"],
                        assembly=row["assembly"],
                        contig=row["contig"],
                        position_0based=row["position_0based"],
                        strand=row["strand"],
                        mapping_method=row["mapping_method"],
                    ),
                    tuple(attempts),
                )
        return TranscriptLookup(None, tuple(attempts))
