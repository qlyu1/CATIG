"""Species-checked UniProt lookups with process-wide bounded concurrency."""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Any, Literal

import httpx

ACCESSION = re.compile(
    r"^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})(?:-[1-9][0-9]*)?$", re.I,
)
ProteinIssue = Literal[
    "unavailable", "species_mismatch", "no_gene_names", "deleted", "inactive", "invalid_response", "request_rejected",
]


@dataclass(frozen=True)
class ProteinLookup:
    names: tuple[str, ...] = ()
    issue: ProteinIssue | None = None


def parse_entry(value: Any, tax_id: int) -> ProteinLookup:
    if isinstance(value, dict) and value.get("entryType") == "Inactive":
        reason = value.get("inactiveReason")
        deleted = isinstance(reason, dict) and reason.get("inactiveReasonType") == "DELETED"
        return ProteinLookup(issue="deleted" if deleted else "inactive")
    if not isinstance(value, dict) or not isinstance(value.get("organism"), dict):
        return ProteinLookup(issue="invalid_response")
    taxon = value["organism"].get("taxonId")
    if not isinstance(taxon, int):
        return ProteinLookup(issue="invalid_response")
    if taxon != tax_id:
        return ProteinLookup(issue="species_mismatch")
    genes = value.get("genes", [])
    if not isinstance(genes, list):
        return ProteinLookup(issue="invalid_response")
    names: dict[str, None] = {}
    for gene in genes:
        name = gene.get("geneName") if isinstance(gene, dict) else None
        name = name.get("value") if isinstance(name, dict) else None
        if isinstance(name, str) and name.strip():
            names[name.strip()] = None
    return ProteinLookup(tuple(names)) if names else ProteinLookup(issue="no_gene_names")


def lookup_failure(error: Exception) -> ProteinLookup:
    if isinstance(error, httpx.HTTPStatusError):
        code = error.response.status_code
        if code != 429 and code < 500:
            return ProteinLookup(issue="request_rejected")
    if isinstance(error, ValueError):
        return ProteinLookup(issue="invalid_response")
    return ProteinLookup(issue="unavailable")


class UniProtClient:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self.slots = asyncio.Semaphore(4)

    async def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        async with self.slots:
            # The deadline covers response transfer and limited transient retries.
            async with asyncio.timeout(30):
                for attempt in range(2):
                    response = await self.client.get(path, params=params)
                    if response.status_code == 404:
                        return None
                    if attempt == 0 and response.status_code in {429, 502, 503, 504}:
                        retry = response.headers.get("Retry-After", "1")
                        if retry.isdigit() and int(retry) <= 2:
                            await asyncio.sleep(int(retry))
                            continue
                    response.raise_for_status()
                    return response.json()
        return None

    async def lookup(self, ids: list[str], tax_id: int) -> dict[str, ProteinLookup]:
        # Official accession syntax is case-insensitive; preserve callers' keys.
        normalized = list(dict.fromkeys(value.upper() for value in ids if ACCESSION.fullmatch(value)))
        results = await self._lookup(normalized, tax_id) if normalized else {}
        return {value: results.get(value.upper(), ProteinLookup()) for value in ids}

    async def _lookup(self, ids: list[str], tax_id: int) -> dict[str, ProteinLookup]:
        if len(ids) == 1:
            return {ids[0]: await self._single(ids[0], tax_id)}
        try:
            payload = await self._get("accessions", {
                "accessions": ",".join(ids), "fields": "accession,gene_primary,organism_id", "format": "json",
            })
            if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
                raise ValueError("Invalid UniProt response")
            results = {
                entry["primaryAccession"]: parse_entry(entry, tax_id)
                for entry in payload["results"]
                if isinstance(entry, dict) and entry.get("primaryAccession") in ids
            }
        except (httpx.HTTPError, TimeoutError, ValueError) as error:
            return dict.fromkeys(ids, lookup_failure(error))
        # Secondary accessions must be looked up directly to avoid mis-association.
        for identifier in ids:
            if identifier not in results:
                results[identifier] = await self._single(identifier, tax_id)
        return results

    async def _single(self, identifier: str, tax_id: int) -> ProteinLookup:
        if not ACCESSION.fullmatch(identifier):
            return ProteinLookup()
        try:
            value = await self._get(identifier)
            return ProteinLookup() if value is None else parse_entry(value, tax_id)
        except (httpx.HTTPError, TimeoutError, ValueError) as error:
            return lookup_failure(error)
