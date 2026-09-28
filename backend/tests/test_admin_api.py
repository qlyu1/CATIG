from __future__ import annotations

from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.admin.service import create_admin_user
from app.admin.settings_service import apply_database_worker_settings
from app.db import Database, DesignTaskRecord
from app.settings import Settings
from app.tasks.diagnostics import write_failure_diagnostic
from app.worker.dispatcher import claim_next_task, fail_task
from tests.factories import prepare_specification

USERNAME = "platform-admin"
PASSWORD = "correct horse battery staple"


async def create_test_administrator(database_url: str) -> None:
    database = Database(database_url)
    try:
        async with database.sessions() as session:
            await create_admin_user(session, username=USERNAME, password=PASSWORD)
    finally:
        await database.close()


async def login(client: AsyncClient) -> str:
    response = await client.post(
        "/api/v1/admin/session",
        json={"username": USERNAME, "password": PASSWORD},
    )
    assert response.status_code == 200
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=strict" in response.headers["set-cookie"]
    csrf_token = client.cookies.get("vivo_sgrna_admin_session_csrf")
    assert csrf_token
    return csrf_token


@pytest.mark.asyncio
async def test_admin_detail_exposes_restricted_failure_log(
    client: AsyncClient, migrated_database_url: str, tmp_path: Path,
) -> None:
    created = await client.post("/api/v1/design-tasks", json=await prepare_specification(client),
                                headers={"Idempotency-Key": "admin-log_0123456789abcdef0123456789"})
    task_id = created.json()["task"]["id"]
    token = created.json()["task_access_token"]
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            task = await session.scalar(select(DesignTaskRecord).where(DesignTaskRecord.public_id == task_id))
            task.status = "failed"
            task.error_code = "DESIGN_PIPELINE_FAILED"
            task.diagnostic_id = "diag_admin_log"
            await session.commit()
    finally:
        await database.close()
    write_failure_diagnostic(tmp_path, task_id, "diag_admin_log", error_code="DESIGN_PIPELINE_FAILED",
                             error_message="Failed", cause=RuntimeError("configured row limit"))
    path = f"/api/v1/admin/tasks/{task_id}"
    assert (await client.get(path)).status_code == 401
    assert (await client.get(path, headers={"Authorization": f"Task {token}"})).status_code == 401
    public = await client.get(f"/api/v1/design-tasks/{task_id}/diagnostic",
                              headers={"Authorization": f"Task {token}"})
    assert public.status_code == 200 and "configured row limit" not in public.text
    await create_test_administrator(migrated_database_url)
    await login(client)
    detail = await client.get(path)
    assert detail.status_code == 200 and detail.headers["cache-control"] == "no-store"
    assert "RuntimeError: configured row limit" in detail.json()["diagnostic_log"]
    assert detail.json()["diagnostic_log_truncated"] is False


