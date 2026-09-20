"""Read-only, batch identifier resolution against a prepared HGNC/MGI index."""
from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from pydantic import ValidationError

from app.api.schemas import GeneResolution, GeneResolveItem
from app.design.gene_catalog import GENE_INPUT_PATTERN
from app.design.models import ResolvedTarget, Species
from app.resources.registry import ReferenceRegistry, ResourceLookupError
from app.tasks.service import TaskServiceError

VERSIONED_ID = re.compile(r'^(?:ENS(?:MUS)?[GTP]\d+|[NX][MRP]_\d+|uc[0-9a-z]+)\.\d+$', re.I)


def lookup_key(value: str) -> str:
    value = value.strip().casefold()
    return value.rsplit('.', 1)[0] if VERSIONED_ID.fullmatch(value) else value


class IdentifierCatalog:
    def __init__(self, path: Path, annotation_sha256: str):
        self.path = path.resolve()
        self.annotation_sha256 = annotation_sha256
        with closing(self.connect()) as db:
            self.version = self.validate(db)

    @classmethod
    def from_registry(cls, registry: ReferenceRegistry) -> IdentifierCatalog:
        try:
            manifest = registry.load()
            resource = next(item for item in manifest.resources if item.id == 'annotation.gencode')
            annotation = next(item for item in resource.files if item.role == 'query_database')
            if annotation.checksum_status != 'verified' or not annotation.sha256:
                raise ResourceLookupError('Annotation checksum is unavailable')
            return cls(registry.file_for('annotation.identifiers', 'query_database'), annotation.sha256)
        except (OSError, sqlite3.Error, ValueError, KeyError, StopIteration, ResourceLookupError) as error:
            raise TaskServiceError('GENE_IDENTIFIERS_UNAVAILABLE',
                                   'Prepare the identifier index for the active annotation', status=503) from error

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)
        connection.row_factory = sqlite3.Row
        return connection

    def validate(self, db: sqlite3.Connection) -> str:
        meta = {row['key']: json.loads(row['value']) for row in db.execute('SELECT key,value FROM metadata')}
        if meta.get('schema_version') != 1 or meta.get('annotation_sha256') != self.annotation_sha256:
            raise ResourceLookupError('Identifier index does not match the active annotation; rebuild identifiers')
        return f"{meta['version']}:{meta.get('built_at', '')}"

    def resolve_many(self, items: list[GeneResolveItem], species: Species) -> list[GeneResolution]:
        found: dict[str, list[sqlite3.Row]] = defaultdict(list)
        keys = list(dict.fromkeys(lookup_key(item.value) for item in items))
        with closing(self.connect()) as db:
            if self.validate(db) != self.version:
                raise ResourceLookupError('Identifier data changed; restart identification')
            for offset in range(0, len(keys), 400):
                chunk = keys[offset:offset + 400]
                placeholders = ','.join('?' for _ in chunk)
                for row in db.execute(f'''
                    SELECT k.key,k.priority,k.namespace,k.source,k.identity,i.symbol,t.gene_id,t.gene_symbol
                    FROM identifiers k JOIN identities i ON i.species=k.species AND i.identity=k.identity
                    LEFT JOIN targets t ON t.species=k.species AND t.identity=k.identity
                    WHERE k.species=? AND k.key IN ({placeholders})
                ''', [species.value, *chunk]):
                    found[row['key']].append(row)
        results = []
        for item in items:
            if item.value.casefold().startswith(('pmid:', 'pubmed:')):
                results.append(GeneResolution(input_value=item.value, status='invalid', candidates=[],
                                              mapping_issue='unsupported_identifier'))
                continue
            if not GENE_INPUT_PATTERN.fullmatch(item.value.strip()):
                results.append(GeneResolution(input_value=item.value, status='invalid', candidates=[]))
                continue
            rows = found.get(lookup_key(item.value), [])
            if not rows:
                results.append(GeneResolution(input_value=item.value, status='not_found', candidates=[]))
                continue
            # An exact gene symbol can resemble a protein accession. Preserve
            # gene-name semantics before trying external identifier namespaces.
            symbol_rows = [row for row in rows if row['namespace'] == 'symbol']
            if symbol_rows:
                rows = symbol_rows
            priority = min(row['priority'] for row in rows)
            rows = [row for row in rows if row['priority'] == priority]
            identities = {row['identity'] for row in rows}
            try:
                candidates = {row['gene_id']: ResolvedTarget(
                    input_value=item.value, gene_id=row['gene_id'], gene_symbol=row['gene_symbol'], species=species,
                    tax_id=9606 if species is Species.HUMAN else 10090, source=item.source, source_row=item.source_row,
                ) for row in rows if row['gene_id']}
            except ValidationError:
                results.append(GeneResolution(input_value=item.value, status='error', candidates=[],
                                              lookup_error_code='GENE_REFERENCE_INVALID'))
                continue
            ambiguous = len(identities) > 1 or len(candidates) > 1
            results.append(GeneResolution(
                input_value=item.value,
                status='ambiguous' if ambiguous else 'resolved' if candidates else 'not_found',
                candidates=[candidates[key] for key in sorted(candidates)][:20],
                mapped_symbols=sorted({row['symbol'] for row in rows})[:20],
                matched_by=sorted({row['namespace'] for row in rows}),
                mapping_issue='not_in_reference' if not candidates and not ambiguous else None,
            ))
        return results
