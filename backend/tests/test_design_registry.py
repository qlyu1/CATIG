from __future__ import annotations

import pytest

from app.design.models import CrisprMode, Nuclease, Species
from app.design.profile import PROFILE
from app.design.registry import MODE_REGISTRY, available_design_modes
from app.design.strategies import KnockoutModeStrategy, RegulatoryModeStrategy, strategy_for


def test_registry_exposes_modes_in_product_order() -> None:
    assert available_design_modes() == (
        CrisprMode.CRISPRI,
        CrisprMode.CRISPRA,
        CrisprMode.CRISPR_KO,
    )
    assert [definition.id for definition in MODE_REGISTRY.all()] == list(available_design_modes())
    assert tuple(mode.value for mode in available_design_modes()) == PROFILE.supported_modes


@pytest.mark.parametrize(
    ("mode", "strategy_kind", "evidence_kind", "context_required"),
    [
        (CrisprMode.CRISPRI, "regulatory", "tss", True),
        (CrisprMode.CRISPRA, "regulatory", "tss", True),
        (CrisprMode.CRISPR_KO, "knockout", "cds", False),
    ],
)
def test_mode_definition_declares_its_scientific_boundary(
    mode: CrisprMode,
    strategy_kind: str,
    evidence_kind: str,
    context_required: bool,
) -> None:
    definition = MODE_REGISTRY.get(mode)

    assert definition.strategy_kind == strategy_kind
    assert definition.target_evidence_kind == evidence_kind
    assert definition.requires_expression_context is context_required
    assert definition.supports(species=Species.HUMAN, nuclease=Nuclease.SPCAS9)
    assert set(definition.component_map) == {
        "nuclease_profile",
        "candidate_generator",
        "activity_model",
        "off_target_engine",
        "specificity_model",
        "selection_policy",
    }


@pytest.mark.parametrize("mode", (CrisprMode.CRISPRI, CrisprMode.CRISPRA))
def test_regulatory_modes_publish_all_strategy_parameter_keys(mode: CrisprMode) -> None:
    definition = MODE_REGISTRY.get(mode)

    assert set(definition.parameter_keys) == {
        "context_id",
        "cell_type",
        "data_source",
        "matched_sample_ids",
        "tss_policy",
        "minimum_tpm",
        "minimum_detection_fraction",
        "minimum_cage_activity",
        "include_alternative_tss",
        "allow_tss_fallback",
        "custom_tss_bed",
    }


def test_registry_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError, match="unsupported design mode"):
        MODE_REGISTRY.get("base-editing")


def test_each_mode_resolves_to_a_strategy_without_transport_dependencies() -> None:
    assert isinstance(strategy_for(CrisprMode.CRISPRI), RegulatoryModeStrategy)
    assert isinstance(strategy_for(CrisprMode.CRISPRA), RegulatoryModeStrategy)
    assert isinstance(strategy_for(CrisprMode.CRISPR_KO), KnockoutModeStrategy)
