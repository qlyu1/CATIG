from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import httpx
import pytest

from app.api.schemas import GeneResolveItem
from app.design.models import Species
from app.genes.files import parse_target_file
from app.genes.identifiers import IdentifierCatalog
from app.genes.service import identify, stream_identification
from app.resources import ReferenceRegistry
from app.tasks.service import TaskServiceError


@pytest.mark.parametrize('header', ['gene', 'geneName', 'gene_name', ' GENE_NAME '])
def test_table_first_column_and_source_rows(header: str) -> None:
    rows = parse_target_file(
        f'\ufeff"{header}",note\r\n"Gt(ROSA)26Sor","long\nnote"\r\nTP53,1\r\ntp53,2\n=bad,3'.encode(), 'genes.csv',
    )
    assert [row.value for row in rows] == ['Gt(ROSA)26Sor', 'TP53', '=bad']
    assert [row.source_row for row in rows] == [2, 4, 6]
    assert all(row.source == 'upload' for row in rows)


@pytest.mark.parametrize(('body', 'filename', 'code'), [
    (b'"MYH7', 'list.csv', 'TARGET_FILE_INVALID'),
    (b'"MYH7"oops,x', 'list.csv', 'TARGET_FILE_INVALID'),
    (b'gene\n', 'list.csv', 'TARGET_FILE_EMPTY'),
    (b'\xff', 'list.csv', 'TARGET_FILE_ENCODING'),
    (b'MYH7', 'list.xlsx', 'TARGET_FILE_FORMAT'),
    (b'x' * (2 * 1024 * 1024 + 1), 'list.txt', 'TARGET_FILE_SIZE'),
])
def test_bad_files_fail_before_streaming(body: bytes, filename: str, code: str) -> None:
    with pytest.raises(TaskServiceError) as caught:
        parse_target_file(body, filename)
    assert caught.value.code == code


@pytest.mark.parametrize(('body', 'filename'), [(b'MYH7\t1\nTP53\t2', 'list.tsv'),
                                               (b'MYH7;1\nTP53;2', 'list.csv'),
                                               (b'MYH7\nTP53', 'list.txt')])
def test_supported_delimiters_preserve_first_row(body: bytes, filename: str) -> None:
    assert [row.value for row in parse_target_file(body, filename)] == ['MYH7', 'TP53']


@pytest.mark.asyncio
async def test_upload_continues_invalid_rows_and_resolves_proteins_locally(client: httpx.AsyncClient) -> None:
    response = await client.post('/api/v1/genes/identify', params={
        'filename': 'genes.csv', 'species': 'human', 'assembly': 'hg38',
    }, content=b'gene,note\nMYH7,x\n=bad,1\nTP53,2\nmyh7,3\np12883,4',
        headers={'Content-Type': 'application/octet-stream'})
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('application/x-ndjson')
    events = [json.loads(line) for line in response.text.splitlines() if line]
    assert [row['value'] for row in events[0]['items']] == ['MYH7', '=bad', 'TP53', 'p12883']
    rows = [row['result'] for event in events if event['type'] == 'results' for row in event['updates']]
    assert [row['status'] for row in rows] == ['resolved', 'invalid', 'resolved', 'resolved']
    assert rows[-1]['candidates'][0]['gene_symbol'] == 'MYH7'
    assert rows[-1]['matched_by'] == ['uniprot']
    assert events[-1]['type'] == 'complete'
    assert events[-1]['completed'] == 4
    assert all(event['phase'] == 'local' for event in events)


@pytest.mark.asyncio
async def test_one_request_handles_large_lists(client: httpx.AsyncClient) -> None:
    response = await client.post('/api/v1/genes/identify', json={
        'organism': {'species': 'human', 'assembly': 'hg38'},
        'items': [{'value': f'UNKNOWN_{i}'} for i in range(2501)],
    })
    assert response.status_code == 200
    events = [json.loads(line) for line in response.text.splitlines() if line]
    assert events[0]['total'] == events[-1]['completed'] == 2501
    assert len([event for event in events if event['type'] == 'results']) == 3


@pytest.mark.asyncio
async def test_bad_organism_and_oversize_body(client: httpx.AsyncClient) -> None:
    response = await client.post('/api/v1/genes/identify?filename=a.txt&species=human&assembly=mm10', content=b'MYH7')
    assert response.status_code == 422
    response = await client.post('/api/v1/genes/identify?filename=a.txt&species=human&assembly=hg38',
                                 content=b'x' * (2 * 1024 * 1024 + 1))
    assert response.status_code == 413


@pytest.mark.asyncio
async def test_species_versions_and_original_input(reference_data_dir: Path) -> None:
    catalog = IdentifierCatalog.from_registry(ReferenceRegistry(reference_data_dir))
    items = [GeneResolveItem(value=value, source='upload', source_row=i + 2)
             for i, value in enumerate(['p12883', 'ENSG00000092054.9', 'Q91Z83', 'PMID:123'])]
    events = [event async for event in identify(items, Species.HUMAN, catalog)]
    rows = [update.result for event in events for update in event.updates or []]
    assert [row.status for row in rows] == ['resolved', 'resolved', 'not_found', 'invalid']
    assert rows[0].candidates[0].input_value == 'p12883'
    assert rows[0].candidates[0].source_row == 2
    assert rows[-1].mapping_issue == 'unsupported_identifier'


@pytest.mark.asyncio
async def test_stale_mapping_fails_with_actionable_code(client: httpx.AsyncClient, reference_data_dir: Path) -> None:
    with sqlite3.connect(reference_data_dir / 'identifiers/identifiers.sqlite3') as db:
        db.execute("UPDATE metadata SET value=? WHERE key='annotation_sha256'", (json.dumps('f' * 64),))
    response = await client.post('/api/v1/genes/identify', json={
        'organism': {'species': 'human', 'assembly': 'hg38'}, 'items': [{'value': 'MYH7'}],
    })
    assert response.status_code == 503
    assert response.json()['code'] == 'GENE_IDENTIFIERS_UNAVAILABLE'


@pytest.mark.asyncio
async def test_stream_stops_after_cancellation(reference_data_dir: Path) -> None:
    catalog = IdentifierCatalog.from_registry(ReferenceRegistry(reference_data_dir))
    stream = stream_identification([GeneResolveItem(value=f'UNKNOWN_{i}') for i in range(2501)], Species.HUMAN, catalog)
    assert json.loads(await anext(stream))['type'] == 'inputs'
    assert json.loads(await anext(stream))['completed'] == 1000
    await stream.aclose()
    with pytest.raises(StopAsyncIteration):
        await anext(stream)


@pytest.mark.asyncio
async def test_bad_reference_row_does_not_stop_other_inputs(reference_data_dir: Path) -> None:
    catalog = IdentifierCatalog.from_registry(ReferenceRegistry(reference_data_dir))
    with sqlite3.connect(catalog.path) as db:
        db.execute("UPDATE targets SET gene_symbol='' WHERE gene_id='ENSG00000092054'")
    events = [event async for event in identify(
        [GeneResolveItem(value='P12883'), GeneResolveItem(value='TP53')], Species.HUMAN, catalog,
    )]
    rows = [update.result for event in events for update in event.updates or []]
    assert rows[0].status == 'error'
    assert rows[0].lookup_error_code == 'GENE_REFERENCE_INVALID'
    assert rows[1].status == 'resolved'
    assert events[-1].type == 'complete'
