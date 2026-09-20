from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.db import Database, DesignTaskRecord, TaskArtifactRecord
from app.main import create_app
from app.settings import Settings
from app.tasks.models import TaskStatus
from app.worker.dispatcher import claim_next_task, interrupt_claimed_task, recover_expired_tasks
from app.worker.main import DesignWorker
from app.worker.protocol import CompleteEvent, ProgressEvent, RunnerProtocolError, parse_runner_event
from tests.factories import prepare_specification


async def create_queued_task(client: AsyncClient, *, key: str) -> dict[str, object]:
    specification = await prepare_specification(client)
    response = await client.post(
        "/api/v1/design-tasks",
        json=specification,
        headers={"Idempotency-Key": key},
    )
    if response.status_code != 202:
        raise RuntimeError("test task could not be created")
    return response.json()


@pytest.mark.asyncio
async def test_competing_workers_claim_a_task_only_once(
    client: AsyncClient,
    migrated_database_url: str,
) -> None:
    await create_queued_task(client, key="claim_0123456789abcdef0123456789abcdef")
    database = Database(migrated_database_url)

    async def claim(worker_id: str) -> DesignTaskRecord | None:
        async with database.sessions() as session:
            return await claim_next_task(
                session,
                worker_id=worker_id,
                lease_seconds=30,
                now_ms=10_000,
            )

    try:
        claims = await asyncio.gather(claim("worker-a"), claim("worker-b"))
        claimed = [task for task in claims if task is not None]
        async with database.sessions() as session:
            stored = (await session.scalars(select(DesignTaskRecord))).one()
    finally:
        await database.close()

    assert len(claimed) == 1
    assert stored.status == TaskStatus.RUNNING.value
    assert stored.lease_owner in {"worker-a", "worker-b"}
    assert stored.attempt == 1
    assert stored.lease_expires_at_ms == 40_000


@pytest.mark.asyncio
async def test_concurrency_limit_is_shared_across_worker_claims(
    client: AsyncClient, migrated_database_url: str
) -> None:
    for index in range(4):
        await create_queued_task(client, key=f"global_limit_0123456789abcdef0123456789_{index}")
    database = Database(migrated_database_url)

    async def claim(index: int) -> DesignTaskRecord | None:
        async with database.sessions() as session:
            return await claim_next_task(
                session, worker_id=f"process-{index}", lease_seconds=30, max_concurrent_tasks=2
            )

    try:
        claimed = [task for task in await asyncio.gather(*(claim(index) for index in range(6))) if task]
        assert len(claimed) == 2
        async with database.sessions() as session:
            # Cancelling tasks still consume resources until the process exits.
            stored = await session.get(DesignTaskRecord, claimed[0].id)
            stored.status = "cancelling"
            await session.commit()
        assert await claim(7) is None
        async with database.sessions() as session:
            stored = await session.get(DesignTaskRecord, claimed[0].id)
            stored.status = "cancelled"
            await session.commit()
        assert await claim(8) is not None
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_expired_worker_lease_becomes_interrupted(
    client: AsyncClient,
    migrated_database_url: str,
) -> None:
    await create_queued_task(client, key="lease_0123456789abcdef0123456789abcdef")
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            claimed = await claim_next_task(
                session,
                worker_id="worker-a",
                lease_seconds=5,
                now_ms=10_000,
            )
        assert claimed is not None

        async with database.sessions() as session:
            recovered = await recover_expired_tasks(session, now_ms=15_001)
        async with database.sessions() as session:
            stored = (await session.scalars(select(DesignTaskRecord))).one()
    finally:
        await database.close()

    assert recovered == (claimed.public_id,)
    assert stored.status == TaskStatus.INTERRUPTED.value
    assert stored.lease_owner is None
    assert stored.lease_expires_at_ms is None
    assert stored.error_code == "WORKER_LEASE_EXPIRED"


@pytest.mark.asyncio
async def test_shutdown_does_not_overwrite_another_owner_or_finished_task(client, migrated_database_url) -> None:
    await create_queued_task(client, key="shutdown_owner_0123456789abcdef0123456789")
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            claimed = await claim_next_task(session, worker_id="owner", lease_seconds=30)
            assert claimed is not None
            assert not await interrupt_claimed_task(session, task_id=claimed.id, worker_id="other")
            claimed.status = TaskStatus.COMPLETED.value
            await session.commit()
            assert not await interrupt_claimed_task(session, task_id=claimed.id, worker_id="owner")
            await session.refresh(claimed)
            assert claimed.status == TaskStatus.COMPLETED.value
    finally:
        await database.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("stop_during_spawn", [False, True])
