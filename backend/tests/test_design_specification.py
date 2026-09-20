from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.design import DesignSpecification, specification_checksum


def test_design_specification_has_no_fixed_target_count_limit() -> None:
    payload = valid_specification()
    payload["targets"] = [
        {"input_value": f"GENE_{index}", "gene_id": f"ENSG_{index}", "gene_symbol": f"GENE_{index}",
         "species": "human", "tax_id": 9606}
        for index in range(1001)
    ]
    specification = DesignSpecification.model_validate(payload)
    assert len(specification.targets) == 1001


def valid_specification() -> dict[str, object]:
    return {
        "project": {"name": "Cardiac CRISPRi"},
        "organism": {"species": "human", "assembly": "hg38"},
        "experiment": {"mode": "CRISPRi", "guides_per_gene": 6},
        "targets": [
            {
                "input_value": "MYH7",
                "gene_id": "ENSG00000092054",
                "gene_symbol": "MYH7",
                "species": "human",
                "tax_id": 9606,
            }
        ],
        "strategy": {
            "kind": "regulatory",
            "context_id": "human:cardiomyocyte-abcd1234",
            "tss_policy": "dominant_active_tss",
        },
        "preflight": {
            "id": "pfl_0123456789abcdef",
            "input_checksum": "a" * 64,
            "reference_release_id": "contexttss-crispr-reference-2026.09",
            "expires_at": (datetime.now(UTC) + timedelta(minutes=30)).isoformat(),
        },
        "acknowledged_warnings": [],
    }


def test_valid_specification_is_immutable_and_has_stable_checksum() -> None:
    specification = DesignSpecification.model_validate(valid_specification())

    assert specification.organism.assembly.value == "hg38"
    assert specification_checksum(specification) == specification_checksum(specification)
    with pytest.raises(ValidationError):
        specification.project.name = "Changed"


def test_parenthesized_gene_symbol_is_preserved_without_relaxing_stable_ids() -> None:
    from app.design.models import ResolvedTarget, Species

    target = ResolvedTarget(
        input_value="Gt(ROSA)26Sor", gene_id="ENSMUSG_ROSA_TEST", gene_symbol="Gt(ROSA)26Sor",
        species=Species.MOUSE, tax_id=10090,
    )
    assert target.model_dump()["gene_symbol"] == "Gt(ROSA)26Sor"
    for invalid in ("Gene;command", "Gene$(command)", "Gene/path", "<script>"):
        with pytest.raises(ValidationError):
            ResolvedTarget.model_validate({**target.model_dump(), "gene_symbol": invalid})
    with pytest.raises(ValidationError):
        ResolvedTarget.model_validate({**target.model_dump(), "gene_id": "ENSMUSG(test)"})


def test_species_and_assembly_must_match() -> None:
    payload = valid_specification()
    payload["organism"] = {"species": "human", "assembly": "mm10"}

    with pytest.raises(ValidationError, match="human requires assembly hg38"):
        DesignSpecification.model_validate(payload)


def test_mode_and_strategy_must_match() -> None:
    payload = valid_specification()
    payload["experiment"] = {"mode": "CRISPR-KO"}

    with pytest.raises(ValidationError, match="requires knockout strategy"):
        DesignSpecification.model_validate(payload)


def test_duplicate_resolved_targets_are_rejected() -> None:
    payload = valid_specification()
    payload["targets"] = [payload["targets"][0], payload["targets"][0]]  # type: ignore[index]

    with pytest.raises(ValidationError, match="duplicate resolved target"):
        DesignSpecification.model_validate(payload)
