import json
import sqlite3
from contextlib import closing

import pytest

from scripts.reference_tss import REQUIRED_ROLES, build_catalog, digest, load_sources
from scripts.reference_gene_identity import build_fantom_identity


def test_fantom_bridge_matches_stable_ids_across_renames_and_records_conflicts(tss_inputs, tmp_path):
    database, _, _, paths, _, _ = tss_inputs
    paths['human_mane_select_summary'].write_text(
        'Ensembl_Gene\tHGNC_ID\t#NCBI_GeneID\tRefSeq_nuc\nH1.2\tHGNC:25565\tGeneID:55732\tNM_H1.2\n'
    )
    fantom = tmp_path / 'fantom.sqlite3'
    with sqlite3.connect(fantom) as connection:
        connection.execute('CREATE TABLE peaks(species,peak_id,gene_symbol,hgnc_id,entrez_gene_id,association_with_transcript,'
                           'target_build,target_chrom,target_start,target_strand,liftover_status)')
        connection.executemany('INSERT INTO peaks(species,peak_id,gene_symbol,hgnc_id,entrez_gene_id,association_with_transcript) VALUES (?,?,?,?,?,?)', [
            ('human', 'renamed', 'C1orf112', '25565', '55732', ''),
            ('human', 'conflict', 'OTHER', '25565', '', ''),
            ('mouse', 'mouse-rename', 'OldMouseName', '', '10', ''),
        ])
    with sqlite3.connect(database) as connection:
        connection.execute('ALTER TABLE genes ADD COLUMN gene_symbol TEXT')
        connection.execute("UPDATE genes SET gene_symbol=CASE species WHEN 'human' THEN 'FIRRM' ELSE 'NewMouseName' END")
        connection.execute("INSERT INTO genes VALUES ('human','H2','chr1','+','OTHER')")
        audit = build_fantom_identity(connection, fantom, paths)
        assert audit == {'ready': 2, 'ambiguous': 1}
        rows = connection.execute('SELECT species,gene_id,peak_id,status FROM fantom_gene_peaks ORDER BY peak_id,gene_id').fetchall()
        assert rows == [
            ('human','H1','conflict','ambiguous'), ('human','H2','conflict','ambiguous'),
            ('mouse','ENSMUSG1','mouse-rename','ready'), ('human','H1','renamed','ready'),
        ]
        evidence = json.loads(connection.execute('SELECT evidence_json FROM fantom_identity_audit').fetchone()[0])
        assert evidence['matches'] == {'hgnc': ['H1'], 'symbol': ['H2']}


@pytest.mark.parametrize('species,build,transcript', [
    ('human', 'hg38', 'ENST00000435212'), ('mouse', 'mm10', 'ENSMUST00000000001'),
])
@pytest.mark.parametrize('scenario,expected', [
    ('different_chromosome', 'ready'),
    ('different_strand', 'ready'),
    ('same_locus', 'ambiguous'),
    ('outside_transcript', 'ambiguous'),
    ('wrong_assembly', 'ambiguous'),
    ('failed_liftover', 'ambiguous'),
    ('symbol_only', 'ambiguous'),
])
def test_identity_resolution_requires_corroborated_transcript_coordinates(
    tss_inputs, tmp_path, species, build, transcript, scenario, expected,
):
    database, _, _, paths, _, _ = tss_inputs
    fantom = tmp_path / 'fantom.sqlite3'
    with sqlite3.connect(fantom) as connection:
        connection.execute('CREATE TABLE peaks(species,peak_id,gene_symbol,hgnc_id,entrez_gene_id,association_with_transcript,'
                           'target_build,target_chrom,target_start,target_strand,liftover_status)')
        connection.execute('INSERT INTO peaks VALUES (?,?,?,?,?,?,?,?,?,?,?)', (
            species, 'peak', 'OLD', '', '', '' if scenario == 'symbol_only' else f'14bp_to_{transcript}.2_5end',
            'hg19' if scenario == 'wrong_assembly' else build, 'chr2',
            90 if scenario == 'outside_transcript' else 110, '+',
            'unmapped' if scenario == 'failed_liftover' else 'unique_mapped',
        ))
    with sqlite3.connect(database) as connection:
        connection.execute('ALTER TABLE genes ADD COLUMN gene_symbol TEXT')
        connection.execute("UPDATE genes SET gene_symbol='UNRELATED'")
        connection.executemany('INSERT INTO genes VALUES (?,?,?,?,?)', [
            (species, 'OLD_GENE', 'chr2' if scenario in ('same_locus', 'different_strand') else 'chrM',
             '-' if scenario == 'different_strand' else '+', 'OLD'),
            (species, 'TRANSCRIPT_GENE', 'chr2', '+', 'CURRENT'),
        ])
        connection.execute('INSERT INTO transcripts VALUES (?,?,?,?,?,?,?)',
                           (species, transcript, 'TRANSCRIPT_GENE', 'chr2', 100, 200, '+'))
        report = build_fantom_identity(connection, fantom, paths)
        assert report == {expected: 1}
        statuses = dict(connection.execute('SELECT gene_id,status FROM fantom_gene_peaks'))
        assert statuses['OLD_GENE'] == ('rejected' if expected == 'ready' else 'ambiguous')
        if scenario != 'symbol_only':
            assert statuses['TRANSCRIPT_GENE'] == expected
        evidence = json.loads(connection.execute('SELECT evidence_json FROM fantom_identity_audit').fetchone()[0])
        assert evidence['selected_genes'] == (['TRANSCRIPT_GENE'] if expected == 'ready' else [])


