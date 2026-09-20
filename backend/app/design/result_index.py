"""Immutable, task-local result index and CSV projections; no algorithm decisions."""

from __future__ import annotations

import csv
import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

from app.design.gene_catalog import MITOCHONDRIAL_TARGET_UNSUPPORTED
from app.design.models import DesignSpecification
from app.design.results import (
    DesignResultDocument,
    GeneDesignResult,
    GeneResultPage,
    GeneResultRow,
    GuideResult,
    ResultOverview,
)

INDEX_VERSION = 1
SUMMARY_FIELDS = [
    "library_id",
    "input_id",
    "gene_symbol",
    "target_gene",
    "status",
    "selected_guide_count",
    "guide_id",
    "spacer_20nt",
    "pam",
    "cfd_specificity_score",
    "mit_specificity_score",
    "evidence_source",
    "reason",
    "reason_description",
    "fallback_reason",
]
DETAIL_FIELDS = [
    "library_id",
    "input_id",
    "gene_symbol",
    "target_gene",
    "gene_status",
    "guide_id",
    "decision",
    "selection_rank",
    "backup_rank",
    "spacer_20nt",
    "pam",
    "assembly",
    "contig",
    "protospacer_start_0based",
    "protospacer_end_0based_exclusive",
    "strand",
    "gc_fraction",
    "sequence_activity_score",
    "local_rank_score",
    "final_rank_score",
    "specificity_status",
    "cfd_specificity_score",
    "mit_specificity_score",
    "mit_risk_sum",
    "maximum_off_target_mit",
    "candidate_pool_rank",
    "position_bin_id",
    "position_bin_start_bp",
    "position_bin_end_bp",
    "position_bin_rank",
    "position_selection_round",
    "qc_passed",
    "stage_b_bin_id",
    "final_selection_phase",
    "cfd_risk_sum",
    "maximum_off_target_cfd",
    "exact_additional_loci",
    "mismatch_site_counts",
    "maximum_mismatches",
    "target_kind",
    "tss_source",
    "tss_annotation_release",
    "tss_position_0based",
    "relative_to_tss_bp",
    "tss_transcript_id",
    "tss_refseq_transcript_id",
    "tss_median_tpm",
    "tss_fallback_reason",
    "transcript_ids",
    "transcript_coverage_fraction",
    "relative_cds_position",
    "cds_region",
    "last_exon_fraction",
    "regulatory_context_status",
    "overlapping_gene_ids",
    "reason_codes",
    "mode",
    "algorithm_profile_id",
    "algorithm_profile_version",
    "reference_release_id",
]


