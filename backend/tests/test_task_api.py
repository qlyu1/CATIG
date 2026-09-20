from __future__ import annotations

import asyncio
from copy import deepcopy

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db import Database, DesignTaskRecord, TaskEmailNotificationRecord
from app.design.models import DesignSpecification
from app.worker.dispatcher import claim_next_task, fail_task
from tests.factories import prepare_specification, valid_payload

IDEMPOTENCY_KEY = "submission_0123456789abcdef0123456789abcdef"


@pytest.mark.asyncio
@pytest.mark.parametrize('mode', ['CRISPRi', 'CRISPRa'])
async def test_mixed_low_activity_and_missing_annotation_have_distinct_submission_outcomes(
    client, reference_data_dir, mode,
):
    import sqlite3

    from app.resources import ReferenceRegistry
    from tests.test_tss import install_catalog

    database = ReferenceRegistry(reference_data_dir).file_for('annotation.gencode', 'query_database')
    install_catalog(database)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE transcript_tss SET gene_id='ENSG00000141510' WHERE species='human'")
    specification = valid_payload()
    specification['experiment']['mode'] = mode
    specification['strategy'].update(minimum_tpm=10000.0, allow_tss_fallback=True)
    specification['targets'].append({
        **specification['targets'][0], 'gene_id': 'ENSG00000141510', 'gene_symbol': 'TP53', 'input_value': 'TP53',
    })
    response = await client.post('/api/v1/preflights', json={
        key: specification[key] for key in ('organism', 'experiment', 'targets', 'strategy')
    })
    assert response.status_code == 201
    check = response.json()
    assert check['blocker_count'] == 0
    inactive, missing = check['targets']
    assert inactive['issue_code'] == 'NO_ACTIVE_TSS'
    assert inactive['fallback_reason'] is None and inactive['source'] is None
    assert missing['readiness'] == 'ready' and missing['source'] == 'mane_select'
    assert missing['fallback_reason'] == 'FANTOM_ANNOTATION_MISSING'
    assert check['skipped_targets'] == [{
        'gene_id': 'ENSG00000092054', 'gene_symbol': 'MYH7', 'issue_code': 'NO_ACTIVE_TSS',
    }]
    assert set(check['required_warning_codes']) == {'TARGETS_SKIPPED', 'GENERIC_TSS_FALLBACK'}
    specification.update(
        preflight=check['preflight'], skipped_targets=check['skipped_targets'],
        acknowledged_warnings=check['required_warning_codes'], targets=specification['targets'][1:],
    )
    accepted = await client.post(
        '/api/v1/design-tasks', json=specification, headers={'Idempotency-Key': IDEMPOTENCY_KEY},
    )
    assert accepted.status_code == 202


