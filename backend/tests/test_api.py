from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.main import create_app
from tests.factories import valid_payload

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.asyncio
async def test_health_and_capabilities(client: AsyncClient) -> None:
    live = await client.get("/api/v1/health/live")
    ready = await client.get("/api/v1/health/ready")
    capabilities = await client.get("/api/v1/capabilities")

    assert live.status_code == 200
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.json()["checks"][0] == {"name": "database", "status": "pass"}
    assert capabilities.status_code == 200
    assert capabilities.json()["limits"]["max_targets"] is None
    assert capabilities.json()["reference_release_id"] == "contexttss-crispr-reference-2026.09"
    assert [item["id"] for item in capabilities.json()["design_modes"]] == [
        "CRISPRi",
        "CRISPRa",
        "CRISPR-KO",
    ]
    assert capabilities.json()["design_modes"][0]["components"]["off_target_engine"] == "crispritz-2.6.6-seed-v1"
    assert capabilities.json()["organisms"][0]["modes"] == [
        "CRISPRi",
        "CRISPRa",
        "CRISPR-KO",
    ]
    assert live.headers["X-Request-ID"].startswith("req_")


@pytest.mark.asyncio
async def test_api_contract_uses_the_project_contract_endpoint(client: AsyncClient) -> None:
    contract = await client.get("/api/contract.json")
    legacy_name = await client.get("/api/openapi.json")

    assert contract.status_code == 200
    assert "/api/v1/design-tasks/{task_id}/cancel" in contract.json()["paths"]
    assert "/api/v1/design-tasks/{task_id}/retry" in contract.json()["paths"]
    assert legacy_name.status_code == 404


def test_checked_in_api_contract_matches_fastapi_schema() -> None:
    contract_path = PROJECT_ROOT / "contracts" / "api-contract.json"
    checked_in = json.loads(contract_path.read_text(encoding="utf-8"))

    assert checked_in == create_app().openapi()


@pytest.mark.asyncio
async def test_gene_resolution_accepts_more_than_500_inputs(client: AsyncClient) -> None:
    response = await client.post("/api/v1/genes/resolve", json={
        "organism": {"species": "human", "assembly": "hg38"},
        "items": [{"value": f"GENE_{index}", "source_row": index + 1} for index in range(501)],
    })
    assert response.status_code == 200
    assert len(response.json()["results"]) == 501


@pytest.mark.asyncio
async def test_validate_design_specification(client: AsyncClient) -> None:
    response = await client.post("/api/v1/design-specifications/validate", json=valid_payload())

    assert response.status_code == 200
    assert response.json()["valid"] is True
    assert len(response.json()["specification_checksum"]) == 64


@pytest.mark.asyncio
async def test_invalid_specification_uses_problem_details(client: AsyncClient) -> None:
    payload = valid_payload()
    payload["targets"] = []

    response = await client.post("/api/v1/design-specifications/validate", json=payload)

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "INVALID_DESIGN_SPECIFICATION"
    assert response.json()["errors"][0]["path"] == "targets"


@pytest.mark.asyncio
async def test_expired_preflight_is_rejected(client: AsyncClient) -> None:
    payload = valid_payload()
    payload["preflight"]["expires_at"] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()  # type: ignore[index]

    response = await client.post("/api/v1/design-specifications/validate", json=payload)

    assert response.status_code == 409
    assert response.json()["code"] == "PREFLIGHT_EXPIRED"