@pytest.mark.asyncio
async def test_admin_session_settings_and_logout(
    client: AsyncClient,
    migrated_database_url: str,
) -> None:
    await create_test_administrator(migrated_database_url)

    anonymous = await client.get("/api/v1/admin/dashboard")
    assert anonymous.status_code == 401
    assert anonymous.json()["code"] == "ADMIN_AUTHENTICATION_REQUIRED"

    csrf_token = await login(client)
    initial_settings = await client.get("/api/v1/admin/settings")
    cleanup = next(item for item in initial_settings.json()["items"] if item["key"] == "task_cleanup_minute_of_day")
    assert cleanup["configured"] == 120
    assert cleanup["restart_required"] is False
    for invalid_time in (-1, 1440):
        invalid = await client.patch(
            "/api/v1/admin/settings", headers={"X-CSRF-Token": csrf_token},
            json={"values": {"task_cleanup_minute_of_day": invalid_time}},
        )
        assert invalid.status_code == 422
    current = await client.get("/api/v1/admin/session")
    assert current.status_code == 200
    assert current.json()["user"]["username"] == USERNAME

    missing_csrf = await client.patch(
        "/api/v1/admin/settings",
        json={"values": {"max_concurrent_tasks": 2}},
    )
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["code"] == "ADMIN_CSRF_INVALID"

    updated = await client.patch(
        "/api/v1/admin/settings",
        headers={"X-CSRF-Token": csrf_token},
        json={"values": {"max_concurrent_tasks": 2, "worker_threads": 3, "task_cleanup_minute_of_day": 210}},
    )
    assert updated.status_code == 200
    values = {item["key"]: item for item in updated.json()["items"]}
    assert values["max_concurrent_tasks"]["effective"] == 2
    assert values["max_concurrent_tasks"]["source"] == "database"
    assert values["worker_threads"]["configured"] == 3
    assert values["worker_threads"]["restart_required"] is True
    assert values["task_cleanup_minute_of_day"]["effective"] == 210
    assert values["task_cleanup_minute_of_day"]["restart_required"] is False

    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            worker_settings = await apply_database_worker_settings(
                session,
                Settings(database_url=migrated_database_url),
            )
    finally:
        await database.close()
    assert worker_settings.worker_max_concurrent_tasks == 2
    assert worker_settings.worker_threads == 3

    logged_out = await client.delete(
        "/api/v1/admin/session",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert logged_out.status_code == 204
    assert (await client.get("/api/v1/admin/dashboard")).status_code == 401


@pytest.mark.asyncio
async def test_admin_can_list_and_cancel_a_task(
    client: AsyncClient,
    migrated_database_url: str,
) -> None:
    await create_test_administrator(migrated_database_url)
    specification = await prepare_specification(client)
    created = await client.post(
        "/api/v1/design-tasks",
        headers={"Idempotency-Key": "admin-test_0123456789abcdef0123456789abcdef"},
        json=specification,
    )
    task_id = created.json()["task"]["id"]
    csrf_token = await login(client)

    tasks = await client.get("/api/v1/admin/tasks", params={"query": task_id})
    assert tasks.status_code == 200
    assert tasks.json()["total"] == 1
    assert tasks.json()["items"][0]["id"] == task_id

    cancelled = await client.post(
        f"/api/v1/admin/tasks/{task_id}/cancel",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert cancelled.status_code == 202
    assert cancelled.json()["status"] == "cancelled"

    audit = await client.get("/api/v1/admin/audit")
    assert audit.status_code == 200
    assert "task.cancel_requested" in {item["action"] for item in audit.json()["items"]}


@pytest.mark.asyncio
async def test_admin_can_retry_a_failed_task(
    client: AsyncClient,
    migrated_database_url: str,
) -> None:
    await create_test_administrator(migrated_database_url)
    specification = await prepare_specification(client)
    created = await client.post(
        "/api/v1/design-tasks",
        headers={"Idempotency-Key": "admin-retry_0123456789abcdef0123456789"},
        json=specification,
    )
    assert created.status_code == 202
    task_id = created.json()["task"]["id"]

    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            task = await session.scalar(select(DesignTaskRecord).where(DesignTaskRecord.public_id == task_id))
            assert task is not None
            claimed = await claim_next_task(session, worker_id="admin-retry-worker", lease_seconds=30, now_ms=10_000)
            assert claimed is not None
            assert await fail_task(
                session,
                task_id=task.id,
                worker_id="admin-retry-worker",
                error_code="TEST_FAILURE",
                error_message="test failure",
                diagnostic_id="diag_admin_retry",
                now_ms=10_100,
            )
    finally:
        await database.close()

    csrf_token = await login(client)
    retried = await client.post(
        f"/api/v1/admin/tasks/{task_id}/retry",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert retried.status_code == 202
    assert retried.json()["status"] == "queued"
    audit = await client.get("/api/v1/admin/audit")
    assert "task.retry_requested" in {item["action"] for item in audit.json()["items"]}


@pytest.mark.asyncio
async def test_repeated_login_failures_lock_the_administrator(
    client: AsyncClient,
    migrated_database_url: str,
) -> None:
    await create_test_administrator(migrated_database_url)

    for _ in range(5):
        rejected = await client.post(
            "/api/v1/admin/session",
            json={"username": USERNAME, "password": "not-the-password"},
        )
        assert rejected.status_code == 401
        assert rejected.json()["code"] == "ADMIN_LOGIN_REJECTED"

    locked = await client.post(
        "/api/v1/admin/session",
        json={"username": USERNAME, "password": PASSWORD},
    )
    assert locked.status_code == 401
    assert locked.json()["code"] == "ADMIN_LOGIN_REJECTED"
