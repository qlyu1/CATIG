"""The small, explicit registry for design modes and scientific components.

Design modes are the product-level concept (what experiment is being designed).
The registry keeps their compatible scientific components together without
turning the application into a dynamic plugin system.  A task stores the
resolved profile and component identifiers, so adding a mode or a second
implementation can happen without changing task orchestration.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

from app.design.models import CrisprMode, Nuclease, Species
from app.design.profile import (
    ACTIVITY_MODEL_CRISPRA,
    ACTIVITY_MODEL_CRISPRI,
    ACTIVITY_MODEL_KO,
    CANDIDATE_GENERATOR_ID,
    NUCLEASE_PROFILE_ID,
    OFF_TARGET_ENGINE_ID,
    SELECTION_POLICY_ID,
    SPECIFICITY_MODEL_ID,
    FrozenAlgorithmProfile,
)

if TYPE_CHECKING:
    from app.design.components import ResolvedDesignComponents

StrategyKind = Literal["regulatory", "knockout"]
TargetEvidenceKind = Literal["tss", "cds"]


@dataclass(frozen=True)
class DesignModeDefinition:
    """Approved capabilities and component composition for one design mode."""

    id: CrisprMode
    label: str
    description: str
    strategy_kind: StrategyKind
    target_evidence_kind: TargetEvidenceKind
    requires_expression_context: bool
    supported_species: tuple[Species, ...]
    supported_nucleases: tuple[Nuclease, ...]
    parameter_keys: tuple[str, ...]
    components: tuple[tuple[str, str], ...]

    @property
    def component_map(self) -> dict[str, str]:
        """Return a serializable copy suitable for API responses and manifests."""

        return dict(self.components)

    def supports(self, *, species: Species, nuclease: Nuclease) -> bool:
        return species in self.supported_species and nuclease in self.supported_nucleases


class DesignModeRegistry:
    """Immutable lookup for the modes shipped by this application."""

    def __init__(self, definitions: Iterable[DesignModeDefinition]) -> None:
        ordered = tuple(definitions)
        by_id = {definition.id: definition for definition in ordered}
        if len(by_id) != len(ordered):
            raise ValueError("design mode identifiers must be unique")
        self._definitions = ordered
        self._by_id = by_id

    def all(self) -> tuple[DesignModeDefinition, ...]:
        return self._definitions

    def get(self, mode: CrisprMode | str) -> DesignModeDefinition:
        try:
            normalized = mode if isinstance(mode, CrisprMode) else CrisprMode(mode)
        except ValueError as error:
            raise ValueError(f"unsupported design mode: {mode}") from error
        try:
            return self._by_id[normalized]
        except KeyError as error:
            raise ValueError(f"unsupported design mode: {normalized.value}") from error

    def supports(self, *, mode: CrisprMode | str, species: Species, nuclease: Nuclease) -> bool:
        return self.get(mode).supports(species=species, nuclease=nuclease)

    def resolve_components(
        self,
        mode: CrisprMode | str,
        *,
        nuclease: Nuclease,
        profile: FrozenAlgorithmProfile | None = None,
    ) -> ResolvedDesignComponents:
        """Resolve the approved scientific components for one mode.

        The import is deliberately local: the registry is the source of mode
        metadata, while the component module contains executable adapters.
        Keeping the edge lazy avoids a module cycle and leaves the registry
        usable by lightweight API capability code.
        """

        from app.design.components import resolve_components, validate_component_set

        definition = self.get(mode)
        if profile is not None:
            definition = replace(definition, components=tuple(profile.component_map_for(definition.id.value).items()))
        components = resolve_components(definition, nuclease=nuclease)
        validate_component_set(definition, components)
        return components


MODE_REGISTRY = DesignModeRegistry(
    (
        DesignModeDefinition(
            id=CrisprMode.CRISPRI,
            label="CRISPRi",
            description="Transcriptional repression around a context-relevant transcription start site.",
            strategy_kind="regulatory",
            target_evidence_kind="tss",
            requires_expression_context=True,
            supported_species=(Species.HUMAN, Species.MOUSE),
            supported_nucleases=(Nuclease.SPCAS9,),
            parameter_keys=(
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
            ),
            components=(
                ("nuclease_profile", NUCLEASE_PROFILE_ID),
                ("candidate_generator", CANDIDATE_GENERATOR_ID),
                ("activity_model", ACTIVITY_MODEL_CRISPRI),
                ("off_target_engine", OFF_TARGET_ENGINE_ID),
                ("specificity_model", SPECIFICITY_MODEL_ID),
                ("selection_policy", SELECTION_POLICY_ID),
            ),
        ),
        DesignModeDefinition(
            id=CrisprMode.CRISPRA,
            label="CRISPRa",
            description="Transcriptional activation around a context-relevant transcription start site.",
            strategy_kind="regulatory",
            target_evidence_kind="tss",
            requires_expression_context=True,
            supported_species=(Species.HUMAN, Species.MOUSE),
            supported_nucleases=(Nuclease.SPCAS9,),
            parameter_keys=(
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
            ),
            components=(
                ("nuclease_profile", NUCLEASE_PROFILE_ID),
                ("candidate_generator", CANDIDATE_GENERATOR_ID),
                ("activity_model", ACTIVITY_MODEL_CRISPRA),
                ("off_target_engine", OFF_TARGET_ENGINE_ID),
                ("specificity_model", SPECIFICITY_MODEL_ID),
                ("selection_policy", SELECTION_POLICY_ID),
            ),
        ),
        DesignModeDefinition(
            id=CrisprMode.CRISPR_KO,
            label="CRISPR-KO",
            description="Coding-sequence disruption with transcript coverage and exon-risk evidence.",
            strategy_kind="knockout",
            target_evidence_kind="cds",
            requires_expression_context=False,
            supported_species=(Species.HUMAN, Species.MOUSE),
            supported_nucleases=(Nuclease.SPCAS9,),
            parameter_keys=("transcript_policy", "target_region", "avoid_last_exon"),
            components=(
                ("nuclease_profile", NUCLEASE_PROFILE_ID),
                ("candidate_generator", CANDIDATE_GENERATOR_ID),
                ("activity_model", ACTIVITY_MODEL_KO),
                ("off_target_engine", OFF_TARGET_ENGINE_ID),
                ("specificity_model", SPECIFICITY_MODEL_ID),
                ("selection_policy", SELECTION_POLICY_ID),
            ),
        ),
    )
)


def available_design_modes() -> tuple[CrisprMode, ...]:
    return tuple(definition.id for definition in MODE_REGISTRY.all())
