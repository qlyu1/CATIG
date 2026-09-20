from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from shutil import disk_usage
from tempfile import TemporaryDirectory
from typing import Annotated, Literal, TypeVar, cast

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.api.downloads import TemporaryArchiveResponse
from app.api.schemas import (
    AlgorithmProfileCapability,
    CapabilitiesResponse,
    CapabilityLimits,
    DesignModeCapability,
    DesignPreflightRequest,
    DesignPreflightResponse,
    DesignTaskAcceptedResponse,
    DesignTaskSnapshot,
    ExpressionContext,
    ExpressionContextSearchResponse,
    GeneResolveRequest,
    GeneResolveResponse,
    HealthCheck,
    HealthResponse,
    OrganismCapability,
    PreflightFinding,
    PreflightTargetSummary,
    SpecificationValidationResponse,
    TaskArtifactListResponse,
    TaskArtifactSummary,
    TaskDiagnosticResponse,
)
from app.db import Database, DesignPreflightRecord, DesignTaskRecord, TaskArtifactRecord
from app.design.fantom import FantomCatalog
from app.design.models import (
    DesignSpecification,
    Nuclease,
    PreflightReference,
    RegulatoryStrategy,
    Species,
)
from app.design.preflight import PreflightAnalysis, PreflightResourcePaths, analyze_preflight
from app.design.profile import PROFILE_ID, PROFILE_VERSION
from app.design.progress import ProgressDetails
from app.design.registry import MODE_REGISTRY, available_design_modes
from app.design.result_index import read_gene_detail, read_gene_page, read_overview, write_result_csv
from app.design.results import (
    DesignResultDocument,
    GeneDesignResult,
    GeneResultPage,
    QcDocument,
    ResultOverview,
    load_design_result_json,
)
from app.design.validation import (
    SpecificationDependencyError,
    specification_checksum,
    validate_specification_dependencies,
)
from app.genes.identifiers import IdentifierCatalog
from app.resources import ReferenceRegistry
from app.settings import Settings
from app.tasks.artifacts import ArtifactError, resolve_artifact_path, task_workspace, write_artifact_archive
from app.tasks.diagnostics import read_diagnostic
from app.tasks.models import TaskStage, TaskStatus
from app.tasks.result_queries import get_result_index
from app.tasks.retention import delete_authorized_task
from app.tasks.service import (
    TaskCreation,
    TaskServiceError,
    create_design_task,
    create_preflight,
    get_design_task,
    get_design_task_artifact_by_id,
    get_design_task_artifact_by_key,
    get_design_task_artifacts,
    request_design_task_cancellation,
    retry_design_task,
)
from app.worker.heartbeat import latest_heartbeat

router = APIRouter(prefix="/api/v1")


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_reference_registry(settings: Annotated[Settings, Depends(get_app_settings)]) -> ReferenceRegistry:
    return ReferenceRegistry(settings.reference_data_dir)


ReferenceRegistryDependency = Annotated[ReferenceRegistry, Depends(get_reference_registry)]
IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=32,
        max_length=200,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._~-]+$",
    ),
]
TaskAuthorization = Annotated[str | None, Header(alias="Authorization")]


@router.get("/health/live", response_model=HealthResponse, tags=["Health"])
def liveness() -> HealthResponse:
    return HealthResponse(status="ok", checks=[HealthCheck(name="api", status="pass")])


@router.get("/health/ready", response_model=HealthResponse, tags=["Health"])
async def readiness(
    request: Request,
    response: Response,
    registry: ReferenceRegistryDependency,
) -> HealthResponse:
    resource_health = registry.health()
    settings = get_app_settings(request)
    database_ready = True
    try:
        database = cast(Database, request.app.state.database)
        await database.ping()
    except Exception:  # readiness converts infrastructure failures to a stable public response
        database_ready = False

    checks = [
        HealthCheck(name="database", status="pass" if database_ready else "fail"),
        HealthCheck(name="reference_data", status="pass" if resource_health.ready else "fail"),
    ]
    worker_alive = (
        latest_heartbeat(
            settings.runtime_dir,
            max_age_seconds=max(settings.worker_lease_seconds * 2, 30),
        )
        is not None
    )
    worker_status = "pass" if worker_alive or not settings.require_worker_heartbeat else "fail"
    checks.append(HealthCheck(name="worker", status=worker_status))
    try:
        free_disk_bytes = disk_usage(settings.runtime_dir).free
        disk_ready = free_disk_bytes >= settings.min_free_disk_gb * 1_000_000_000
    except OSError:
        disk_ready = False
    checks.append(HealthCheck(name="disk", status="pass" if disk_ready else "fail"))
    if not resource_health.ready or not database_ready or worker_status == "fail" or not disk_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(status="not_ready", checks=checks)
    return HealthResponse(status="ready", checks=checks)


