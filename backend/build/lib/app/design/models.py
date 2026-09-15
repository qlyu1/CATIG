from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.design.bed import parse_tss_bed
from app.design.profile import PROFILE_ID, PROFILE_VERSION

SHA256_PATTERN = r"^[a-f0-9]{64}$"
CODE_PATTERN = r"^[A-Z][A-Z0-9_]{2,63}$"
SAFE_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"


class Species(StrEnum):
    HUMAN = "human"
    MOUSE = "mouse"


class Assembly(StrEnum):
    HG38 = "hg38"
    MM10 = "mm10"


class CrisprMode(StrEnum):
    CRISPRI = "CRISPRi"
    CRISPRA = "CRISPRa"
    CRISPR_KO = "CRISPR-KO"


class Nuclease(StrEnum):
    SPCAS9 = "SpCas9"


class ExpressionDataSource(StrEnum):
    FANTOM5 = "FANTOM5"
    CUSTOM = "custom"


class ExpressionContextGroup(StrEnum):
    TISSUE = "tissue"
    PRIMARY_CELL = "primary_cell"
    CELL_LINE = "cell_line"
    OTHER = "other"


class TssPolicy(StrEnum):
    DOMINANT_ACTIVE = "dominant_active_tss"
    ALL_ACTIVE = "all_active_tss"
    USER_DEFINED = "user_defined_tss"


class TranscriptPolicy(StrEnum):
    ALL_CODING = "all_coding_transcripts"
    CANONICAL_PREFERRED = "canonical_preferred"


class TargetInputSource(StrEnum):
    MANUAL = "manual"
    UPLOAD = "upload"
    API = "api"
    EXAMPLE = "example"


class FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class ProjectMetadata(FrozenModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class Organism(FrozenModel):
    species: Species
    assembly: Assembly

    @model_validator(mode="after")
    def validate_species_assembly(self) -> Self:
        expected = Assembly.HG38 if self.species is Species.HUMAN else Assembly.MM10
        if self.assembly is not expected:
            raise ValueError(f"{self.species.value} requires assembly {expected.value}")
        return self


class AlgorithmProfileReference(FrozenModel):
    id: str = Field(default=PROFILE_ID, pattern=SAFE_ID_PATTERN)
    version: str = Field(default=PROFILE_VERSION, pattern=r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


class Experiment(FrozenModel):
    mode: CrisprMode
    nuclease: Literal[Nuclease.SPCAS9] = Nuclease.SPCAS9
    pam: Literal["NGG"] = "NGG"
    guides_per_gene: int = Field(default=6, ge=1, le=20)
    algorithm_profile: AlgorithmProfileReference = Field(default_factory=AlgorithmProfileReference)


class ResolvedTarget(FrozenModel):
    input_value: str = Field(min_length=1, max_length=128)
    gene_id: str = Field(min_length=1, max_length=128, pattern=SAFE_ID_PATTERN)
    gene_symbol: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._()-]*$")
    species: Species
    tax_id: int
    source: TargetInputSource = TargetInputSource.MANUAL
    source_row: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_taxonomy(self) -> Self:
        expected = 9606 if self.species is Species.HUMAN else 10090
        if self.tax_id != expected:
            raise ValueError(f"{self.species.value} requires tax_id {expected}")
        return self


class RegulatoryStrategy(FrozenModel):
    kind: Literal["regulatory"] = "regulatory"
    context_id: str = Field(min_length=1, max_length=128, pattern=SAFE_ID_PATTERN)
    cell_type: str | None = Field(default=None, max_length=255)
    data_source: ExpressionDataSource = ExpressionDataSource.FANTOM5
    matched_sample_ids: list[str] = Field(default_factory=list, max_length=2_000)
    tss_policy: TssPolicy = TssPolicy.DOMINANT_ACTIVE
    include_alternative_tss: bool = False
    allow_tss_fallback: bool = True
    minimum_tpm: float = Field(default=1.0, ge=0, le=1_000_000)
    minimum_detection_fraction: float = Field(default=0.5, ge=0, le=1)
    minimum_cage_activity: float | None = Field(default=None, ge=0, le=1_000_000)
    custom_tss_bed: str | None = Field(default=None, max_length=500_000)

    @field_validator("matched_sample_ids")
    @classmethod
    def normalize_sample_ids(cls, value: list[str]) -> list[str]:
        normalized = list(dict.fromkeys(item.strip() for item in value if item.strip()))
        if any(len(item) > 255 for item in normalized):
            raise ValueError("matched_sample_ids entries must be at most 255 characters")
        return normalized

    @field_validator("custom_tss_bed")
    @classmethod
    def validate_custom_tss_bed(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parse_tss_bed(value)
        return value.strip()

    @model_validator(mode="after")
    def validate_legacy_expression_parameters(self) -> Self:
        if self.tss_policy is TssPolicy.USER_DEFINED and not self.custom_tss_bed:
            raise ValueError("user_defined_tss requires custom_tss_bed")
        if self.custom_tss_bed and self.tss_policy is not TssPolicy.USER_DEFINED:
            raise ValueError("custom_tss_bed requires user_defined_tss")
        return self


class KnockoutStrategy(FrozenModel):
    kind: Literal["knockout"] = "knockout"
    transcript_policy: TranscriptPolicy = TranscriptPolicy.CANONICAL_PREFERRED
    target_region: Literal["coding_sequence"] = "coding_sequence"
    avoid_last_exon: bool = True


TargetingStrategy = Annotated[RegulatoryStrategy | KnockoutStrategy, Field(discriminator="kind")]


class PreflightReference(FrozenModel):
    id: str = Field(pattern=r"^pfl_[A-Za-z0-9_-]{16,64}$")
    input_checksum: str = Field(pattern=SHA256_PATTERN)
    reference_release_id: str = Field(min_length=1, max_length=128, pattern=r"^[a-z0-9][a-z0-9._-]+$")
    expires_at: datetime

    @field_validator("expires_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("expires_at must include a timezone")
        return value


class SkippedTarget(FrozenModel):
    gene_id: str
    gene_symbol: str
    issue_code: Annotated[str, Field(pattern=CODE_PATTERN)]


class DesignInput(FrozenModel):
    organism: Organism
    experiment: Experiment
    targets: Annotated[list[ResolvedTarget], Field(min_length=1)]
    strategy: TargetingStrategy
    skipped_targets: list[SkippedTarget] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_cross_field_compatibility(self) -> Self:
        is_knockout = self.experiment.mode is CrisprMode.CRISPR_KO
        if is_knockout != isinstance(self.strategy, KnockoutStrategy):
            expected = "knockout" if is_knockout else "regulatory"
            raise ValueError(f"{self.experiment.mode.value} requires {expected} strategy")

        target_ids: set[str] = set()
        for target in self.targets:
            if target.species is not self.organism.species:
                raise ValueError(f"target {target.gene_id} species does not match organism")
            normalized_id = target.gene_id.casefold()
            if normalized_id in target_ids:
                raise ValueError(f"duplicate resolved target: {target.gene_id}")
            target_ids.add(normalized_id)

        skipped_ids: set[str] = set()
        for skipped in self.skipped_targets:
            normalized_id = skipped.gene_id.casefold()
            if normalized_id in target_ids or normalized_id in skipped_ids:
                raise ValueError(f"skipped target duplicates an executable or skipped gene: {skipped.gene_id}")
            skipped_ids.add(normalized_id)

        return self


class DesignSpecification(DesignInput):
    schema_version: Literal["1.0"] = "1.0"
    project: ProjectMetadata
    notification_email: str | None = Field(default=None, max_length=320)
    preflight: PreflightReference
    acknowledged_warnings: Annotated[
        list[Annotated[str, Field(pattern=CODE_PATTERN)]],
        Field(default_factory=list, max_length=100),
    ]

    @model_validator(mode="after")
    def validate_acknowledged_warnings(self) -> Self:
        if len(self.acknowledged_warnings) != len(set(self.acknowledged_warnings)):
            raise ValueError("acknowledged_warnings must be unique")
        return self

    @field_validator("notification_email")
    @classmethod
    def validate_notification_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            return None
        if "@" not in normalized or normalized.startswith("@") or normalized.endswith("@"):
            raise ValueError("notification_email must be a valid email address")
        local, _, domain = normalized.rpartition("@")
        if (
            not local
            or "." not in domain
            or domain.startswith(".")
            or domain.endswith(".")
            or any(character.isspace() or character in "<>(),;:[]" for character in normalized)
        ):
            raise ValueError("notification_email must be a valid email address")
        return normalized
