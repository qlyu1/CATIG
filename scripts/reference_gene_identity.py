"""Build a frozen gene-to-FANTOM bridge from explicit cross references."""

import csv
import gzip
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing


def build_fantom_identity(connection, fantom_path, paths):
    connection.executescript("""
        DROP TABLE IF EXISTS fantom_gene_peaks;
        CREATE TABLE fantom_gene_peaks (
            species TEXT, gene_id TEXT, peak_id TEXT, status TEXT, mapping_method TEXT,
            PRIMARY KEY(species, gene_id, peak_id)
        );
        DROP TABLE IF EXISTS fantom_identity_audit;
        CREATE TABLE fantom_identity_audit (
            species TEXT, peak_id TEXT, resolution TEXT, evidence_json TEXT,
            PRIMARY KEY(species, peak_id)
        );
    """)
    identifiers = defaultdict(set)
    symbols = defaultdict(set)
    genes = set()
    locations = {}
    transcript_locations = defaultdict(list)
    for species, gene, symbol, chrom, strand in connection.execute(
        "SELECT species,gene_id,gene_symbol,chrom,strand FROM genes"
    ):
        genes.add((species, gene))
        locations[(species, gene)] = (chrom, strand)
        symbols[(species, symbol.casefold())].add(gene)
    for species, transcript, gene, chrom, start, end, strand in connection.execute(
        "SELECT species,transcript_id,gene_id,chrom,start,end,strand FROM transcripts"
    ):
        key = (species, 'transcript', transcript.split('.')[0])
        identifiers[key].add(gene)
        transcript_locations[key].append((gene, chrom, start, end, strand))

    def rows(path):
        opener = gzip.open if path.suffix == '.gz' else open
        with opener(path, 'rt', encoding='utf-8') as stream:
            yield from csv.DictReader(stream, delimiter='\t')

    for row in rows(paths['human_mane_select_summary']):
        gene = row['Ensembl_Gene'].split('.')[0]
        if ('human', gene) not in genes:
            continue
        for namespace, value in (
            ('hgnc', row.get('HGNC_ID', '').removeprefix('HGNC:')),
            ('entrez', row.get('#NCBI_GeneID', '').removeprefix('GeneID:')),
            ('transcript', row.get('RefSeq_nuc', '').split('.')[0]),
        ):
            if value:
                identifiers[('human', namespace, value)].add(gene)
    for row in rows(paths['mouse_gene_id_to_ensembl_gene_id_cross_references']):
        if row['#tax_id'] != '10090':
            continue
        for value in row['dbXrefs'].split('|'):
            gene = value.removeprefix('Ensembl:')
            if ('mouse', gene) in genes:
                identifiers[('mouse', 'entrez', row['GeneID'])].add(gene)

    audit = Counter()
    with closing(sqlite3.connect(f'{fantom_path.resolve().as_uri()}?mode=ro', uri=True)) as catalog:
        for species, peak, symbol, hgnc, entrez, transcripts, build, chrom, start, strand, mapping in catalog.execute(
            'SELECT species,peak_id,gene_symbol,hgnc_id,entrez_gene_id,association_with_transcript,'
            'target_build,target_chrom,target_start,target_strand,liftover_status FROM peaks'
        ):
            evidence = defaultdict(set)
            for namespace, text in [('hgnc', hgnc), ('entrez', entrez)]:
                for identifier in re.findall(r'\d+', text or ''):
                    evidence[namespace].update(identifiers[(species, namespace, identifier)])
            overlapping_transcripts = set()
            for identifier in re.findall(r'(?:ENST\d+|ENSMUST\d+|NM_\d+)(?:\.\d+)?', transcripts or ''):
                key = (species, 'transcript', identifier.split('.')[0])
                evidence['transcript'].update(identifiers[key])
                for gene, tx_chrom, tx_start, tx_end, tx_strand in transcript_locations[key]:
                    if (chrom, strand) == (tx_chrom, tx_strand) and start is not None and tx_start <= start < tx_end:
                        overlapping_transcripts.add(gene)
            for name in re.split(r'[,;|\s]+', symbol or ''):
                evidence['symbol'].update(symbols[(species, name.casefold())])
            matches = set().union(*evidence.values())
            status = 'ready' if len(matches) == 1 else 'ambiguous' if matches else 'unmapped'
            selected = matches if status == 'ready' else set()
            resolution = status
            # Compare only uniquely lifted coordinates in the catalog's assembly.
            # A nearby/overlapping gene alone is never sufficient to assign a peak.
            coordinates_valid = (
                mapping == 'unique_mapped' and build == {'human': 'hg38', 'mouse': 'mm10'}[species]
                and chrom and strand in ('+', '-') and start is not None and start >= 0
            )
            if matches and coordinates_valid:
                compatible = {gene for gene in matches if locations[(species, gene)] == (chrom, strand)}
                if len(matches) == 1 and not compatible:
                    status, resolution, selected = 'ambiguous', 'coordinate_conflict', set()
                elif len(matches) > 1 and len(compatible) == 1 and compatible <= overlapping_transcripts:
                    # All alternative identities contradict chromosome/strand;
                    # the surviving stable transcript also contains the lifted TSS.
                    status, resolution, selected = 'ready', 'transcript_coordinate_resolved', compatible
                # Same-locus conflicts remain unresolved, regardless of ID priority.
            audit[status] += 1
            if len(matches) > 1 or status == 'ambiguous':
                connection.execute('INSERT INTO fantom_identity_audit VALUES (?,?,?,?)', (
                    species, peak, resolution, json.dumps({
                        'identifiers': {'symbol': symbol, 'hgnc': hgnc, 'entrez': entrez, 'transcripts': transcripts},
                        'matches': {key: sorted(value) for key, value in evidence.items() if value},
                        'target': {'build': build, 'chrom': chrom, 'start': start, 'strand': strand, 'mapping': mapping},
                        'selected_genes': sorted(selected),
                    }, sort_keys=True),
                ))
            for gene in sorted(matches):
                row_status = 'ready' if gene in selected else 'rejected' if selected else status
                method = '+'.join(sorted(key for key, value in evidence.items() if gene in value))
                if resolution == 'transcript_coordinate_resolved':
                    method += '+coordinate_checked'
                connection.execute('INSERT INTO fantom_gene_peaks VALUES (?,?,?,?,?)',
                                   (species, gene, peak, row_status, method))
    return dict(audit)
