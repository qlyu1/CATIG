from __future__ import annotations

from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.api.downloads import TemporaryArchiveResponse
from app.db import Database, DesignTaskRecord, TaskArtifactRecord
from app.design.result_index import DETAIL_FIELDS, SUMMARY_FIELDS
from app.tasks.archive_readme import ARTIFACT_DESCRIPTIONS, render_archive_readme
from app.tasks.artifacts import ArtifactError, ArtifactPayload, publish_artifacts, write_artifact_archive
from tests.factories import prepare_specification


async def published_task(client: AsyncClient, database_url: str, runtime: Path) -> tuple[str, dict[str, str]]:
    response = await client.post(
        "/api/v1/design-tasks", json=await prepare_specification(client),
        headers={"Idempotency-Key": "archive_0123456789abcdef0123456789abcdef"},
    )
    assert response.status_code == 202
    accepted = response.json()
    task_id = accepted["task"]["id"]
    auth = {"Authorization": f"Task {accepted['task_access_token']}"}
    # A queued task has no downloadable archive.
    not_ready = await client.get(f"/api/v1/design-tasks/{task_id}/archive", headers=auth)
    assert not_ready.status_code == 409
    assert not_ready.json()["code"] == "TASK_RESULT_NOT_READY"
    database = Database(database_url)
    try:
        async with database.sessions() as session:
            task = (await session.scalars(select(DesignTaskRecord).where(DesignTaskRecord.public_id == task_id))).one()
            registrations = publish_artifacts(runtime, task, (
                ArtifactPayload("result", "result", "result.json", "application/json", b'{"test":true}\n'),
                ArtifactPayload("selected_library", "data", "selected_library.csv", "text/csv", b"id,score\n1,0.5\n"),
            ))
            session.add_all(TaskArtifactRecord(task_id=task.id, **asdict(item)) for item in registrations)
            task.status = "completed"
            await session.commit()
    finally:
        await database.close()
    (runtime / "tasks" / task_id / "private-runner.log").write_text("not a published output")
    return task_id, auth


@pytest.mark.asyncio
async def test_archive_download_is_authorized_complete_and_temporary(
    client: AsyncClient, migrated_database_url: str, tmp_path: Path,
) -> None:
    task_id, auth = await published_task(client, migrated_database_url, tmp_path)
    endpoint = f"/api/v1/design-tasks/{task_id}/archive"
    assert (await client.get(endpoint)).status_code == 404
    assert (await client.get(endpoint, headers={"Authorization": "Task wrong-token"})).status_code == 404
    listed = (await client.get(f"/api/v1/design-tasks/{task_id}/artifacts", headers=auth)).json()["items"]
    for _ in range(2):
        response = await client.get(endpoint, headers=auth)
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/zip"
        assert response.headers["cache-control"] == "no-store"
        assert f"{task_id}-results.zip" in response.headers["content-disposition"]
        with ZipFile(BytesIO(response.content)) as archive:
            assert archive.testzip() is None
            assert set(archive.namelist()) == {"README.md", *(item["filename"] for item in listed)}
            assert archive.namelist()[0] == "README.md"
            readme = archive.read("README.md").decode("utf-8")
            assert task_id in readme
            assert "Results guide" in readme
            assert "ContextTSS-CRISPR" in readme
            assert "结果说明" in readme
            assert "{{" not in readme
            assert auth["Authorization"].removeprefix("Task ") not in readme
            assert "private-runner.log" not in readme
            inventory = readme.split("## 2.", 1)[1].split("## 3.", 1)[0]
            assert "selected_library.csv" in inventory
            assert "crispritz.log" not in inventory
            for item in listed:
                individual = await client.get(
                    f"/api/v1/design-tasks/{task_id}/artifacts/{item['id']}", headers=auth,
                )
                assert archive.read(item["filename"]) == individual.content
        assert not list((tmp_path / "tasks" / task_id).glob(".download-*"))