def connect_index(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def write_result_index(path: Path, specification: DesignSpecification, result: DesignResultDocument) -> None:
    """Index each gene's bounded Stage A pool, including QC failures for the drawer."""
    inputs = {target.gene_id: target.input_value for target in specification.targets}
    genes = {gene.gene_id: gene for gene in result.genes}
    overview = ResultOverview(
        task_id=result.task_id,
        summary=result.summary,
        checked_target_count=len(result.genes) + len(result.skipped_targets),
        skipped_target_count=len(result.skipped_targets),
        guides_per_gene=specification.experiment.guides_per_gene,
        mode=specification.experiment.mode.value,
        assembly=specification.organism.assembly.value,
        algorithm_profile_id=result.algorithm_profile_id,
        algorithm_profile_version=result.algorithm_profile_version,
        reference_release_id=result.reference_release_id,
        off_target=result.off_target,
    )
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript("""
            CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE genes (
                ordinal INTEGER PRIMARY KEY, gene_id TEXT UNIQUE NOT NULL, status TEXT NOT NULL,
                search_text TEXT NOT NULL, summary TEXT NOT NULL, detail TEXT
            );
            CREATE INDEX genes_status ON genes(status, ordinal);
            CREATE TABLE guides (ordinal INTEGER PRIMARY KEY, decision TEXT NOT NULL, data TEXT NOT NULL);
            CREATE INDEX guides_decision ON guides(decision, ordinal);
        """)
        connection.executemany(
            "INSERT INTO metadata VALUES (?, ?)",
            [
                ("version", str(INDEX_VERSION)),
                ("overview", overview.model_dump_json()),
            ],
        )
        for ordinal, target in enumerate(specification.targets):
            gene = genes[target.gene_id]
            guides = sorted(
                (
                    guide
                    for guide in gene.guides
                    if guide.shortlist_rank is not None or guide.decision in {"selected", "backup"}
                ),
                key=lambda guide: (
                    guide.decision != "selected",
                    guide.selection_rank or guide.backup_rank or 0,
                    guide.id,
                ),
            )
            first = next((guide for guide in guides if guide.decision == "selected"), None)
            source = None
            fallback_reason = None
            if gene.target_evidence.kind == "tss":
                fallback_reason = gene.target_evidence.fallback_reason
                peak_id = (
                    first.targeting_context.tss_peak_id if first and first.targeting_context.kind == "tss" else None
                )
                site = next((site for site in gene.target_evidence.selected_peaks if site.peak_id == peak_id), None)
                source = (
                    site.source if site else next((site.source for site in gene.target_evidence.selected_peaks), None)
                )
            else:
                source = "gencode"
            row = GeneResultRow(
                gene_id=gene.gene_id,
                gene_symbol=gene.gene_symbol,
                input_id=inputs[gene.gene_id],
                status=gene.status,
                selected_guide_count=gene.selected_guide_count,
                guide_id=first.id if first else None,
                spacer_20nt=first.sequence if first else None,
                pam=first.pam if first else None,
                cfd_specificity_score=first.specificity.cfd_specificity_score if first and first.specificity else None,
                mit_specificity_score=first.specificity.mit_specificity_score if first and first.specificity else None,
                source=source,
                reason=gene.failure_code,
                fallback_reason=fallback_reason,
            )
            detail = gene.model_copy(update={"guides": tuple(guides)})
            connection.execute(
                "INSERT INTO genes VALUES (?, ?, ?, ?, ?, ?)",
                (
                    ordinal,
                    gene.gene_id,
                    gene.status,
                    f"{gene.gene_symbol} {gene.gene_id} {inputs[gene.gene_id]}".casefold(),
                    row.model_dump_json(),
                    detail.model_dump_json(),
                ),
            )
            for guide in guides:
                connection.execute(
                    "INSERT INTO guides(decision, data) VALUES (?, ?)",
                    (
                        guide.decision,
                        json.dumps(_guide_row(overview, gene, guide, inputs[gene.gene_id]), ensure_ascii=False),
                    ),
                )
        for ordinal, skipped in enumerate(result.skipped_targets, start=len(specification.targets)):
            row = GeneResultRow(
                gene_id=skipped.gene_id,
                gene_symbol=skipped.gene_symbol,
                input_id="",
                status="skipped",
                selected_guide_count=0,
                reason=skipped.issue_code,
            )
            connection.execute(
                "INSERT INTO genes VALUES (?, ?, ?, ?, ?, NULL)",
                (
                    ordinal,
                    row.gene_id,
                    row.status,
                    f"{row.gene_symbol} {row.gene_id}".casefold(),
                    row.model_dump_json(),
                ),
            )


def read_overview(path: Path) -> ResultOverview:
    with closing(connect_index(path)) as connection:
        return ResultOverview.model_validate_json(
            connection.execute("SELECT value FROM metadata WHERE key='overview'").fetchone()[0]
        )


def read_gene_page(path: Path, *, query: str, status: str, page: int, page_size: int) -> GeneResultPage:
    conditions, parameters = [], []
    if query.strip():
        conditions.append("instr(search_text, ?) > 0")
        parameters.append(query.strip().casefold())
    if status != "all":
        conditions.append("status = ?")
        parameters.append(status)
    clause = " WHERE " + " AND ".join(conditions) if conditions else ""
    with closing(connect_index(path)) as connection:
        total = connection.execute("SELECT count(*) FROM genes" + clause, parameters).fetchone()[0]
        items = connection.execute(
            "SELECT summary FROM genes" + clause + " ORDER BY ordinal LIMIT ? OFFSET ?",
            [*parameters, page_size, (page - 1) * page_size],
        )
        return GeneResultPage(
            items=[GeneResultRow.model_validate_json(row[0]) for row in items],
            total=total,
            page=page,
            page_size=page_size,
        )


def read_gene_detail(path: Path, gene_id: str) -> GeneDesignResult | None:
    with closing(connect_index(path)) as connection:
        row = connection.execute("SELECT detail FROM genes WHERE gene_id=?", (gene_id,)).fetchone()
        return GeneDesignResult.model_validate_json(row[0]) if row and row[0] else None


def _csv_cell(value: object) -> object:
    # Quoting alone does not prevent spreadsheets from executing formulas.
    if (
        isinstance(value, str)
        and value not in {"+", "-"}
        and (value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@")))
    ):
        return "'" + value
    return value


def write_result_csv(path: Path, output: Path, *, kind: str, include_backups: bool = False) -> None:
    with closing(connect_index(path)) as connection, output.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=SUMMARY_FIELDS if kind == "genes" else DETAIL_FIELDS)
        writer.writeheader()
        for row in _export_rows(connection, kind=kind, include_backups=include_backups):
            writer.writerow({key: _csv_cell(value) for key, value in row.items()})


def _export_rows(connection: sqlite3.Connection, *, kind: str, include_backups: bool) -> Iterator[dict[str, object]]:
    if kind == "genes":
        task_id = json.loads(connection.execute("SELECT value FROM metadata WHERE key='overview'").fetchone()[0])[
            "task_id"
        ]
        for record in connection.execute("SELECT summary FROM genes ORDER BY ordinal"):
            row = json.loads(record[0])
            row["library_id"] = task_id
            row["target_gene"] = row.pop("gene_id")
            row["evidence_source"] = row.pop("source")
            row["reason_description"] = (
                "线粒体基因组靶点不在当前系统支持范围内"
                if row.get("reason") == MITOCHONDRIAL_TARGET_UNSUPPORTED else ""
            )
            yield row
    else:
        clause = " WHERE decision IN ('selected', 'backup')" if include_backups else " WHERE decision='selected'"
        for record in connection.execute("SELECT data FROM guides" + clause + " ORDER BY ordinal"):
            yield json.loads(record[0])


def _guide_row(
    overview: ResultOverview, gene: GeneDesignResult, guide: GuideResult, input_id: str
) -> dict[str, object]:
    row: dict[str, object] = dict.fromkeys(DETAIL_FIELDS, "")
    row.update(
        library_id=overview.task_id,
        input_id=input_id,
        gene_symbol=gene.gene_symbol,
        target_gene=gene.gene_id,
        gene_status=gene.status,
        guide_id=guide.id,
        decision=guide.decision,
        selection_rank=guide.selection_rank,
        backup_rank=guide.backup_rank,
        candidate_pool_rank=guide.shortlist_rank,
        position_bin_id=guide.position_bin_id,
        position_bin_start_bp=guide.position_bin_start_bp,
        position_bin_end_bp=guide.position_bin_end_bp,
        position_bin_rank=guide.position_bin_rank,
        position_selection_round=guide.position_selection_round,
        qc_passed=guide.qc_passed,
        stage_b_bin_id=guide.stage_b_bin_id,
        final_selection_phase=guide.final_selection_phase,
        spacer_20nt=guide.sequence,
        pam=guide.pam,
        assembly=overview.assembly,
        contig=guide.contig,
        protospacer_start_0based=guide.protospacer_start_0based,
        protospacer_end_0based_exclusive=guide.protospacer_end_0based,
        strand=guide.strand,
        gc_fraction=guide.gc_fraction,
        sequence_activity_score=guide.sequence_activity_score,
        local_rank_score=guide.local_rank_score,
        final_rank_score=guide.final_rank_score,
        specificity_status="passed"
        if guide.specificity and guide.specificity.passed
        else "review"
        if guide.specificity
        else "not_assessed",
        maximum_mismatches=overview.off_target.maximum_mismatches,
        target_kind=guide.targeting_context.kind,
        reason_codes=";".join(guide.reason_codes),
        mode=overview.mode,
        algorithm_profile_id=overview.algorithm_profile_id,
        algorithm_profile_version=overview.algorithm_profile_version,
        reference_release_id=overview.reference_release_id,
    )
    if guide.specificity:
        for key in (
            "cfd_specificity_score",
            "cfd_risk_sum",
            "maximum_off_target_cfd",
            "exact_additional_loci",
            "mit_specificity_score",
            "mit_risk_sum",
            "maximum_off_target_mit",
        ):
            row[key] = getattr(guide.specificity, key)
        row["mismatch_site_counts"] = ";".join(
            f"{index}:{count}" for index, count in enumerate(guide.specificity.mismatch_site_counts)
        )
    context = guide.targeting_context
    if context.kind == "tss" and gene.target_evidence.kind == "tss":
        row.update(
            tss_position_0based=context.tss_position_0based,
            relative_to_tss_bp=context.relative_to_tss_bp,
            tss_fallback_reason=gene.target_evidence.fallback_reason,
        )
        site = next((site for site in gene.target_evidence.selected_peaks if site.peak_id == context.tss_peak_id), None)
        if site:
            row.update(
                tss_source=site.source,
                tss_annotation_release=site.annotation_release,
                tss_transcript_id=site.transcript_id,
                tss_refseq_transcript_id=site.refseq_transcript_id,
                tss_median_tpm=site.median_tpm,
            )
    elif context.kind == "cds":
        row.update(
            transcript_ids=";".join(context.transcript_ids),
            transcript_coverage_fraction=context.transcript_coverage_fraction,
            relative_cds_position=context.relative_cds_position,
            cds_region=context.cds_region,
            last_exon_fraction=context.last_exon_fraction,
        )
    row["regulatory_context_status"] = (
        guide.regulatory_context.status
        if guide.regulatory_context
        else "not_assessed"
        if context.kind == "tss"
        else "not_applicable"
    )
    if guide.regulatory_context:
        row["overlapping_gene_ids"] = ";".join(
            dict.fromkeys(site.gene_id for site in guide.regulatory_context.overlapping_tss)
        )
    return row
