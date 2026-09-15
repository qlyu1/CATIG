from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import ValidationError

from app.design.progress import ProgressDetails
from app.tasks.models import TaskStage


class RunnerProtocolError(ValueError):
    pass


@dataclass(frozen=True)
class ProgressEvent:
    type: Literal["progress"]
    stage: TaskStage
    progress: float
    details: ProgressDetails | None = None


@dataclass(frozen=True)
class CompleteEvent:
    type: Literal["complete"]


RunnerEvent = ProgressEvent | CompleteEvent


def parse_runner_event(line: bytes) -> RunnerEvent:
    try:
        payload: Any = json.loads(line)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RunnerProtocolError("runner emitted invalid JSON") from error

    if not isinstance(payload, dict):
        raise RunnerProtocolError("runner event must be an object")
    event_type = payload.get("type")
    if event_type == "complete":
        if set(payload) != {"type"}:
            raise RunnerProtocolError("complete event contains unexpected fields")
        return CompleteEvent(type="complete")
    if event_type != "progress":
        raise RunnerProtocolError("runner emitted an unknown event type")
    if set(payload) not in ({"type", "stage", "progress"}, {"type", "stage", "progress", "details"}):
        raise RunnerProtocolError("progress event contains unexpected fields")

    try:
        stage = TaskStage(payload["stage"])
        progress = float(payload["progress"])
    except (KeyError, TypeError, ValueError) as error:
        raise RunnerProtocolError("runner emitted invalid progress data") from error
    if isinstance(payload["progress"], bool) or not 0 <= progress <= 1:
        raise RunnerProtocolError("runner progress must be between zero and one")
    try:
        details = ProgressDetails.model_validate(payload["details"]) if "details" in payload else None
    except ValidationError as error:
        raise RunnerProtocolError("runner emitted invalid work counters") from error
    return ProgressEvent(type="progress", stage=stage, progress=progress, details=details)
