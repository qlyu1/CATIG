from __future__ import annotations

import asyncio
import time
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db import Database, DesignTaskRecord, TaskEmailNotificationRecord
from app.notifications.security import decrypt_access_token, encrypt_access_token
from app.notifications.service import deliver_one_pending_notification
from app.settings import Settings
from tests.factories import prepare_specification


def test_notification_token_envelope_is_authenticated_and_round_trips() -> None:
    token = "tat_" + "a" * 43
    encrypted = encrypt_access_token(token, "test-secret")

    assert encrypted != token
    assert decrypt_access_token(encrypted, "test-secret") == token
    with pytest.raises(ValueError):
        decrypt_access_token(encrypted, "wrong-secret")


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario", ["pending", "expired", "active", "exhausted", "competing", "retry_in_flight"])
async def test_task_email_is_queued_and_delivered_after_terminal_state(
    client: AsyncClient,
    migrated_database_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
) -> None:
    specification = await prepare_specification(client)
    specification["notification_email"] = "researcher@example.org"
    created = await client.post(
        "/api/v1/design-tasks",
        headers={"Idempotency-Key": "notify_0123456789abcdef0123456789abcdef"},
        json=specification,
    )
    assert created.status_code == 202
    task_id = created.json()["task"]["id"]

    database = Database(migrated_database_url)
    try:
        async with database.sessions() as session:
            task = await session.scalar(select(DesignTaskRecord).where(DesignTaskRecord.public_id == task_id))
            assert task is not None
            task.status = "completed"
            notification = await session.scalar(
                select(TaskEmailNotificationRecord).where(TaskEmailNotificationRecord.task_id == task.id)
            )
            assert notification is not None
            assert notification.status == "pending"
            if scenario in {"expired", "active", "exhausted"}:
                notification.status = "sending"
                notification.attempt_count = 5 if scenario == "exhausted" else 1
                notification.updated_at_ms = time.time_ns() // 1_000_000 if scenario == "active" else 0
            await session.commit()

        delivered: list[tuple[str, str, str]] = []

        async def fake_send(
            _config: object, recipient: str, subject: str, body: str, *, html_body: str | None = None
        ) -> None:
            assert html_body is not None
            assert "查看结果" in html_body
            assert task_id in html_body
            delivered.append((recipient, subject, body))
            if scenario == "retry_in_flight":
                async with database.sessions() as session:
                    current = await session.scalar(select(TaskEmailNotificationRecord))
                    current.public_id = "ntf_new-execution"
                    current.status = "pending"
                    current.attempt_count = 0
                    await session.commit()

        monkeypatch.setattr("app.notifications.service.send_message", fake_send)
        settings = Settings(
            database_url=migrated_database_url,
            runtime_dir=tmp_path,
            reference_data_dir=tmp_path,
            task_token_secret="unit-test-secret-with-enough-entropy",
            email_enabled=True,
            smtp_host="smtp.example.org",
            smtp_username="notify@example.org",
            smtp_password="smtp-password",
            smtp_sender="notify@example.org",
            email_frontend_base_url="https://sgrna.example.org",
        )
        if scenario == "competing":
            results = await asyncio.gather(*(deliver_one_pending_notification(database, settings) for _ in range(3)))
            assert sum(result is not None for result in results) == 1
            result = next(result for result in results if result is not None)
            assert len(delivered) == 1
        else:
            result = await deliver_one_pending_notification(database, settings)
        if scenario in {"active", "exhausted"}:
            assert result is None and not delivered
            async with database.sessions() as session:
                current = await session.scalar(select(TaskEmailNotificationRecord))
                assert current.status == ("sending" if scenario == "active" else "failed")
            return
        assert result is not None
        assert result.status == ("superseded" if scenario == "retry_in_flight" else "sent")
        assert delivered and delivered[0][0] == "researcher@example.org"
        assert delivered[0][1].startswith("CATIG ")
        assert task_id in delivered[0][2]

        async with database.sessions() as session:
            notification = await session.scalar(
                select(TaskEmailNotificationRecord).where(TaskEmailNotificationRecord.task_id == task.id)
            )
            assert notification is not None
            assert notification.status == ("pending" if scenario == "retry_in_flight" else "sent")
    finally:
        await database.close()