@pytest.mark.asyncio
@pytest.mark.parametrize('mode', ['CRISPRi', 'CRISPR-KO'])
async def test_preflight_skips_gene_failures_and_binds_the_execution_list(client, migrated_database_url, mode):
    specification = valid_payload()
    if mode == 'CRISPR-KO':
        specification['experiment']['mode'] = mode
        specification['strategy'] = {'kind': 'knockout', 'transcript_policy': 'all_coding_transcripts'}
    else:
        specification['strategy']['allow_tss_fallback'] = False
    specification['targets'].append({
        **specification['targets'][0], 'gene_id': 'ENSG00000999999', 'gene_symbol': 'NO_EVIDENCE',
        'input_value': 'NO_EVIDENCE',
    })
    original_targets = deepcopy(specification['targets'])
    response = await client.post('/api/v1/preflights', json={
        key: specification[key] for key in ('organism', 'experiment', 'targets', 'strategy')
    })
    assert response.status_code == 201
    check = response.json()
    assert check['blocker_count'] == 0
    assert len(check['targets']) == 2
    assert check['targets'][1]['readiness'] == 'blocked'
    assert check['skipped_targets'] == [{
        'gene_id': 'ENSG00000999999', 'gene_symbol': 'NO_EVIDENCE',
        'issue_code': 'NO_CODING_CDS' if mode == 'CRISPR-KO' else 'NO_FANTOM_PEAK',
    }]
    assert 'TARGETS_SKIPPED' in check['required_warning_codes']
    specification.update(preflight=check['preflight'], skipped_targets=check['skipped_targets'])
    specification['targets'] = original_targets[:1]
    headers = {'Idempotency-Key': IDEMPOTENCY_KEY}
    rejected = await client.post('/api/v1/design-tasks', json=specification, headers=headers)
    assert rejected.status_code == 409 and rejected.json()['code'] == 'WARNINGS_NOT_ACKNOWLEDGED'
    specification['acknowledged_warnings'] = check['required_warning_codes']
    for mutation in ('restore_targets', 'omit_skips', 'change_reason'):
        altered = deepcopy(specification)
        if mutation == 'restore_targets':
            altered['targets'] = original_targets
        elif mutation == 'omit_skips':
            altered['skipped_targets'] = []
        else:
            altered['skipped_targets'][0]['issue_code'] = 'NO_ACTIVE_TSS'
        rejected = await client.post('/api/v1/design-tasks', json=altered, headers=headers)
        assert rejected.status_code in (409, 422)
    accepted = await client.post('/api/v1/design-tasks', json=specification, headers=headers)
    assert accepted.status_code == 202
    repeated = await client.post('/api/v1/design-tasks', json=specification, headers=headers)
    assert repeated.status_code == 202 and repeated.json()['reused']
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            task = await session.scalar(select(DesignTaskRecord).where(
                DesignTaskRecord.public_id == accepted.json()['task']['id'],
            ))
            assert task.specification['targets'] == (
                DesignSpecification.model_validate(specification).model_dump(mode='json')['targets']
            )
            assert task.specification['skipped_targets'] == check['skipped_targets']
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_all_genes_skipped_cannot_create_an_empty_task(client):
    specification = valid_payload()
    specification['strategy']['allow_tss_fallback'] = False
    specification['targets'][0].update(gene_id='ENSG00000999999', gene_symbol='NO_EVIDENCE')
    response = await client.post('/api/v1/preflights', json={
        key: specification[key] for key in ('organism', 'experiment', 'targets', 'strategy')
    })
    check = response.json()
    assert check['blocker_count'] == 1 and len(check['skipped_targets']) == 1
    assert any(finding['code'] == 'NO_READY_TARGETS' for finding in check['findings'])
    specification.update(preflight=check['preflight'], acknowledged_warnings=check['required_warning_codes'])
    rejected = await client.post(
        '/api/v1/design-tasks', json=specification, headers={'Idempotency-Key': IDEMPOTENCY_KEY},
    )
    assert rejected.status_code == 409 and rejected.json()['code'] == 'PREFLIGHT_BLOCKED'


@pytest.mark.asyncio
async def test_missing_generic_resources_block_even_with_other_ready_genes(client):
    specification = valid_payload()
    specification['targets'].append({
        **specification['targets'][0], 'gene_id': 'ENSG00000999999', 'gene_symbol': 'NO_EVIDENCE',
    })
    response = await client.post('/api/v1/preflights', json={
        key: specification[key] for key in ('organism', 'experiment', 'targets', 'strategy')
    })
    check = response.json()
    assert check['blocker_count'] == 1 and not check['skipped_targets']
    assert check['targets'][0]['readiness'] == 'ready'
    assert check['targets'][1]['issue_code'] == 'TSS_FALLBACK_DATA_UNAVAILABLE'


@pytest.mark.asyncio
async def test_preflight_does_not_accept_client_fabricated_skips(client):
    specification = valid_payload()
    request = {key: specification[key] for key in ('organism', 'experiment', 'targets', 'strategy')}
    request['skipped_targets'] = [{
        'gene_id': 'ENSG00000999999', 'gene_symbol': 'NO_EVIDENCE', 'issue_code': 'NO_ACTIVE_TSS',
    }]
    assert (await client.post('/api/v1/preflights', json=request)).status_code == 422


