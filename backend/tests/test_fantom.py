from __future__ import annotations

from pathlib import Path

import pytest
from httpx import AsyncClient

from app.design.catalog_db import catalog_connection
from app.design.fantom import FantomCatalog
from app.design.models import Species, TssPolicy
from app.resources import ReferenceRegistry


def test_shared_custom_bed_index_matches_direct_selection_and_parses_once(
    reference_data_dir: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.design.fantom as module

    registry = ReferenceRegistry(reference_data_dir)
    path = registry.file_for("expression.fantom5", "query_database")
    matrix = registry.file_for("expression.fantom5", "human_tpm_matrix")
    options = dict(policy=TssPolicy.USER_DEFINED, minimum_tpm=1.0, minimum_detection_fraction=0.5,
                   custom_tss_bed="chr14\t100\t101\tMYH7|TP53\t.\t-\nchr14\t200\t201\tTP53\t.\t+",
                   include_alternative_tss=True)
    direct = FantomCatalog(path, matrix)
    symbols = ("MYH7", "tp53", "UNKNOWN")
    expected = [direct.select_tss(Species.HUMAN, symbol, "human:cardiomyocyte-abcd1234", **options)
                for symbol in symbols]
    parse = module.parse_tss_bed
    calls = 0

    def tracked(text: str):
        nonlocal calls
        calls += 1
        return parse(text)

    monkeypatch.setattr(module, "parse_tss_bed", tracked)
    with catalog_connection(path) as connection:
        shared = FantomCatalog(path, matrix, connection=connection)
        actual = [shared.select_tss(Species.HUMAN, symbol, "human:cardiomyocyte-abcd1234", **options)
                  for symbol in symbols]
    assert actual == expected
    assert calls == 1


def test_fantom_catalog_selects_active_context_specific_tss(reference_data_dir: Path) -> None:
    registry = ReferenceRegistry(reference_data_dir)
    catalog = FantomCatalog(
        registry.file_for("expression.fantom5", "query_database"),
        registry.file_for("expression.fantom5", "human_tpm_matrix"),
    )

    contexts = catalog.search_contexts(Species.HUMAN, query="cardio")
    selection = catalog.select_tss(
        Species.HUMAN,
        "MYH7",
        contexts[0].context_id,
        policy=TssPolicy.DOMINANT_ACTIVE,
        minimum_tpm=1.0,
        minimum_detection_fraction=0.5,
    )

    assert contexts[0].display_name == "cardiomyocyte"
    assert selection.status == "selected"
    assert selection.selected_peaks[0].design_build == "hg38"
    assert selection.selected_peaks[0].median_tpm == 50.0
    assert selection.selected_peaks[0].promoter_usage_fraction == 1.0


def test_fantom_catalog_reports_no_active_tss_when_threshold_is_unmet(reference_data_dir: Path) -> None:
    registry = ReferenceRegistry(reference_data_dir)
    catalog = FantomCatalog(
        registry.file_for("expression.fantom5", "query_database"),
        registry.file_for("expression.fantom5", "human_tpm_matrix"),
    )

    selection = catalog.select_tss(
        Species.HUMAN,
        "MYH7",
        "human:cardiomyocyte-abcd1234",
        policy=TssPolicy.DOMINANT_ACTIVE,
        minimum_tpm=100.0,
        minimum_detection_fraction=0.5,
    )

    assert selection.status == "no_active_tss"
    assert selection.peaks
    assert selection.selected_peaks == ()


def test_fantom_catalog_supports_v1_sample_subset_and_user_defined_tss(reference_data_dir: Path) -> None:
    registry = ReferenceRegistry(reference_data_dir)
    catalog = FantomCatalog(
        registry.file_for("expression.fantom5", "query_database"),
        registry.file_for("expression.fantom5", "human_tpm_matrix"),
    )

    selection = catalog.select_tss(
        Species.HUMAN,
        "MYH7",
        "human:cardiomyocyte-abcd1234",
        policy=TssPolicy.USER_DEFINED,
        minimum_tpm=1.0,
        minimum_detection_fraction=0.5,
        matched_sample_ids=("human-1",),
        custom_tss_bed="chr14\t100\t101\tMYH7\t.\t-\nchr14\t200\t201\tTP53\t.\t+",
    )

    assert selection.context.sample_ids == ("human-1",)
    assert selection.context.replicate_count == 1
    assert len(selection.peaks) == 1
    assert selection.selected_peaks[0].peak_id.startswith("custom:")
    assert selection.selected_peaks[0].design_strand == "-"


@pytest.mark.asyncio
async def test_context_search_api_returns_local_fantom_contexts(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/expression-contexts",
        params={"species": "human", "query": "cardio"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "id": "human:cardiomyocyte-abcd1234",
                "name": "cardiomyocyte",
                "species": "human",
                "replicate_count": 1,
                "group": "primary_cell",
                "sample_ids": ["human-1"],
            }
        ]
    }
