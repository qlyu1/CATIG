import csv
import gzip
import json
import sqlite3
from pathlib import Path

import pytest

from scripts.reference_identifiers import SOURCES, build_identifiers, digest


def table(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'wt', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter='\t')
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def identifier_inputs(tmp_path):
    raw = tmp_path / 'raw'
    annotation = tmp_path / 'genes.sqlite3'
    with sqlite3.connect(annotation) as db:
        db.executescript('CREATE TABLE genes(species,gene_id,gene_symbol); CREATE TABLE transcripts(species,transcript_id,gene_id);')
        db.executemany('INSERT INTO genes VALUES (?,?,?)', [
            ('human', 'ENSG00000092054', 'MYH7'), ('human', 'ENSG00000141510', 'TP53'),
            ('mouse', 'ENSMUSG00000053093', 'Myh7'), ('mouse', 'ENSMUSG00000059552', 'Gt(ROSA)26Sor'),
        ])
        db.execute('INSERT INTO transcripts VALUES (?,?,?)', ('mouse', 'ENSMUST00000102803', 'ENSMUSG00000053093'))
    human_fields = ['hgnc_id', 'symbol', 'status', 'ensembl_gene_id', 'entrez_id', 'ucsc_id',
                    'refseq_accession', 'uniprot_ids', 'alias_symbol', 'prev_symbol', 'pubmed_id']
    human = [
        dict(hgnc_id='HGNC:7577', symbol='MYH7', status='Approved', ensembl_gene_id='ENSG00000092054',
             entrez_id='4625', ucsc_id='uc001wjx.4', refseq_accession='NM_000257', uniprot_ids='P12883|P99999',
             alias_symbol='SHARED', prev_symbol='OLD_MYH7', pubmed_id='123456'),
        dict(hgnc_id='HGNC:11998', symbol='TP53', status='Approved', ensembl_gene_id='ENSG00000141510',
             uniprot_ids='P04637|P99999', alias_symbol='p53|MYH7|SHARED'),
        dict(hgnc_id='HGNC:99999', symbol='NEW_GENE', status='Approved', ensembl_gene_id='ENSG00009999999',
             uniprot_ids='Q99999|P99999'),
    ]
    table(raw / SOURCES['hgnc'][0], human_fields, human)
    table(raw / SOURCES['mgi_names'][0], ['MGI Accession ID', 'Marker Symbol', 'Marker Type', 'Status', 'Marker Synonyms (pipe-separated)'], [
        {'MGI Accession ID': 'MGI:2155600', 'Marker Symbol': 'Myh7', 'Marker Type': 'Gene', 'Status': 'O', 'Marker Synonyms (pipe-separated)': 'OldMouse'},
        {'MGI Accession ID': 'MGI:104735', 'Marker Symbol': 'Gt(ROSA)26Sor', 'Marker Type': 'Gene', 'Status': 'O'},
        {'MGI Accession ID': 'MGI:99999', 'Marker Symbol': 'Region1', 'Marker Type': 'Other Genome Feature', 'Status': 'O'},
    ])
    table(raw / SOURCES['mgi_models'][0], ['1. MGI accession id', '2. marker type', '3. marker symbol', '6. Entrez gene id', '11. Ensembl gene id'], [
        {'1. MGI accession id': 'MGI:2155600', '2. marker type': 'Gene', '3. marker symbol': 'Myh7', '6. Entrez gene id': '140781',
         '11. Ensembl gene id': 'ENSMUSG00000053093'},
    ])
    table(raw / SOURCES['mgi_sequence'][0], ['MGI Marker Accession ID', 'Marker Symbol', 'Marker Type', 'Status', 'UniProt IDs',
        'TrEMBL IDs', 'RefSeq transcript IDs', 'RefSeq protein IDs', 'Ensembl transcript IDs', 'Ensembl protein IDs'], [
        {'MGI Marker Accession ID': 'MGI:2155600', 'Marker Symbol': 'Myh7', 'Marker Type': 'Gene', 'Status': 'O', 'UniProt IDs': 'Q91Z83',
         'TrEMBL IDs': 'A0A2I3BQV3', 'RefSeq transcript IDs': 'NM_080728', 'RefSeq protein IDs': 'NP_542766',
         'Ensembl transcript IDs': 'ENSMUST00000102803', 'Ensembl protein IDs': 'ENSMUSP00000099867'},
    ])
    return raw, annotation, tmp_path / 'identifiers.sqlite3'


def catalog(inputs):
    from app.genes.identifiers import IdentifierCatalog
    raw, annotation, output = inputs
    build_identifiers(raw, annotation, output, version='test')
    return IdentifierCatalog(output, digest(annotation))


@pytest.mark.parametrize('identifier', ['P12883', 'p12883', 'HGNC:7577', 'ENSG00000092054.4',
    'uc001wjx.4', 'uc001wjx', 'NM_000257.4', '4625', 'GeneID:4625', 'OLD_MYH7', 'myh7'])
def test_human_identifiers(identifier_inputs, identifier):
    from app.api.schemas import GeneResolveItem
    from app.design.models import Species
    row = catalog(identifier_inputs).resolve_many([GeneResolveItem(value=identifier)], Species.HUMAN)[0]
    assert row.status == 'resolved'
    assert row.candidates[0].gene_symbol == 'MYH7'


@pytest.mark.parametrize('identifier', ['MGI:2155600', 'Q91Z83', 'A0A2I3BQV3', '140781', 'OldMouse',
    'NM_080728.4', 'NP_542766.1', 'ENSMUSP00000099867', 'ENSMUST00000102803.2'])
