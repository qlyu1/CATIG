from __future__ import annotations

import csv
import sqlite3
from copy import deepcopy
from dataclasses import fields

import pytest
from sqlalchemy import select

from app.db import Database, DesignTaskRecord
from app.design.gene_catalog import MITOCHONDRIAL_TARGET_UNSUPPORTED, GeneCatalog
from app.design.models import DesignInput, DesignSpecification, Organism, SkippedTarget
from app.design.pipeline import PipelineResources, run_design_pipeline
from app.design.preflight import PreflightResourcePaths, analyze_preflight
from app.design.result_index import read_gene_page, write_result_csv, write_result_index
from app.resources import ReferenceRegistry
from tests.factories import valid_payload
from tests.test_result_index import documents


@pytest.fixture
def mitochondrial_catalog(reference_data_dir):
    path = ReferenceRegistry(reference_data_dir).file_for("annotation.gencode", "query_database")
    with sqlite3.connect(path) as connection:
        connection.executemany("INSERT INTO genes VALUES (?,?,?,?,?,?,?,?,?)", [
            ("human", "ENSG_MITO", "MT-ATP8", "protein_coding", "chrM", 100, 200, "+", "test"),
            ("mouse", "ENSMUSG_MITO", "mt-Atp8", "protein_coding", "MT", 100, 200, "+", "test"),
        ])
    return path


def payload_for(mode, species="human"):
    payload = valid_payload()
    payload["experiment"]["mode"] = mode
    if species == "mouse":
        payload["organism"] = {"species": species, "assembly": "mm10"}
        payload["targets"][0].update(
            input_value="Myh7", gene_symbol="Myh7", gene_id="ENSMUSG00000053093", species=species, tax_id=10090,
        )
    if mode == "CRISPR-KO":
        payload["strategy"] = {"kind": "knockout", "transcript_policy": "all_coding_transcripts"}
    else:
        payload["strategy"]["context_id"] = f"{species}:cardiomyocyte-abcd1234"
    payload["targets"].append({
        **payload["targets"][0],
        "gene_id": "ENSG_MITO" if species == "human" else "ENSMUSG_MITO",
        "gene_symbol": "MT-ATP8" if species == "human" else "mt-Atp8",
        # The scope is independent of the originally supplied ID or displayed symbol.
        "input_value": "P03928",
    })
    return payload


@pytest.mark.parametrize("species,assembly,accession", [
    ("human", "hg38", "NC_012920"), ("mouse", "mm10", "NC_005089"),
])
def test_contig_aliases_are_species_scoped_and_not_symbol_based(mitochondrial_catalog, species, assembly, accession):
    aliases = ["chrM", "MT", "M", "chrMT", " chRm ", accession, f"{accession}.1"]
    nuclear = ["chr1", "chrM_random", "chrMT_alt", "NC_005089.1" if species == "human" else "NC_012920.1"]
    with sqlite3.connect(mitochondrial_catalog) as connection:
        for index, chrom in enumerate(aliases + nuclear):
            connection.execute("INSERT INTO genes VALUES (?,?,?,?,?,?,?,?,?)", (
                species, f"GENE_{index}", "MT-NUCLEAR" if chrom in nuclear else "NoPrefix",
                "Mt_tRNA", chrom, 1, 50, "+", "test",
            ))
    found = GeneCatalog(mitochondrial_catalog).mitochondrial_gene_ids(Organism(species=species, assembly=assembly))
    assert {f"GENE_{index}" for index in range(len(aliases))} <= found
    assert not {f"GENE_{index}" for index in range(len(aliases), len(aliases + nuclear))} & found
    assert ("ENSMUSG_MITO" if species == "human" else "ENSG_MITO") not in found


@pytest.mark.parametrize("mode", ["CRISPRi", "CRISPRa", "CRISPR-KO"])
@pytest.mark.parametrize("species", ["human", "mouse"])
def test_preflight_skips_mitochondrial_targets_before_evidence_selection(
    mitochondrial_catalog, reference_data_dir, monkeypatch, mode, species,
):
    from app.design import preflight

    payload = payload_for(mode, species)
    design_input = DesignInput.model_validate({key: payload[key] for key in (
        "organism", "experiment", "targets", "strategy",
    )})
    registry = ReferenceRegistry(reference_data_dir)
    resources = PreflightResourcePaths(
        gene_catalog=mitochondrial_catalog,
        fantom_catalog=registry.file_for("expression.fantom5", "query_database"),
        human_expression_matrix=registry.file_for("expression.fantom5", "human_tpm_matrix"),
        mouse_expression_matrix=registry.file_for("expression.fantom5", "mouse_tpm_matrix"),
    )
    original = preflight._analyze_supported_targets

    def only_nuclear(data, *args):
        assert all(not target.gene_id.endswith("_MITO") for target in data.targets)
        return original(data, *args)

    monkeypatch.setattr(preflight, "_analyze_supported_targets", only_nuclear)
    analysis = analyze_preflight(design_input, resources)
    assert analysis.blocker_count == 0
    assert [target.readiness for target in analysis.targets] == ["ready", "blocked"]
    assert analysis.targets[1].issue_code == MITOCHONDRIAL_TARGET_UNSUPPORTED
    assert analysis.targets[1].evidence_count == analysis.targets[1].selected_count == 0
    assert analysis.required_warning_codes == ("TARGETS_SKIPPED",)
    assert analysis.skipped_targets[0].gene_id == design_input.targets[1].gene_id

    # Neither fallback nor custom BED may admit a mitochondrial genome target.
    strategy = design_input.strategy
    variants = [strategy] if mode == "CRISPR-KO" else [
        strategy.model_copy(update={"allow_tss_fallback": value}) for value in (True, False)
    ] + [strategy.model_copy(update={"custom_tss_bed": "chr14\t100\t101\tMT-ATP8\t0\t+"})]
    for variant in variants:
        all_mito = design_input.model_copy(update={"targets": [design_input.targets[1]], "strategy": variant})
        analysis = analyze_preflight(all_mito, resources)
        assert analysis.blocker_count == 1
        assert analysis.skipped_targets[0].issue_code == MITOCHONDRIAL_TARGET_UNSUPPORTED
        assert any(f.code == "NO_READY_TARGETS" for f in analysis.findings)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["CRISPRi", "CRISPRa", "CRISPR-KO"])