@pytest.fixture
def tss_inputs(tmp_path):
    root = tmp_path / "raw"
    root.mkdir()
    texts = {
        "human_mane_select_summary": "MANE_status\tEnsembl_Gene\tEnsembl_nuc\tRefSeq_nuc\tGRCh38_chr\tchr_start\tchr_end\tchr_strand\nMANE Select\tH1.2\tHT1.3\tNM_H1.2\tNC_H\t101\t200\t+\n",
        "human_refseq_accession_to_ucsc_contig": "# Assembly name: GRCh38.p14\n1\tassembled-molecule\t1\tChromosome\tCM_H\t=\tNC_H\tPrimary Assembly\t1000\tchr1\n",
        "mouse_refseq_accession_to_ucsc_contig": "# Assembly name: GRCm38.p6\n1\tassembled-molecule\t1\tChromosome\tCM_M\t=\tNC_M\tC57BL/6J\t1000\tchr1\n",
        "mouse_refseq_select_annotation": "#!genome-build GRCm38.p6\n#!annotation-source NCBI Mus musculus Updated Annotation Release 108.20200622\nNC_M\tRefSeq\tmRNA\t201\t300\t.\t-\t.\tDbxref=GeneID:10;tag=RefSeq Select;transcript_id=NM_M1.2\n",
        "mouse_gene_id_to_ensembl_gene_id_cross_references": "#tax_id\tGeneID\tdbXrefs\n10090\t10\tEnsembl:ENSMUSG1\n10091\t10\tEnsembl:ENSMUSG_other\n",
        "mouse_official_canonical_transcript_internal_ids": "1\t1\t11\tENSMUSG1\n",
        "mouse_transcript_internal_to_stable_ids": "11\t1\tMT1\t2\t201\t300\t-1\n",
        "ensembl_dump_column_definitions": "CREATE TABLE `gene` (\n  `gene_id` int,\n  `is_current` int,\n  `canonical_transcript_id` int,\n  `stable_id` text\n) ENGINE=MyISAM;\nCREATE TABLE `transcript` (\n  `transcript_id` int,\n  `gene_id` int,\n  `stable_id` text,\n  `version` int,\n  `seq_region_start` int,\n  `seq_region_end` int,\n  `seq_region_strand` int\n) ENGINE=MyISAM;\n",
        "ensembl_release_and_assembly_metadata": "1\t1\tschema_version\t100\n2\t1\tassembly.name\tGRCm38.p6\n",
    }
    paths = {}
    for role in REQUIRED_ROLES:
        paths[role] = root / (role + ".txt")
        paths[role].write_text(texts[role])
    payload = {
        "kind": "raw_annotation_download_inventory",
        "schema_version": 1,
        "release_metadata": {
            "human_mane": {"assembly": "GRCh38", "release": "1.5"},
            "mouse_refseq": {"assembly": "GRCm38.p6", "release": "108.20200622"},
            "mouse_canonical": {"ensembl_release": 100, "gencode_release": "M25"},
        },
        "sources": [
            {
                "role": role,
                "path": path.name,
                "size_bytes": path.stat().st_size,
                "sha256": digest(path),
            }
            for role, path in paths.items()
        ],
    }
    inventory = root / "sources.json"
    inventory.write_text(json.dumps(payload))
    gtf = root / "human.gtf"
    gtf.write_text(
        'chr1\tGENCODE\ttranscript\t101\t200\t.\t+\t.\tgene_id "H1.2"; transcript_id "HT1.3"; tag "basic"; tag "Ensembl_canonical"; tag "other";\n'
    )
    fai = root / "genome.fai"
    fai.write_text("chr1\t1000\t6\t1000\t1001\n")
    database = tmp_path / "genes.sqlite3"
    with sqlite3.connect(database) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript("""
            CREATE TABLE genes(species, gene_id, chrom, strand);
            CREATE TABLE transcripts(species, transcript_id, gene_id, chrom, start, end, strand);
            INSERT INTO genes VALUES ('human','H1','chr1','+'), ('mouse','ENSMUSG1','chr1','-');
            INSERT INTO transcripts VALUES ('mouse','MT1','ENSMUSG1','chr1',200,300,'-');
        """)
    conn.close()
    return database, inventory, payload, paths, gtf, {"human": fai, "mouse": fai}


