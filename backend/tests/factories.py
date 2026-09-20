from __future__ import annotations

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient

from app.design.models import DesignInput
from app.design.validation import preflight_input_checksum


def valid_payload() -> dict[str, object]:
    design_input: dict[str, object] = {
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
        },
    }
    checksum = preflight_input_checksum(DesignInput.model_validate(design_input))
    return {
        "project": {"name": "Cardiac CRISPRi"},
        **design_input,
        "preflight": {
            "id": "pfl_0123456789abcdef",
            "input_checksum": checksum,
            "reference_release_id": "contexttss-crispr-reference-2026.09",
            "expires_at": (datetime.now(UTC) + timedelta(minutes=30)).isoformat(),
        },
    }


async def prepare_specification(client: AsyncClient) -> dict[str, object]:
    specification = valid_payload()
    preflight_input = {key: specification[key] for key in ("organism", "experiment", "targets", "strategy")}
    response = await client.post("/api/v1/preflights", json=preflight_input)
    if response.status_code != 201:
        raise RuntimeError("test preflight could not be created")
    payload = response.json()
    specification["preflight"] = payload["preflight"]
    specification["acknowledged_warnings"] = payload["required_warning_codes"]
    return specification
