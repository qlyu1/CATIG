from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from app.api.schemas import GeneResolveItem
from app.design.gene_catalog import GeneCatalog
from app.design.models import Species
from app.genes.files import parse_target_file
from app.genes.service import identify, stream_identification
from app.genes.uniprot import UniProtClient, parse_entry
from app.resources import ReferenceRegistry
from app.tasks.service import TaskServiceError


def protein(name: str = "MYH7", taxon: int = 9606) -> dict:
    return {"organism": {"taxonId": taxon}, "genes": [{"geneName": {"value": name}}]}


@pytest.mark.asyncio
async def test_deleted_accessions_are_not_transient_failures(reference_data_dir: Path) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("accessions"):
            return httpx.Response(200, json={"results": []})
        return httpx.Response(200, json={
            "entryType": "Inactive", "primaryAccession": request.url.path.rsplit("/", 1)[-1],
            "inactiveReason": {"inactiveReasonType": "DELETED"},
        })

    catalog = GeneCatalog(ReferenceRegistry(reference_data_dir).file_for("annotation.gencode", "query_database"))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://test/") as client:
        events = [event async for event in identify(
            [GeneResolveItem(value=value) for value in ["H2afy2", "H2afb2", "H2afb3"]],
            Species.MOUSE, catalog, UniProtClient(client),
        )]
    rows = [update.result for event in events for update in event.updates or []]
    assert len(rows) == 3
    assert all(row.status == "not_found" and row.protein_lookup_issue == "deleted" for row in rows)
    assert all(row.lookup_error_code is None for row in rows)
    merged = {"entryType": "Inactive", "inactiveReason": {"inactiveReasonType": "MERGED"}}
    assert parse_entry(merged, 9606).issue == "inactive"


@pytest.mark.asyncio
async def test_accession_filter_is_case_insensitive_and_deduplicated() -> None:
    requests = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=protein())

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://test/") as client:
        ids = ["p12883", "P12883", "TP53", "Gt(ROSA)26Sor", "ENSG00000092054"]
        result = await UniProtClient(client).lookup(ids, 9606)
    assert len(requests) == 1
    assert requests[0].url.path == "/P12883"
    assert result["p12883"].names == result["P12883"].names == ("MYH7",)
    assert not result["TP53"].names


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "payload", "issue"), [
    (404, {}, None), (400, {}, "request_rejected"), (403, {}, "request_rejected"),
    (429, {}, "unavailable"), (503, {}, "unavailable"), (500, {}, "unavailable"),
    (200, {}, "invalid_response"), (200, {"organism": {"taxonId": 10090}}, "species_mismatch"),
    (200, {"organism": {"taxonId": 9606}}, "no_gene_names"),
])
async def test_protein_failure_classification(status: int, payload: dict, issue: str | None) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=payload, headers={"Retry-After": "0"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://test/") as client:
        result = await UniProtClient(client).lookup(["P12883"], 9606)
    assert result["P12883"].issue == issue


@pytest.mark.parametrize("header", ["gene", "geneName", "gene_name", " GENE_NAME "])
def test_table_first_column_and_source_rows(header: str) -> None:
    rows = parse_target_file(
        f'\ufeff"{header}",note\r\n"Gt(ROSA)26Sor","long\nnote"\r\nTP53,1\r\ntp53,2\n=bad,3'.encode(), "genes.csv",
    )
    assert [row.value for row in rows] == ["Gt(ROSA)26Sor", "TP53", "=bad"]
    assert [row.source_row for row in rows] == [2, 4, 6]
    assert all(row.source == "upload" for row in rows)


@pytest.mark.parametrize(("body", "filename", "code"), [
    (b'"MYH7', "list.csv", "TARGET_FILE_INVALID"),
    (b'"MYH7"oops,x', "list.csv", "TARGET_FILE_INVALID"),
    (b"gene\n", "list.csv", "TARGET_FILE_EMPTY"),
    (b"\xff", "list.csv", "TARGET_FILE_ENCODING"),
    (b"MYH7", "list.xlsx", "TARGET_FILE_FORMAT"),
    (b"x" * (2 * 1024 * 1024 + 1), "list.txt", "TARGET_FILE_SIZE"),
])
def test_bad_files_fail_before_streaming(body: bytes, filename: str, code: str) -> None:
    with pytest.raises(TaskServiceError) as caught:
        parse_target_file(body, filename)
    assert caught.value.code == code


@pytest.mark.parametrize(("body", "filename"), [(b"MYH7\t1\nTP53\t2", "list.tsv"),
                                               (b"MYH7;1\nTP53;2", "list.csv"),
                                               (b"MYH7\nTP53", "list.txt")])
def test_supported_delimiters_preserve_first_row(body: bytes, filename: str) -> None:
    assert [row.value for row in parse_target_file(body, filename)] == ["MYH7", "TP53"]


@pytest.mark.asyncio
async def test_raw_upload_stream_starts_with_inputs_and_continues_invalid_rows(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/genes/identify", params={
        "filename": "genes.csv", "species": "human", "assembly": "hg38",
    }, content=b"gene,note\nMYH7,x\n=bad,1\nTP53,2\nmyh7,3", headers={"Content-Type": "application/octet-stream"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(line) for line in response.text.splitlines() if line]
    assert events[0]["type"] == "inputs"
    assert [row["value"] for row in events[0]["items"]] == ["MYH7", "=bad", "TP53"]
    assert [row["result"]["status"] for event in events if event["type"] == "results"
            for row in event["updates"]] == ["resolved", "invalid", "resolved"]
    assert events[-1]["type"] == "complete"
    assert events[-1]["completed"] == 3


@pytest.mark.asyncio
async def test_one_request_handles_more_than_frontend_batch_size(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/genes/identify", json={
        "organism": {"species": "human", "assembly": "hg38"},
        "items": [{"value": f"UNKNOWN_{i}"} for i in range(2501)],
    })
    assert response.status_code == 200
    events = [json.loads(line) for line in response.text.splitlines() if line]
    assert events[0]["total"] == events[-1]["completed"] == 2501
    assert len([event for event in events if event["type"] == "results"]) == 3