@router.get("/capabilities", response_model=CapabilitiesResponse, tags=["Capabilities"])
def capabilities(registry: ReferenceRegistryDependency) -> CapabilitiesResponse:
    manifest = registry.load()
    definitions = MODE_REGISTRY.all()
    modes = list(available_design_modes())
    human_modes = [
        definition.id
        for definition in definitions
        if definition.supports(species=Species.HUMAN, nuclease=Nuclease.SPCAS9)
    ]
    mouse_modes = [
        definition.id
        for definition in definitions
        if definition.supports(species=Species.MOUSE, nuclease=Nuclease.SPCAS9)
    ]
    return CapabilitiesResponse(
        reference_release_id=manifest.release_id,
        design_modes=[
            DesignModeCapability(
                id=definition.id,
                label=definition.label,
                description=definition.description,
                strategy_kind=definition.strategy_kind,
                target_evidence_kind=definition.target_evidence_kind,
                requires_expression_context=definition.requires_expression_context,
                supported_nucleases=list(definition.supported_nucleases),
                parameter_keys=list(definition.parameter_keys),
                components=MODE_REGISTRY.resolve_components(
                    definition.id,
                    nuclease=Nuclease.SPCAS9,
                ).ids,
            )
            for definition in definitions
        ],
        organisms=[
            OrganismCapability(
                species=Species.HUMAN,
                tax_id=9606,
                assemblies=["hg38"],
                modes=human_modes,
                nucleases=[Nuclease.SPCAS9],
            ),
            OrganismCapability(
                species=Species.MOUSE,
                tax_id=10090,
                assemblies=["mm10"],
                modes=mouse_modes,
                nucleases=[Nuclease.SPCAS9],
            ),
        ],
        algorithm_profiles=[
            AlgorithmProfileCapability(
                id=PROFILE_ID,
                version=PROFILE_VERSION,
                is_default=True,
                modes=modes,
            )
        ],
        limits=CapabilityLimits(max_targets=None, max_guides_per_gene=20),
    )


@router.post(
    "/genes/resolve",
    response_model=GeneResolveResponse,
    tags=["Design Preparation"],
)
def resolve_genes(
    payload: GeneResolveRequest,
    registry: ReferenceRegistryDependency,
) -> GeneResolveResponse:
    organism = payload.organism
    if not registry.supports(organism.species.value, organism.assembly.value):
        raise TaskServiceError("CAPABILITY_UNAVAILABLE", "Organism and assembly are not available", status=422)

    catalog = IdentifierCatalog.from_registry(registry)
    return GeneResolveResponse(results=catalog.resolve_many(payload.items, organism.species))


@router.get(
    "/expression-contexts",
    response_model=ExpressionContextSearchResponse,
    tags=["Design Preparation"],
)
def search_expression_contexts(
    registry: ReferenceRegistryDependency,
    species: Annotated[Species, Query()],
    query: Annotated[str, Query(max_length=120)] = "",
    limit: Annotated[int, Query(ge=1, le=2_000)] = 2_000,
) -> ExpressionContextSearchResponse:
    matrix_role = "human_tpm_matrix" if species is Species.HUMAN else "mouse_tpm_matrix"
    catalog = FantomCatalog(
        registry.file_for("expression.fantom5", "query_database"),
        registry.file_for("expression.fantom5", matrix_role),
    )
    contexts = catalog.search_contexts(species, query=query, limit=limit)
    return ExpressionContextSearchResponse(
        items=[
            ExpressionContext(
                id=context.context_id,
                name=context.display_name,
                species=context.species,
                replicate_count=context.replicate_count,
                group=context.group,
                sample_ids=list(context.sample_ids),
            )
            for context in contexts
        ]
    )


