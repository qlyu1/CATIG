from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import AbstractContextManager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from app.design.bed import BedTss, parse_tss_bed
from app.design.catalog_db import catalog_connection
from app.design.models import ExpressionContextGroup, ExpressionDataSource, Species, TssPolicy

TssSelectionStatus = Literal[
    "selected", "no_annotated_peak", "no_active_tss", "invalid_tss_mapping", "invalid_expression_evidence"
]


@dataclass(frozen=True)
class FantomContext:
    species: Species
    context_id: str
    display_name: str
    sample_indices: tuple[int, ...]
    sample_ids: tuple[str, ...]
    replicate_count: int
    group: ExpressionContextGroup


@dataclass(frozen=True)
class TssPeak:
    peak_id: str
    source_build: str
    source_chrom: str
    source_start_0based: int
    source_end_0based: int
    source_strand: str
    design_build: str
    design_chrom: str
    design_start_0based: int
    design_end_0based: int
    design_strand: str
    liftover_status: str
    median_tpm: float | None
    mean_tpm: float | None
    maximum_tpm: float | None
    detection_fraction: float | None
    active: bool
    active_rank: int | None = None
    promoter_usage_fraction: float | None = None
    selected: bool = False


@dataclass(frozen=True)
class TssSelection:
    gene_symbol: str
    context: FantomContext
    status: TssSelectionStatus
    peaks: tuple[TssPeak, ...]
    selected_peaks: tuple[TssPeak, ...]


