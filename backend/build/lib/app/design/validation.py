from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from app.design.models import DesignInput, DesignSpecification
from app.design.registry import MODE_REGISTRY


class SpecificationDependencyError(ValueError):
    def __init__(self, code: str, message: str, *, status: int = 409):
        super().__init__(message)
        self.code = code
        self.status = status


def specification_checksum(specification: DesignSpecification) -> str:
    return _model_checksum(specification)


def preflight_input_checksum(design_input: DesignInput) -> str:
    payload = {field_name: getattr(design_input, field_name) for field_name in DesignInput.model_fields}
    normalized = DesignInput.model_validate(payload)
    return _model_checksum(normalized)


def _model_checksum(model: DesignInput) -> str:
    canonical = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def validate_specification_dependencies(
    specification: DesignSpecification,
    *,
    reference_release_id: str,
    profile_id: str,
    profile_version: str,
    now: datetime | None = None,
) -> None:
    current_time = now or datetime.now(UTC)
    try:
        mode_definition = MODE_REGISTRY.get(specification.experiment.mode)
    except ValueError as error:
        raise SpecificationDependencyError(
            "DESIGN_MODE_UNAVAILABLE",
            "Requested design mode is not available in the current algorithm profile",
            status=422,
        ) from error
    if not mode_definition.supports(
        species=specification.organism.species,
        nuclease=specification.experiment.nuclease,
    ):
        raise SpecificationDependencyError(
            "DESIGN_MODE_INCOMPATIBLE",
            "The selected design mode is incompatible with the organism or nuclease",
            status=422,
        )
    if specification.preflight.expires_at <= current_time:
        raise SpecificationDependencyError("PREFLIGHT_EXPIRED", "Preflight has expired")
    if specification.preflight.reference_release_id != reference_release_id:
        raise SpecificationDependencyError("PREFLIGHT_RESOURCE_STALE", "Preflight uses a different resource release")
    if specification.preflight.input_checksum != preflight_input_checksum(specification):
        raise SpecificationDependencyError("PREFLIGHT_INPUT_STALE", "Preflight does not match the current design input")
    profile = specification.experiment.algorithm_profile
    if profile.id != profile_id or profile.version != profile_version:
        raise SpecificationDependencyError(
            "ALGORITHM_PROFILE_UNAVAILABLE",
            "Requested algorithm profile is not available",
            status=422,
        )