@router.post(
    "/design-specifications/validate",
    response_model=SpecificationValidationResponse,
    tags=["Design Preparation"],
)
def validate_design_specification(
    specification: DesignSpecification,
    registry: ReferenceRegistryDependency,
) -> SpecificationValidationResponse:
    manifest = registry.load()
    validate_specification_dependencies(
        specification,
        reference_release_id=manifest.release_id,
        profile_id=PROFILE_ID,
        profile_version=PROFILE_VERSION,
    )
    return SpecificationValidationResponse(
        specification_checksum=specification_checksum(specification),
        specification=specification,
    )


@router.post(
    "/preflights",
    response_model=DesignPreflightResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Design Preparation"],
)
async def run_design_preflight(
    design_input: DesignPreflightRequest,
    request: Request,
    registry: ReferenceRegistryDependency,
) -> DesignPreflightResponse:
    settings = get_app_settings(request)
    try:
        mode_definition = MODE_REGISTRY.get(design_input.experiment.mode)
    except ValueError as error:
        raise SpecificationDependencyError(
            "DESIGN_MODE_UNAVAILABLE",
            "Requested design mode is not available in the current algorithm profile",
            status=422,
        ) from error
    if not mode_definition.supports(
        species=design_input.organism.species,
        nuclease=design_input.experiment.nuclease,
    ):
        raise SpecificationDependencyError(
            "DESIGN_MODE_INCOMPATIBLE",
            "The selected design mode is incompatible with the organism or nuclease",
            status=422,
        )
    profile = design_input.experiment.algorithm_profile
    if profile.id != PROFILE_ID or profile.version != PROFILE_VERSION:
        raise SpecificationDependencyError(
            "ALGORITHM_PROFILE_UNAVAILABLE",
            "Requested algorithm profile is not available",
            status=422,
        )
    if not registry.supports(design_input.organism.species.value, design_input.organism.assembly.value):
        raise TaskServiceError("CAPABILITY_UNAVAILABLE", "Organism and assembly are not available", status=422)

    analysis = await run_in_threadpool(
        analyze_preflight,
        design_input,
        PreflightResourcePaths(
            human_fasta_index=registry.file_for("genome.human.hg38", "fai"),
            mouse_fasta_index=registry.file_for("genome.mouse.mm10", "fai"),
            gene_catalog=registry.file_for("annotation.gencode", "query_database"),
            fantom_catalog=(
                registry.file_for("expression.fantom5", "query_database")
                if isinstance(design_input.strategy, RegulatoryStrategy)
                else None
            ),
            human_expression_matrix=(
                registry.file_for("expression.fantom5", "human_tpm_matrix")
                if isinstance(design_input.strategy, RegulatoryStrategy)
                else None
            ),
            mouse_expression_matrix=(
                registry.file_for("expression.fantom5", "mouse_tpm_matrix")
                if isinstance(design_input.strategy, RegulatoryStrategy)
                else None
            ),
        ),
    )
    database = cast(Database, request.app.state.database)
    async with database.sessions() as session:
        checked_input = design_input
        if analysis.blocker_count == 0 and analysis.skipped_targets:
            skipped_ids = {target.gene_id for target in analysis.skipped_targets}
            checked_input = design_input.model_copy(
                update={
                    "targets": [target for target in design_input.targets if target.gene_id not in skipped_ids],
                    "skipped_targets": list(analysis.skipped_targets),
                }
            )
        record = await create_preflight(
            session,
            checked_input,
            reference_release_id=registry.load().release_id,
            profile_id=PROFILE_ID,
            profile_version=PROFILE_VERSION,
            ttl_minutes=settings.preflight_ttl_minutes,
            blocker_count=analysis.blocker_count,
            required_warning_codes=analysis.required_warning_codes,
        )
    return _preflight_response(record, analysis)


