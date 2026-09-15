from __future__ import annotations

from enum import StrEnum


class TaskStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    CANCELLING = "cancelling"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"


class TaskStage(StrEnum):
    VALIDATION = "validation"
    RESOURCE_RESOLUTION = "resource_resolution"
    TARGET_REGION = "target_region"
    CANDIDATE_GENERATION = "candidate_generation"
    FILTERING_SCORING = "filtering_scoring"
    OFF_TARGET = "off_target"
    FINAL_SELECTION = "final_selection"
    ARTIFACTS = "artifacts"


TERMINAL_TASK_STATUSES = frozenset({TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED})

ALLOWED_TASK_TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.QUEUED: frozenset({TaskStatus.RUNNING, TaskStatus.CANCELLED}),
    TaskStatus.RUNNING: frozenset(
        {TaskStatus.CANCELLING, TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.INTERRUPTED}
    ),
    TaskStatus.CANCELLING: frozenset({TaskStatus.CANCELLED, TaskStatus.FAILED, TaskStatus.INTERRUPTED}),
    TaskStatus.INTERRUPTED: frozenset({TaskStatus.QUEUED, TaskStatus.FAILED}),
    TaskStatus.COMPLETED: frozenset(),
    # A failed run keeps its immutable specification and capability token and
    # may be explicitly re-queued after the user confirms a retry.
    TaskStatus.FAILED: frozenset({TaskStatus.QUEUED}),
    TaskStatus.CANCELLED: frozenset(),
}


def ensure_task_transition(current: TaskStatus, target: TaskStatus) -> None:
    if target not in ALLOWED_TASK_TRANSITIONS[current]:
        raise ValueError(f"invalid task transition: {current.value} -> {target.value}")