def test_import_preserves_source_versions_tags_and_five_prime_coordinates(tss_inputs):
    database, inventory, payload, paths, gtf, indexes = tss_inputs
    assert load_sources(inventory)[0] == payload
    with sqlite3.connect(database) as conn:
        report = build_catalog(conn, payload, paths, gtf, indexes)
        rows = conn.execute(
            "SELECT source, transcript_id, position_0based, status FROM transcript_tss ORDER BY source"
        ).fetchall()
    assert rows == [
        ("ensembl_canonical", "MT1.2", 299, "ready"),
        ("gencode_canonical", "HT1.3", 100, "ready"),
        ("mane_select", "HT1.3", 100, "ready"),
        ("refseq_select", "NM_M1.2", 299, "ready"),
    ]
    assert all(counts["ready"] == 1 for counts in report.values())


def test_checksums_and_assembly_metadata_are_required(tss_inputs):
    _, inventory, payload, paths, _, _ = tss_inputs
    paths["human_mane_select_summary"].write_text("damaged")
    with pytest.raises(ValueError, match="checksum"):
        load_sources(inventory)
    payload["sources"] = [
        item
        for item in payload["sources"]
        if item["role"] != "human_mane_select_summary"
    ]
    inventory.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="Missing TSS source"):
        load_sources(inventory)


def test_full_reference_build_includes_transcript_sources(tss_inputs):
    import gzip

    from scripts.prepare_reference_data import build, build_parser
    from scripts.verify_reference_data import verify_manifest
    from tests.test_prepare_reference_data import ReferenceDataBuilderTests

    _, inventory, _, _, _, _ = tss_inputs
    fixture = ReferenceDataBuilderTests()
    fixture.setUp()
    try:
        for species, gene, transcript, start, end, strand, filename in (
            ("human", "H1", "HT1.3", 101, 200, "+", "gencode.v48.annotation.gtf"),
            ("mouse", "ENSMUSG1", "MT1.2", 201, 300, "-", "gencode.vM25.annotation.gtf.gz"),
        ):
            attrs = f'gene_id "{gene}"; gene_name "{gene}"; gene_type "protein_coding";'
            gtf = f"chr1\tGENCODE\tgene\t{start}\t{end}\t.\t{strand}\t.\t{attrs}\n"
            gtf += f'chr1\tGENCODE\ttranscript\t{start}\t{end}\t.\t{strand}\t.\t{attrs} transcript_id "{transcript}"; tag "Ensembl_canonical";\n'
            path = fixture.raw / "annotations" / filename
            if path.suffix == ".gz":
                with gzip.open(path, "wt") as stream:
                    stream.write(gtf)
            else:
                path.write_text(gtf)
        with gzip.open(fixture.raw / "genomes/hg38.fa.gz", "wt") as stream:
            stream.write(">chr1\n" + "ACGT" * 250 + "\n")
        (fixture.raw / "genomes/mm10.fa").write_text(">chr1\n" + "ACGT" * 250 + "\n")
        args = build_parser().parse_args([
            "--raw-dir", str(fixture.raw), "--output-dir", str(fixture.output),
            "--tss-sources", str(inventory), "--release-id", "test-tss-full",
        ])
        build(args)
        manifest = json.loads((fixture.output / "manifests/resources.json").read_text())
        assert verify_manifest(manifest, fixture.output, deep=True, require_complete=True)["valid"]
        with sqlite3.connect(fixture.output / "annotations/gene-models.sqlite3") as connection:
            assert connection.execute("SELECT COUNT(*) FROM transcript_tss WHERE status='ready'").fetchone()[0] == 4
    finally:
        fixture.doCleanups()


@pytest.mark.parametrize(
    "role,before,after",
    [
        ("mouse_refseq_select_annotation", "GRCm38.p6", "GRCm39"),
        ("mouse_refseq_select_annotation", "108.20200622", "109"),
        ("mouse_refseq_accession_to_ucsc_contig", "GRCm38.p6", "GRCm39"),
        ("ensembl_release_and_assembly_metadata", "GRCm38.p6", "GRCm39"),
    ],
)
def test_incompatible_annotation_fails_build(tss_inputs, role, before, after):
    database, _, payload, paths, gtf, indexes = tss_inputs
    paths[role].write_text(paths[role].read_text().replace(before, after))
    with sqlite3.connect(database) as conn, pytest.raises(ValueError):
        build_catalog(conn, payload, paths, gtf, indexes)