@pytest.mark.asyncio
async def test_generic_tss_requires_warning_acknowledgement(client, reference_data_dir):
    import sqlite3

    from app.resources import ReferenceRegistry
    from tests.test_tss import install_catalog

    registry = ReferenceRegistry(reference_data_dir)
    install_catalog(registry.file_for("annotation.gencode", "query_database"))
    with sqlite3.connect(registry.file_for("expression.fantom5", "query_database")) as connection:
        connection.execute("DELETE FROM peaks")
    specification = await prepare_specification(client)
    assert "GENERIC_TSS_FALLBACK" in specification["acknowledged_warnings"]
    missing = deepcopy(specification)
    missing["acknowledged_warnings"].remove("GENERIC_TSS_FALLBACK")
    rejected = await client.post("/api/v1/design-tasks", json=missing, headers={"Idempotency-Key": IDEMPOTENCY_KEY})
    assert rejected.status_code == 409
    assert rejected.json()["code"] == "WARNINGS_NOT_ACKNOWLEDGED"
    accepted = await client.post(
        "/api/v1/design-tasks", json=specification, headers={"Idempotency-Key": IDEMPOTENCY_KEY}
    )
    assert accepted.status_code == 202


@pytest.mark.asyncio
async def test_idempotent_submission_retry_and_task_access(client: AsyncClient) -> None:
    specification = await prepare_specification(client)
    headers = {"Idempotency-Key": IDEMPOTENCY_KEY}

    created = await client.post("/api/v1/design-tasks", json=specification, headers=headers)
    repeated = await client.post("/api/v1/design-tasks", json=specification, headers=headers)

    assert created.status_code == 202
    assert repeated.status_code == 202
    created_payload = created.json()
    assert created_payload["reused"] is False
    assert repeated.json()["reused"] is True
    assert repeated.json()["task"]["id"] == created_payload["task"]["id"]
    assert repeated.json()["task_access_token"] == created_payload["task_access_token"]

    task_id = created_payload["task"]["id"]
    token = created_payload["task_access_token"]
    task = await client.get(f"/api/v1/design-tasks/{task_id}", headers={"Authorization": f"Task {token}"})
    assert task.status_code == 200
    assert task.json()["status"] == "queued"
    assert task.json()["project_name"] == "Cardiac CRISPRi"


@pytest.mark.asyncio
async def test_queued_task_can_be_cancelled_only_with_its_token(client: AsyncClient) -> None:
    specification = await prepare_specification(client)
    created = await client.post(
        "/api/v1/design-tasks",
        json=specification,
        headers={"Idempotency-Key": IDEMPOTENCY_KEY},
    )
    task_id = created.json()["task"]["id"]
    token = created.json()["task_access_token"]

    without_token = await client.post(f"/api/v1/design-tasks/{task_id}/cancel")
    cancelled = await client.post(
        f"/api/v1/design-tasks/{task_id}/cancel",
        headers={"Authorization": f"Task {token}"},
    )
    repeated = await client.post(
        f"/api/v1/design-tasks/{task_id}/cancel",
        headers={"Authorization": f"Task {token}"},
    )

    assert without_token.status_code == 404
    assert cancelled.status_code == 202
    assert cancelled.json()["status"] == "cancelled"
    assert repeated.status_code == 409
    assert repeated.json()["code"] == "TASK_NOT_CANCELLABLE"


