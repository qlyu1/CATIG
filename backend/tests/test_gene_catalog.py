from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.design.gene_catalog import GeneCatalog
from app.design.models import DesignInput, Species, TargetInputSource, TranscriptPolicy
from app.design.preflight import PreflightResourcePaths, analyze_preflight
from app.resources import ReferenceRegistry


def test_bulk_resolution_scans_once_and_continues_after_bad_reference(
    reference_data_dir: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    database = ReferenceRegistry(reference_data_dir).file_for("annotation.gencode", "query_database")
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO genes VALUES (?,?,?,?,?,?,?,?,?)",
            ("human", "ENSG_BAD_TEST", "invalid symbol", "lncRNA", "chr1", 100, 300, "+", "test"),
        )
    catalog = GeneCatalog(database)
    connect = catalog._connection
    statements: list[str] = []
    connections: list[sqlite3.Connection] = []

    @contextmanager
    def tracked_connection() -> Iterator[sqlite3.Connection]:
        with connect() as connection:
            connection.set_trace_callback(statements.append)
            connections.append(connection)
            yield connection

    monkeypatch.setattr(catalog, "_connection", tracked_connection)
    values = ["tp53", "ENSG_BAD_TEST", "bad;input", "", "x" * 129, "MYH7", "ENSG00000092054", "unknown"]
    results = catalog.resolve_many(
        [(value, TargetInputSource.UPLOAD, index + 1) for index, value in enumerate(values)], species=Species.HUMAN,
    )
    assert [row.input_value for row in results] == values
    assert [row.status for row in results] == [
        "resolved", "error", "invalid", "invalid", "invalid", "resolved", "resolved", "not_found",
    ]
    assert results[5].candidates[0].gene_id == results[6].candidates[0].gene_id
    assert results[5].candidates[0].source == TargetInputSource.UPLOAD
    assert results[5].candidates[0].source_row == 6
    assert len(connections) == 1
    assert len([statement for statement in statements if statement.startswith("SELECT")]) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        connections[0].execute("SELECT 1")


@pytest.mark.asyncio
async def test_bad_identifiers_are_row_errors_not_batch_validation_errors(client: AsyncClient) -> None:
    response = await client.post("/api/v1/genes/resolve", json={
        "organism": {"species": "human", "assembly": "hg38"},
        "items": [{"value": value} for value in ["MYH7", "", "=SUM(A1)", "x" * 129, " TP53 "]],
    })
    assert response.status_code == 200
    assert [row["status"] for row in response.json()["results"]] == [
        "resolved", "invalid", "invalid", "invalid", "resolved",
    ]


@pytest.mark.asyncio
async def test_parenthesized_mouse_symbol_resolves_and_reaches_preflight(
    client: AsyncClient, reference_data_dir: Path,
) -> None:
    registry = ReferenceRegistry(reference_data_dir)
    database = registry.file_for("annotation.gencode", "query_database")
    # Use a test-only noncoding locus; never change the production reference catalog.
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO genes VALUES (?,?,?,?,?,?,?,?,?)",
            ("mouse", "ENSMUSG_ROSA_TEST", "Gt(ROSA)26Sor", "lncRNA", "chr6", 100, 300, "-", "test"),
        )
    with sqlite3.connect(registry.file_for('annotation.identifiers', 'query_database')) as connection:
        connection.execute('INSERT INTO identities VALUES (?,?,?)', ('mouse', 'MGI:104735', 'Gt(ROSA)26Sor'))
        connection.execute('INSERT INTO targets VALUES (?,?,?,?)',
                           ('mouse', 'MGI:104735', 'ENSMUSG_ROSA_TEST', 'Gt(ROSA)26Sor'))
        connection.execute('INSERT INTO identifiers VALUES (?,?,?,?,?,?)',
                           ('mouse', 'gt(rosa)26sor', 'symbol', 'MGI:104735', 1, 'test'))
    response = await client.post("/api/v1/genes/resolve", json={
        "organism": {"species": "mouse", "assembly": "mm10"},
        "items": [{"value": "Gt(ROSA)26Sor", "source": "upload", "source_row": 8660},
                  {"value": "Gt(UNKNOWN)1", "source_row": 8661}],
    })
    assert response.status_code == 200
    results = response.json()["results"]
    assert [row["status"] for row in results] == ["resolved", "not_found"]
    target = results[0]["candidates"][0]
    assert target["input_value"] == target["gene_symbol"] == "Gt(ROSA)26Sor"
    assert target["source_row"] == 8660
    data = DesignInput.model_validate({
        "organism": {"species": "mouse", "assembly": "mm10"},
        "experiment": {"mode": "CRISPR-KO"}, "targets": [target],
        "strategy": {"kind": "knockout"},
    })
    report = analyze_preflight(data, PreflightResourcePaths(database, None, None, None))
    # Valid naming does not imply CDS-based knockout is applicable to a noncoding gene.
    assert report.targets[0].gene_symbol == "Gt(ROSA)26Sor"
    assert report.targets[0].issue_code == "NO_CODING_CDS"
    assert report.skipped_targets[0].issue_code == "NO_CODING_CDS"
    assert any(finding.code == "NO_READY_TARGETS" for finding in report.findings)