@pytest.mark.asyncio
@pytest.mark.parametrize("damage", ["missing", "modified"])
async def test_archive_refuses_partial_results_and_cleans_up(
    client: AsyncClient, migrated_database_url: str, tmp_path: Path, damage: str,
) -> None:
    task_id, auth = await published_task(client, migrated_database_url, tmp_path)
    path = tmp_path / "tasks" / task_id / "artifacts" / "selected_library.csv"
    if damage == "missing":
        path.unlink()
    else:
        path.write_bytes(b"x" * path.stat().st_size)
    response = await client.get(f"/api/v1/design-tasks/{task_id}/archive", headers=auth)
    assert response.status_code == 503
    assert response.json()["code"] == "ARTIFACT_UNAVAILABLE"
    assert not list((tmp_path / "tasks" / task_id).glob(".download-*"))


@pytest.mark.parametrize("name", ["../secret", "/secret", "..\\secret", "C:secret", "a\x00b", "README.md", "readme.MD"])
def test_archive_rejects_unsafe_member_names(tmp_path: Path, name: str) -> None:
    with pytest.raises(ArtifactError, match="filename"):
        write_artifact_archive(
            tmp_path, DesignTaskRecord(public_id="tsk_0123456789abcdef"),
            (TaskArtifactRecord(filename=name),), tmp_path / "test.zip",
        )


def test_archive_rejects_case_insensitive_duplicate_names(tmp_path: Path) -> None:
    with pytest.raises(ArtifactError, match="filename"):
        write_artifact_archive(
            tmp_path, DesignTaskRecord(public_id="tsk_0123456789abcdef"),
            (TaskArtifactRecord(filename="result.json"), TaskArtifactRecord(filename="RESULT.JSON")),
            tmp_path / "test.zip",
        )


def test_readme_documents_csv_fields_and_actual_artifacts() -> None:
    artifacts = [(key, f"{key}.test") for key in ARTIFACT_DESCRIPTIONS]
    artifacts.append(("future_output", "additional.tsv"))
    readme = render_archive_readme("tsk_0123456789abcdef", artifacts)
    for field in set(SUMMARY_FIELDS + DETAIL_FIELDS):
        assert f"`{field}`" in readme, f"Export field needs documentation: {field}"
    inventory = readme.split("## 2.", 1)[1].split("## 3.", 1)[0]
    for _, filename in artifacts:
        assert f"`{filename}`" in inventory
    assert "Additional published artifact" in inventory
    assert "excludes backups" in inventory
    assert "not the application database" in inventory
    assert "not guarantee all raw hits" in readme
    assert "Stage A pool records" in inventory
    assert "QC-failed candidates" in inventory
    assert "selected/backup details" not in inventory
    assert "更新说明文档不会重新计算旧任务" in readme


def test_readme_groups_only_published_files_with_separate_language_paragraphs() -> None:
    readme = render_archive_readme("tsk_0123456789abcdef", [
        ("result_index", "result-index.sqlite3"),
        ("guide_details", "guide_details.csv"),
        ("future_output", "extra.tsv"),
    ])
    inventory = readme.split("## 2.", 1)[1].split("## 3.", 1)[0]
    assert inventory.index("Primary results") < inventory.index("Candidate and selection audit")
    assert inventory.index("Candidate and selection audit") < inventory.index("Additional files")
    assert "Settings and provenance" not in inventory
    assert "gene_summary.csv" not in inventory
    assert "- `guide_details.csv`\n\n  入选序列明细。" in inventory
    assert "\n\n  Selected-guide details" in inventory
    for filename in ("result-index.sqlite3", "guide_details.csv", "extra.tsv"):
        assert inventory.count(f"`{filename}`") == 1


@pytest.mark.asyncio
async def test_archive_is_removed_when_sending_fails(tmp_path: Path) -> None:
    temporary = TemporaryDirectory(dir=tmp_path)
    path = Path(temporary.name) / "results.zip"
    path.write_bytes(b"archive")
    response = TemporaryArchiveResponse(path, temporary, filename="results.zip")

    async def receive() -> dict:
        return {"type": "http.request"}

    async def send(message: dict) -> None:
        raise RuntimeError("client disconnected")

    with pytest.raises(RuntimeError, match="disconnected"):
        await response({"type": "http", "method": "GET", "headers": []}, receive, send)
    assert not Path(temporary.name).exists()
