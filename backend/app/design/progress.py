"""Bounded, stage-specific work counters. A task remains one submitted library."""

from __future__ import annotations

from collections.abc import Callable
from time import monotonic
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ProgressDetails(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    phase: Literal[
        "validating",
        "resources",
        "candidates",
        "searching",
        "scoring",
        "selecting",
        "finalizing",
        "writing",
        "indexing",
        "publishing",
    ] = "validating"
    genes_total: int = Field(ge=0)
    genes_processed: int = Field(default=0, ge=0)
    genes_candidates_done: int | None = Field(default=None, ge=0)
    genes_finalized: int | None = Field(default=None, ge=0)
    genes_for_assessment: int | None = Field(default=None, ge=0)
    genes_with_scores: int | None = Field(default=None, ge=0)
    round_genes: int | None = Field(default=None, ge=0)
    skipped_genes: int = Field(default=0, ge=0)
    last_gene_id: str | None = Field(default=None, max_length=128)
    last_gene_symbol: str | None = Field(default=None, max_length=64)
    current_gene_id: str | None = Field(default=None, max_length=128)
    current_gene_symbol: str | None = Field(default=None, max_length=64)
    gene_step: Literal["evidence", "candidates", "finalizing", "complete"] | None = None
    candidate_count: int = Field(default=0, ge=0)
    round_number: int = Field(default=0, ge=0)
    round_sequences: int = Field(default=0, ge=0)
    assessed_sequences: int = Field(default=0, ge=0)
    total_sequences: int | None = Field(default=None, ge=0)
    total_rounds: int | None = Field(default=None, ge=0)
    selected_guides: int = Field(default=0, ge=0)
    search_reference: str | None = Field(default=None, max_length=128)
    search_started_at_ms: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_counts(self) -> ProgressDetails:
        if self.total_sequences is not None and self.assessed_sequences > self.total_sequences:
            raise ValueError("assessed sequences exceed the frozen pool total")
        if self.total_rounds is not None and self.round_number > self.total_rounds:
            raise ValueError("assessment round exceeds total rounds")
        if self.genes_processed > self.genes_total:
            raise ValueError("processed genes exceed the current stage total")
        for count in (
            self.genes_candidates_done,
            self.genes_finalized,
            self.genes_for_assessment,
            self.genes_with_scores,
            self.round_genes,
        ):
            if count is not None and count > self.genes_total:
                raise ValueError("gene count exceeds task total")
        if (
            self.genes_for_assessment is not None
            and self.genes_with_scores is not None
            and self.genes_with_scores > self.genes_for_assessment
        ):
            raise ValueError("scored genes exceed assessable genes")
        return self


ProgressCallback = Callable[[str, float, ProgressDetails], None]


class ProgressReporter:
    def __init__(self, callback: ProgressCallback | None, *, genes_total: int, skipped_genes: int) -> None:
        self.callback = callback
        self.details = ProgressDetails(genes_total=genes_total, skipped_genes=skipped_genes)
        self.last_time = float("-inf")
        self.last_marker: tuple[str, str, int] | None = None
        self.last_details: ProgressDetails | None = None

    def report(self, stage: str, progress: float, *, force: bool = False, **changes: Any) -> None:
        self.details = ProgressDetails.model_validate({**self.details.model_dump(), **changes})
        marker = (stage, self.details.phase, self.details.round_number)
        now = monotonic()
        observed_gene_step_changed = (
            self.last_details is not None
            and self.details.current_gene_id is not None
            and self.details.current_gene_id == self.last_details.current_gene_id
            and self.details.gene_step != self.last_details.gene_step
        )
        starting_after_observed_completion = (
            self.last_details is not None
            and self.last_details.gene_step == "complete"
            and self.details.current_gene_id is not None
        )
        if self.callback and (
            force
            or marker != self.last_marker
            or observed_gene_step_changed
            or starting_after_observed_completion
            or now - self.last_time >= 1.0
        ):
            self.callback(stage, progress, self.details)
            self.last_time, self.last_marker = now, marker
            self.last_details = self.details