@router.post(
    "/design-tasks",
    response_model=DesignTaskAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Design Tasks"],
)
async def submit_design_task(
    specification: DesignSpecification,
    request: Request,
    idempotency_key: IdempotencyKey,
) -> DesignTaskAcceptedResponse:
    settings = get_app_settings(request)
    database = cast(Database, request.app.state.database)
    async with database.sessions() as session:
        creation = await create_design_task(
            session,
            specification,
            idempotency_key=idempotency_key,
            token_secret=settings.task_token_secret.get_secret_value(),
            token_key_version=settings.task_token_key_version,
            idempotency_ttl_hours=settings.idempotency_ttl_hours,
        )
    return _accepted_task_response(creation)


@router.get(
    "/design-tasks/{task_id}",
    response_model=DesignTaskSnapshot,
    tags=["Design Tasks"],
)
async def read_design_task(
    task_id: str,
    request: Request,
    authorization: TaskAuthorization = None,
) -> DesignTaskSnapshot:
    access_token = _task_access_token(authorization)
    database = cast(Database, request.app.state.database)
    async with database.sessions() as session:
        task = await get_design_task(
            session, task_id=task_id, access_token=access_token, include_specification=False
        )
    return _task_snapshot(task)


@router.delete(
    "/design-tasks/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    tags=["Design Tasks"],
)
async def delete_design_task(
    task_id: str, request: Request, authorization: TaskAuthorization = None,
) -> Response:
    await delete_authorized_task(
        cast(Database, request.app.state.database), get_app_settings(request),
        task_id=task_id, access_token=_task_access_token(authorization),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/design-tasks/{task_id}/diagnostic",
    response_model=TaskDiagnosticResponse,
    tags=["Design Tasks"],
)
async def read_design_task_diagnostic(
    task_id: str,
    request: Request,
    authorization: TaskAuthorization = None,
) -> TaskDiagnosticResponse:
    """Read the safe, bounded diagnostic for a task failure.

    The task capability is required just like the task snapshot. The API never
    exposes the worker's raw traceback or arbitrary files from the runtime
    directory; only the diagnostic created for the task's current failure is
    eligible for reading.
    """

    access_token = _task_access_token(authorization)
    database = cast(Database, request.app.state.database)
    async with database.sessions() as session:
        task = await get_design_task(session, task_id=task_id, access_token=access_token)

    log: str | None = None
    log_truncated = False
    if task.diagnostic_id:
        settings = get_app_settings(request)
        log, log_truncated = read_diagnostic(
            settings.runtime_dir,
            task.public_id,
            task.diagnostic_id,
        )
    return TaskDiagnosticResponse(
        task_id=task.public_id,
        status=TaskStatus(task.status),
        stage=TaskStage(task.stage) if task.stage else None,
        error_code=task.error_code,
        error_message=task.error_message,
        diagnostic_id=task.diagnostic_id,
        log=log,
        log_truncated=log_truncated,
    )


@router.post(
    "/design-tasks/{task_id}/cancel",
    response_model=DesignTaskSnapshot,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Design Tasks"],
)
async def cancel_design_task(
    task_id: str,
    request: Request,
    authorization: TaskAuthorization = None,
) -> DesignTaskSnapshot:
    access_token = _task_access_token(authorization)
    database = cast(Database, request.app.state.database)
    async with database.sessions() as session:
        task = await request_design_task_cancellation(
            session,
            task_id=task_id,
            access_token=access_token,
        )
    return _task_snapshot(task)


@router.post(
    "/design-tasks/{task_id}/retry",
    response_model=DesignTaskSnapshot,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Design Tasks"],
)
async def retry_design_task_run(
    task_id: str,
    request: Request,
    authorization: TaskAuthorization = None,
) -> DesignTaskSnapshot:
    access_token = _task_access_token(authorization)
    database = cast(Database, request.app.state.database)
    async with database.sessions() as session:
        task = await retry_design_task(
            session,
            task_id=task_id,
            access_token=access_token,
        )
    return _task_snapshot(task)