def test_mouse_identifiers(identifier_inputs, identifier):
    from app.api.schemas import GeneResolveItem
    from app.design.models import Species
    row = catalog(identifier_inputs).resolve_many([GeneResolveItem(value=identifier)], Species.MOUSE)[0]
    assert row.status == 'resolved'
    assert row.candidates[0].gene_symbol == 'Myh7'


def test_ambiguity_unannotated_pubmed_and_species(identifier_inputs):
    from app.api.schemas import GeneResolveItem
    from app.design.models import Species
    index = catalog(identifier_inputs)
    rows = index.resolve_many([GeneResolveItem(value=value) for value in
                              ['P99999', 'SHARED', 'Q99999', '123456', 'PMID:123456', 'Q91Z83', 'P12883-2']], Species.HUMAN)
    assert [row.status for row in rows] == ['ambiguous', 'ambiguous', 'not_found', 'not_found', 'invalid', 'not_found', 'not_found']
    assert rows[0].mapped_symbols == ['MYH7', 'NEW_GENE', 'TP53']
    assert rows[2].mapping_issue == 'not_in_reference'
    assert rows[2].mapped_symbols == ['NEW_GENE']
    assert rows[4].mapping_issue == 'unsupported_identifier'
    row = index.resolve_many([GeneResolveItem(value='Gt(ROSA)26Sor')], Species.MOUSE)[0]
    assert row.status == 'resolved'
    assert index.resolve_many([GeneResolveItem(value='MGI:99999')], Species.MOUSE)[0].status == 'not_found'


def test_build_metadata_and_failure_preserves_existing_index(identifier_inputs):
    raw, annotation, output = identifier_inputs
    build_identifiers(raw, annotation, output, version='test')
    original = output.read_bytes()
    assert output.stat().st_mode & 0o444 == 0o444
    with sqlite3.connect(output) as db:
        meta = {key: json.loads(value) for key, value in db.execute('SELECT * FROM metadata')}
    assert meta['annotation_sha256'] == digest(annotation)
    assert len(meta['sources']) == 4
    assert meta['statistics']['unlinked_identities'] == 1
    (raw / SOURCES['hgnc'][0]).write_text('<html>Server error</html>')
    with pytest.raises(ValueError, match='missing columns'):
        build_identifiers(raw, annotation, output, version='broken')
    assert output.read_bytes() == original


def test_index_rejects_changed_annotation(identifier_inputs):
    from app.genes.identifiers import IdentifierCatalog
    from app.resources.registry import ResourceLookupError
    catalog(identifier_inputs)
    with pytest.raises(ResourceLookupError, match='active annotation'):
        IdentifierCatalog(identifier_inputs[2], 'f' * 64)


def test_exact_annotation_symbol_precedes_protein_accession(identifier_inputs):
    from app.api.schemas import GeneResolveItem
    from app.design.models import Species
    with sqlite3.connect(identifier_inputs[1]) as db:
        db.execute("UPDATE genes SET gene_symbol='P12883' WHERE gene_id='ENSG00000141510'")
    row = catalog(identifier_inputs).resolve_many([GeneResolveItem(value='P12883')], Species.HUMAN)[0]
    assert row.status == 'resolved'
    assert row.candidates[0].gene_id == 'ENSG00000141510'


def test_identifier_only_publication_and_verification(identifier_inputs, tmp_path):
    from scripts.prepare_reference_data import build, build_parser
    from scripts.verify_reference_data import verify_manifest
    raw, annotation, _ = identifier_inputs
    raw.rename(tmp_path / 'identifiers')
    root = tmp_path / 'reference'
    (root / 'manifests').mkdir(parents=True)
    copied_annotation = root / 'genes.sqlite3'
    copied_annotation.write_bytes(annotation.read_bytes())
    manifest = {'schema_version': 1, 'release_id': 'test', 'resources': [
        {'id': 'annotation.gencode', 'kind': 'gene_annotation', 'version': 'test', 'species': ['human', 'mouse'],
         'files': [{'path': 'genes.sqlite3', 'entry_type': 'file', 'role': 'query_database',
                    'size': copied_annotation.stat().st_size, 'sha256': digest(copied_annotation), 'checksum_status': 'verified'}]},
    ]}
    manifest_path = root / 'manifests/resources.json'
    manifest_path.write_text(json.dumps(manifest))
    args = build_parser().parse_args(['--identifiers-only', '--raw-dir', str(tmp_path), '--output-dir', str(root)])
    build(args)
    published = json.loads(manifest_path.read_text())
    assert published['resources'][0] == manifest['resources'][0]
    assert verify_manifest(published, root, deep=True)['valid']
    original_manifest = manifest_path.read_bytes()
    original_index = (root / 'identifiers/identifiers.sqlite3').read_bytes()
    (tmp_path / 'identifiers' / SOURCES['hgnc'][0]).write_text('bad source')
    with pytest.raises(ValueError, match='missing columns'):
        build(args)
    assert manifest_path.read_bytes() == original_manifest
    assert (root / 'identifiers/identifiers.sqlite3').read_bytes() == original_index
    published['resources'][0]['files'][0]['sha256'] = 'f' * 64
    report = verify_manifest(published, root)
    assert any(issue['code'] == 'IDENTIFIER_ANNOTATION_MISMATCH' for issue in report['issues'])
