from __future__ import annotations

import json
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db import AuditLogRecord, Database, DesignTaskRecord, TaskArtifactRecord
from app.design.results import QcDocument
from app.settings import Settings
from app.tasks.artifacts import ArtifactPayload, publish_artifacts
from app.tasks.retention import prune_tasks
from tests.factories import prepare_specification
from tests.test_admin_api import create_test_administrator, login
from tests.test_result_index import documents


async def completed_task(client: AsyncClient, database_url: str, runtime: Path) -> tuple[str, str]:
    created = await client.post(
        "/api/v1/design-tasks",
        json=await prepare_specification(client),
        headers={"Idempotency-Key": "examples_0123456789abcdef0123456789abcdef"},
    )
    assert created.status_code == 202
    task_id = created.json()["task"]["id"]
    specification, result = documents()
    result = result.model_copy(update={"task_id": task_id})
    specification = specification.model_copy(update={"notification_email": "private-recipient@example.org"})
    qc = QcDocument(task_id=task_id, overall_status="review", checks=(), limitations=())
    database = Database(database_url)
    try:
        async with database.sessions() as session:
            task = await session.scalar(select(DesignTaskRecord).where(DesignTaskRecord.public_id == task_id))
            task.specification = specification.model_dump(mode="json")
            task.summary = {
                "project_name": specification.project.name,
                "species": specification.organism.species.value,
                "assembly": specification.organism.assembly,
                "mode": specification.experiment.mode.value,
                "target_count": len(specification.targets),
                "skipped_target_count": len(specification.skipped_targets),
            }
            registrations = publish_artifacts(
                runtime,
                task,
                (
                    ArtifactPayload(
                        "result", "result", "result.json", "application/json", result.model_dump_json().encode()
                    ),
                    ArtifactPayload(
                        "qc_report", "qc", "qc_report.json", "application/json", qc.model_dump_json().encode()
                    ),
                    ArtifactPayload(
                        "specification",
                        "manifest",
                        "specification.json",
                        "application/json",
                        specification.model_dump_json().encode(),
                    ),
                    ArtifactPayload(
                        "private_metadata",
                        "manifest",
                        "private.json",
                        "application/json",
                        b'{"private":"internal-only-marker"}',
                    ),
                ),
            )
            session.add_all(TaskArtifactRecord(task_id=task.id, **asdict(item)) for item in registrations)
            task.status = "completed"
            task.updated_at_ms = 1
            await session.commit()
    finally:
        await database.close()
    return task_id, created.json()["task_access_token"]


