"""Stable scientific component ports and the shipped implementations.

This module is intentionally small and explicit.  It is not a runtime plugin
loader: the mode registry chooses approved component IDs, and this module
resolves those IDs to in-process implementations.  A future algorithm can be
added by implementing one of the protocols, adding tests, and registering a
new versioned ID.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TypeVar

from app.design.activity import ActivityModel, activity_model_for
from app.design.candidates import (
    GuideCandidate,
    GuideCandidateSet,
    KnockoutCandidateSet,
    RegulatoryCandidateSet,
    build_knockout_shortlist,
    build_regulatory_shortlist,
)
from app.design.gene_catalog import KnockoutTargetSelection
from app.design.genome import IndexedFasta
from app.design.models import CrisprMode, Nuclease, ResolvedTarget
from app.design.nuclease import NucleaseProfile, profile_for
from app.design.offtarget import (
    CrispritzResources,
    FinalSelection,
    GuideSpecificity,
    finalize_selection,
    run_crispritz,
    score_crispritz_targets,
)
from app.design.profile import CANDIDATE_GENERATOR_ID, OFF_TARGET_ENGINE_ID, SELECTION_POLICY_ID, SPECIFICITY_MODEL_ID
from app.design.registry import DesignModeDefinition
from app.design.selection import select_library
from app.design.tss import TssSite


class CandidateGenerator(Protocol):
    """Build candidates for the target evidence selected by a design mode."""

    @property
    def id(self) -> str: ...

    def regulatory(
        self,
        genome: IndexedFasta,
        *,
        assembly: str,
        mode: CrisprMode,
        target: ResolvedTarget,
        tss_peak: TssSite,
        guides_per_gene: int,
        nuclease_profile: NucleaseProfile,
        activity_model: ActivityModel,
    ) -> RegulatoryCandidateSet: ...

    def knockout(
        self,
        genome: IndexedFasta,
        *,
        assembly: str,
        target: ResolvedTarget,
        selection: KnockoutTargetSelection,
        guides_per_gene: int,
        avoid_last_exon: bool,
        nuclease_profile: NucleaseProfile,
        activity_model: ActivityModel,
    ) -> KnockoutCandidateSet: ...


class OffTargetEngine(Protocol):
    """Run the external off-target search and return its normalized output path."""

    @property
    def id(self) -> str: ...

    def search(
        self,
        candidates: tuple[GuideCandidate, ...],
        resources: CrispritzResources,
        work_directory: Path,
        *,
        mismatches: int,
        threads: int,
        timeout_seconds: int,
        runner: Callable[..., Path] | None = None,
        on_reference: Callable[[str], None] | None = None,
    ) -> Path: ...


class SpecificityModel(Protocol):
    """Convert normalized off-target hits into per-guide risk summaries."""

    @property
    def id(self) -> str: ...

    def score(
        self,
        target_path: Path,
        resources: CrispritzResources,
        expected_sequences: tuple[str, ...],
        *,
        mismatches: int,
        scorer: Callable[..., dict[str, GuideSpecificity]] | None = None,
    ) -> dict[str, GuideSpecificity]: ...


class SelectionPolicy(Protocol):
    """Choose selected and backup guides from evaluated candidates."""

    @property
    def id(self) -> str: ...

    def select(
        self,
        candidate_set: GuideCandidateSet,
        specificity_by_sequence: dict[str, GuideSpecificity],
        *,
        guides_per_gene: int,
        excluded_sequences: frozenset[str] = frozenset(),
    ) -> FinalSelection: ...

    def select_library(
        self,
        candidate_sets: tuple[GuideCandidateSet | None, ...],
        specificity_by_sequence: dict[str, GuideSpecificity],
        *,
        guides_per_gene: int,
    ) -> tuple[FinalSelection, ...]: ...


@dataclass(frozen=True)
class ResolvedDesignComponents:
    """The immutable component set captured for one pipeline run."""

    nuclease_profile: NucleaseProfile
    candidate_generator: CandidateGenerator
    activity_model: ActivityModel
    off_target_engine: OffTargetEngine
    specificity_model: SpecificityModel
    selection_policy: SelectionPolicy

    @property
    def ids(self) -> dict[str, str]:
        return {
            "nuclease_profile": self.nuclease_profile.id,
            "candidate_generator": self.candidate_generator.id,
            "activity_model": self.activity_model.id,
            "off_target_engine": self.off_target_engine.id,
            "specificity_model": self.specificity_model.id,
            "selection_policy": self.selection_policy.id,
        }


@dataclass(frozen=True)
class SpCas9NggCandidateGenerator:
    id: str

    def regulatory(
        self,
        genome: IndexedFasta,
        *,
        assembly: str,
        mode: CrisprMode,
        target: ResolvedTarget,
        tss_peak: TssSite,
        guides_per_gene: int,
        nuclease_profile: NucleaseProfile,
        activity_model: ActivityModel,
    ) -> RegulatoryCandidateSet:
        return build_regulatory_shortlist(
            genome,
            assembly=assembly,
            mode=mode,
            target=target,
            tss_peak=tss_peak,
            guides_per_gene=guides_per_gene,
            nuclease_profile=nuclease_profile,
            activity_model=activity_model,
        )

    def knockout(
        self,
        genome: IndexedFasta,
        *,
        assembly: str,
        target: ResolvedTarget,
        selection: KnockoutTargetSelection,
        guides_per_gene: int,
        avoid_last_exon: bool,
        nuclease_profile: NucleaseProfile,
        activity_model: ActivityModel,
    ) -> KnockoutCandidateSet:
        return build_knockout_shortlist(
            genome,
            assembly=assembly,
            target=target,
            selection=selection,
            guides_per_gene=guides_per_gene,
            avoid_last_exon=avoid_last_exon,
            nuclease_profile=nuclease_profile,
            activity_model=activity_model,
        )


@dataclass(frozen=True)
class CrispritzOffTargetEngine:
    id: str

    def search(
        self,
        candidates: tuple[GuideCandidate, ...],
        resources: CrispritzResources,
        work_directory: Path,
        *,
        mismatches: int,
        threads: int,
        timeout_seconds: int,
        runner: Callable[..., Path] | None = None,
        on_reference: Callable[[str], None] | None = None,
    ) -> Path:
        run = runner or run_crispritz
        return run(
            candidates,
            resources,
            work_directory,
            mismatches=mismatches,
            threads=threads,
            timeout_seconds=timeout_seconds,
            **({"on_reference": on_reference} if on_reference is not None else {}),
        )


@dataclass(frozen=True)
class CfdSpecificityModel:
    id: str

    def score(
        self,
        target_path: Path,
        resources: CrispritzResources,
        expected_sequences: tuple[str, ...],
        *,
        mismatches: int,
        scorer: Callable[..., dict[str, GuideSpecificity]] | None = None,
    ) -> dict[str, GuideSpecificity]:
        score_targets = scorer or score_crispritz_targets
        return score_targets(
            target_path,
            resources,
            expected_sequences,
            mismatches=mismatches,
        )


@dataclass(frozen=True)
class BalancedLibrarySelectionPolicy:
    id: str

    def select_library(
        self,
        candidate_sets: tuple[GuideCandidateSet | None, ...],
        specificity_by_sequence: dict[str, GuideSpecificity],
        *,
        guides_per_gene: int,
    ) -> tuple[FinalSelection, ...]:
        return select_library(candidate_sets, specificity_by_sequence, guides_per_gene=guides_per_gene)

    def select(
        self,
        candidate_set: GuideCandidateSet,
        specificity_by_sequence: dict[str, GuideSpecificity],
        *,
        guides_per_gene: int,
        excluded_sequences: frozenset[str] = frozenset(),
    ) -> FinalSelection:
        return finalize_selection(
            candidate_set,
            specificity_by_sequence,
            guides_per_gene=guides_per_gene,
            excluded_sequences=excluded_sequences,
        )


CANDIDATE_GENERATORS: dict[str, Callable[[], CandidateGenerator]] = {
    CANDIDATE_GENERATOR_ID: lambda: SpCas9NggCandidateGenerator(CANDIDATE_GENERATOR_ID),
}
OFF_TARGET_ENGINES: dict[str, Callable[[], OffTargetEngine]] = {
    OFF_TARGET_ENGINE_ID: lambda: CrispritzOffTargetEngine(OFF_TARGET_ENGINE_ID),
}
SPECIFICITY_MODELS: dict[str, Callable[[], SpecificityModel]] = {
    SPECIFICITY_MODEL_ID: lambda: CfdSpecificityModel(SPECIFICITY_MODEL_ID),
}
SELECTION_POLICIES: dict[str, Callable[[], SelectionPolicy]] = {
    SELECTION_POLICY_ID: lambda: BalancedLibrarySelectionPolicy(SELECTION_POLICY_ID),
}
Component = TypeVar("Component")


def _resolve_factory(factories: dict[str, Callable[[], Component]], component_id: str) -> Component:
    try:
        factory = factories[component_id]
    except KeyError as error:
        raise ValueError(f"no implementation registered for component: {component_id}") from error
    return factory()


def resolve_components(
    definition: DesignModeDefinition,
    *,
    nuclease: Nuclease,
) -> ResolvedDesignComponents:
    """Resolve one registry definition to approved, executable components."""

    component_ids = definition.component_map
    nuclease_profile = profile_for(nuclease, profile_id=component_ids["nuclease_profile"])
    if component_ids["nuclease_profile"] != nuclease_profile.id:
        raise ValueError("the requested nuclease profile is not registered for this design mode")
    return ResolvedDesignComponents(
        nuclease_profile=nuclease_profile,
        candidate_generator=_resolve_factory(CANDIDATE_GENERATORS, component_ids["candidate_generator"]),
        activity_model=activity_model_for(component_ids["activity_model"]),
        off_target_engine=_resolve_factory(OFF_TARGET_ENGINES, component_ids["off_target_engine"]),
        specificity_model=_resolve_factory(SPECIFICITY_MODELS, component_ids["specificity_model"]),
        selection_policy=_resolve_factory(SELECTION_POLICIES, component_ids["selection_policy"]),
    )


def validate_component_set(
    definition: DesignModeDefinition,
    components: ResolvedDesignComponents,
) -> None:
    """Fail fast if a resolver returns a component set inconsistent with the registry."""

    if components.ids != definition.component_map:
        raise ValueError("resolved component IDs do not match the design mode registry")
