from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.design.models import DesignInput
from app.design.preflight import PreflightResourcePaths, analyze_preflight
from app.resources import ReferenceRegistry
from tests.factories import valid_payload


@pytest.mark.parametrize("mode", ["CRISPRi", "CRISPR-KO"])
def test_large_preflight_reuses_connections_groups_findings_and_closes_resources(
    reference_data_dir: Path, monkeypatch: pytest.MonkeyPatch, mode: str,
) -> None:
    payload = valid_payload()
    payload["experiment"] = {"mode": mode, "guides_per_gene": 2}
    if mode == "CRISPR-KO":
        payload["strategy"] = {"kind": "knockout", "transcript_policy": "canonical_preferred"}
    data = DesignInput.model_validate({key: payload[key] for key in ("organism", "experiment", "targets", "strategy")})
    data = data.model_copy(update={"targets": [
        data.targets[0].model_copy(update={"gene_id": f"ENSG_UNKNOWN_{i}", "gene_symbol": f"UNKNOWN_{i}"})
        for i in range(250)
    ]})
    registry = ReferenceRegistry(reference_data_dir)
    resources = PreflightResourcePaths(
        gene_catalog=registry.file_for("annotation.gencode", "query_database"),
        fantom_catalog=registry.file_for("expression.fantom5", "query_database"),
        human_expression_matrix=registry.file_for("expression.fantom5", "human_tpm_matrix"),
        mouse_expression_matrix=None,
    )
    connect = sqlite3.connect
    connections = []
    statements: list[str] = []

    def tracked(*args, **kwargs):
        connection = connect(*args, **kwargs)
        connections.append(connection)
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(sqlite3, "connect", tracked)
    analysis = analyze_preflight(data, resources)
    assert len(connections) == (2 if mode == "CRISPRi" else 1)
    assert analysis.blocker_count == (250 if mode == 'CRISPRi' else 1)
    blockers = [finding for finding in analysis.findings if finding.severity == "blocker"]
    assert len(blockers) == 1 and blockers[0].count == analysis.blocker_count
    assert len(analysis.targets) == 250
    if mode == 'CRISPRi':
        assert all(target.issue_code == blockers[0].code for target in analysis.targets)
        assert not analysis.skipped_targets
    else:
        assert blockers[0].code == 'NO_READY_TARGETS'
        assert len(analysis.skipped_targets) == 250
        assert all(target.issue_code == 'NO_CODING_CDS' for target in analysis.targets)
    assert len([s for s in statements if "SELECT * FROM contexts" in s]) <= 1
    assert len([s for s in statements if "sqlite_master" in s]) <= 1
    for connection in connections:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            connection.execute("SELECT 1")


def test_knockout_preflight_does_not_resolve_expression_resources(
    reference_data_dir: Path,
) -> None:
    payload = valid_payload()
    payload["experiment"] = {"mode": "CRISPR-KO", "guides_per_gene": 2}
    payload["strategy"] = {
        "kind": "knockout",
        "transcript_policy": "canonical_preferred",
        "target_region": "coding_sequence",
        "avoid_last_exon": True,
    }
    design_input = DesignInput.model_validate(
        {key: payload[key] for key in ("organism", "experiment", "targets", "strategy")}
    )
    registry = ReferenceRegistry(reference_data_dir)

    analysis = analyze_preflight(
        design_input,
        PreflightResourcePaths(
            gene_catalog=registry.file_for("annotation.gencode", "query_database"),
            fantom_catalog=None,
            human_expression_matrix=None,
            mouse_expression_matrix=None,
        ),
    )

    assert analysis.blocker_count == 0
    assert analysis.targets[0].selected_count == 1
    assert "CANONICAL_TRANSCRIPT_FALLBACK" in analysis.required_warning_codes
