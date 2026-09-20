"""Execution strategies for the registered design modes.

The shared pipeline owns ordering, progress, off-target assessment and
artifact publication.  A mode strategy owns only its target evidence and
candidate construction.  This keeps CRISPRi/a and CRISPR-KO distinct while
making a future mode an additive change.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from app.design.bed import validate_bed_coordinates
from app.design.candidates import (
    GuideCandidateSet,
    merge_regulatory_candidate_sets,
)
from app.design.components import ResolvedDesignComponents
from app.design.fantom import FantomCatalog
from app.design.gene_catalog import GeneCatalog, KnockoutTargetSelection
from app.design.genome import IndexedFasta
from app.design.models import (
    CrisprMode,
    DesignSpecification,
    KnockoutStrategy,
    RegulatoryStrategy,
    ResolvedTarget,
)
from app.design.profile import algorithm_profile_for
from app.design.registry import MODE_REGISTRY, DesignModeDefinition
from app.design.transcript_catalog import TranscriptCatalog
from app.design.tss import TssResolution, resolve_tss


@dataclass(frozen=True)
class ModeTargetResult:
    selection: TssResolution | KnockoutTargetSelection
    candidate_set: GuideCandidateSet | None


@dataclass(frozen=True)
class ModeBuildContext:
    specification: DesignSpecification
    genome: IndexedFasta
    fantom: FantomCatalog | None
    gene_catalog: GeneCatalog | None
    components: ResolvedDesignComponents | None = None
    transcripts: TranscriptCatalog | None = None
    on_evidence_resolved: Callable[[], None] | None = None

    def resolved_components(self) -> ResolvedDesignComponents:
        """Return the run's component set, resolving it for direct callers too."""

        if self.components is not None:
            return self.components
        return MODE_REGISTRY.resolve_components(
            self.specification.experiment.mode,
            nuclease=self.specification.experiment.nuclease,
            profile=algorithm_profile_for(
                self.specification.experiment.algorithm_profile.id,
                self.specification.experiment.algorithm_profile.version,
            ),
        )


class DesignModeStrategy(Protocol):
    definition: DesignModeDefinition

    def build_target(self, target: ResolvedTarget, context: ModeBuildContext) -> ModeTargetResult:
        """Build target evidence and candidates for one resolved gene."""


class RegulatoryModeStrategy:
    definition: DesignModeDefinition

    def __init__(self, mode: CrisprMode) -> None:
        self.definition = MODE_REGISTRY.get(mode)

    def build_target(self, target: ResolvedTarget, context: ModeBuildContext) -> ModeTargetResult:
        strategy = context.specification.strategy
        if not isinstance(strategy, RegulatoryStrategy):
            raise TypeError(f"{self.definition.id.value} requires a regulatory strategy")
        if context.fantom is None:
            raise RuntimeError("regulatory catalog was not initialized")
        components = context.resolved_components()

        if strategy.custom_tss_bed:
            validate_bed_coordinates(
                strategy.custom_tss_bed, {name: record.length for name, record in context.genome.records.items()}
            )
        selection = resolve_tss(
            target,
            context.specification.organism,
            strategy,
            context.fantom,
            context.transcripts,
        )
        if context.on_evidence_resolved:
            context.on_evidence_resolved()
        candidate_sets = tuple(
            components.candidate_generator.regulatory(
                context.genome,
                assembly=context.specification.organism.assembly.value,
                mode=self.definition.id,
                target=target,
                tss_peak=peak,
                guides_per_gene=context.specification.experiment.guides_per_gene,
                nuclease_profile=components.nuclease_profile,
                activity_model=components.activity_model,
            )
            for peak in selection.selected_sites
        )
        candidate_set = (
            merge_regulatory_candidate_sets(
                candidate_sets,
                guides_per_gene=context.specification.experiment.guides_per_gene,
                mode=self.definition.id,
            )
            if candidate_sets
            else None
        )
        return ModeTargetResult(selection=selection, candidate_set=candidate_set)


class KnockoutModeStrategy:
    definition = MODE_REGISTRY.get(CrisprMode.CRISPR_KO)

    def build_target(self, target: ResolvedTarget, context: ModeBuildContext) -> ModeTargetResult:
        strategy = context.specification.strategy
        if not isinstance(strategy, KnockoutStrategy):
            raise TypeError("CRISPR-KO requires a knockout strategy")
        if context.gene_catalog is None:
            raise RuntimeError("gene catalog was not initialized")
        components = context.resolved_components()

        selection = context.gene_catalog.select_knockout_transcripts(
            target,
            species=context.specification.organism.species,
            policy=strategy.transcript_policy,
        )
        if context.on_evidence_resolved:
            context.on_evidence_resolved()
        candidate_set = (
            components.candidate_generator.knockout(
                context.genome,
                assembly=context.specification.organism.assembly.value,
                target=target,
                selection=selection,
                guides_per_gene=context.specification.experiment.guides_per_gene,
                avoid_last_exon=strategy.avoid_last_exon,
                nuclease_profile=components.nuclease_profile,
                activity_model=components.activity_model,
            )
            if selection.selected_transcripts
            else None
        )
        return ModeTargetResult(selection=selection, candidate_set=candidate_set)


MODE_STRATEGIES: dict[CrisprMode, DesignModeStrategy] = {
    CrisprMode.CRISPRI: RegulatoryModeStrategy(CrisprMode.CRISPRI),
    CrisprMode.CRISPRA: RegulatoryModeStrategy(CrisprMode.CRISPRA),
    CrisprMode.CRISPR_KO: KnockoutModeStrategy(),
}


def strategy_for(mode: CrisprMode | str) -> DesignModeStrategy:
    normalized = mode if isinstance(mode, CrisprMode) else CrisprMode(mode)
    try:
        return MODE_STRATEGIES[normalized]
    except KeyError as error:
        raise ValueError(f"no execution strategy is registered for mode: {normalized.value}") from error
