from __future__ import annotations

import shutil
from datetime import UTC, datetime
from typing import Annotated, Literal, cast

from fastapi import APIRouter, Cookie, Depends, Header, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from app.admin.management import (
    cancel_admin_task,
    dashboard_task_counts,
    get_admin_task,
    list_admin_tasks,
    list_administrators,
    list_audit_logs,
    retry_admin_task,
)
from app.admin.schemas import (
    AdminAlgorithmSummary,
    AdminDashboardResponse,
    AdminIdentity,
    AdministratorListResponse,
    AdminLoginRequest,
    AdminResourceSummary,
    AdminSessionResponse,
    AdminTaskDetailResponse,
    AdminTaskListResponse,
    AdminTaskSummary,
    AuditLogItem,
    AuditLogListResponse,
    ExampleUpdateRequest,
    RuntimeSetting,
    RuntimeSettingsResponse,
    RuntimeSettingsUpdateRequest,
)
from app.admin.service import (
    AdminPrincipal,
    create_admin_session,
    revoke_admin_session,
    verify_csrf_token,
)
from app.admin.settings_service import read_runtime_settings, update_runtime_settings
from app.api.schemas import TaskArtifactSummary
from app.db import Database, DesignTaskRecord, TaskArtifactRecord
from app.design.models import CrisprMode, Species
from app.design.profile import PROFILE_ID, PROFILE_VERSION
from app.design.registry import available_design_modes
from app.examples.service import set_example
from app.resources import ReferenceRegistry
from app.settings import Settings
from app.tasks.artifacts import ArtifactError, resolve_artifact_path
from app.tasks.diagnostics import read_admin_diagnostic
from app.tasks.models import TaskStatus

SESSION_COOKIE_NAME = "vivo_sgrna_admin_session"
CSRF_COOKIE_NAME = f"{SESSION_COOKIE_NAME}_csrf"

router = APIRouter(prefix="/api/v1/admin", tags=["Administration"])


def _settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def _database(request: Request) -> Database:
    return cast(Database, request.app.state.database)


async def require_admin(
    request: Request,
    session_token: Annotated[str | None, Cookie(alias=SESSION_COOKIE_NAME)] = None,
) -> AdminPrincipal:
    async with _database(request).sessions() as session:
        from app.admin.service import authenticate_admin_session

        return await authenticate_admin_session(session, session_token=session_token)


