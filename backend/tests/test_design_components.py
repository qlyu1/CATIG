from __future__ import annotations

from dataclasses import replace

import pytest

from app.design.activity import activity_model_for
from app.design.models import CrisprMode, Nuclease
from app.design.profile import PROFILE
from app.design.registry import MODE_REGISTRY


@pytest.mark.parametrize("mode", tuple(CrisprMode))
def test_resolved_components_match_mode_registry(mode: CrisprMode) -> None:
    definition = MODE_REGISTRY.get(mode)
    components = MODE_REGISTRY.resolve_components(mode, nuclease=Nuclease.SPCAS9)

    assert components.ids == definition.component_map
    assert components.nuclease_profile.nuclease is Nuclease.SPCAS9


def test_activity_models_are_versioned_and_deterministic() -> None:
    model = activity_model_for("crispri-tss-position-proxy-v1")

    first = model.regulatory_score(position_score=1.0, sequence_score=0.8, evidence_score=0.6)
    second = model.regulatory_score(position_score=1.0, sequence_score=0.8, evidence_score=0.6)

    assert model.id == "crispri-tss-position-proxy-v1"
    assert first == second == pytest.approx(0.87)


def test_unknown_component_id_fails_at_resolution() -> None:
    with pytest.raises(ValueError, match="no activity model"):
        activity_model_for("unapproved-model")


@pytest.mark.parametrize(
    "field",
    [
        "candidate_generator_id",
        "off_target_engine_id",
        "specificity_model_id",
        "selection_policy_id",
        "nuclease_profile_id",
    ],
)
def test_unknown_profile_component_is_rejected(field: str) -> None:
    profile = replace(PROFILE, **{field: "unknown-component"})
    with pytest.raises(ValueError):
        MODE_REGISTRY.resolve_components(CrisprMode.CRISPRI, nuclease=Nuclease.SPCAS9, profile=profile)


def test_frozen_profile_ignores_changed_mode_defaults(monkeypatch) -> None:
    definition = MODE_REGISTRY.get(CrisprMode.CRISPRI)
    changed = {**definition.component_map, "off_target_engine": "new-unregistered-engine"}
    monkeypatch.setitem(
        MODE_REGISTRY._by_id, CrisprMode.CRISPRI, replace(definition, components=tuple(changed.items()))
    )
    components = MODE_REGISTRY.resolve_components(CrisprMode.CRISPRI, nuclease=Nuclease.SPCAS9, profile=PROFILE)
    assert components.ids == PROFILE.component_map_for("CRISPRi")
    with pytest.raises(ValueError, match="new-unregistered-engine"):
        MODE_REGISTRY.resolve_components(CrisprMode.CRISPRI, nuclease=Nuclease.SPCAS9)
