from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.api.routes import ReferenceRegistryDependency
from app.api.schemas import GeneIdentifyEvent, GeneResolveItem, GeneResolveRequest
from app.design.gene_catalog import GeneCatalog
from app.design.models import Organism
from app.genes.files import MAX_FILE_BYTES, parse_target_file
from app.genes.service import stream_identification
from app.tasks.service import TaskServiceError

router = APIRouter(prefix="/api/v1")


class GeneStreamResponse(StreamingResponse):
    media_type = "application/x-ndjson"


@router.post(
    "/genes/identify", tags=["Design Preparation"], response_model=GeneIdentifyEvent,
    response_class=GeneStreamResponse,
    responses={200: {"description": "NDJSON stream: inputs, results, progress, complete or error"}},
    openapi_extra={"requestBody": {"required": True, "content": {
        "application/json": {"schema": {"$ref": "#/components/schemas/GeneResolveRequest"}},
        "application/octet-stream": {"schema": {"type": "string", "format": "binary"}},
    }}},
)
async def identify_genes(
    request: Request, registry: ReferenceRegistryDependency,
    filename: str | None = None, species: str | None = None, assembly: str | None = None,
) -> StreamingResponse:
    """Send JSON GeneResolveRequest, or raw file bytes with filename/species/assembly query parameters."""
    maximum = MAX_FILE_BYTES if filename is not None else 8 * 1024 * 1024
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > maximum:
            raise TaskServiceError("TARGET_FILE_SIZE" if filename is not None else "REQUEST_TOO_LARGE",
                                   "Identification input is too large", status=413)
        body.extend(chunk)
    try:
        if filename is not None:
            organism = Organism.model_validate({"species": species, "assembly": assembly})
            items = await run_in_threadpool(parse_target_file, bytes(body), filename)
        else:
            payload = GeneResolveRequest.model_validate_json(body)
            organism, items = payload.organism, payload.items
    except ValidationError as error:
        raise TaskServiceError("INVALID_GENE_INPUT", "Invalid organism or gene-list request", status=422) from error
    if not registry.supports(organism.species.value, organism.assembly.value):
        raise TaskServiceError("CAPABILITY_UNAVAILABLE", "Organism and assembly are not available", status=422)
    # First occurrence wins; keep original source and physical file row.
    unique: dict[str, GeneResolveItem] = {}
    for item in items:
        unique.setdefault(item.value.lower(), item)
    catalog = GeneCatalog(registry.file_for("annotation.gencode", "query_database"))
    return GeneStreamResponse(
        stream_identification(list(unique.values()), organism.species, catalog, request.app.state.uniprot),
        media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
