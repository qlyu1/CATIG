from __future__ import annotations

import json

import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.db import Database
from app.design.progress import ProgressDetails, ProgressReporter
from app.tasks.models import TaskStage
from app.worker.dispatcher import claim_next_task, fail_task, update_task_progress
from app.worker.protocol import ProgressEvent, RunnerProtocolError, parse_runner_event
from tests.test_worker_execution import create_queued_task


@pytest.mark.parametrize(
    "invalid",
    [
        {"genes_total": -1},
        {"genes_total": True},
        {"genes_total": 2, "genes_processed": 3},
        {"genes_total": 2, "round_sequences": -1},
        {"genes_total": 2, "unknown": 1},
    ],
)
def test_progress_rejects_invalid_counts(invalid: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ProgressDetails.model_validate(invalid)
    event = {"type": "progress", "stage": "off_target", "progress": 0.45, "details": invalid}
    with pytest.raises(RunnerProtocolError):
        parse_runner_event(json.dumps(event).encode())


def test_reporter_throttles_counts_but_flushes_transitions_and_final_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [0.0]
    monkeypatch.setattr("app.design.progress.monotonic", lambda: now[0])
    events: list[tuple[str, float, ProgressDetails]] = []
    reporter = ProgressReporter(lambda *event: events.append(event), genes_total=10000, skipped_genes=2)
    reporter.report("candidate_generation", 0.15, phase="candidates")
    for count in range(1, 10000):
        reporter.report("candidate_generation", 0.2, genes_processed=count)
    assert len(events) == 1
    assert events[0][2].genes_processed == 0
    now[0] = 1.1
    reporter.report("candidate_generation", 0.44)
    assert events[-1][2].genes_processed == 9999
    reporter.report("candidate_generation", 0.45, genes_processed=10000, force=True)
    reporter.report("off_target", 0.45, phase="searching", round_number=1, round_sequences=200)
    reporter.report("off_target", 0.45, phase="scoring")
    reporter.report("off_target", 0.45, phase="searching", round_number=2, round_sequences=30)
    assert len(events) == 6
    assert events[2][2].genes_processed == 10000
    assert events[-1][2].round_number == 2
    assert events[-1][2].skipped_genes == 2


def test_observed_gene_step_updates_are_immediate_without_emitting_every_gene(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [0.0]
    monkeypatch.setattr("app.design.progress.monotonic", lambda: now[0])
    events: list[ProgressDetails] = []
    reporter = ProgressReporter(
        lambda stage, value, details: events.append(details), genes_total=10000, skipped_genes=0
    )
    for index in range(10000):
        reporter.report(
            "candidate_generation", 0.2, phase="candidates", current_gene_id=f"G{index}", gene_step="evidence"
        )
        reporter.report("candidate_generation", 0.2, gene_step="candidates")
        reporter.report(
            "candidate_generation", 0.2, current_gene_id=None, gene_step="complete", genes_processed=index + 1
        )
    assert len(events) == 2
    assert [item.gene_step for item in events] == ["evidence", "candidates"]
    assert reporter.details.genes_processed == 10000
    now[0] = 1.1
    reporter.report("candidate_generation", 0.4, gene_step="complete", genes_processed=9999)
    reporter.report("candidate_generation", 0.4, current_gene_id="G9999", gene_step="evidence")
    reporter.report("candidate_generation", 0.4, gene_step="candidates")
    assert [item.gene_step for item in events[-3:]] == ["complete", "evidence", "candidates"]


@pytest.mark.asyncio
async def test_progress_round_updates_reach_snapshot_and_retry_clears_them(
    client: AsyncClient,
    migrated_database_url: str,
) -> None:
    accepted = await create_queued_task(client, key="progress_0123456789abcdef0123456789abcdef")
    task_payload = accepted["task"]
    assert isinstance(task_payload, dict)
    task_id = task_payload["id"]
    headers = {"Authorization": f"Task {accepted['task_access_token']}"}
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            claimed = await claim_next_task(session, worker_id="progress-worker", lease_seconds=30)
            assert claimed is not None
            for round_number in (1, 2):
                details = ProgressDetails(
                    genes_total=1,
                    phase="searching",
                    round_number=round_number,
                    round_sequences=20,
                    assessed_sequences=(round_number - 1) * 20,
                )
                event = parse_runner_event(
                    json.dumps(
                        {"type": "progress", "stage": "off_target", "progress": 0.45, "details": details.model_dump()}
                    ).encode()
                )
                assert isinstance(event, ProgressEvent)
                assert await update_task_progress(
                    session,
                    task_id=claimed.id,
                    worker_id="progress-worker",
                    stage=event.stage,
                    progress=event.progress,
                    details=event.details,
                    lease_seconds=30,
                )
                response = await client.get(f"/api/v1/design-tasks/{task_id}", headers=headers)
                assert response.status_code == 200
                assert response.json()["progress_details"]["round_number"] == round_number
                assert response.json()["progress"] == 0.45
            assert not await update_task_progress(
                session,
                task_id=claimed.id,
                worker_id="other-worker",
                stage=TaskStage.OFF_TARGET,
                progress=0.45,
                details=details,
                lease_seconds=30,
            )
            await fail_task(
                session,
                task_id=claimed.id,
                worker_id="progress-worker",
                error_code="TEST_FAILURE",
                error_message="test failure",
                diagnostic_id="diag_progress_test",
            )
        failed = await client.get(f"/api/v1/design-tasks/{task_id}", headers=headers)
        assert failed.json()["progress_details"]["round_number"] == 2
        retried = await client.post(f"/api/v1/design-tasks/{task_id}/retry", headers=headers)
        assert retried.status_code == 202
        assert retried.json()["progress_details"] is None
        assert retried.json()["progress"] == 0
    finally:
        await database.close()