def test_ambiguous_mapping_is_not_silently_selected(tss_inputs):
    database, _, payload, paths, gtf, indexes = tss_inputs
    mapping = paths["mouse_gene_id_to_ensembl_gene_id_cross_references"]
    mapping.write_text(
        mapping.read_text() + "10090\t20\tEnsembl:ENSMUSG1|Ensembl:ENSMUSG2\n"
    )
    gff = paths["mouse_refseq_select_annotation"]
    gff.write_text(
        gff.read_text()
        + "NC_M\tRefSeq\tmRNA\t201\t300\t.\t-\t.\tDbxref=GeneID:20;tag=RefSeq Select;transcript_id=NM_AMBIG.1\n"
    )
    with sqlite3.connect(database) as conn:
        build_catalog(conn, payload, paths, gtf, indexes)
        assert conn.execute(
            "SELECT status FROM transcript_tss WHERE transcript_id='NM_AMBIG.1'"
        ).fetchone() == ("ambiguous_gene_mapping",)


@pytest.mark.parametrize("fail_validation", [False, True])
def test_tss_only_publication_preserves_other_resources(tss_inputs, tmp_path, monkeypatch, fail_validation):
    from scripts.prepare_reference_data import build, build_parser, resource_entry

    database, inventory, _, _, gtf, indexes = tss_inputs
    root = tmp_path / "references"
    (root / "manifests").mkdir(parents=True)
    for source in (database, gtf, indexes["human"]):
        (root / source.name).write_bytes(source.read_bytes())
    for species in ("human", "mouse"):
        (root / f"{species}.fai").write_bytes(indexes[species].read_bytes())
    with closing(sqlite3.connect(root / database.name)) as connection:
        connection.execute('PRAGMA journal_mode=DELETE')
        connection.execute('ALTER TABLE genes ADD COLUMN gene_symbol TEXT')
        connection.execute('UPDATE genes SET gene_symbol=gene_id')
        connection.commit()
    with closing(sqlite3.connect(root / 'fantom.sqlite3')) as connection:
        connection.execute('CREATE TABLE peaks(species,peak_id,gene_symbol,hgnc_id,entrez_gene_id,association_with_transcript,'
                           'target_build,target_chrom,target_start,target_strand,liftover_status)')
        connection.commit()
    manifest = {
        "schema_version": 1,
        "release_id": "before",
        "resources": [
            {
                "id": "annotation.gencode",
                "version": "old",
                "files": [
                    resource_entry(root, database.name, "query_database"),
                    resource_entry(root, gtf.name, "human_gtf"),
                ],
            },
            {'id': 'expression.fantom5', 'files': [resource_entry(root, 'fantom.sqlite3', 'query_database')]},
            *[
                {
                    "id": f"genome.{species}.{assembly}",
                    "files": [resource_entry(root, f"{species}.fai", "fai")],
                }
                for species, assembly in (("human", "hg38"), ("mouse", "mm10"))
            ],
        ],
    }
    manifest_path = root / "manifests/resources.json"
    manifest_path.write_text(json.dumps(manifest))
    original_gene_hash = digest(root / database.name)
    args = build_parser().parse_args(
        [
            "--tss-only",
            "--tss-sources",
            str(inventory),
            "--output-dir",
            str(root),
            "--release-id",
            "after",
        ]
    )
    if fail_validation:
        monkeypatch.setattr("scripts.prepare_reference_data.verify_manifest", lambda *a, **kw: {
            "valid": False, "issues": [{"code": "TEST_VALIDATION_FAILURE"}],
        })
        with pytest.raises(ValueError, match="reference validation failed"):
            build(args)
        assert json.loads(manifest_path.read_text()) == manifest
        assert digest(root / database.name) == original_gene_hash
        return
    build(args)
    published = json.loads(manifest_path.read_text())
    assert published["release_id"] == "after"
    assert digest(root / database.name) == original_gene_hash
    assert published["resources"][1:] == manifest["resources"][1:]
    catalog = next(
        item
        for item in published["resources"][0]["files"]
        if item["role"] == "query_database"
    )
    assert digest(root / catalog["path"]) == catalog["sha256"]
    with sqlite3.connect(root / catalog["path"]) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    assert not (root / (catalog["path"] + "-wal")).exists()
    with pytest.raises(FileExistsError, match="already exists"):
        args.release_id = "before"
        # An occupied release directory must never be overwritten.
        (root / "annotations/tss/before").mkdir()
        build(args)
