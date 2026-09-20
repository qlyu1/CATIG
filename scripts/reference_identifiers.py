"""Offline HGNC/MGI importer. No network access or coordinate replacement."""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import re
import sqlite3
import tempfile
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

SOURCES = {
    'hgnc': ('human/hgnc_complete_set.txt', 'https://storage.googleapis.com/public-download-files/hgnc/tsv/tsv/hgnc_complete_set.txt'),
    'mgi_sequence': ('mouse/MRK_Sequence.rpt', 'https://www.informatics.jax.org/downloads/reports/MRK_Sequence.rpt'),
    'mgi_names': ('mouse/MRK_List2.rpt.gz', 'https://www.informatics.jax.org/downloads/reports/MRK_List2.rpt.gz'),
    'mgi_models': ('mouse/MGI_Gene_Model_Coord.rpt', 'https://www.informatics.jax.org/downloads/reports/MGI_Gene_Model_Coord.rpt'),
}


def digest(path: Path) -> str:
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def values(value: str) -> list[str]:
    return [part.strip() for part in value.split('|') if part.strip() not in {'', '-', 'null'}]


def records(path: Path, required: set[str]):
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rt', encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle, delimiter='\t')
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f'{path.name}: missing columns {sorted(required - set(reader.fieldnames or []))}')
        count = 0
        for row in reader:
            extra = row.pop(None, [])
            if any(extra) or any(value is None for value in row.values()):
                raise ValueError(f'{path.name}: malformed row {reader.line_num}')
            count += 1
            yield row
        if not count:
            raise ValueError(f'{path.name}: empty source')


