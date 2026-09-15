"""One identification request; one local catalog scan; incremental NDJSON results."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterator

from starlette.concurrency import run_in_threadpool

from app.api.schemas import GeneIdentifyEvent, GeneIdentifyUpdate, GeneResolution, GeneResolveItem
from app.design.gene_catalog import GeneCatalog, GeneLookup, GeneResolutionResult
from app.design.models import Species
from app.genes.uniprot import ACCESSION, UniProtClient

logger = logging.getLogger(__name__)


def row_result(row: GeneResolutionResult) -> GeneResolution:
    return GeneResolution(
        input_value=row.input_value, status=row.status, candidates=list(row.candidates),
        lookup_error_code="GENE_REFERENCE_INVALID" if row.status == "error" else None,
    )


async def identify(
    items: list[GeneResolveItem], species: Species, catalog: GeneCatalog, proteins: UniProtClient,
) -> AsyncGenerator[GeneIdentifyEvent, None]:
    total = len(items)
    yield GeneIdentifyEvent(type="inputs", total=total, items=items)
    lookup = await run_in_threadpool(catalog.load_lookup, species)
    pending: list[int] = []
    completed = 0
    for offset in range(0, total, 1000):
        rows = lookup.resolve_many([(item.value, item.source, item.source_row) for item in items[offset:offset + 1000]])
        updates = []
        for index, row in enumerate(rows, offset):
            if row.status == "not_found" and ACCESSION.fullmatch(row.input_value):
                pending.append(index)
            else:
                completed += 1
                updates.append(GeneIdentifyUpdate(index=index, result=row_result(row)))
        yield GeneIdentifyEvent(type="results", total=total, completed=completed, updates=updates)
        await asyncio.sleep(0)
    if pending:
        yield GeneIdentifyEvent(type="progress", total=total, completed=completed, phase="protein")
    canonical = [index for index in pending if "-" not in items[index].value]
    singles = [index for index in pending if "-" in items[index].value]
    jobs = [canonical[i:i + 50] for i in range(0, len(canonical), 50)] + [[i] for i in singles]
    # A small worker window, not one task per input; cancellation drains all children.
    for start in range(0, len(jobs), 4):
        tasks = [asyncio.create_task(_protein_batch(job, items, lookup, proteins)) for job in jobs[start:start + 4]]
        try:
            for done in asyncio.as_completed(tasks):
                updates = await done
                completed += len(updates)
                yield GeneIdentifyEvent(
                    type="results", total=total, completed=completed, phase="protein", updates=updates,
                )
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    yield GeneIdentifyEvent(type="complete", total=total, completed=completed)


async def _protein_batch(
    indexes: list[int], items: list[GeneResolveItem], lookup: GeneLookup, proteins: UniProtClient,
) -> list[GeneIdentifyUpdate]:
    found = await proteins.lookup(
        [items[i].value.upper() for i in indexes], 9606 if lookup.species is Species.HUMAN else 10090,
    )
    updates = []
    for index in indexes:
        item = items[index]
        protein = found[item.value.upper()]
        genes = lookup.resolve_many([(name, item.source, item.source_row) for name in protein.names])
        candidates = {target.gene_id: target.model_copy(update={"input_value": item.value})
                      for gene in genes for target in gene.candidates}
        failed = any(gene.status == "error" for gene in genes)
        result = GeneResolution(
            input_value=item.value,
            status="error" if failed or protein.issue in {"unavailable", "invalid_response", "request_rejected"} else
            "ambiguous" if len(protein.names) > 1 or len(candidates) > 1 else
            "resolved" if candidates else "not_found",
            candidates=[] if failed else list(candidates.values()),
            protein_lookup_issue=protein.issue,
            lookup_error_code="GENE_REFERENCE_INVALID" if failed else
            "UNIPROT_UNAVAILABLE" if protein.issue == "unavailable" else None,
        )
        updates.append(GeneIdentifyUpdate(index=index, result=result))
    return updates


async def stream_identification(
    items: list[GeneResolveItem], species: Species, catalog: GeneCatalog, proteins: UniProtClient,
) -> AsyncIterator[str]:
    source = identify(items, species, catalog, proteins)
    pending: asyncio.Future[GeneIdentifyEvent] | None = None
    try:
        while True:
            pending = asyncio.ensure_future(anext(source))
            while not pending.done():
                done, _ = await asyncio.wait({pending}, timeout=5)
                if not done:
                    yield "\n"  # Keep proxies and readers alive while external requests wait.
            try:
                event = pending.result()
            except StopAsyncIteration:
                break
            yield event.model_dump_json(exclude_none=True) + "\n"
    except Exception:
        logger.exception("Gene identification stream failed")
        yield GeneIdentifyEvent(type="error", total=len(items), code="IDENTIFICATION_FAILED").model_dump_json() + "\n"
    finally:
        if pending is not None:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
        await source.aclose()