async def require_admin_write(
    request: Request,
    principal: Annotated[AdminPrincipal, Depends(require_admin)],
    csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> AdminPrincipal:
    verify_csrf_token(
        principal,
        header_token=csrf_token,
        cookie_token=request.cookies.get(CSRF_COOKIE_NAME),
    )
    return principal


AdminRead = Annotated[AdminPrincipal, Depends(require_admin)]
AdminWrite = Annotated[AdminPrincipal, Depends(require_admin_write)]


@router.post("/session", response_model=AdminSessionResponse)
async def login_admin(
    payload: AdminLoginRequest,
    request: Request,
    response: Response,
) -> AdminSessionResponse:
    settings = _settings(request)
    async with _database(request).sessions() as session:
        created = await create_admin_session(
            session,
            username=payload.username,
            password=payload.password,
            ttl_hours=settings.admin_session_ttl_hours,
            max_failures=settings.admin_login_max_failures,
            lockout_minutes=settings.admin_login_lockout_minutes,
            request_id=getattr(request.state, "request_id", None),
        )
    max_age = settings.admin_session_ttl_hours * 3_600
    response.set_cookie(
        SESSION_COOKIE_NAME,
        created.session_token,
        max_age=max_age,
        httponly=True,
        secure=settings.admin_cookie_secure,
        samesite="strict",
        path="/api/v1/admin",
    )
    response.set_cookie(
        CSRF_COOKIE_NAME,
        created.csrf_token,
        max_age=max_age,
        httponly=False,
        secure=settings.admin_cookie_secure,
        samesite="strict",
        path="/",
    )
    return _session_response(created.principal)


@router.get("/session", response_model=AdminSessionResponse)
def read_admin_session(principal: AdminRead) -> AdminSessionResponse:
    return _session_response(principal)


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
async def logout_admin(request: Request, response: Response, principal: AdminWrite) -> None:
    async with _database(request).sessions() as session:
        await revoke_admin_session(
            session,
            principal=principal,
            request_id=getattr(request.state, "request_id", None),
        )
    response.delete_cookie(SESSION_COOKIE_NAME, path="/api/v1/admin")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")


@router.get("/dashboard", response_model=AdminDashboardResponse)
async def read_admin_dashboard(request: Request, _: AdminRead) -> AdminDashboardResponse:
    async with _database(request).sessions() as session:
        counts = await dashboard_task_counts(session)
    settings = _settings(request)
    resource_health = ReferenceRegistry(settings.reference_data_dir).health()
    disk_path = settings.runtime_dir if settings.runtime_dir.exists() else settings.runtime_dir.parent
    free_bytes = shutil.disk_usage(disk_path).free
    active = sum(counts.by_status.get(item, 0) for item in ("running", "cancelling"))
    return AdminDashboardResponse(
        task_counts=counts.by_status,
        active_tasks=active,
        queued_tasks=counts.by_status.get("queued", 0),
        failed_last_24_hours=counts.failed_last_24_hours,
        database_status="ready",
        reference_status="ready" if resource_health.ready else "unavailable",
        reference_release_id=resource_health.release_id,
        runtime_disk_free_bytes=free_bytes,
    )


@router.get("/tasks", response_model=AdminTaskListResponse)
async def read_admin_tasks(
    request: Request,
    _: AdminRead,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    task_status: Annotated[TaskStatus | None, Query(alias="status")] = None,
    query: Annotated[str, Query(max_length=120)] = "",
    is_example: bool | None = None,
) -> AdminTaskListResponse:
    async with _database(request).sessions() as session:
        tasks, total = await list_admin_tasks(
            session,
            page=page,
            page_size=page_size,
            status=task_status.value if task_status else None,
            query=query,
            is_example=is_example,
        )
    return AdminTaskListResponse(
        items=[_admin_task_summary(task) for task in tasks],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/tasks/{task_id}", response_model=AdminTaskDetailResponse)
async def read_admin_task(task_id: str, request: Request, response: Response, _: AdminRead) -> AdminTaskDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    async with _database(request).sessions() as session:
        task, artifacts = await get_admin_task(session, task_id=task_id)
    log, truncated = None, False
    if task.diagnostic_id:
        log, truncated = await run_in_threadpool(
            read_admin_diagnostic, _settings(request).runtime_dir, task.public_id, task.diagnostic_id,
        )
    return AdminTaskDetailResponse(
        task=_admin_task_summary(task),
        specification=task.specification,
        artifacts=[_artifact_summary(item) for item in artifacts],
        error_message=task.error_message,
        diagnostic_log=log,
        diagnostic_log_truncated=truncated,
    )


@router.patch("/tasks/{task_id}/example", response_model=AdminTaskSummary)
async def update_task_example(
    task_id: str, body: ExampleUpdateRequest, request: Request, principal: AdminWrite,
) -> AdminTaskSummary:
    async with _database(request).sessions() as session:
        task = await set_example(
            session, _settings(request), task_id=task_id, enabled=body.is_example,
            principal=principal, request_id=getattr(request.state, "request_id", None),
        )
    return _admin_task_summary(task)


@router.post("/tasks/{task_id}/cancel", response_model=AdminTaskSummary, status_code=status.HTTP_202_ACCEPTED)
async def cancel_task_as_admin(task_id: str, request: Request, principal: AdminWrite) -> AdminTaskSummary:
    async with _database(request).sessions() as session:
        task = await cancel_admin_task(
            session,
            task_id=task_id,
            principal=principal,
            request_id=getattr(request.state, "request_id", None),
        )
    return _admin_task_summary(task)


@router.post("/tasks/{task_id}/retry", response_model=AdminTaskSummary, status_code=status.HTTP_202_ACCEPTED)
async def retry_task_as_admin(task_id: str, request: Request, principal: AdminWrite) -> AdminTaskSummary:
    async with _database(request).sessions() as session:
        task = await retry_admin_task(
            session,
            task_id=task_id,
            principal=principal,
            request_id=getattr(request.state, "request_id", None),
        )
    return _admin_task_summary(task)


@router.get("/tasks/{task_id}/artifacts/{artifact_id}", response_class=FileResponse)
async def download_task_artifact_as_admin(
    task_id: str,
    artifact_id: str,
    request: Request,
    _: AdminRead,
) -> FileResponse:
    async with _database(request).sessions() as session:
        task, artifacts = await get_admin_task(session, task_id=task_id)
    artifact = next((item for item in artifacts if item.public_id == artifact_id), None)
    if artifact is None:
        from app.admin.service import AdminServiceError

        raise AdminServiceError("ADMIN_ARTIFACT_NOT_FOUND", "Artifact was not found", status=404)
    try:
        path = resolve_artifact_path(_settings(request).runtime_dir, task, artifact)
    except ArtifactError as error:
        from app.admin.service import AdminServiceError

        raise AdminServiceError("ADMIN_ARTIFACT_UNAVAILABLE", "Artifact is unavailable", status=503) from error
    return FileResponse(path, media_type=artifact.media_type, filename=artifact.filename)


@router.get("/settings", response_model=RuntimeSettingsResponse)
async def read_admin_settings(request: Request, _: AdminRead) -> RuntimeSettingsResponse:
    async with _database(request).sessions() as session:
        items = await read_runtime_settings(session, _settings(request))
    return RuntimeSettingsResponse(items=[RuntimeSetting.model_validate(item.__dict__) for item in items])


@router.patch("/settings", response_model=RuntimeSettingsResponse)
async def update_admin_settings(
    payload: RuntimeSettingsUpdateRequest,
    request: Request,
    principal: AdminWrite,
) -> RuntimeSettingsResponse:
    async with _database(request).sessions() as session:
        items = await update_runtime_settings(
            session,
            settings=_settings(request),
            values=payload.values,
            principal=principal,
            request_id=getattr(request.state, "request_id", None),
        )
    return RuntimeSettingsResponse(items=[RuntimeSetting.model_validate(item.__dict__) for item in items])


@router.get("/resources", response_model=AdminResourceSummary)
def read_admin_resources(request: Request, _: AdminRead) -> AdminResourceSummary:
    health = ReferenceRegistry(_settings(request).reference_data_dir).health()
    return AdminResourceSummary(release_id=health.release_id, ready=health.ready, errors=list(health.errors))


@router.get("/algorithms", response_model=list[AdminAlgorithmSummary])
def read_admin_algorithms(_: AdminRead) -> list[AdminAlgorithmSummary]:
    return [
        AdminAlgorithmSummary(
            id=PROFILE_ID,
            version=PROFILE_VERSION,
            enabled=True,
            is_default=True,
            modes=[mode.value for mode in available_design_modes()],
        )
    ]


@router.get("/audit", response_model=AuditLogListResponse)
async def read_admin_audit(
    request: Request,
    _: AdminRead,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AuditLogListResponse:
    async with _database(request).sessions() as session:
        rows, total = await list_audit_logs(session, page=page, page_size=page_size)
    return AuditLogListResponse(
        items=[
            AuditLogItem(
                id=record.public_id,
                action=record.action,
                target_type=record.target_type,
                target_id=record.target_id,
                actor_username=username,
                request_id=record.request_id,
                details=record.details,
                created_at=_datetime(record.created_at_ms),
            )
            for record, username in rows
        ],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/administrators", response_model=AdministratorListResponse)
async def read_administrators(request: Request, _: AdminRead) -> AdministratorListResponse:
    async with _database(request).sessions() as session:
        users = await list_administrators(session)
    return AdministratorListResponse(items=[_identity(user) for user in users])


def _session_response(principal: AdminPrincipal) -> AdminSessionResponse:
    return AdminSessionResponse(user=_identity(principal.user), expires_at=_datetime(principal.session.expires_at_ms))


def _identity(user: object) -> AdminIdentity:
    from app.db import AdminUserRecord

    item = cast(AdminUserRecord, user)
    return AdminIdentity(
        id=item.public_id,
        username=item.username,
        is_active=item.is_active,
        last_login_at=_datetime(item.last_login_at_ms) if item.last_login_at_ms else None,
    )


def _admin_task_summary(task: DesignTaskRecord) -> AdminTaskSummary:
    specification = task.specification
    organism = specification["organism"]
    experiment = specification["experiment"]
    targets = specification["targets"]
    project = specification["project"]
    return AdminTaskSummary(
        id=task.public_id,
        is_example=task.is_example,
        status=TaskStatus(task.status),
        stage=task.stage,
        progress=task.progress,
        project_name=str(project["name"]),
        species=Species(str(organism["species"])),
        assembly=str(organism["assembly"]),
        mode=CrisprMode(str(experiment["mode"])),
        target_count=len(targets),
        algorithm_profile_id=task.profile_id,
        algorithm_profile_version=task.profile_version,
        reference_release_id=task.reference_release_id,
        attempt=task.attempt,
        error_code=task.error_code,
        error_message=task.error_message,
        diagnostic_id=task.diagnostic_id,
        created_at=_datetime(task.created_at_ms),
        updated_at=_datetime(task.updated_at_ms),
    )


def _artifact_summary(artifact: TaskArtifactRecord) -> TaskArtifactSummary:
    return TaskArtifactSummary(
        id=artifact.public_id,
        key=artifact.artifact_key,
        category=cast(Literal["result", "qc", "data", "manifest"], artifact.category),
        filename=artifact.filename,
        media_type=artifact.media_type,
        size_bytes=artifact.size_bytes,
        sha256=artifact.sha256,
        created_at=_datetime(artifact.created_at_ms),
    )


def _datetime(timestamp_ms: int) -> datetime:
    return datetime.fromtimestamp(timestamp_ms / 1_000, UTC)
