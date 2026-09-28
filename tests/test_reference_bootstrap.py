import json
import sqlite3

import pytest

from scripts.prepare_reference_data import DEFAULT_SCHEMA, main, resource_entry, split_search_genome
from scripts.reference_tss import initialize
from scripts.verify_reference_data import verify_manifest, verify_runtime_resources
from tests import test_prepare_reference_data as fixtures


def test_schema_is_shipped_outside_ignored_data():
    assert DEFAULT_SCHEMA.is_file()
    assert DEFAULT_SCHEMA.parent.name == 'data'
    assert DEFAULT_SCHEMA.parent.parent.name == 'scripts'


def test_public_full_build_requires_tss_inputs(tmp_path):
    with pytest.raises(FileNotFoundError):
        main(['--raw-dir', str(tmp_path), '--output-dir', str(tmp_path / 'output')])
    assert not (tmp_path / 'output').exists()


def test_split_preserves_all_contigs_and_normalizes_headers(tmp_path):
    fasta = tmp_path / 'genome.fa'
    fasta.write_bytes(b'>chr1 primary\nACGT\n>chrM mitochondria\nAGGC\n>chrUn_GL123 alt\nNNac\n')
    split_search_genome(fasta, tmp_path / 'split')
    assert {p.name for p in (tmp_path / 'split').iterdir()} == {'chr1.fa', 'chrM.fa', 'chrUn_GL123.fa'}
    assert (tmp_path / 'split/chrUn_GL123.fa').read_bytes() == b'>chrUn_GL123\nNNac\n'


@pytest.mark.parametrize('headers', ['>../bad\nACGT\n', '>chr1\nAC\n>chr1\nGT\n'])
def test_split_rejects_unsafe_and_duplicate_contigs(tmp_path, headers):
    fasta = tmp_path / 'genome.fa'
    fasta.write_text(headers)
    with pytest.raises(ValueError):
        split_search_genome(fasta, tmp_path / 'split')


def test_complete_requires_runtime_roles(tmp_path):
    path = tmp_path / 'data.txt'
    path.write_text('tiny')
    manifest = {'schema_version': 1, 'resources': [{'id': 'example', 'files': [resource_entry(tmp_path, 'data.txt', 'data')]}]}
    assert verify_manifest(manifest, tmp_path, require_complete=True)['valid']
    report = verify_manifest(manifest, tmp_path, require_complete=True, require_ready=True)
    assert not report['valid']
    assert 'REQUIRED_RESOURCE_ROLE_MISSING' in {item['code'] for item in report['issues']}


@pytest.fixture
def ready_reference():
    fixture = fixtures.ReferenceDataBuilderTests()
    fixture.setUp()
    try:
        root = fixture._build()
        manifest = json.loads((root / 'manifests/resources.json').read_text())
        gene_db = root / 'annotations/gene-models.sqlite3'
        with sqlite3.connect(gene_db) as db:
            initialize(db)
            db.executescript('CREATE TABLE fantom_gene_peaks(species); CREATE TABLE fantom_identity_audit(species);')
            for species, assembly, sources in [('human', 'hg38', ['mane_select', 'gencode_canonical']),
                                              ('mouse', 'mm10', ['refseq_select', 'ensembl_canonical'])]:
                db.execute('INSERT INTO fantom_gene_peaks VALUES (?)', (species,))
                for source in sources:
                    db.execute('INSERT INTO transcript_tss_sources VALUES (?,?,?,?,?,?)',
                               (species, source, assembly, 'ready', 'fixture', '{}'))
                    db.execute('INSERT INTO transcript_tss (species) VALUES (?)', (species,))
        sources_dir = root / 'annotations/tss-sources'
        sources_dir.mkdir()
        (sources_dir / 'sources.json').write_text('{}')
        annotation = next(r for r in manifest['resources'] if r['id'] == 'annotation.gencode')
        annotation['files'].append(resource_entry(root, 'annotations/tss-sources', 'tss_sources'))
        index = root / 'identifiers.sqlite3'
        with sqlite3.connect(index) as db:
            db.executescript("CREATE TABLE identities(species); CREATE TABLE identifiers(species); "
                             "CREATE TABLE targets(species); CREATE TABLE metadata(key,value); "
                             "INSERT INTO targets VALUES ('human'),('mouse');")
        manifest['resources'].append({'id': 'annotation.identifiers',
                                     'files': [resource_entry(root, 'identifiers.sqlite3', 'query_database')]})
        tool = root / 'offtarget/crispritz/2.6.6/tool'
        (tool / 'LICENSE').write_text('fixture')
        from app.design.native.build import SOURCES
        for name in SOURCES:
            path = tool / 'sourceCode/CRISPRofiler' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('fixture')
        yield root, manifest['resources']
    finally:
        fixture.doCleanups()


def test_runtime_ready_checks_small_complete_fixture(ready_reference):
    root, resources = ready_reference
    assert verify_runtime_resources(resources, root, deep=True) == []


def test_runtime_ready_rejects_missing_tss_table(ready_reference):
    root, resources = ready_reference
    with sqlite3.connect(root / 'annotations/gene-models.sqlite3') as db:
        db.execute('DROP TABLE fantom_gene_peaks')
    assert any(i['code'] == 'RUNTIME_DATABASE_INVALID' for i in verify_runtime_resources(resources, root, deep=False))


def test_runtime_ready_rejects_search_genome_missing_contig(ready_reference):
    root, resources = ready_reference
    (root / 'offtarget/crispritz/2.6.6/genomes/hg38/chr1.fa').unlink()
    assert any(i['code'] == 'SEARCH_REFERENCE_INVALID' for i in verify_runtime_resources(resources, root, deep=False))


def test_runtime_ready_rejects_matrix_shape_drift(ready_reference):
    import numpy as np
    root, resources = ready_reference
    np.save(root / 'expression/fantom5/matrices/human.float32.npy', np.zeros((2, 2), dtype=np.float32))
    assert any(i['code'] == 'RUNTIME_DATABASE_INVALID' for i in verify_runtime_resources(resources, root, deep=False))


def test_verifier_cli_reads_manifest_from_selected_root(tmp_path, capsys):
    from scripts.verify_reference_data import main as verify_main
    (tmp_path / 'manifests').mkdir()
    (tmp_path / 'input.txt').write_text('tiny')
    manifest = {'schema_version': 1, 'release_id': 'custom-test', 'resources': [
        {'id': 'fixture', 'files': [resource_entry(tmp_path, 'input.txt', 'data')]}]}
    (tmp_path / 'manifests/resources.json').write_text(json.dumps(manifest))
    assert verify_main(['--reference-root', str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)['release_id'] == 'custom-test'