async def test_worker_shutdown_terminates_runner_and_releases_task(
    client, migrated_database_url, reference_data_dir, tmp_path, monkeypatch, stop_during_spawn,
) -> None:
    await create_queued_task(client, key="shutdown_0123456789abcdef0123456789abcdef")
    monkeypatch.setattr("app.worker.executor.PIPELINE_RUNNER_MODULE", "tests.support_cancellable_runner")
    processes = []
    spawned = asyncio.Event()
    spawn = asyncio.create_subprocess_exec

    async def record_process(*args, **kwargs):
        process = await spawn(*args, **kwargs)
        processes.append(process)
        spawned.set()
        if stop_during_spawn:
            await asyncio.sleep(0.15)
        return process

    monkeypatch.setattr("asyncio.create_subprocess_exec", record_process)
    settings = Settings(
        runtime_dir=tmp_path, reference_data_dir=reference_data_dir,
        database_url=migrated_database_url, worker_heartbeat_seconds=0.25,
    )
    worker = DesignWorker(settings, worker_id="shutdown-test")
    running = asyncio.create_task(worker.run_once())
    try:
        if stop_during_spawn:
            await asyncio.wait_for(spawned.wait(), timeout=5)
        else:
            for _ in range(100):
                async with worker.database.sessions() as session:
                    stored = (await session.scalars(select(DesignTaskRecord))).one()
                    if stored.stage == "candidate_generation":
                        break
                await asyncio.sleep(0.05)
            else:
                raise AssertionError("runner did not start")
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(running, timeout=5)
        async with worker.database.sessions() as session:
            stored = (await session.scalars(select(DesignTaskRecord))).one()
            assert stored.status == TaskStatus.INTERRUPTED.value
            assert stored.error_code == "WORKER_STOPPED"
            assert stored.lease_owner is None
            assert stored.lease_expires_at_ms is None
            assert not (await session.scalars(select(TaskArtifactRecord))).all()
        assert processes and all(process.returncode is not None for process in processes)
        assert not tuple((tmp_path / "tasks" / stored.public_id).glob(".pipeline-*"))
    finally:
        if not running.done():
            running.cancel()
            await asyncio.gather(running, return_exceptions=True)
        await worker.close()


