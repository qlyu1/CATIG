"""One request, local indexed batches and incremental NDJSON results."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterator

from starlette.concurrency import run_in_threadpool

from app.api.schemas import GeneIdentifyEvent, GeneIdentifyUpdate, GeneResolveItem
from app.design.models import Species
from app.genes.identifiers import IdentifierCatalog

logger = logging.getLogger(__name__)


async def identify(
    items: list[GeneResolveItem], species: Species, catalog: IdentifierCatalog,
) -> AsyncGenerator[GeneIdentifyEvent, None]:
    total = len(items)
    yield GeneIdentifyEvent(type="inputs", total=total, items=items)
    for offset in range(0, total, 1000):
        rows = await run_in_threadpool(catalog.resolve_many, items[offset:offset + 1000], species)
        yield GeneIdentifyEvent(type="results", total=total, completed=offset + len(rows), updates=[
            GeneIdentifyUpdate(index=index, result=row) for index, row in enumerate(rows, offset)
        ])
        await asyncio.sleep(0)
    yield GeneIdentifyEvent(type="complete", total=total, completed=total)


async def stream_identification(
    items: list[GeneResolveItem], species: Species, catalog: IdentifierCatalog,
) -> AsyncIterator[str]:
    try:
        async for event in identify(items, species, catalog):
            yield event.model_dump_json(exclude_none=True) + "\n"
    except Exception:
        logger.exception("Gene identification stream failed")
        yield GeneIdentifyEvent(type="error", total=len(items), code="IDENTIFICATION_FAILED").model_dump_json() + "\n"