@router.get(
    "/design-tasks/{task_id}/result",
    response_model=DesignResultDocument,
    tags=["Design Results"],
)
async def read_design_result(
    task_id: str,
    request: Request,
    authorization: TaskAuthorization = None,
) -> DesignResultDocument:
    task, artifact = await _authorized_artifact_by_key(
        task_id,
        "result",
        request,
        authorization,
    )
    path = _verified_artifact_path(request, task, artifact)
    try:
        return load_design_result_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        raise TaskServiceError(
            "ARTIFACT_UNAVAILABLE",
            "The result artifact could not be read",
            status=503,
        ) from error


async def _authorized_result_artifacts(
    task_id: str,
    request: Request,
    authorization: str | None,
) -> tuple[DesignTaskRecord, tuple[TaskArtifactRecord, ...]]:
    database = cast(Database, request.app.state.database)
    async with database.sessions() as session:
        task, artifacts = await get_design_task_artifacts(
            session,
            task_id=task_id,
            access_token=_task_access_token(authorization),
        )
    return task, artifacts


async def _authorized_result_index(task_id: str, request: Request, authorization: str | None) -> Path:
    task, artifacts = await _authorized_result_artifacts(task_id, request, authorization)
    return await run_in_threadpool(get_result_index, get_app_settings(request).runtime_dir, task, artifacts)


QueryResult = TypeVar("QueryResult")


async def _result_query(operation: Callable[[], QueryResult]) -> QueryResult:
    try:
        return await run_in_threadpool(operation)
    except (OSError, sqlite3.Error, ValueError) as error:
        raise TaskServiceError("ARTIFACT_UNAVAILABLE", "The result data could not be read", status=503) from error


@router.get("/design-tasks/{task_id}/result/overview", response_model=ResultOverview, tags=["Design Results"])
async def read_result_overview(
    task_id: str, request: Request, authorization: TaskAuthorization = None
) -> ResultOverview:
    path = await _authorized_result_index(task_id, request, authorization)
    return await _result_query(lambda: read_overview(path))


