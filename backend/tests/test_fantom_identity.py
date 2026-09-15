import json
import sqlite3

import pytest

from app.design.fantom_identity import describe_identity_conflicts


@pytest.fixture
def identity_db():
    connection = sqlite3.connect(':memory:')
    connection.executescript('''
        CREATE TABLE genes(species,gene_id,gene_symbol,chrom,strand);
        CREATE TABLE fantom_gene_peaks(species,gene_id,peak_id,status,mapping_method);
        CREATE TABLE fantom_identity_audit(species,peak_id,resolution,evidence_json);
    ''')
    connection.executemany('INSERT INTO genes VALUES (?,?,?,?,?)', [
        ('human', f'GENE{i}', f'Name{i}', 'chr2', '-') for i in range(6)
    ])
    yield connection
    connection.close()


def add_peak(connection, name, resolution='ambiguous', *, chrom='chr2', strand='-', matches=None):
    connection.execute('INSERT INTO fantom_gene_peaks VALUES (?,?,?,?,?)',
                       ('human', 'GENE0', name, 'ambiguous', 'transcript'))
    connection.execute('INSERT INTO fantom_identity_audit VALUES (?,?,?,?)', (
        'human', name, resolution, json.dumps({
            'target': {'build': 'hg38', 'chrom': chrom, 'start': 99, 'strand': strand},
            'matches': matches or {'symbol': ['GENE0'], 'transcript': ['GENE0', 'GENE1']},
        }),
    ))


def test_conflicts_group_counts_and_cap_examples_and_genes(identity_db):
    for index in range(12):
        add_peak(identity_db, f'peak{index:02}', matches={
            'symbol': ['GENE0'], 'transcript': [f'GENE{i}' for i in range(6)],
        })
    groups = describe_identity_conflicts(identity_db, 'human', 'GENE0', 12)
    assert len(groups) == 1
    group = groups[0]
    assert group.reason == 'multiple_genes' and group.peak_count == 12
    assert len(group.examples) == 2
    example = group.examples[0]
    assert example.peak_id == 'peak00' and example.position_0based == 99
    assert example.total_genes == 6 and len(example.genes) == 4
    assert example.genes[0].gene_id == 'GENE0'
    assert example.genes[0].matched_by == ('symbol', 'transcript')


def test_coordinate_conflicts_distinguish_chromosome_and_strand(identity_db):
    add_peak(identity_db, 'chrom', 'coordinate_conflict', chrom='chr3')
    add_peak(identity_db, 'strand', 'coordinate_conflict', strand='+')
    groups = describe_identity_conflicts(identity_db, 'human', 'GENE0', 2)
    assert [(group.reason, group.peak_count) for group in groups] == [
        ('chromosome_mismatch', 1), ('strand_mismatch', 1),
    ]
    assert groups[1].examples[0].strand == '+'
    assert groups[1].examples[0].genes[0].strand == '-'


@pytest.mark.parametrize('missing', ['table', 'row', 'malformed'])
def test_unavailable_audit_is_explicit_and_preserves_blocking(identity_db, missing):
    add_peak(identity_db, 'peak')
    if missing == 'table':
        identity_db.execute('DROP TABLE fantom_identity_audit')
    elif missing == 'row':
        identity_db.execute('DELETE FROM fantom_identity_audit')
    else:
        identity_db.execute("UPDATE fantom_identity_audit SET evidence_json='invalid json'")
    groups = describe_identity_conflicts(identity_db, 'human', 'GENE0', 1)
    assert groups[0].reason == 'unresolved'
    assert groups[0].peak_count == 1 and not groups[0].examples