@pytest.mark.asyncio
async def test_bad_organism_and_oversize_body_are_rejected(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/genes/identify?filename=a.txt&species=human&assembly=mm10", content=b"MYH7")
    assert response.status_code == 422
    response = await client.post("/api/v1/genes/identify?filename=a.txt&species=human&assembly=hg38",
                                 content=b"x" * (2 * 1024 * 1024 + 1))
    assert response.status_code == 413


@pytest.mark.asyncio
async def test_protein_matching_reuses_one_local_scan_and_keeps_order(
    reference_data_dir: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    catalog = GeneCatalog(ReferenceRegistry(reference_data_dir).file_for("annotation.gencode", "query_database"))
    scans = 0
    original = catalog.load_lookup

    def load(species: Species):
        nonlocal scans
        scans += 1
        return original(species)

    monkeypatch.setattr(catalog, "load_lookup", load)
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"results": [
            {"primaryAccession": "P04637", **protein("TP53")}, {"primaryAccession": "P12883", **protein()},
        ]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://test/") as client:
        items = [GeneResolveItem(value=value, source_row=i + 1) for i, value in enumerate(["P12883", "MYH7", "P04637"])]
        events = [event async for event in identify(items, Species.HUMAN, catalog, UniProtClient(client))]
    rows = {update.index: update.result for event in events for update in event.updates or []}
    assert scans == 1
    assert len(requests) == 1
    assert requests[0].url.params["accessions"] == "P12883,P04637"
    assert [rows[i].candidates[0].gene_symbol for i in range(3)] == ["MYH7", "MYH7", "TP53"]
    assert rows[0].candidates[0].input_value == "P12883"
    assert rows[2].candidates[0].source_row == 3


@pytest.mark.asyncio
async def test_uniprot_bad_batches_continue_with_global_concurrency_limit() -> None:
    active = peak = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0)
        active -= 1
        if request.url.path.endswith("P12883"):
            raise httpx.ConnectError("offline")
        return httpx.Response(200, json=protein())

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://test/") as client:
        service = UniProtClient(client)
        results = await asyncio.gather(*[service.lookup(["P12883" if i % 2 else "P04637"], 9606) for i in range(12)])
    assert peak == 4
    assert results[1]["P12883"].issue == "unavailable"
    assert results[-2]["P04637"].names == ("MYH7",)


@pytest.mark.asyncio
async def test_protein_species_ambiguity_and_secondary_accession(reference_data_dir: Path) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("accessions"):
            return httpx.Response(200, json={"results": []})
        if request.url.path.endswith("P12883"):
            return httpx.Response(200, json=protein(taxon=10090))
        value = protein()
        value["genes"].append({"geneName": {"value": "TP53"}})
        return httpx.Response(200, json=value)

    catalog = GeneCatalog(ReferenceRegistry(reference_data_dir).file_for("annotation.gencode", "query_database"))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://test/") as client:
        events = [event async for event in identify([GeneResolveItem(value="P12883"), GeneResolveItem(value="P04637")],
                                                    Species.HUMAN, catalog, UniProtClient(client))]
    rows = {update.index: update.result for event in events for update in event.updates or []}
    assert rows[0].protein_lookup_issue == "species_mismatch"
    assert rows[0].status == "not_found"
    assert rows[1].status == "ambiguous"


@pytest.mark.asyncio
async def test_stream_cancellation_cleans_up_external_requests(reference_data_dir: Path) -> None:
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def handler(request: httpx.Request) -> httpx.Response:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()
        return httpx.Response(200, json=protein())

    catalog = GeneCatalog(ReferenceRegistry(reference_data_dir).file_for("annotation.gencode", "query_database"))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://test/") as client:
        stream = stream_identification([GeneResolveItem(value="P12883")], Species.HUMAN, catalog, UniProtClient(client))

        async def consume() -> None:
            async for _ in stream:
                pass

        task = asyncio.create_task(consume())
        await asyncio.wait_for(started.wait(), timeout=2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert cancelled.is_set()