@router.get("/design-tasks/{task_id}/result/genes", response_model=GeneResultPage, tags=["Design Results"])
async def read_result_genes(
    task_id: str,
    request: Request,
    authorization: TaskAuthorization = None,
    q: Annotated[str, Query(max_length=128)] = "",
    status: Literal["all", "designed", "partial", "failed", "skipped"] = "all",
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> GeneResultPage:
    path = await _authorized_result_index(task_id, request, authorization)
    return await _result_query(lambda: read_gene_page(path, query=q, status=status, page=page, page_size=page_size))


@router.get("/design-tasks/{task_id}/result/genes/{gene_id}", response_model=GeneDesignResult, tags=["Design Results"])
async def read_result_gene(
    task_id: str, gene_id: str, request: Request, authorization: TaskAuthorization = None
) -> GeneDesignResult:
    path = await _authorized_result_index(task_id, request, authorization)
    detail = await _result_query(lambda: read_gene_detail(path, gene_id))
    if detail is None:
        raise TaskServiceError("GENE_RESULT_NOT_FOUND", "No executable result exists for this gene", status=404)
    return detail


@router.get("/design-tasks/{task_id}/result/export", response_class=FileResponse, tags=["Design Results"])
async def export_result_csv(
    task_id: str,
    request: Request,
    kind: Literal["genes", "guides"] = "genes",
    include_backups: bool = False,
    authorization: TaskAuthorization = None,
) -> FileResponse:
    task, artifacts = await _authorized_result_artifacts(task_id, request, authorization)
    settings = get_app_settings(request)
    filename = (
        "gene_summary.csv"
        if kind == "genes"
        else "guide_details_with_backups.csv"
        if include_backups
        else "guide_details.csv"
    )
    key = "gene_summary" if kind == "genes" else "guide_details"
    published = next((artifact for artifact in artifacts if artifact.artifact_key == key), None)
    if published is not None and (kind == "genes" or not include_backups):
        path = await run_in_threadpool(_verified_artifact_path, request, task, published)
        return FileResponse(
            path,
            media_type="text/csv; charset=utf-8",
            filename=f"{task_id}-{filename}",
            headers={"Cache-Control": "no-store"},
        )
    index = await run_in_threadpool(get_result_index, settings.runtime_dir, task, artifacts)
    root = task_workspace(settings.runtime_dir, task_id)
    temporary = TemporaryDirectory(prefix=".export-", dir=root)
    path = Path(temporary.name) / filename
    try:
        await _result_query(lambda: write_result_csv(index, path, kind=kind, include_backups=include_backups))
        return TemporaryArchiveResponse(
            path, temporary, filename=f"{task_id}-{filename}", media_type="text/csv; charset=utf-8"
        )
    except BaseException:
        temporary.cleanup()
        raise


@router.get(
    "/design-tasks/{task_id}/qc",
    response_model=QcDocument,
    tags=["Design Results"],
)
async def read_design_qc(
    task_id: str,
    request: Request,
    authorization: TaskAuthorization = None,
) -> QcDocument:
    task, artifact = await _authorized_artifact_by_key(
        task_id,
        "qc_report",
        request,
        authorization,
    )
    path = _verified_artifact_path(request, task, artifact)
    try:
        return QcDocument.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        raise TaskServiceError(
            "ARTIFACT_UNAVAILABLE",
            "The QC artifact could not be read",
            status=503,
        ) from error


@router.get(
    "/design-tasks/{task_id}/artifacts",
    response_model=TaskArtifactListResponse,
    tags=["Design Results"],
)
async def list_design_task_artifacts(
    task_id: str,
    request: Request,
    authorization: TaskAuthorization = None,
) -> TaskArtifactListResponse:
    access_token = _task_access_token(authorization)
    database = cast(Database, request.app.state.database)
    async with database.sessions() as session:
        _, artifacts = await get_design_task_artifacts(
            session,
            task_id=task_id,
            access_token=access_token,
        )
    return TaskArtifactListResponse(
        items=[
            TaskArtifactSummary(
                id=artifact.public_id,
                key=artifact.artifact_key,
                category=cast(Literal["result", "qc", "data", "manifest"], artifact.category),
                filename=artifact.filename,
                media_type=artifact.media_type,
                size_bytes=artifact.size_bytes,
                sha256=artifact.sha256,
                created_at=datetime.fromtimestamp(artifact.created_at_ms / 1_000, UTC),
            )
            for artifact in artifacts
        ]
    )


@router.get(
    "/design-tasks/{task_id}/archive",
    response_class=FileResponse,
    responses={200: {"content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}}},
    tags=["Design Results"],
)
async def download_design_task_archive(
    task_id: str,
    request: Request,
    authorization: TaskAuthorization = None,
) -> FileResponse:
    access_token = _task_access_token(authorization)
    database = cast(Database, request.app.state.database)
    async with database.sessions() as session:
        task, artifacts = await get_design_task_artifacts(session, task_id=task_id, access_token=access_token)
    if not artifacts:
        raise TaskServiceError("TASK_RESULT_NOT_READY", "Task result is not available", status=409)
    settings = get_app_settings(request)
    temporary: TemporaryDirectory[str] | None = None
    try:
        temporary = TemporaryDirectory(prefix=".download-", dir=task_workspace(settings.runtime_dir, task_id))
        path = Path(temporary.name) / "results.zip"
        await run_in_threadpool(write_artifact_archive, settings.runtime_dir, task, artifacts, path)
        return TemporaryArchiveResponse(path, temporary, filename=f"{task_id}-results.zip")
    except BaseException as error:
        if temporary is not None:
            temporary.cleanup()
        if isinstance(error, (ArtifactError, OSError)):
            raise TaskServiceError(
                "ARTIFACT_UNAVAILABLE",
                "The result archive could not be prepared",
                status=503,
            ) from error
        raise


@router.get(
    "/design-tasks/{task_id}/artifacts/{artifact_id}",
    response_class=FileResponse,
    tags=["Design Results"],
)
async def download_design_task_artifact(
    task_id: str,
    artifact_id: str,
    request: Request,
    authorization: TaskAuthorization = None,
) -> FileResponse:
    access_token = _task_access_token(authorization)
    database = cast(Database, request.app.state.database)
    async with database.sessions() as session:
        task, artifact = await get_design_task_artifact_by_id(
            session,
            task_id=task_id,
            access_token=access_token,
            artifact_id=artifact_id,
        )
    path = _verified_artifact_path(request, task, artifact)
    return FileResponse(path, media_type=artifact.media_type, filename=artifact.filename)


def _task_access_token(authorization: str | None) -> str:
    if authorization is None or not authorization.startswith("Task "):
        raise TaskServiceError("TASK_NOT_FOUND", "Task was not found", status=404)
    token = authorization.removeprefix("Task ")
    if not token or " " in token:
        raise TaskServiceError("TASK_NOT_FOUND", "Task was not found", status=404)
    return token


async def _authorized_artifact_by_key(
    task_id: str,
    artifact_key: str,
    request: Request,
    authorization: str | None,
) -> tuple[DesignTaskRecord, TaskArtifactRecord]:
    access_token = _task_access_token(authorization)
    database = cast(Database, request.app.state.database)
    async with database.sessions() as session:
        return await get_design_task_artifact_by_key(
            session,
            task_id=task_id,
            access_token=access_token,
            artifact_key=artifact_key,
        )


def _verified_artifact_path(
    request: Request,
    task: DesignTaskRecord,
    artifact: TaskArtifactRecord,
) -> Path:
    settings = get_app_settings(request)
    try:
        return resolve_artifact_path(settings.runtime_dir, task, artifact)
    except ArtifactError as error:
        raise TaskServiceError(
            "ARTIFACT_UNAVAILABLE",
            "The artifact is unavailable or failed integrity verification",
            status=503,
        ) from error


def _preflight_response(
    record: DesignPreflightRecord,
    analysis: PreflightAnalysis,
) -> DesignPreflightResponse:
    expires_at = datetime.fromtimestamp(record.expires_at_ms / 1_000, UTC)
    return DesignPreflightResponse(
        preflight=PreflightReference(
            id=record.public_id,
            input_checksum=record.input_checksum,
            reference_release_id=record.reference_release_id,
            expires_at=expires_at,
        ),
        blocker_count=analysis.blocker_count,
        skipped_targets=list(analysis.skipped_targets),
        required_warning_codes=record.required_warning_codes,
        findings=[
            PreflightFinding(
                severity=finding.severity,
                code=finding.code,
                title=finding.title,
                count=finding.count,
            )
            for finding in analysis.findings
        ],
        targets=[
            PreflightTargetSummary(
                gene_id=target.gene_id,
                gene_symbol=target.gene_symbol,
                readiness=target.readiness,
                evidence_kind=target.evidence_kind,
                evidence_count=target.evidence_count,
                selected_count=target.selected_count,
                source=target.source,
                context_specific=target.context_specific,
                fallback_reason=target.fallback_reason,
                issue_code=target.issue_code,
                identity_conflicts=target.identity_conflicts,
            )
            for target in analysis.targets
        ],
    )


def _accepted_task_response(creation: TaskCreation) -> DesignTaskAcceptedResponse:
    return DesignTaskAcceptedResponse(
        task=_task_snapshot(creation.task),
        task_access_token=creation.access_token,
        reused=creation.reused,
    )


def _task_snapshot(task: DesignTaskRecord) -> DesignTaskSnapshot:
    summary = task.summary
    return DesignTaskSnapshot(
        id=task.public_id,
        status=TaskStatus(task.status),
        stage=TaskStage(task.stage) if task.stage else None,
        progress=task.progress,
        progress_details=ProgressDetails.model_validate(task.progress_details) if task.progress_details else None,
        skipped_target_count=summary["skipped_target_count"],
        project_name=summary["project_name"],
        species=summary["species"],
        assembly=summary["assembly"],
        mode=summary["mode"],
        target_count=summary["target_count"],
        algorithm_profile_id=task.profile_id,
        algorithm_profile_version=task.profile_version,
        reference_release_id=task.reference_release_id,
        error_code=task.error_code,
        error_message=task.error_message,
        diagnostic_id=task.diagnostic_id,
        created_at=datetime.fromtimestamp(task.created_at_ms / 1_000, UTC),
        updated_at=datetime.fromtimestamp(task.updated_at_ms / 1_000, UTC),
    )
