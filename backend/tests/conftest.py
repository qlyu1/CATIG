from __future__ import annotations

import json
import sqlite3
from collections.abc import AsyncIterator
from pathlib import Path

import numpy as np
import pytest
import pytest_asyncio
from alembic.config import Config
from httpx import ASGITransport, AsyncClient

from alembic import command
from app.main import create_app
from app.settings import Settings

BACKEND_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unit tests use explicit fixtures, never the developer's private .env."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)


@pytest.fixture
def reference_data_dir(tmp_path: Path) -> Path:
    """Create a tiny manifest tree so unit tests never touch production-sized resources."""

    root = tmp_path / "reference-data"
    manifest_dir = root / "manifests"
    manifest_dir.mkdir(parents=True)

    resources: list[dict[str, object]] = []
    for species, assembly in (("human", "hg38"), ("mouse", "mm10")):
        relative_path = f"genomes/{species}/{assembly}/genome.fa"
        resource_file = root / relative_path
        resource_file.parent.mkdir(parents=True)
        sequence = "A" * 100 + "ACGTACGTACGTACGTACGTAGG" * 12 + "A" * 100
        header = ">chr14\n"
        resource_file.write_text(f"{header}{sequence}\n", encoding="utf-8")
        index_file = resource_file.with_suffix(".fa.fai")
        index_file.write_text(
            f"chr14\t{len(sequence)}\t{len(header)}\t{len(sequence)}\t{len(sequence) + 1}\n",
            encoding="ascii",
        )
        resources.append(
            {
                "id": f"genome.{species}.{assembly}",
                "kind": "reference_genome",
                "version": assembly,
                "species": [species],
                "assemblies": [assembly],
                "files": [
                    {
                        "path": relative_path,
                        "entry_type": "file",
                        "role": "fasta",
                        "size": resource_file.stat().st_size,
                        "checksum_status": "verified",
                        "sha256": "0" * 64,
                    },
                    {
                        "path": f"{relative_path}.fai",
                        "entry_type": "file",
                        "role": "fai",
                        "size": index_file.stat().st_size,
                        "checksum_status": "verified",
                        "sha256": "0" * 64,
                    },
                ],
            }
        )

    gene_catalog_path = root / "annotations" / "gene-models.sqlite3"
    gene_catalog_path.parent.mkdir(parents=True)
    with sqlite3.connect(gene_catalog_path) as connection:
        connection.execute(
            """
            CREATE TABLE genes (
                species TEXT NOT NULL,
                gene_id TEXT NOT NULL,
                gene_symbol TEXT NOT NULL,
                gene_type TEXT,
                chrom TEXT NOT NULL,
                start INTEGER NOT NULL,
                end INTEGER NOT NULL,
                strand TEXT NOT NULL,
                annotation_release TEXT NOT NULL,
                PRIMARY KEY (species, gene_id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE transcripts (
                species TEXT NOT NULL,
                transcript_id TEXT NOT NULL,
                gene_id TEXT NOT NULL,
                gene_symbol TEXT NOT NULL,
                transcript_type TEXT,
                chrom TEXT NOT NULL,
                start INTEGER NOT NULL,
                end INTEGER NOT NULL,
                strand TEXT NOT NULL,
                PRIMARY KEY (species, transcript_id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE cds (
                species TEXT NOT NULL,
                gene_id TEXT NOT NULL,
                gene_symbol TEXT NOT NULL,
                transcript_id TEXT NOT NULL,
                chrom TEXT NOT NULL,
                start INTEGER NOT NULL,
                end INTEGER NOT NULL,
                strand TEXT NOT NULL,
                exon_number INTEGER,
                protein_id TEXT,
                phase TEXT
            )
            """
        )
        connection.executemany(
            "INSERT INTO genes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                ("human", "ENSG00000092054", "MYH7", "protein_coding", "chr14", 10, 450, "-", "test"),
                ("human", "ENSG00000141510", "TP53", "protein_coding", "chr17", 10, 100, "-", "test"),
                ("mouse", "ENSMUSG00000053093", "Myh7", "protein_coding", "chr14", 10, 450, "+", "test"),
            ],
        )
        connection.executemany(
            "INSERT INTO transcripts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                ("human", "ENST_TEST_LONG", "ENSG00000092054", "MYH7", "protein_coding", "chr14", 80, 400, "-"),
                ("human", "ENST_TEST_SHORT", "ENSG00000092054", "MYH7", "protein_coding", "chr14", 100, 330, "-"),
                ("human", "ENST_NONCODING", "ENSG00000092054", "MYH7", "lncRNA", "chr14", 90, 360, "-"),
                ("mouse", "ENSMUST_TEST", "ENSMUSG00000053093", "Myh7", "protein_coding", "chr14", 80, 400, "+"),
            ],
        )
        connection.executemany(
            "INSERT INTO cds VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                ("human", "ENSG00000092054", "MYH7", "ENST_TEST_LONG", "chr14", 100, 220, "-", 2, None, "0"),
                ("human", "ENSG00000092054", "MYH7", "ENST_TEST_LONG", "chr14", 250, 380, "-", 1, None, "0"),
                ("human", "ENSG00000092054", "MYH7", "ENST_TEST_SHORT", "chr14", 100, 190, "-", 2, None, "0"),
                ("human", "ENSG00000092054", "MYH7", "ENST_TEST_SHORT", "chr14", 250, 330, "-", 1, None, "0"),
                ("human", "ENSG00000092054", "MYH7", "ENST_NONCODING", "chr14", 100, 200, "-", 1, None, "0"),
                ("mouse", "ENSMUSG00000053093", "Myh7", "ENSMUST_TEST", "chr14", 100, 220, "+", 1, None, "0"),
                ("mouse", "ENSMUSG00000053093", "Myh7", "ENSMUST_TEST", "chr14", 250, 380, "+", 2, None, "0"),
            ],
        )
    resources.append(
        {
            "id": "annotation.gencode",
            "kind": "gene_annotation",
            "version": "test",
            "species": ["human", "mouse"],
            "assemblies": ["hg38", "mm10"],
            "files": [
                {
                    "path": "annotations/gene-models.sqlite3",
                    "entry_type": "file",
                    "role": "query_database",
                    "size": gene_catalog_path.stat().st_size,
                    "checksum_status": "verified",
                    "sha256": "0" * 64,
                }
            ],
        }
    )

    fantom_path = root / "expression" / "fantom5" / "fantom5.sqlite3"
    fantom_path.parent.mkdir(parents=True)
    with sqlite3.connect(fantom_path) as connection:
        connection.execute(
            """
            CREATE TABLE contexts (
                species TEXT NOT NULL,
                context_id TEXT NOT NULL,
                display_name TEXT NOT NULL,
                sample_indices_json TEXT NOT NULL,
                sample_ids_json TEXT NOT NULL,
                replicate_count INTEGER NOT NULL,
                PRIMARY KEY (species, context_id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE peaks (
                species TEXT NOT NULL,
                peak_id TEXT NOT NULL,
                matrix_row INTEGER NOT NULL,
                source_build TEXT NOT NULL,
                chrom TEXT NOT NULL,
                start INTEGER NOT NULL,
                end INTEGER NOT NULL,
                strand TEXT NOT NULL,
                summit_start INTEGER NOT NULL,
                summit_end INTEGER NOT NULL,
                target_build TEXT NOT NULL,
                target_chrom TEXT,
                target_start INTEGER,
                target_end INTEGER,
                target_strand TEXT,
                liftover_status TEXT NOT NULL,
                short_description TEXT,
                description TEXT,
                association_with_transcript TEXT,
                entrez_gene_id TEXT,
                hgnc_id TEXT,
                uniprot_id TEXT,
                gene_symbol TEXT,
                PRIMARY KEY (species, peak_id)
            )
            """
        )
        connection.executemany(
            "INSERT INTO contexts VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("human", "human:cardiomyocyte-abcd1234", "cardiomyocyte", "[0]", '["human-1"]', 1),
                ("mouse", "mouse:cardiomyocyte-abcd1234", "cardiomyocyte", "[0]", '["mouse-1"]', 1),
            ],
        )
        connection.executemany(
            "INSERT INTO peaks VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    "human",
                    "human-myh7-p1",
                    0,
                    "hg19",
                    "chr14",
                    195,
                    205,
                    "-",
                    200,
                    201,
                    "hg38",
                    "chr14",
                    200,
                    201,
                    "-",
                    "unique_mapped",
                    "MYH7 p1",
                    None,
                    None,
                    "4625",
                    None,
                    None,
                    "MYH7",
                ),
                (
                    "mouse",
                    "mouse-myh7-p1",
                    0,
                    "mm9",
                    "chr14",
                    195,
                    205,
                    "-",
                    200,
                    201,
                    "mm10",
                    "chr14",
                    200,
                    201,
                    "-",
                    "unique_mapped",
                    "Myh7 p1",
                    None,
                    None,
                    None,
                    None,
                    None,
                    "Myh7",
                ),
            ],
        )
    matrix_directory = fantom_path.parent / "matrices"
    matrix_directory.mkdir()
    human_matrix_path = matrix_directory / "human.float32.npy"
    mouse_matrix_path = matrix_directory / "mouse.float32.npy"
    np.save(human_matrix_path, np.asarray([[50.0]], dtype=np.float32))
    np.save(mouse_matrix_path, np.asarray([[40.0]], dtype=np.float32))
    resources.append(
        {
            "id": "expression.fantom5",
            "kind": "tss_expression",
            "version": "test",
            "species": ["human", "mouse"],
            "assemblies": ["hg19", "hg38", "mm9", "mm10"],
            "files": [
                {
                    "path": "expression/fantom5/fantom5.sqlite3",
                    "entry_type": "file",
                    "role": "query_database",
                    "size": fantom_path.stat().st_size,
                    "checksum_status": "verified",
                    "sha256": "0" * 64,
                },
                {
                    "path": "expression/fantom5/matrices/human.float32.npy",
                    "entry_type": "file",
                    "role": "human_tpm_matrix",
                    "size": human_matrix_path.stat().st_size,
                    "checksum_status": "verified",
                    "sha256": "0" * 64,
                },
                {
                    "path": "expression/fantom5/matrices/mouse.float32.npy",
                    "entry_type": "file",
                    "role": "mouse_tpm_matrix",
                    "size": mouse_matrix_path.stat().st_size,
                    "checksum_status": "verified",
                    "sha256": "0" * 64,
                },
            ],
        }
    )

    with sqlite3.connect(gene_catalog_path) as connection:
        connection.execute('CREATE TABLE fantom_gene_peaks(species,gene_id,peak_id,status,mapping_method)')
        for species, gene, symbol in connection.execute('SELECT species,gene_id,gene_symbol FROM genes').fetchall():
            if symbol.casefold() == 'myh7':
                connection.execute('INSERT INTO fantom_gene_peaks VALUES (?,?,?,?,?)',
                                   (species, gene, f'{species}-myh7-p1', 'ready', 'test_stable_id'))
    identifier_path = root / 'identifiers/identifiers.sqlite3'
    identifier_path.parent.mkdir()
    with sqlite3.connect(identifier_path) as identifiers, sqlite3.connect(gene_catalog_path) as genes:
        identifiers.executescript('''
            CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE identities(species TEXT,identity TEXT,symbol TEXT);
            CREATE TABLE identifiers(species TEXT,key TEXT,namespace TEXT,identity TEXT,priority INTEGER,source TEXT);
            CREATE TABLE targets(species TEXT,identity TEXT,gene_id TEXT,gene_symbol TEXT);
            CREATE INDEX lookup_key ON identifiers(species,key,priority);
        ''')
        identifiers.executemany('INSERT INTO metadata VALUES (?,?)', [
            ('schema_version', '1'), ('version', '"test"'), ('annotation_sha256', json.dumps('0' * 64)),
        ])
        for species, gid, symbol in genes.execute('SELECT species,gene_id,gene_symbol FROM genes'):
            identifiers.execute('INSERT INTO identities VALUES (?,?,?)', (species, gid, symbol))
            identifiers.execute('INSERT INTO targets VALUES (?,?,?,?)', (species, gid, gid, symbol))
            for key in (gid.lower(), symbol.lower()):
                identifiers.execute('INSERT INTO identifiers VALUES (?,?,?,?,?,?)', (species, key, 'symbol', gid, 1, 'test'))
        for species, key, gid in [('human', 'p12883', 'ENSG00000092054'), ('human', 'p04637', 'ENSG00000141510'),
                                  ('mouse', 'q91z83', 'ENSMUSG00000053093')]:
            identifiers.execute('INSERT INTO identifiers VALUES (?,?,?,?,?,?)', (species, key, 'uniprot', gid, 0, 'test'))
    resources.append({'id': 'annotation.identifiers', 'kind': 'gene_identifiers', 'version': 'test',
        'species': ['human', 'mouse'], 'files': [{'path': 'identifiers/identifiers.sqlite3', 'entry_type': 'file',
        'role': 'query_database', 'size': identifier_path.stat().st_size, 'checksum_status': 'verified', 'sha256': '0' * 64}]})
    manifest = {
        "schema_version": 1,
        "release_id": "contexttss-crispr-reference-2026.09",
        "resources": resources,
    }
    for resource in resources:
        for entry in resource['files']:
            if entry['path'] == 'annotations/gene-models.sqlite3':
                entry['size'] = gene_catalog_path.stat().st_size
    (manifest_dir / "resources.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root


@pytest.fixture
def migrated_database_url(tmp_path: Path) -> str:
    database_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    alembic_config = Config(BACKEND_ROOT / "alembic.ini")
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")
    return database_url


@pytest_asyncio.fixture
async def client(
    tmp_path: Path,
    reference_data_dir: Path,
    migrated_database_url: str,
) -> AsyncIterator[AsyncClient]:
    settings = Settings(
        reference_data_dir=reference_data_dir,
        runtime_dir=tmp_path,
        database_url=migrated_database_url,
        task_token_secret="unit-test-secret-with-enough-entropy",
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as test_client:
            yield test_client
