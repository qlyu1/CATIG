from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.design.fantom_identity import FantomIdentityConflict
from app.design.gene_catalog import GeneResolutionStatus
from app.design.models import (
    CrisprMode,
    DesignInput,
    DesignSpecification,
    ExpressionContextGroup,
    Nuclease,
    Organism,
    PreflightReference,
    ResolvedTarget,
    SkippedTarget,
    Species,
    TargetInputSource,
)
from app.design.progress import ProgressDetails
from app.tasks.models import TaskStage, TaskStatus


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HealthCheck(ApiModel):
    name: str
    status: Literal["pass", "fail"]


class HealthResponse(ApiModel):
    status: Literal["ok", "ready", "not_ready"]
    checks: list[HealthCheck] = Field(default_factory=list)


class AlgorithmProfileCapability(ApiModel):
    id: str
    version: str
    is_default: bool
    modes: list[CrisprMode]


class DesignModeCapability(ApiModel):
    """Public, read-only description of one selectable design mode."""

    id: CrisprMode
    label: str
    description: str
    strategy_kind: Literal["regulatory", "knockout"]
    target_evidence_kind: Literal["tss", "cds"]
    requires_expression_context: bool
    supported_nucleases: list[Nuclease]
    parameter_keys: list[str]
    components: dict[str, str]


class OrganismCapability(ApiModel):
    species: Species
    tax_id: int
    assemblies: list[str]
    modes: list[CrisprMode]
    nucleases: list[Nuclease]


class CapabilityLimits(ApiModel):
    max_targets: int | None = Field(default=None, ge=1, description="Null means no fixed target-count limit")
    max_guides_per_gene: int


class CapabilitiesResponse(ApiModel):
    api_version: Literal["1"] = "1"
    specification_schema_version: Literal["1.0"] = "1.0"
    reference_release_id: str
    design_modes: list[DesignModeCapability]
    organisms: list[OrganismCapability]
    algorithm_profiles: list[AlgorithmProfileCapability]
    limits: CapabilityLimits


class SpecificationValidationResponse(ApiModel):
    valid: Literal[True] = True
    specification_checksum: str
    specification: DesignSpecification


class PreflightFinding(ApiModel):
    severity: Literal["blocker", "warning", "info"]
    code: str
    title: str
    count: int = Field(default=1, ge=1)


class PreflightTargetSummary(ApiModel):
    issue_code: str | None = None
    identity_conflicts: tuple[FantomIdentityConflict, ...] = ()
    source: str | None = None
    context_specific: bool | None = None
    fallback_reason: str | None = None
    gene_id: str
    gene_symbol: str
    readiness: Literal["ready", "blocked"]
    evidence_kind: Literal["tss", "cds"]
    evidence_count: int = Field(ge=0)
    selected_count: int = Field(ge=0)


class DesignPreflightRequest(DesignInput):
    @field_validator("skipped_targets")
    @classmethod
    def require_unchecked_input(cls, value: list[SkippedTarget]) -> list[SkippedTarget]:
        if value:
            raise ValueError("Skipped targets are assigned by preflight; submit the full gene list for checking")
        return value


class DesignPreflightResponse(ApiModel):
    preflight: PreflightReference
    blocker_count: int = Field(ge=0)
    required_warning_codes: list[str]
    findings: list[PreflightFinding]
    targets: list[PreflightTargetSummary]
    skipped_targets: list[SkippedTarget] = Field(default_factory=list)


class GeneResolveItem(ApiModel):
    # Identifier validity is a per-row resolution result, not a batch-level 422.
    value: str
    source: TargetInputSource = TargetInputSource.MANUAL
    source_row: int | None = Field(default=None, ge=1)

    @field_validator("value")
    @classmethod
    def normalize_value(cls, value: str) -> str:
        return value.strip()


class GeneResolveRequest(ApiModel):
    organism: Organism
    items: list[GeneResolveItem] = Field(min_length=1)


class GeneResolution(ApiModel):
    input_value: str
    status: GeneResolutionStatus
    candidates: list[ResolvedTarget]
    mapping_issue: Literal["not_in_reference", "unsupported_identifier"] | None = None
    mapped_symbols: list[str] = Field(default_factory=list)
    matched_by: list[str] = Field(default_factory=list)
    lookup_error_code: str | None = None


class GeneIdentifyUpdate(ApiModel):
    index: int = Field(ge=0)
    result: GeneResolution


class GeneIdentifyEvent(ApiModel):
    type: Literal["inputs", "results", "progress", "complete", "error"]
    total: int = Field(ge=0)
    completed: int = Field(default=0, ge=0)
    phase: Literal["local"] = "local"
    items: list[GeneResolveItem] | None = None
    updates: list[GeneIdentifyUpdate] | None = None
    code: str | None = None


def gene_resolver_limitations() -> list[Literal["EXACT_IDENTIFIER_ONLY"]]:
    return ["EXACT_IDENTIFIER_ONLY"]


class GeneResolveResponse(ApiModel):
    resolver: Literal["gencode_local"] = "gencode_local"
    limitation_codes: list[Literal["EXACT_IDENTIFIER_ONLY"]] = Field(default_factory=gene_resolver_limitations)
    results: list[GeneResolution]


class ExpressionContext(ApiModel):
    id: str
    name: str
    species: Species
    replicate_count: int = Field(ge=1)
    group: ExpressionContextGroup
    sample_ids: list[str] = Field(default_factory=list)


class ExpressionContextSearchResponse(ApiModel):
    items: list[ExpressionContext]


class DesignTaskSnapshot(ApiModel):
    id: str
    status: TaskStatus
    stage: TaskStage | None
    progress: float = Field(ge=0, le=1, description="Internal stage position, not a work-completion or time estimate.")
    progress_details: ProgressDetails | None = None
    skipped_target_count: int = Field(default=0, ge=0)
    project_name: str
    species: Species
    assembly: str
    mode: CrisprMode
    target_count: int = Field(ge=1)
    algorithm_profile_id: str
    algorithm_profile_version: str
    reference_release_id: str
    error_code: str | None = None
    error_message: str | None = None
    diagnostic_id: str | None = None
    created_at: datetime
    updated_at: datetime


class DesignTaskAcceptedResponse(ApiModel):
    task: DesignTaskSnapshot
    task_access_token: str
    reused: bool


class TaskDiagnosticResponse(ApiModel):
    task_id: str
    status: TaskStatus
    stage: TaskStage | None
    error_code: str | None
    error_message: str | None
    diagnostic_id: str | None
    log: str | None
    log_truncated: bool = False


class TaskArtifactSummary(ApiModel):
    id: str
    key: str
    category: Literal["result", "qc", "data", "manifest"]
    filename: str
    media_type: str
    size_bytes: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    created_at: datetime


class TaskArtifactListResponse(ApiModel):
    items: list[TaskArtifactSummary]