@pytest.mark.asyncio
async def test_failed_task_can_be_requeued_with_the_same_capability(
    client: AsyncClient,
    migrated_database_url: str,
) -> None:
    specification = await prepare_specification(client)
    created = await client.post(
        "/api/v1/design-tasks",
        json=specification,
        headers={"Idempotency-Key": "retry_0123456789abcdef0123456789abcdef"},
    )
    task_id = created.json()["task"]["id"]
    token = created.json()["task_access_token"]
    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            task = await session.scalar(select(DesignTaskRecord).where(DesignTaskRecord.public_id == task_id))
            assert task is not None
            claimed = await claim_next_task(session, worker_id="retry-worker", lease_seconds=30, now_ms=10_000)
            assert claimed is not None
            await fail_task(
                session,
                task_id=task.id,
                worker_id="retry-worker",
                error_code="TEST_FAILURE",
                error_message="test failure",
                diagnostic_id="diag_test",
                now_ms=10_100,
            )
    finally:
        await database.close()

    retried = await client.post(
        f"/api/v1/design-tasks/{task_id}/retry",
        headers={"Authorization": f"Task {token}"},
    )

    assert retried.status_code == 202
    assert retried.json()["status"] == "queued"
    assert retried.json()["progress"] == 0

    repeated = await client.post(
        f"/api/v1/design-tasks/{task_id}/retry",
        headers={"Authorization": f"Task {token}"},
    )
    assert repeated.status_code == 409
    assert repeated.json()["code"] == "TASK_NOT_RETRYABLE"


@pytest.mark.asyncio
async def test_failed_task_exposes_safe_snapshot_and_diagnostic_fields(
    client: AsyncClient,
    migrated_database_url: str,
) -> None:
    specification = await prepare_specification(client)
    created = await client.post(
        "/api/v1/design-tasks",
        json=specification,
        headers={"Idempotency-Key": "diagnostic_0123456789abcdef0123456789"},
    )
    task_id = created.json()["task"]["id"]
    token = created.json()["task_access_token"]

    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            task = await session.scalar(select(DesignTaskRecord).where(DesignTaskRecord.public_id == task_id))
            assert task is not None
            claimed = await claim_next_task(session, worker_id="diagnostic-worker", lease_seconds=30, now_ms=10_000)
            assert claimed is not None
            await fail_task(
                session,
                task_id=task.id,
                worker_id="diagnostic-worker",
                error_code="DESIGN_PIPELINE_FAILED",
                error_message="The scientific design pipeline did not complete successfully",
                diagnostic_id="diag_test_public",
                now_ms=10_100,
            )
    finally:
        await database.close()

    headers = {"Authorization": f"Task {token}"}
    snapshot = await client.get(f"/api/v1/design-tasks/{task_id}", headers=headers)
    diagnostic = await client.get(f"/api/v1/design-tasks/{task_id}/diagnostic", headers=headers)

    assert snapshot.status_code == 200
    assert snapshot.json()["error_code"] == "DESIGN_PIPELINE_FAILED"
    assert snapshot.json()["error_message"] == "The scientific design pipeline did not complete successfully"
    assert snapshot.json()["diagnostic_id"] == "diag_test_public"
    assert diagnostic.status_code == 200
    assert diagnostic.json()["task_id"] == task_id
    assert diagnostic.json()["error_code"] == "DESIGN_PIPELINE_FAILED"
    assert diagnostic.json()["log"] is None

    unauthorized = await client.get(f"/api/v1/design-tasks/{task_id}/diagnostic")
    assert unauthorized.status_code == 404