class FantomCatalog:
    """Read-only context and expression evidence access over the local FANTOM5 snapshot."""

    def __init__(self, database_path: Path, matrix_path: Path, *, connection: sqlite3.Connection | None = None):
        self._shared_connection = connection
        self._contexts: dict[tuple[Species, str], FantomContext] = {}
        self._bed_text: str | None = None
        self._bed_by_gene: dict[str, list[BedTss]] = {}
        self.database_path = Path(database_path).resolve()
        self.matrix_path = Path(matrix_path).resolve()
        if not self.database_path.is_file():
            raise FileNotFoundError(f"FANTOM5 catalog is unavailable: {self.database_path}")
        if not self.matrix_path.is_file():
            raise FileNotFoundError(f"FANTOM5 matrix is unavailable: {self.matrix_path}")
        self._expression_matrix: NDArray[np.float32] | None = None

    def search_contexts(
        self,
        species: Species,
        *,
        query: str = "",
        limit: int = 2_000,
    ) -> tuple[FantomContext, ...]:
        normalized_query = query.strip()
        bounded_limit = max(1, min(limit, 2_000))
        with self._connection() as connection:
            if normalized_query:
                rows = connection.execute(
                    """
                    SELECT * FROM contexts
                    WHERE species = ?
                      AND (display_name LIKE ? COLLATE NOCASE OR context_id LIKE ? COLLATE NOCASE)
                    ORDER BY CASE
                               WHEN display_name LIKE ? COLLATE NOCASE
                                 OR context_id LIKE ? COLLATE NOCASE
                               THEN 0 ELSE 1
                             END,
                             replicate_count DESC, display_name
                    LIMIT ?
                    """,
                    (
                        species.value,
                        f"%{normalized_query}%",
                        f"%{normalized_query}%",
                        f"{normalized_query}%",
                        f"{normalized_query}%",
                        bounded_limit,
                    ),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT * FROM contexts
                    WHERE species = ?
                    ORDER BY replicate_count DESC, display_name
                    LIMIT ?
                    """,
                    (species.value, bounded_limit),
                ).fetchall()
        return tuple(self._context_from_row(row) for row in rows)

    def select_tss(
        self,
        species: Species,
        gene_symbol: str,
        context_id: str,
        *,
        policy: TssPolicy,
        minimum_tpm: float,
        minimum_detection_fraction: float,
        data_source: ExpressionDataSource = ExpressionDataSource.FANTOM5,
        matched_sample_ids: tuple[str, ...] = (),
        include_alternative_tss: bool = False,
        custom_tss_bed: str | None = None,
        peak_ids: tuple[str, ...] | None = None,
    ) -> TssSelection:
        """Select context-specific or user-defined TSS evidence.

        ``data_source`` is retained in the task specification for provenance.
        A custom source uses the selected local context and,
        when supplied, the explicitly matched sample subset.
        """
        context = self._get_context(species, context_id)
        if matched_sample_ids:
            context = self._context_for_samples(context, matched_sample_ids)
        if policy is TssPolicy.USER_DEFINED:
            return self._select_user_defined_tss(
                species,
                gene_symbol,
                context,
                custom_tss_bed or "",
                include_alternative_tss=include_alternative_tss,
            )
        with self._connection() as connection:
            if peak_ids is None:
                rows = connection.execute(
                    "SELECT * FROM peaks WHERE species=? AND gene_symbol=? COLLATE NOCASE ORDER BY peak_id",
                    (species.value, gene_symbol),
                ).fetchall()
            else:
                rows = []
                for offset in range(0, len(peak_ids), 500):
                    batch = peak_ids[offset : offset + 500]
                    rows.extend(
                        connection.execute(
                            f"SELECT * FROM peaks WHERE species=? AND peak_id IN ({','.join('?' for _ in batch)}) "
                            "ORDER BY peak_id",
                            (species.value, *batch),
                        ).fetchall()
                    )
        if not rows:
            return TssSelection(gene_symbol, context, "no_annotated_peak", (), ())

        matrix_rows = [int(row["matrix_row"]) for row in rows]
        values = np.asarray(
            self._matrix()[np.ix_(matrix_rows, context.sample_indices)],
            dtype=np.float64,
        )
        finite_values = bool(np.isfinite(values).all())
        with np.errstate(all="ignore"):
            # Prepared matrices are normally finite. Avoid NumPy's masked-array
            # median machinery on this common path; retain NaN handling exactly.
            medians = np.median(values, axis=1) if finite_values else np.nanmedian(values, axis=1)
            means = np.mean(values, axis=1) if finite_values else np.nanmean(values, axis=1)
            maxima = np.max(values, axis=1) if finite_values else np.nanmax(values, axis=1)
            detection = np.mean(values >= minimum_tpm, axis=1)

        peaks: list[TssPeak] = []
        for index, row in enumerate(rows):
            median = _finite_number(medians[index])
            detection_fraction = _finite_number(detection[index])
            uniquely_mapped = row["liftover_status"] == "unique_mapped"
            has_design_coordinate = all(
                row[field] is not None for field in ("target_chrom", "target_start", "target_end", "target_strand")
            )
            active = bool(
                uniquely_mapped
                and has_design_coordinate
                and median is not None
                and median >= minimum_tpm
                and detection_fraction is not None
                and detection_fraction >= minimum_detection_fraction
            )
            peaks.append(
                TssPeak(
                    peak_id=row["peak_id"],
                    source_build=row["source_build"],
                    source_chrom=row["chrom"],
                    source_start_0based=int(row["summit_start"]),
                    source_end_0based=int(row["summit_end"]),
                    source_strand=row["strand"],
                    design_build=row["target_build"],
                    design_chrom=row["target_chrom"] or "",
                    design_start_0based=int(row["target_start"] or 0),
                    design_end_0based=int(row["target_end"] or 0),
                    design_strand=row["target_strand"] or row["strand"],
                    liftover_status=row["liftover_status"],
                    median_tpm=median,
                    mean_tpm=_finite_number(means[index]),
                    maximum_tpm=_finite_number(maxima[index]),
                    detection_fraction=detection_fraction,
                    active=active,
                )
            )

        active_peaks = sorted(
            (peak for peak in peaks if peak.active),
            key=lambda peak: (peak.median_tpm or 0.0, peak.mean_tpm or 0.0, peak.peak_id),
            reverse=True,
        )
        total_activity = sum(peak.median_tpm or 0.0 for peak in active_peaks)
        ranked = [
            replace(
                peak,
                active_rank=rank,
                promoter_usage_fraction=(peak.median_tpm or 0.0) / total_activity if total_activity else 0.0,
            )
            for rank, peak in enumerate(active_peaks, start=1)
        ]
        selected_count = 1 if policy is TssPolicy.DOMINANT_ACTIVE and not include_alternative_tss else len(ranked)
        selected_ids = {peak.peak_id for peak in ranked[:selected_count]}
        ranked_by_id = {peak.peak_id: peak for peak in ranked}
        finalized = tuple(
            replace(ranked_by_id.get(peak.peak_id, peak), selected=peak.peak_id in selected_ids) for peak in peaks
        )
        selected = tuple(peak for peak in finalized if peak.selected)
        status: TssSelectionStatus = "selected" if selected else "no_active_tss"
        if not selected:
            # Missing coordinates/data are not evidence of low activity. Preserve
            # these failures even when other peaks have valid but low signals.
            if not finite_values:
                status = "invalid_expression_evidence"
            elif any(
                row["liftover_status"] != "unique_mapped"
                or any(row[field] is None for field in ("target_chrom", "target_start", "target_end", "target_strand"))
                for row in rows
            ):
                status = "invalid_tss_mapping"
        ordered = tuple(
            sorted(
                finalized,
                key=lambda peak: (
                    not peak.selected,
                    not peak.active,
                    -(peak.median_tpm or 0.0),
                    peak.peak_id,
                ),
            )
        )
        return TssSelection(gene_symbol, context, status, ordered, selected)

    def _context_for_samples(
        self,
        context: FantomContext,
        sample_ids: tuple[str, ...],
    ) -> FantomContext:
        requested = tuple(dict.fromkeys(item.strip() for item in sample_ids if item.strip()))
        index_by_id = dict(zip(context.sample_ids, context.sample_indices, strict=True))
        missing = tuple(item for item in requested if item not in index_by_id)
        if missing:
            raise LookupError(
                "requested samples are not part of the selected FANTOM5 context: " + ", ".join(missing[:5])
            )
        indices = tuple(index_by_id[item] for item in requested)
        return replace(context, sample_indices=indices, sample_ids=requested, replicate_count=len(requested))

    def _select_user_defined_tss(
        self,
        species: Species,
        gene_symbol: str,
        context: FantomContext,
        bed_text: str,
        *,
        include_alternative_tss: bool,
    ) -> TssSelection:
        """Select TSS coordinates from a bounded BED-text override.

        The API accepts BED text in the immutable specification rather than a
        server filesystem path,
        so a task remains portable and cannot read arbitrary files.
        """

        build = "hg38" if species is Species.HUMAN else "mm10"
        peaks: list[TssPeak] = []
        for record in self._custom_records(bed_text, gene_symbol):
            chrom, start, end, strand = record.contig, record.start, record.end, record.strand
            digest = hashlib.sha256(repr(record).encode()).hexdigest()[:16]
            peaks.append(
                TssPeak(
                    peak_id=f"custom:{digest}",
                    source_build=build,
                    source_chrom=chrom,
                    source_start_0based=start,
                    source_end_0based=end,
                    source_strand=strand,
                    design_build=build,
                    design_chrom=chrom,
                    design_start_0based=start if strand == "+" else end - 1,
                    design_end_0based=start + 1 if strand == "+" else end,
                    design_strand=strand,
                    liftover_status="user_defined",
                    median_tpm=None,
                    mean_tpm=None,
                    maximum_tpm=None,
                    detection_fraction=None,
                    active=True,
                )
            )

        if not peaks:
            return TssSelection(gene_symbol, context, "no_active_tss", (), ())
        ordered_peaks = tuple(
            replace(
                peak,
                active_rank=index,
                promoter_usage_fraction=1.0 / len(peaks),
                selected=include_alternative_tss or index == 1,
            )
            for index, peak in enumerate(peaks, start=1)
        )
        selected = tuple(peak for peak in ordered_peaks if peak.selected)
        return TssSelection(gene_symbol, context, "selected", ordered_peaks, selected)

    def _custom_records(self, text: str, symbol: str) -> tuple[BedTss, ...] | list[BedTss]:
        if self._shared_connection is None:
            return tuple(record for record in parse_tss_bed(text) if _bed_name_matches_gene(record.name, symbol))
        if self._bed_text != text:
            by_gene: dict[str, list[BedTss]] = {}
            for record in parse_tss_bed(text):
                for token in {token.casefold() for token in re.split(r"[|,;:=\s]+", record.name) if token}:
                    by_gene.setdefault(token, []).append(record)
            self._bed_by_gene = by_gene
            self._bed_text = text
        return self._bed_by_gene.get(symbol.casefold(), [])

    def _get_context(self, species: Species, context_id: str) -> FantomContext:
        key = (species, context_id)
        if self._shared_connection is not None and key in self._contexts:
            return self._contexts[key]
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM contexts WHERE species = ? AND context_id = ?",
                (species.value, context_id),
            ).fetchone()
        if row is None:
            raise LookupError(f"FANTOM5 context was not found: {context_id}")
        context = self._context_from_row(row)
        if self._shared_connection is not None:
            self._contexts[key] = context
        return context

    def _context_from_row(self, row: sqlite3.Row) -> FantomContext:
        return FantomContext(
            species=Species(row["species"]),
            context_id=row["context_id"],
            display_name=row["display_name"],
            sample_indices=tuple(json.loads(row["sample_indices_json"])),
            sample_ids=tuple(json.loads(row["sample_ids_json"])),
            replicate_count=int(row["replicate_count"]),
            group=classify_context_group(row["display_name"]),
        )

    def _connection(self) -> AbstractContextManager[sqlite3.Connection]:
        return catalog_connection(self.database_path, self._shared_connection)

    def _matrix(self) -> NDArray[np.float32]:
        if self._expression_matrix is None:
            self._expression_matrix = np.asarray(
                np.load(self.matrix_path, mmap_mode="r"),
                dtype=np.float32,
            )
        return self._expression_matrix


def _finite_number(value: np.float64) -> float | None:
    return round(float(value), 6) if np.isfinite(value) else None


def _bed_name_matches_gene(name: str, gene_symbol: str) -> bool:
    normalized_gene = gene_symbol.casefold()
    tokens = {token.casefold() for token in re.split(r"[|,;:=\s]+", name) if token}
    return normalized_gene in tokens


_CELL_LINE_PATTERN = re.compile(
    r"(?:\b293(?:t|sl[a-z]*)?\b|\bhela\b|\bhek(?:-?293)?\b|\bk562\b|\bmcf-?7\b|\bu2os\b|"
    r"\bu87\b|\ba549\b|\bhct116\b|\bhuh7\b|\bjurkat\b|\bthp-?1\b|\bpc-?3\b|"
    r"\bcell[- ]line\b|immortal|carcinoma|leukemia|melanoma|lymphoblastoid|cancer)\b",
    re.IGNORECASE,
)
_TISSUE_PATTERN = re.compile(
    r"\b(?:tissue|organ|heart|brain|muscle|liver|kidney|lung|skin|blood|spleen|bone(?:[- ]marrow)?|"
    r"retina|placenta|testis|ovary|colon|intestin(?:e|al)|adipose|thymus|pancreas|prostate|stomach|"
    r"esophagus|uterus|cerebellum|hippocampus|pituitary|aorta|artery|vein)\b",
    re.IGNORECASE,
)
_PRIMARY_CELL_PATTERN = re.compile(
    r"\b(?:cell|cells|fibroblast\w*|macrophage\w*|monocyte\w*|lymphocyte\w*|neuron\w*|myocyte\w*|"
    r"endothelial\w*|epithelial\w*|stem|myoblast\w*|hepatocyte\w*|keratinocyte\w*|astrocyte\w*|"
    r"microglia\w*|platelet\w*|megakaryocyte\w*|osteoblast\w*|cardiomyocyte\w*|mesenchymal)\b",
    re.IGNORECASE,
)


def classify_context_group(display_name: str) -> ExpressionContextGroup:
    """Assign a stable presentation group from the FANTOM5 display name."""

    if _CELL_LINE_PATTERN.search(display_name):
        return ExpressionContextGroup.CELL_LINE
    if _TISSUE_PATTERN.search(display_name):
        return ExpressionContextGroup.TISSUE
    if _PRIMARY_CELL_PATTERN.search(display_name):
        return ExpressionContextGroup.PRIMARY_CELL
    return ExpressionContextGroup.OTHER
