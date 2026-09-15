"""Versioned activity models used by design-mode candidate generation.

The first release intentionally uses transparent proxy scores rather than a
black-box predictor.  Keeping the model behind this small interface means a
validated predictor can be added later without changing target selection or
task orchestration.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.design.profile import (
    ACTIVITY_MODEL_CRISPRA,
    ACTIVITY_MODEL_CRISPRI,
    ACTIVITY_MODEL_KO,
)


class ActivityModel(Protocol):
    """Contract for a mode-compatible local activity model."""

    @property
    def id(self) -> str: ...

    def regulatory_score(
        self,
        *,
        position_score: float,
        sequence_score: float,
        evidence_score: float,
    ) -> float:
        """Return a normalized score for a TSS-targeting candidate."""

    def knockout_score(
        self,
        *,
        sequence_score: float,
        coverage_fraction: float,
        position_score: float,
    ) -> float:
        """Return a normalized score for a CDS-targeting candidate."""


@dataclass(frozen=True)
class TransparentActivityModel:
    """A deterministic weighted model with explicit, reviewable weights."""

    id: str
    regulatory_weights: tuple[float, float, float] = (0.50, 0.35, 0.15)
    knockout_weights: tuple[float, float, float] = (0.45, 0.35, 0.20)

    def regulatory_score(
        self,
        *,
        position_score: float,
        sequence_score: float,
        evidence_score: float,
    ) -> float:
        position_weight, sequence_weight, evidence_weight = self.regulatory_weights
        return _bounded(
            position_weight * position_score + sequence_weight * sequence_score + evidence_weight * evidence_score
        )

    def knockout_score(
        self,
        *,
        sequence_score: float,
        coverage_fraction: float,
        position_score: float,
    ) -> float:
        sequence_weight, coverage_weight, position_weight = self.knockout_weights
        return _bounded(
            sequence_weight * sequence_score + coverage_weight * coverage_fraction + position_weight * position_score
        )


ACTIVITY_MODELS: dict[str, TransparentActivityModel] = {
    ACTIVITY_MODEL_CRISPRI: TransparentActivityModel(ACTIVITY_MODEL_CRISPRI),
    ACTIVITY_MODEL_CRISPRA: TransparentActivityModel(ACTIVITY_MODEL_CRISPRA),
    ACTIVITY_MODEL_KO: TransparentActivityModel(ACTIVITY_MODEL_KO),
}


def activity_model_for(model_id: str) -> ActivityModel:
    """Resolve an approved activity model by its provenance identifier."""

    try:
        return ACTIVITY_MODELS[model_id]
    except KeyError as error:
        raise ValueError(f"no activity model is registered for: {model_id}") from error


def _bounded(value: float) -> float:
    return max(0.0, min(1.0, value))