async def test_submission_preserves_skips_and_rejects_all_mitochondrial_or_tampered_targets(
    client, mitochondrial_catalog, migrated_database_url, mode,
):
    specification = payload_for(mode)
    original = deepcopy(specification["targets"])
    keys = ("organism", "experiment", "targets", "strategy")
    response = await client.post("/api/v1/preflights", json={key: specification[key] for key in keys})
    assert response.status_code == 201
    check = response.json()
    assert check["blocker_count"] == 0
    specification.update(
        preflight=check["preflight"], skipped_targets=check["skipped_targets"],
        acknowledged_warnings=check["required_warning_codes"], targets=original[:1],
    )
    headers = {"Idempotency-Key": "mitochondrial_scope_submission_12345678"}
    tampered = deepcopy(specification)
    tampered.update(targets=original, skipped_targets=[])
    assert (await client.post("/api/v1/design-tasks", json=tampered, headers=headers)).status_code == 409
    accepted = await client.post("/api/v1/design-tasks", json=specification, headers=headers)
    assert accepted.status_code == 202
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            task = await session.scalar(select(DesignTaskRecord).where(
                DesignTaskRecord.public_id == accepted.json()["task"]["id"],
            ))
            assert task.specification["skipped_targets"] == [{
                "gene_id": "ENSG_MITO", "gene_symbol": "MT-ATP8", "issue_code": MITOCHONDRIAL_TARGET_UNSUPPORTED,
            }]
    finally:
        await database.close()

    blocked = payload_for(mode)
    blocked["targets"] = original[1:]
    check = (await client.post("/api/v1/preflights", json={key: blocked[key] for key in keys})).json()
    assert check["blocker_count"] == 1
    blocked.update(preflight=check["preflight"], acknowledged_warnings=check["required_warning_codes"])
    rejected = await client.post(
        "/api/v1/design-tasks", json=blocked, headers={"Idempotency-Key": "mitochondrial_all_submission_12345678"},
    )
    assert rejected.status_code == 409 and rejected.json()["code"] == "PREFLIGHT_BLOCKED"


@pytest.mark.parametrize("mode", ["CRISPRi", "CRISPRa", "CRISPR-KO"])
def test_pipeline_rejects_bypassed_scope_before_generating_candidates(mitochondrial_catalog, tmp_path, mode):
    resources = PipelineResources(**{
        field.name: mitochondrial_catalog if field.name == "gene_catalog" else tmp_path / "unused"
        for field in fields(PipelineResources)
    })
    with pytest.raises(ValueError, match=MITOCHONDRIAL_TARGET_UNSUPPORTED):
        run_design_pipeline(
            DesignSpecification.model_validate(payload_for(mode)), task_id="tsk_mito",
            reference_release_id="test", resources=resources, output_directory=tmp_path / "output",
        )
    assert not (tmp_path / "output").exists()


def test_skipped_mitochondrial_gene_is_retained_in_result_and_csv(tmp_path):
    specification, result = documents(1)
    skipped = SkippedTarget(gene_id="ENSG_MITO", gene_symbol="MT-ATP8", issue_code=MITOCHONDRIAL_TARGET_UNSUPPORTED)
    specification = specification.model_copy(update={"skipped_targets": [skipped]})
    result = result.model_copy(update={"skipped_targets": (skipped,)})
    index = tmp_path / "result-index.sqlite3"
    write_result_index(index, specification, result)
    row = read_gene_page(index, query="", status="skipped", page=1, page_size=20).items[0]
    assert row.reason == MITOCHONDRIAL_TARGET_UNSUPPORTED
    assert result.model_dump()["skipped_targets"][0]["issue_code"] == MITOCHONDRIAL_TARGET_UNSUPPORTED
    output = tmp_path / "gene_summary.csv"
    write_result_csv(index, output, kind="genes")
    with output.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 2 and rows[-1]["status"] == "skipped"
    assert rows[-1]["spacer_20nt"] == "" and rows[-1]["selected_guide_count"] == "0"
    assert rows[-1]["reason"] == MITOCHONDRIAL_TARGET_UNSUPPORTED
    assert rows[-1]["reason_description"] == "线粒体基因组靶点不在当前系统支持范围内"