def build_identifiers(raw: Path, annotation: Path, output: Path, *, version: str) -> dict:
    """Build in a temporary file; only replace output after all sources validate."""
    paths = {name: raw / relative for name, (relative, _) in SOURCES.items()}
    sources = {name: {'url': SOURCES[name][1], 'sha256': digest(path)} for name, path in paths.items()}
    annotation_hash = digest(annotation)
    genes: dict[str, dict[str, str]] = defaultdict(dict)
    symbols: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    transcripts: dict[str, dict[str, str]] = defaultdict(dict)
    with closing(sqlite3.connect(annotation.as_uri() + '?mode=ro', uri=True)) as local:
        for species, gid, symbol in local.execute('SELECT species,gene_id,gene_symbol FROM genes'):
            genes[species][gid] = symbol
            symbols[species][symbol.casefold()].add(gid)
        for species, tid, gid in local.execute('SELECT species,transcript_id,gene_id FROM transcripts'):
            transcripts[species][tid] = gid
    if not genes['human'] or not genes['mouse']:
        raise ValueError('Annotation must contain human and mouse genes')

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix='.identifiers-', suffix='.sqlite3', delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with closing(sqlite3.connect(temporary)) as db:
            db.executescript('''
                CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE identities(species TEXT, identity TEXT, symbol TEXT NOT NULL,
                    PRIMARY KEY(species,identity)) WITHOUT ROWID;
                CREATE TABLE identifiers(species TEXT, key TEXT, namespace TEXT, identity TEXT,
                    priority INTEGER, source TEXT, PRIMARY KEY(species,key,namespace,identity,source)) WITHOUT ROWID;
                CREATE TABLE targets(species TEXT, identity TEXT, gene_id TEXT, gene_symbol TEXT,
                    PRIMARY KEY(species,identity,gene_id)) WITHOUT ROWID;
            ''')

            def identity(species, sid, symbol):
                existing = db.execute('SELECT symbol FROM identities WHERE species=? AND identity=?', (species, sid)).fetchone()
                if existing and existing[0] != symbol:
                    raise ValueError(f'Conflicting symbols for {sid}: {existing[0]} / {symbol}; download matching source files')
                db.execute('INSERT OR IGNORE INTO identities VALUES (?,?,?)', (species, sid, symbol))

            def add(species, sid, namespace, value, source, priority=0):
                for item in values(value):
                    keys = {item.casefold()}
                    # Only known versioned sequence namespaces lose a numeric version.
                    if namespace in {'ensembl_gene', 'ensembl_transcript', 'ensembl_protein', 'refseq', 'ucsc'}:
                        keys.add(re.sub(r'\.\d+$', '', item).casefold())
                    if namespace == 'entrez':
                        keys.update({f'geneid:{item}', f'ncbigene:{item}'})
                    db.executemany('INSERT OR IGNORE INTO identifiers VALUES (?,?,?,?,?,?)',
                                   [(species, key, namespace, sid, priority, source) for key in keys])

            def link(species, sid, gids):
                db.executemany('INSERT OR IGNORE INTO targets VALUES (?,?,?,?)',
                               [(species, sid, gid, genes[species][gid]) for gid in sorted(gids) if gid in genes[species]])

            # Native annotation identifiers always retain their exact meaning.
            for species, entries in genes.items():
                for gid, symbol in entries.items():
                    sid = f'gencode:{gid}'
                    identity(species, sid, symbol)
                    link(species, sid, [gid])
                    add(species, sid, 'ensembl_gene', gid, 'gencode', -1)
                    add(species, sid, 'symbol', symbol, 'gencode', 2)
                for tid, gid in transcripts[species].items():
                    add(species, f'gencode:{gid}', 'ensembl_transcript', tid, 'gencode', -1)

            human_fields = {'hgnc_id': 'hgnc', 'ensembl_gene_id': 'ensembl_gene', 'entrez_id': 'entrez',
                            'ucsc_id': 'ucsc', 'refseq_accession': 'refseq', 'uniprot_ids': 'uniprot'}
            for row in records(paths['hgnc'], {'symbol', 'status', 'alias_symbol', 'prev_symbol', *human_fields}):
                if row['status'] != 'Approved':
                    continue
                sid, symbol = row['hgnc_id'], row['symbol']
                if not sid.startswith('HGNC:') or not symbol:
                    raise ValueError('Invalid HGNC identity')
                identity('human', sid, symbol)
                add('human', sid, 'symbol', symbol, 'hgnc', 1)
                for field, namespace in human_fields.items():
                    add('human', sid, namespace, row[field], 'hgnc')
                for field in ('alias_symbol', 'prev_symbol'):
                    add('human', sid, 'alias', row[field], 'hgnc', 3)
                for item in values(row.get('mane_select', '')):
                    add('human', sid, 'ensembl_transcript' if item.startswith('ENST') else 'refseq', item, 'hgnc')
                stable = {item.split('.')[0] for item in values(row['ensembl_gene_id'])}
                link('human', sid, stable if stable else symbols['human'].get(symbol.casefold(), set()))

            # Models are ID evidence only: their GRCm39 coordinates are deliberately ignored.
            mouse_models: dict[str, set[str]] = defaultdict(set)
            for row in records(paths['mgi_models'], {'1. MGI accession id', '2. marker type', '3. marker symbol', '6. Entrez gene id', '11. Ensembl gene id'}):
                if row['2. marker type'] not in {'Gene', 'Pseudogene'}:
                    continue
                sid, symbol = row['1. MGI accession id'], row['3. marker symbol']
                identity('mouse', sid, symbol)
                gids = values(row['11. Ensembl gene id'])
                mouse_models[sid].update(item.split('.')[0] for item in gids)
                add('mouse', sid, 'ensembl_gene', row['11. Ensembl gene id'], 'mgi_models')
                add('mouse', sid, 'entrez', row['6. Entrez gene id'], 'mgi_models')

            for row in records(paths['mgi_names'], {'MGI Accession ID', 'Marker Symbol', 'Marker Type', 'Status', 'Marker Synonyms (pipe-separated)'}):
                if row['Status'] != 'O' or row['Marker Type'] not in {'Gene', 'Pseudogene'}:
                    continue
                sid, symbol = row['MGI Accession ID'], row['Marker Symbol']
                identity('mouse', sid, symbol)
                add('mouse', sid, 'mgi', sid, 'mgi_names')
                add('mouse', sid, 'symbol', symbol, 'mgi_names', 1)
                add('mouse', sid, 'alias', row['Marker Synonyms (pipe-separated)'], 'mgi_names', 3)

            mouse_fields = {'UniProt IDs': 'uniprot', 'TrEMBL IDs': 'uniprot', 'RefSeq transcript IDs': 'refseq',
                            'RefSeq protein IDs': 'refseq', 'Ensembl transcript IDs': 'ensembl_transcript',
                            'Ensembl protein IDs': 'ensembl_protein'}
            mouse_transcripts: dict[str, set[str]] = defaultdict(set)
            for row in records(paths['mgi_sequence'], {'MGI Marker Accession ID', 'Marker Symbol', 'Marker Type', 'Status', *mouse_fields}):
                if row['Status'] != 'O' or row['Marker Type'] not in {'Gene', 'Pseudogene'}:
                    continue
                sid, symbol = row['MGI Marker Accession ID'], row['Marker Symbol']
                identity('mouse', sid, symbol)
                add('mouse', sid, 'mgi', sid, 'mgi_sequence')
                add('mouse', sid, 'symbol', symbol, 'mgi_sequence', 1)
                for field, namespace in mouse_fields.items():
                    add('mouse', sid, namespace, row[field], 'mgi_sequence')
                mouse_transcripts[sid].update(transcripts['mouse'][tid.split('.')[0]]
                    for tid in values(row['Ensembl transcript IDs']) if tid.split('.')[0] in transcripts['mouse'])
            for sid, symbol in db.execute("SELECT identity,symbol FROM identities WHERE species='mouse' AND identity NOT LIKE 'gencode:%'").fetchall():
                stable = mouse_models.get(sid, set())
                tids = mouse_transcripts.get(sid, set())
                # Preserve disagreement as multiple candidates. Missing current IDs cannot
                # silently redirect to a same-named but different gene in old annotations.
                candidates = (stable | tids) if stable or tids else symbols['mouse'].get(symbol.casefold(), set())
                link('mouse', sid, candidates)

            # The composite primary key already indexes (species, key).
            stats = dict(Counter({
                'identifiers': db.execute('SELECT COUNT(*) FROM identifiers').fetchone()[0],
                'unlinked_identities': db.execute('SELECT COUNT(*) FROM identities i WHERE NOT EXISTS '
                    '(SELECT 1 FROM targets t WHERE t.species=i.species AND t.identity=i.identity)').fetchone()[0],
                'ambiguous_keys': db.execute('SELECT COUNT(*) FROM (SELECT species,key FROM identifiers '
                    'WHERE source != \'gencode\' GROUP BY species,key HAVING COUNT(DISTINCT identity)>1)').fetchone()[0],
            }))
            metadata = {'schema_version': 1, 'version': version, 'built_at': datetime.now(timezone.utc).isoformat(),
                        'annotation_sha256': annotation_hash, 'sources': sources, 'statistics': stats}
            db.executemany('INSERT INTO metadata VALUES (?,?)', [(key, json.dumps(value)) for key, value in metadata.items()])
            db.commit()
            if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Identifier database integrity check failed')
        if digest(annotation) != annotation_hash or any(digest(paths[name]) != item['sha256'] for name, item in sources.items()):
            raise ValueError('Source data changed during identifier preparation')
        # Public reference data must be readable by the non-root Docker user.
        temporary.chmod(0o644)
        temporary.replace(output)
        return stats
    finally:
        temporary.unlink(missing_ok=True)