@pytest.mark.asyncio
async def test_retry_rearms_a_previously_sent_email_notification(
    client: AsyncClient,
    migrated_database_url: str,
) -> None:
    specification = await prepare_specification(client)
    specification["notification_email"] = "researcher@example.org"
    created = await client.post(
        "/api/v1/design-tasks",
        json=specification,
        headers={"Idempotency-Key": "retry_mail_0123456789abcdef0123456789"},
    )
    assert created.status_code == 202
    task_id = created.json()["task"]["id"]
    token = created.json()["task_access_token"]

    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            task = await session.scalar(select(DesignTaskRecord).where(DesignTaskRecord.public_id == task_id))
            assert task is not None
            notification = await session.scalar(
                select(TaskEmailNotificationRecord).where(TaskEmailNotificationRecord.task_id == task.id)
            )
            assert notification is not None
            notification.status = "sent"
            notification.attempt_count = 2
            notification.sent_at_ms = 10_000
            await session.commit()

            claimed = await claim_next_task(session, worker_id="retry-mail-worker", lease_seconds=30, now_ms=10_000)
            assert claimed is not None
            await fail_task(
                session,
                task_id=task.id,
                worker_id="retry-mail-worker",
                error_code="TEST_FAILURE",
                error_message="test failure",
                diagnostic_id="diag_mail",
                now_ms=10_100,
            )
    finally:
        await database.close()

    retried = await client.post(
        f"/api/v1/design-tasks/{task_id}/retry",
        headers={"Authorization": f"Task {token}"},
    )
    assert retried.status_code == 202

    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            notification = await session.scalar(
                select(TaskEmailNotificationRecord).where(TaskEmailNotificationRecord.task_id == task.id)
            )
            assert notification is not None
            assert notification.status == "pending"
            assert notification.attempt_count == 0
            assert notification.sent_at_ms is None
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_idempotency_key_cannot_be_reused_for_another_specification(client: AsyncClient) -> None:
    specification = await prepare_specification(client)
    headers = {"Idempotency-Key": IDEMPOTENCY_KEY}
    created = await client.post("/api/v1/design-tasks", json=specification, headers=headers)
    assert created.status_code == 202

    changed = deepcopy(specification)
    changed["project"] = {"name": "Different project"}
    conflict = await client.post("/api/v1/design-tasks", json=changed, headers=headers)

    assert conflict.status_code == 409
    assert conflict.json()["code"] == "IDEMPOTENCY_KEY_REUSED"


@pytest.mark.asyncio
async def test_task_id_does_not_grant_access(client: AsyncClient) -> None:
    specification = await prepare_specification(client)
    created = await client.post(
        "/api/v1/design-tasks",
        json=specification,
        headers={"Idempotency-Key": IDEMPOTENCY_KEY},
    )
    task_id = created.json()["task"]["id"]

    without_token = await client.get(f"/api/v1/design-tasks/{task_id}")
    wrong_token = await client.get(
        f"/api/v1/design-tasks/{task_id}",
        headers={"Authorization": "Task tat_not-the-right-token"},
    )
    another_specification = await prepare_specification(client)
    another_task = await client.post(
        "/api/v1/design-tasks",
        json=another_specification,
        headers={"Idempotency-Key": "another_0123456789abcdef0123456789abcdef"},
    )
    cross_task_token = await client.get(
        f"/api/v1/design-tasks/{task_id}",
        headers={"Authorization": f"Task {another_task.json()['task_access_token']}"},
    )

    assert without_token.status_code == 404
    assert wrong_token.status_code == 404
    assert cross_task_token.status_code == 404
    assert without_token.json()["code"] == "TASK_NOT_FOUND"


@pytest.mark.asyncio
async def test_scientific_preflight_warnings_must_be_acknowledged(client: AsyncClient) -> None:
    specification = valid_payload()
    specification["experiment"] = {"mode": "CRISPR-KO", "guides_per_gene": 2}
    specification["strategy"] = {"kind": "knockout", "transcript_policy": "canonical_preferred"}
    check = await client.post(
        "/api/v1/preflights",
        json={key: specification[key] for key in ("organism", "experiment", "targets", "strategy")},
    )
    assert check.status_code == 201
    assert check.json()["required_warning_codes"] == ["CANONICAL_TRANSCRIPT_FALLBACK"]
    specification["preflight"] = check.json()["preflight"]
    specification["acknowledged_warnings"] = []

    response = await client.post(
        "/api/v1/design-tasks",
        json=specification,
        headers={"Idempotency-Key": IDEMPOTENCY_KEY},
    )

    assert response.status_code == 409
    assert response.json()["code"] == "WARNINGS_NOT_ACKNOWLEDGED"


