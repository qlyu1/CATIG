from __future__ import annotations

import pytest

from app.tasks.models import TaskStatus, ensure_task_transition


def test_task_state_machine_accepts_documented_transitions() -> None:
    ensure_task_transition(TaskStatus.QUEUED, TaskStatus.RUNNING)
    ensure_task_transition(TaskStatus.RUNNING, TaskStatus.CANCELLING)
    ensure_task_transition(TaskStatus.CANCELLING, TaskStatus.CANCELLED)
    ensure_task_transition(TaskStatus.INTERRUPTED, TaskStatus.QUEUED)


def test_task_state_machine_rejects_terminal_transition() -> None:
    with pytest.raises(ValueError, match="completed -> running"):
        ensure_task_transition(TaskStatus.COMPLETED, TaskStatus.RUNNING)