def test_local_catalog_is_species_scoped_and_rejects_invalid_input(reference_data_dir: Path) -> None:
    registry = ReferenceRegistry(reference_data_dir)
    catalog = GeneCatalog(registry.file_for("annotation.gencode", "query_database"))

    resolved = catalog.resolve(
        "MYH7",
        species=Species.HUMAN,
        source=TargetInputSource.MANUAL,
        source_row=3,
    )
    wrong_species = catalog.resolve(
        "ENSG00000092054",
        species=Species.MOUSE,
        source=TargetInputSource.MANUAL,
        source_row=None,
    )
    invalid = catalog.resolve(
        "MYH7; command",
        species=Species.HUMAN,
        source=TargetInputSource.MANUAL,
        source_row=None,
    )

    assert resolved.status == "resolved"
    assert resolved.candidates[0].gene_id == "ENSG00000092054"
    assert resolved.candidates[0].source_row == 3
    assert wrong_species.status == "not_found"
    assert invalid.status == "invalid"


def test_knockout_transcript_selection_is_coding_only_and_strand_aware(
    reference_data_dir: Path,
) -> None:
    registry = ReferenceRegistry(reference_data_dir)
    catalog = GeneCatalog(registry.file_for("annotation.gencode", "query_database"))
    resolved = catalog.resolve(
        "MYH7",
        species=Species.HUMAN,
        source=TargetInputSource.MANUAL,
        source_row=None,
    ).candidates[0]

    canonical = catalog.select_knockout_transcripts(
        resolved,
        species=Species.HUMAN,
        policy=TranscriptPolicy.CANONICAL_PREFERRED,
    )
    all_coding = catalog.select_knockout_transcripts(
        resolved,
        species=Species.HUMAN,
        policy=TranscriptPolicy.ALL_CODING,
    )

    assert canonical.selection_method == "longest_cds_fallback"
    assert [item.transcript_id for item in canonical.selected_transcripts] == ["ENST_TEST_LONG"]
    assert canonical.selected_transcripts[0].cds_length == 250
    assert [segment.start_0based for segment in canonical.selected_transcripts[0].segments] == [
        250,
        100,
    ]
    assert canonical.selected_transcripts[0].segments[-1].is_last_coding_exon is True
    assert all_coding.coding_transcript_count == 2
    assert len(all_coding.selected_transcripts) == 2


def test_knockout_transcript_selection_reports_missing_cds(reference_data_dir: Path) -> None:
    registry = ReferenceRegistry(reference_data_dir)
    catalog = GeneCatalog(registry.file_for("annotation.gencode", "query_database"))
    target = catalog.resolve(
        "TP53",
        species=Species.HUMAN,
        source=TargetInputSource.MANUAL,
        source_row=None,
    ).candidates[0]

    selection = catalog.select_knockout_transcripts(
        target,
        species=Species.HUMAN,
        policy=TranscriptPolicy.CANONICAL_PREFERRED,
    )

    assert selection.status == "no_coding_cds"
    assert selection.annotated_transcript_count == 0
    assert selection.coding_transcript_count == 0
    assert selection.selected_transcripts == ()


@pytest.mark.asyncio
async def test_gene_resolve_api_uses_local_gencode_and_preserves_order(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/genes/resolve",
        json={
            "organism": {"species": "human", "assembly": "hg38"},
            "items": [
                {"value": "TP53", "source_row": 1},
                {"value": "unknown-gene", "source_row": 2},
            ],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["resolver"] == "gencode_local"
    assert payload["limitation_codes"] == ["EXACT_IDENTIFIER_ONLY"]
    assert [result["status"] for result in payload["results"]] == ["resolved", "not_found"]
    assert payload["results"][0]["candidates"][0]["gene_symbol"] == "TP53"