@pytest.mark.asyncio
async def test_preflight_reports_real_tss_evidence(client: AsyncClient) -> None:
    specification = valid_payload()
    design_input = {key: specification[key] for key in ("organism", "experiment", "targets", "strategy")}

    response = await client.post("/api/v1/preflights", json=design_input)

    assert response.status_code == 201
    payload = response.json()
    assert payload["blocker_count"] == 0
    assert payload["targets"] == [
        {
            "gene_id": "ENSG00000092054",
            "gene_symbol": "MYH7",
            "readiness": "ready",
            "evidence_kind": "tss",
            "identity_conflicts": [],
            "source": "fantom5",
            "issue_code": None,
            "context_specific": True,
            "fallback_reason": None,
            "evidence_count": 1,
            "selected_count": 1,
        }
    ]
    assert payload["required_warning_codes"] == []
    assert {item["code"] for item in payload["findings"] if item["severity"] == "info"} >= {
        "CFD_ASSESSMENT_SCOPE",
        "CANDIDATE_OUTPUT_SCOPE",
        "ACTIVITY_MODEL_REQUIRES_VALIDATION",
        "OFF_TARGET_SCOPE_LIMITED",
    }
    specification["preflight"] = payload["preflight"]
    specification["acknowledged_warnings"] = []
    submitted = await client.post(
        "/api/v1/design-tasks",
        json=specification,
        headers={"Idempotency-Key": IDEMPOTENCY_KEY},
    )
    assert submitted.status_code == 202


@pytest.mark.asyncio
async def test_preflight_reports_selected_knockout_transcript_evidence(
    client: AsyncClient,
) -> None:
    specification = valid_payload()
    specification["experiment"] = {"mode": "CRISPR-KO", "guides_per_gene": 2}
    specification["strategy"] = {
        "kind": "knockout",
        "transcript_policy": "canonical_preferred",
        "target_region": "coding_sequence",
        "avoid_last_exon": True,
    }
    design_input = {key: specification[key] for key in ("organism", "experiment", "targets", "strategy")}

    response = await client.post("/api/v1/preflights", json=design_input)

    assert response.status_code == 201
    payload = response.json()
    assert payload["blocker_count"] == 0
    assert payload["targets"] == [
        {
            "gene_id": "ENSG00000092054",
            "gene_symbol": "MYH7",
            "readiness": "ready",
            "evidence_kind": "cds",
            "identity_conflicts": [],
            "source": None,
            "issue_code": None,
            "context_specific": None,
            "fallback_reason": None,
            "evidence_count": 2,
            "selected_count": 1,
        }
    ]
    assert "CANONICAL_TRANSCRIPT_FALLBACK" in payload["required_warning_codes"]


@pytest.mark.asyncio
async def test_task_submission_rejects_preflight_with_scientific_blocker(client: AsyncClient) -> None:
    specification = valid_payload()
    specification["targets"] = [
        {
            "input_value": "TP53",
            "gene_id": "ENSG00000141510",
            "gene_symbol": "TP53",
            "species": "human",
            "tax_id": 9606,
        }
    ]
    design_input = {key: specification[key] for key in ("organism", "experiment", "targets", "strategy")}
    preflight = await client.post("/api/v1/preflights", json=design_input)
    assert preflight.status_code == 201
    preflight_payload = preflight.json()
    assert preflight_payload["blocker_count"] == 1
    assert preflight_payload["findings"][0]["code"] == "TSS_FALLBACK_DATA_UNAVAILABLE"

    specification["preflight"] = preflight_payload["preflight"]
    specification["acknowledged_warnings"] = preflight_payload["required_warning_codes"]
    response = await client.post(
        "/api/v1/design-tasks",
        json=specification,
        headers={"Idempotency-Key": "blocked_0123456789abcdef0123456789abcdef"},
    )

    assert response.status_code == 409
    assert response.json()["code"] == "PREFLIGHT_BLOCKED"


@pytest.mark.asyncio
async def test_concurrent_retries_create_only_one_task(client: AsyncClient) -> None:
    specification = await prepare_specification(client)
    headers = {"Idempotency-Key": "concurrent_0123456789abcdef0123456789abcdef"}

    first, second = await asyncio.gather(
        client.post("/api/v1/design-tasks", json=specification, headers=headers),
        client.post("/api/v1/design-tasks", json=specification, headers=headers),
    )

    assert first.status_code == 202
    assert second.status_code == 202
    assert first.json()["task"]["id"] == second.json()["task"]["id"]
    assert {first.json()["reused"], second.json()["reused"]} == {False, True}