@pytest.mark.asyncio
async def test_publish_browse_download_and_revoke_example(
    client: AsyncClient,
    migrated_database_url: str,
    tmp_path: Path,
) -> None:
    task_id, token = await completed_task(client, migrated_database_url, tmp_path)
    admin_path = f"/api/v1/admin/tasks/{task_id}/example"
    public_path = f"/api/v1/examples/{task_id}"
    assert (await client.get("/api/v1/examples")).json() == {"items": []}
    assert (await client.get(public_path)).status_code == 404
    assert (await client.patch(admin_path, json={"is_example": True})).status_code == 401
    await create_test_administrator(migrated_database_url)
    csrf = await login(client)
    assert (await client.patch(admin_path, json={"is_example": True})).status_code == 403
    published = await client.patch(admin_path, headers={"X-CSRF-Token": csrf}, json={"is_example": True})
    assert published.status_code == 200, published.text
    assert published.json()["is_example"] is True
    assert (await client.get("/api/v1/admin/tasks?is_example=true")).json()["total"] == 1
    assert (await client.get("/api/v1/admin/tasks?is_example=false")).json()["total"] == 0
    client.cookies.clear()

    listed = await client.get("/api/v1/examples")
    assert listed.headers["cache-control"] == "no-store"
    assert listed.json()["items"][0]["id"] == task_id
    detail = await client.get(public_path)
    assert detail.status_code == 200, detail.text
    assert detail.json()["task"]["status"] == "completed"
    assert detail.json()["qc"]["overall_status"] == "review"
    for secret in (token, "private-recipient", "task_access_token_hash", "notification_email", "internal-only-marker"):
        assert secret not in detail.text + listed.text
    genes = await client.get(public_path + "/result/genes?page_size=1")
    assert genes.json()["total"] == 2 and len(genes.json()["items"]) == 1
    assert (await client.get(public_path + "/result/genes?q=SKIPPED&status=skipped")).json()["total"] == 1
    assert (await client.get(public_path + "/result/genes/GENE_0")).status_code == 200
    assert (await client.get(public_path + "/result/genes/absent")).status_code == 404
    for query in ("kind=genes", "kind=guides", "kind=guides&include_backups=true"):
        download = await client.get(public_path + "/result/export?" + query)
        assert download.status_code == 200
        assert download.headers["cache-control"] == "no-store"
        assert len(download.content) > 0
    response = await client.get(public_path + "/archive")
    assert response.status_code == 200, response.text[:100] if response.status_code != 200 else ""
    with ZipFile(BytesIO(response.content)) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == {
            "README.txt",
            "gene_summary.csv",
            "guide_details.csv",
            "guide_details_with_backups.csv",
            "configuration.json",
            "result.json",
            "qc_report.json",
        }
        configuration = json.loads(archive.read("configuration.json"))
        assert "notification_email" not in configuration and "preflight" not in configuration
        combined = b"".join(archive.read(name) for name in archive.namelist())
        assert b"private-recipient" not in combined and token.encode() not in combined
        assert b"internal-only-marker" not in combined
    assert not list((tmp_path / "tasks" / task_id).glob(".example-*"))
    assert (await client.get(f"/api/v1/design-tasks/{task_id}")).status_code == 404
    assert (await client.get(public_path + "/artifacts")).status_code == 404
    assert (await client.delete(public_path)).status_code == 405
    assert (
        await client.delete(f"/api/v1/design-tasks/{task_id}", headers={"Authorization": f"Task {token}"})
    ).status_code == 409

    database = Database(migrated_database_url)
    settings = Settings(runtime_dir=tmp_path, database_url=migrated_database_url)
    try:
        assert (await prune_tasks(database, settings, retention_days=1, dry_run=True)).candidates == 0
        assert (await prune_tasks(database, settings, retention_days=1)).removed == 0
        csrf = await login(client)
        assert (
            await client.patch(admin_path, headers={"X-CSRF-Token": csrf}, json={"is_example": False})
        ).status_code == 200
        for suffix in ("", "/result/genes", "/result/genes/GENE_0", "/result/export", "/archive"):
            assert (await client.get(public_path + suffix)).status_code == 404
        assert (await client.get("/api/v1/examples")).json()["items"] == []
        async with database.sessions() as session:
            actions = list((await session.scalars(select(AuditLogRecord.action))).all())
            assert "task.example_published" in actions and "task.example_unpublished" in actions
        assert (await prune_tasks(database, settings, retention_days=1)).removed == 1
    finally:
        await database.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("damage", ["running", "lease", "missing", "corrupt"])
async def test_ineligible_or_incomplete_tasks_cannot_be_published(
    client: AsyncClient,
    migrated_database_url: str,
    tmp_path: Path,
    damage: str,
) -> None:
    task_id, _ = await completed_task(client, migrated_database_url, tmp_path)
    if damage in {"running", "lease"}:
        database = Database(migrated_database_url)
        try:
            async with database.sessions() as session:
                task = await session.scalar(select(DesignTaskRecord).where(DesignTaskRecord.public_id == task_id))
                if damage == "running":
                    task.status = "running"
                else:
                    task.lease_owner = "worker-active"
                await session.commit()
        finally:
            await database.close()
    else:
        path = tmp_path / "tasks" / task_id / "artifacts" / "qc_report.json"
        if damage == "missing":
            path.unlink()
        else:
            path.write_text("{}")
    await create_test_administrator(migrated_database_url)
    csrf = await login(client)
    response = await client.patch(
        f"/api/v1/admin/tasks/{task_id}/example",
        headers={"X-CSRF-Token": csrf},
        json={"is_example": True},
    )
    assert response.status_code == 409, response.text
    assert response.json()["code"] == "EXAMPLE_NOT_READY"
    assert (await client.get("/api/v1/examples")).json()["items"] == []
