from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.api.schemas import DesignTaskSnapshot, TaskArtifactSummary


class AdminApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AdminLoginRequest(AdminApiModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class AdminIdentity(AdminApiModel):
    id: str
    username: str
    is_active: bool
    last_login_at: datetime | None


class AdminSessionResponse(AdminApiModel):
    user: AdminIdentity
    expires_at: datetime


class AdminDashboardResponse(AdminApiModel):
    task_counts: dict[str, int]
    active_tasks: int = Field(ge=0)
    queued_tasks: int = Field(ge=0)
    failed_last_24_hours: int = Field(ge=0)
    database_status: Literal["ready"]
    reference_status: Literal["ready", "unavailable"]
    reference_release_id: str | None
    runtime_disk_free_bytes: int = Field(ge=0)


class AdminTaskSummary(DesignTaskSnapshot):
    is_example: bool = False
    attempt: int = Field(ge=0)
    error_code: str | None
    diagnostic_id: str | None


class AdminTaskListResponse(AdminApiModel):
    items: list[AdminTaskSummary]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total: int = Field(ge=0)


class ExampleUpdateRequest(AdminApiModel):
    is_example: bool


class AdminTaskDetailResponse(AdminApiModel):
    task: AdminTaskSummary
    specification: dict[str, Any]
    artifacts: list[TaskArtifactSummary]
    error_message: str | None
    diagnostic_log: str | None = None
    diagnostic_log_truncated: bool = False


class RuntimeSetting(AdminApiModel):
    key: Literal["max_concurrent_tasks", "worker_threads", "task_timeout_seconds", "task_cleanup_minute_of_day"]
    configured: int
    effective: int
    source: Literal["database", "environment_or_default"]
    safe_limit: int
    minimum: int
    restart_required: bool


class RuntimeSettingsResponse(AdminApiModel):
    items: list[RuntimeSetting]


class RuntimeSettingsUpdateRequest(AdminApiModel):
    values: dict[str, int] = Field(min_length=1, max_length=4)


class AdminResourceSummary(AdminApiModel):
    release_id: str | None
    ready: bool
    errors: list[str]


class AdminAlgorithmSummary(AdminApiModel):
    id: str
    version: str
    enabled: bool
    is_default: bool
    modes: list[str]


class AuditLogItem(AdminApiModel):
    id: str
    action: str
    target_type: str
    target_id: str | None
    actor_username: str | None
    request_id: str | None
    details: dict[str, Any]
    created_at: datetime


class AuditLogListResponse(AdminApiModel):
    items: list[AuditLogItem]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total: int = Field(ge=0)


class AdministratorListResponse(AdminApiModel):
    items: list[AdminIdentity]
