from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.service import AdminPrincipal, AdminServiceError, append_audit_log, current_time_ms
from app.db import SystemSettingRecord
from app.settings import Settings


@dataclass(frozen=True)
class SettingDefinition:
    key: str
    settings_attribute: str
    minimum: int
    safe_limit_attribute: str | None
    fixed_safe_limit: int
    restart_required: bool = True


SETTING_DEFINITIONS = (
    SettingDefinition("max_concurrent_tasks", "worker_max_concurrent_tasks", 1, "worker_safe_max_concurrent_tasks", 8),
    SettingDefinition("worker_threads", "worker_threads", 1, None, 32),
    SettingDefinition("task_timeout_seconds", "worker_task_timeout_seconds", 60, None, 86_400),
    SettingDefinition("task_cleanup_minute_of_day", "task_cleanup_minute_of_day", 0, None, 1_439, False),
)
SETTING_BY_KEY = {definition.key: definition for definition in SETTING_DEFINITIONS}


@dataclass(frozen=True)
class ResolvedSetting:
    key: str
    configured: int
    effective: int
    source: str
    safe_limit: int
    minimum: int
    restart_required: bool = True


def _safe_limit(definition: SettingDefinition, settings: Settings) -> int:
    if definition.safe_limit_attribute:
        return int(getattr(settings, definition.safe_limit_attribute))
    return definition.fixed_safe_limit


async def read_runtime_settings(session: AsyncSession, settings: Settings) -> tuple[ResolvedSetting, ...]:
    records = {record.key: record for record in (await session.scalars(select(SystemSettingRecord))).all()}
    resolved: list[ResolvedSetting] = []
    for definition in SETTING_DEFINITIONS:
        record = records.get(definition.key)
        default_value = int(getattr(settings, definition.settings_attribute))
        configured = record.value if record and isinstance(record.value, int) else default_value
        safe_limit = _safe_limit(definition, settings)
        resolved.append(
            ResolvedSetting(
                key=definition.key,
                configured=configured,
                effective=max(definition.minimum, min(configured, safe_limit)),
                source="database" if record else "environment_or_default",
                safe_limit=safe_limit,
                minimum=definition.minimum,
                restart_required=definition.restart_required,
            )
        )
    return tuple(resolved)


async def update_runtime_settings(
    session: AsyncSession,
    *,
    settings: Settings,
    values: dict[str, int],
    principal: AdminPrincipal,
    request_id: str | None,
) -> tuple[ResolvedSetting, ...]:
    unknown = sorted(set(values) - set(SETTING_BY_KEY))
    if unknown:
        raise AdminServiceError("SETTING_NOT_SUPPORTED", f"Unsupported setting: {unknown[0]}", status=422)

    timestamp = current_time_ms()
    changed: dict[str, int] = {}
    for key, value in values.items():
        definition = SETTING_BY_KEY[key]
        safe_limit = _safe_limit(definition, settings)
        if not definition.minimum <= value <= safe_limit:
            raise AdminServiceError(
                "SETTING_OUT_OF_RANGE",
                f"{key} must be between {definition.minimum} and {safe_limit}",
                status=422,
            )
        record = await session.get(SystemSettingRecord, key)
        if record is None:
            session.add(
                SystemSettingRecord(
                    key=key,
                    value=value,
                    updated_by_admin_user_id=principal.user.id,
                    updated_at_ms=timestamp,
                )
            )
        else:
            record.value = value
            record.updated_by_admin_user_id = principal.user.id
            record.updated_at_ms = timestamp
        changed[key] = value

    await append_audit_log(
        session,
        actor_admin_user_id=principal.user.id,
        action="settings.updated",
        target_type="system_settings",
        target_id=None,
        request_id=request_id,
        details={"values": changed},
        now_ms=timestamp,
    )
    await session.commit()
    return await read_runtime_settings(session, settings)


async def apply_database_worker_settings(session: AsyncSession, settings: Settings) -> Settings:
    resolved = {item.key: item.effective for item in await read_runtime_settings(session, settings)}
    return settings.model_copy(
        update={
            "worker_max_concurrent_tasks": resolved["max_concurrent_tasks"],
            "worker_threads": resolved["worker_threads"],
            "worker_task_timeout_seconds": resolved["task_timeout_seconds"],
        }
    )