@pytest.mark.asyncio
async def test_design_worker_publishes_pipeline_artifacts_in_child_process(
    client: AsyncClient,
    migrated_database_url: str,
    reference_data_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    accepted = await create_queued_task(
        client,
        key="execute_0123456789abcdef0123456789abcdef",
    )
    task_payload = accepted["task"]
    assert isinstance(task_payload, dict)
    task_id = task_payload["id"]
    task_token = accepted["task_access_token"]
    assert isinstance(task_id, str)
    assert isinstance(task_token, str)
    monkeypatch.setattr(
        "app.worker.executor.PIPELINE_RUNNER_MODULE",
        "tests.support_pipeline_runner",
    )

    settings = Settings(
        reference_data_dir=reference_data_dir,
        runtime_dir=tmp_path,
        database_url=migrated_database_url,
        worker_lease_seconds=10,
        worker_heartbeat_seconds=1,
        worker_threads=2,
        worker_task_timeout_seconds=10,
    )
    worker = DesignWorker(settings, worker_id="worker-integration")
    try:
        processed_task_id = await worker.run_once()
    finally:
        await worker.close()

    response = await client.get(
        f"/api/v1/design-tasks/{task_id}",
        headers={"Authorization": f"Task {task_token}"},
    )
    assert processed_task_id == task_id
    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["stage"] == "artifacts"
    assert response.json()["progress"] == 1.0
    assert response.json()["progress_details"]["genes_processed"] == 1
    assert (tmp_path / "tasks" / task_id / "input" / "specification.json").is_file()
    assert not tuple((tmp_path / "tasks" / task_id).glob(".pipeline-*"))

    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            artifacts = tuple((await session.scalars(select(TaskArtifactRecord))).all())
    finally:
        await database.close()

    assert {artifact.artifact_key for artifact in artifacts} == {
        "result",
        "specification",
        "qc_report",
        "selected_library",
        "all_candidates",
        "reference_snapshot",
        "run_manifest",
    }
    assert all((tmp_path / "tasks" / task_id / artifact.relative_path).is_file() for artifact in artifacts)

    auth = {"Authorization": f"Task {task_token}"}
    result_response = await client.get(f"/api/v1/design-tasks/{task_id}/result", headers=auth)
    qc_response = await client.get(f"/api/v1/design-tasks/{task_id}/qc", headers=auth)
    artifact_response = await client.get(
        f"/api/v1/design-tasks/{task_id}/artifacts",
        headers=auth,
    )

    assert result_response.status_code == 200
    assert result_response.json()["task_id"] == task_id
    assert qc_response.status_code == 200
    assert qc_response.json()["checks"][0]["code"] == "SPECIFICATION_VALID"
    assert artifact_response.status_code == 200
    result_artifact = next(item for item in artifact_response.json()["items"] if item["key"] == "result")
    download_response = await client.get(
        f"/api/v1/design-tasks/{task_id}/artifacts/{result_artifact['id']}",
        headers=auth,
    )
    assert download_response.status_code == 200
    assert download_response.headers["content-disposition"].endswith('filename="result.json"')
    assert download_response.json()["task_id"] == task_id

    # Result projections use the same capability and build a reusable index for
    # existing published results, without modifying their registered bytes.
    prefix = f"/api/v1/design-tasks/{task_id}/result"
    overview = await client.get(prefix + "/overview", headers=auth)
    assert overview.status_code == 200 and overview.json()["checked_target_count"] == 1
    assert "genes" not in overview.json()
    page = await client.get(prefix + "/genes?q=myh7&page_size=1", headers=auth)
    assert page.status_code == 200 and page.json()["total"] == 1
    assert page.json()["items"][0]["status"] == "failed"
    assert page.json()["items"][0]["spacer_20nt"] is None
    gene_id = page.json()["items"][0]["gene_id"]
    detail = await client.get(prefix + f"/genes/{gene_id}", headers=auth)
    assert detail.status_code == 200 and detail.json()["gene_id"] == gene_id
    assert (await client.get(prefix + "/genes/missing", headers=auth)).status_code == 404
    assert (await client.get(prefix + "/genes?status=designed", headers=auth)).json()["total"] == 0
    assert (await client.get(prefix + "/genes?page_size=101", headers=auth)).status_code == 422
    for suffix in ("/overview", "/genes", f"/genes/{gene_id}", "/export?kind=genes"):
        assert (await client.get(prefix + suffix)).status_code == 404
    for kind in ("genes", "guides"):
        exported = await client.get(prefix + f"/export?kind={kind}", headers=auth)
        assert exported.status_code == 200
        assert exported.content.startswith(b"\xef\xbb\xbf")
        assert exported.headers["content-type"].startswith("text/csv")
        assert "library_id,input_id,gene_symbol,target_gene" in exported.text
    cache_files = tuple((tmp_path / "tasks" / task_id).glob(".result-index-*.sqlite3"))
    assert len(cache_files) == 1
    before = cache_files[0].stat().st_mtime_ns
    await client.get(prefix + "/genes?page=2", headers=auth)
    assert cache_files[0].stat().st_mtime_ns == before
    assert not tuple((tmp_path / "tasks" / task_id).glob(".export-*"))

    run_manifest_artifact = next(item for item in artifact_response.json()["items"] if item["key"] == "run_manifest")
    manifest_response = await client.get(
        f"/api/v1/design-tasks/{task_id}/artifacts/{run_manifest_artifact['id']}",
        headers=auth,
    )
    assert manifest_response.status_code == 200
    reference_snapshot = manifest_response.json()["reference_snapshot"]
    assert reference_snapshot["release_id"] == "contexttss-crispr-reference-2026.09"
    assert reference_snapshot["species"] == "human"
    assert reference_snapshot["assembly"] == "hg38"
    assert reference_snapshot["resources"][0]["resource_id"] == "annotation.gencode"

    unauthorized = await client.get(f"/api/v1/design-tasks/{task_id}/artifacts")
    assert unauthorized.status_code == 404

    # Restore into a second isolated runtime and verify the original capability
    # can still download the same registered result bytes through the real API.
    scripts = Path(__file__).resolve().parents[2] / "scripts/ops"
    with TemporaryDirectory(prefix="sgrna-backup-test-") as temporary:
        archive = Path(temporary) / "runtime.tar.gz"
        subprocess.run(
            [
                sys.executable,
                str(scripts / "backup_runtime.py"),
                "--runtime-dir",
                str(tmp_path),
                "--reference-data-dir",
                str(reference_data_dir),
                "--output",
                str(archive),
            ],
            check=True,
        )
        restored = Path(temporary) / "restored"
        subprocess.run(
            [sys.executable, str(scripts / "restore_runtime.py"), str(archive), "--runtime-dir", str(restored)],
            check=True,
        )
        restored_settings = settings.model_copy(
            update={
                "runtime_dir": restored,
                "database_url": f"sqlite+aiosqlite:///{restored / 'app.db'}",
            }
        )
        restored_app = create_app(restored_settings)
        async with restored_app.router.lifespan_context(restored_app), AsyncClient(
            transport=ASGITransport(app=restored_app), base_url="http://test"
        ) as restored_client:
            recovered = await restored_client.get(
                f"/api/v1/design-tasks/{task_id}/artifacts/{result_artifact['id']}",
                headers=auth,
            )
            assert recovered.status_code == 200
            assert recovered.content == download_response.content


@pytest.mark.asyncio
async def test_design_worker_persists_bounded_failure_diagnostic(
    client: AsyncClient,
    migrated_database_url: str,
    reference_data_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    accepted = await create_queued_task(
        client,
        key="diagnostic_worker_0123456789abcdef0123456789",
    )
    task_payload = accepted["task"]
    assert isinstance(task_payload, dict)
    task_id = task_payload["id"]
    task_token = accepted["task_access_token"]
    assert isinstance(task_id, str)
    assert isinstance(task_token, str)
    monkeypatch.setattr(
        "app.worker.executor.PIPELINE_RUNNER_MODULE",
        "tests.support_failing_runner",
    )

    settings = Settings(
        reference_data_dir=reference_data_dir,
        runtime_dir=tmp_path,
        database_url=migrated_database_url,
        worker_lease_seconds=10,
        worker_heartbeat_seconds=1,
        worker_threads=2,
        worker_task_timeout_seconds=10,
    )
    worker = DesignWorker(settings, worker_id="worker-diagnostic")
    try:
        processed_task_id = await worker.run_once()
    finally:
        await worker.close()

    assert processed_task_id == task_id
    headers = {"Authorization": f"Task {task_token}"}
    diagnostic = await client.get(f"/api/v1/design-tasks/{task_id}/diagnostic", headers=headers)
    assert diagnostic.status_code == 200
    payload = diagnostic.json()
    assert payload["status"] == "failed"
    assert payload["error_code"] == "DESIGN_PIPELINE_FAILED"
    assert "DESIGN_PIPELINE_FAILED" in payload["log"]
    assert "algorithm failed" not in payload["log"]
    assert "/srv/vivo-sgrna" not in payload["log"]
    assert payload["log_truncated"] is False


@pytest.mark.asyncio
async def test_running_task_cancellation_terminates_runner_and_publishes_no_artifacts(
    client: AsyncClient,
    migrated_database_url: str,
    reference_data_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    accepted = await create_queued_task(
        client,
        key="cancel_0123456789abcdef0123456789abcdef",
    )
    task_payload = accepted["task"]
    assert isinstance(task_payload, dict)
    task_id = task_payload["id"]
    task_token = accepted["task_access_token"]
    assert isinstance(task_id, str)
    assert isinstance(task_token, str)
    monkeypatch.setattr(
        "app.worker.executor.PIPELINE_RUNNER_MODULE",
        "tests.support_cancellable_runner",
    )

    settings = Settings(
        reference_data_dir=reference_data_dir,
        runtime_dir=tmp_path,
        database_url=migrated_database_url,
        worker_lease_seconds=10,
        worker_heartbeat_seconds=0.25,
        worker_task_timeout_seconds=30,
    )
    worker = DesignWorker(settings, worker_id="worker-cancellation")
    worker_task = asyncio.create_task(worker.run_once())
    authorization = {"Authorization": f"Task {task_token}"}
    try:
        for _ in range(60):
            snapshot = await client.get(f"/api/v1/design-tasks/{task_id}", headers=authorization)
            if snapshot.json()["stage"] == "candidate_generation":
                break
            await asyncio.sleep(0.05)
        else:
            raise AssertionError("runner did not reach its cancellable stage")

        cancellation = await client.post(
            f"/api/v1/design-tasks/{task_id}/cancel",
            headers=authorization,
        )
        processed_task_id = await asyncio.wait_for(worker_task, timeout=5)
    finally:
        if not worker_task.done():
            worker_task.cancel()
            await asyncio.gather(worker_task, return_exceptions=True)
        await worker.close()

    final_snapshot = await client.get(f"/api/v1/design-tasks/{task_id}", headers=authorization)
    assert cancellation.status_code == 202
    assert cancellation.json()["status"] == "cancelling"
    assert processed_task_id == task_id
    assert final_snapshot.json()["status"] == "cancelled"
    assert not (tmp_path / "tasks" / task_id / "artifacts").exists()
    assert not tuple((tmp_path / "tasks" / task_id).glob(".pipeline-*"))

    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            artifacts = tuple((await session.scalars(select(TaskArtifactRecord))).all())
    finally:
        await database.close()
    assert artifacts == ()


def test_runner_protocol_accepts_only_small_structured_events() -> None:
    progress = parse_runner_event(b'{"type":"progress","stage":"target_region","progress":0.25}')
    completed = parse_runner_event(b'{"type":"complete"}')

    assert progress == ProgressEvent(type="progress", stage=progress.stage, progress=0.25)
    assert completed == CompleteEvent(type="complete")
    with pytest.raises(RunnerProtocolError, match="between zero and one"):
        parse_runner_event(b'{"type":"progress","stage":"target_region","progress":2}')
    with pytest.raises(RunnerProtocolError, match="unexpected fields"):
        parse_runner_event(b'{"type":"complete","path":"/tmp/result"}')
