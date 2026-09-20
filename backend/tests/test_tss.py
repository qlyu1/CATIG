from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np
import pytest

from app.design.fantom import FantomCatalog
from app.design.models import DesignInput, Organism, RegulatoryStrategy, ResolvedTarget, TssPolicy
from app.design.preflight import PreflightResourcePaths, analyze_preflight
from app.design.transcript_catalog import TranscriptCatalog
from app.design.tss import resolve_tss
from app.resources import ReferenceRegistry
from tests.factories import valid_payload


def install_catalog(path: Path) -> None:
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            CREATE TABLE transcript_tss_sources(species, source, assembly, status, release);
            CREATE TABLE transcript_tss(species, assembly, source, gene_id, transcript_id,
                refseq_transcript_id, contig, position_0based, strand, mapping_method, status);
        """)
        for species, assembly, source, canonical, gene in (
            ("human", "hg38", "mane_select", "gencode_canonical", "ENSG00000092054"),
            ("mouse", "mm10", "refseq_select", "ensembl_canonical", "ENSMUSG_TEST"),
        ):
            for name in (source, canonical):
                connection.execute(
                    "INSERT INTO transcript_tss_sources VALUES (?,?,?,?,?)",
                    (
                        species,
                        name,
                        assembly,
                        "ready",
                        "test-release",
                    ),
                )
                connection.execute(
                    "INSERT INTO transcript_tss VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        species,
                        assembly,
                        name,
                        gene,
                        "TX_TEST.1",
                        "NM_TEST.1",
                        "chr14",
                        200,
                        "-",
                        "exact_ID",
                        "ready",
                    ),
                )


@pytest.fixture
def selection_inputs(reference_data_dir):
    registry = ReferenceRegistry(reference_data_dir)
    gene_db = registry.file_for("annotation.gencode", "query_database")
    install_catalog(gene_db)
    payload = valid_payload()
    organism = Organism.model_validate(payload["organism"])
    target = ResolvedTarget.model_validate(payload["targets"][0])
    strategy = RegulatoryStrategy.model_validate(payload["strategy"])
    fantom = FantomCatalog(
        registry.file_for("expression.fantom5", "query_database"),
        registry.file_for("expression.fantom5", "human_tpm_matrix"),
    )
    return organism, target, strategy, fantom, TranscriptCatalog(gene_db)


def test_fantom_precedes_generic_and_low_activity_never_uses_fallback(selection_inputs):
    organism, target, strategy, fantom, transcripts = selection_inputs
    selected = resolve_tss(target, organism, strategy, fantom, transcripts)
    assert selected.selected_sites[0].source == "fantom5"
    assert selected.fallback_reason is None
    low = strategy.model_copy(update={"minimum_tpm": 10000.0})
    inactive = resolve_tss(target, organism, low, fantom, transcripts)
    assert inactive.status == "no_active_tss"
    assert not inactive.selected_sites
    assert inactive.evidence_count == 1
    assert inactive.fallback_reason is None
    assert inactive.attempts == (("fantom5", "no_active_tss"),)
    disabled = resolve_tss(
        target, organism, low.model_copy(update={"allow_tss_fallback": False}), fantom, transcripts
    )
    assert disabled.status == "no_active_tss"
    assert not disabled.selected_sites
    assert disabled.fallback_reason is None


def test_insufficient_detection_fraction_is_not_missing_annotation(selection_inputs, monkeypatch):
    organism, target, strategy, fantom, transcripts = selection_inputs
    np.save(fantom.matrix_path, np.asarray([[50.0, 0.0]], dtype=np.float32))
    with sqlite3.connect(fantom.database_path) as connection:
        connection.execute(
            "UPDATE contexts SET sample_indices_json='[0,1]', "
            "sample_ids_json='[\"human-1\",\"human-2\"]', replicate_count=2 "
            "WHERE species='human'",
        )

    def unexpected_generic_lookup(*args):
        pytest.fail('Insufficient detection fraction must not trigger generic lookup')

    monkeypatch.setattr(transcripts, 'select', unexpected_generic_lookup)
    result = resolve_tss(target, organism, strategy.model_copy(update={
        'minimum_tpm': 1.0, 'minimum_detection_fraction': 0.75,
    }), fantom, transcripts)
    assert result.status == 'no_active_tss'
    assert result.evidence_count == 1
    assert result.selected_sites == () and result.fallback_reason is None


def test_renamed_gene_uses_stable_identity_and_never_false_falls_back(selection_inputs):
    organism, target, strategy, fantom, transcripts = selection_inputs
    with sqlite3.connect(fantom.database_path) as connection:
        connection.execute("UPDATE peaks SET gene_symbol='OLD_NAME'")
    selected = resolve_tss(target, organism, strategy, fantom, transcripts)
    assert selected.selected_sites[0].source == 'fantom5'
    assert selected.fallback_reason is None


def test_ambiguity_respects_disabled_fallback_and_missing_index_always_blocks(selection_inputs):
    organism, target, strategy, fantom, transcripts = selection_inputs
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute("UPDATE fantom_gene_peaks SET status='ambiguous'")
    result = resolve_tss(
        target, organism, strategy.model_copy(update={'allow_tss_fallback': False}), fantom, transcripts,
    )
    assert result.status == 'identity_ambiguous'
    assert result.identity_conflicts[0].reason == 'unresolved'
    assert result.identity_conflicts[0].peak_count == 1
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute('DROP TABLE fantom_gene_peaks')
    assert resolve_tss(target, organism, strategy, fantom, transcripts).status == 'identity_data_unavailable'


def test_preflight_serializes_identity_conflict_details(selection_inputs):
    from dataclasses import asdict

    from app.api.schemas import PreflightTargetSummary

    organism, target, strategy, fantom, transcripts = selection_inputs
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute("UPDATE fantom_gene_peaks SET status='ambiguous'")
    payload = valid_payload()
    data = DesignInput.model_validate({
        'organism': organism, 'targets': [target], 'strategy': strategy, 'experiment': payload['experiment'],
    })
    report = analyze_preflight(data, PreflightResourcePaths(
        gene_catalog=transcripts.database_path, fantom_catalog=fantom.database_path,
        human_expression_matrix=fantom.matrix_path, mouse_expression_matrix=None,
    ))
    response = PreflightTargetSummary.model_validate(asdict(report.targets[0])).model_dump(mode='json')
    assert response['issue_code'] == 'FANTOM_IDENTITY_AMBIGUOUS'
    assert response['fallback_reason'] is None
    assert response['source'] is None
    assert report.blocker_count == 1
    assert 'GENERIC_TSS_FALLBACK' not in report.required_warning_codes
    assert response['identity_conflicts'] == [{'reason': 'unresolved', 'peak_count': 1, 'examples': []}]


@pytest.mark.parametrize('low_activity', [False, True])
def test_mixed_identity_uses_only_reliable_peaks_without_low_activity_fallback(selection_inputs, low_activity):
    organism, target, strategy, fantom, transcripts = selection_inputs
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute('INSERT INTO fantom_gene_peaks VALUES (?,?,?,?,?)',
                           ('human', target.gene_id, 'ambiguous-peak', 'ambiguous', 'symbol+transcript'))
    if low_activity:
        strategy = strategy.model_copy(update={'minimum_cage_activity': 10000.0})
    lookup = transcripts.fantom_identity(target)
    assert lookup.peak_ids == ('human-myh7-p1',)
    assert lookup.ambiguous_count == 1
    selected = resolve_tss(target, organism, strategy, fantom, transcripts)
    assert selected.status == ('no_active_tss' if low_activity else 'selected')
    if low_activity:
        assert not selected.selected_sites
    else:
        assert selected.selected_sites[0].source == 'fantom5'
    assert selected.attempts[0] == ('fantom_identity', 'ambiguous_peaks_excluded:1')
    assert selected.fallback_reason is None


def test_rejected_wrong_gene_links_allow_absent_annotation_fallback(selection_inputs):
    organism, target, strategy, fantom, transcripts = selection_inputs
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute("UPDATE fantom_gene_peaks SET status='rejected'")
    selected = resolve_tss(target, organism, strategy, fantom, transcripts)
    assert selected.selected_sites[0].source == 'mane_select'
    assert selected.fallback_reason == 'FANTOM_ANNOTATION_MISSING'
    assert selected.attempts[0] == ('fantom_identity', 'wrong_gene_peaks_excluded:1')
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute('INSERT INTO fantom_gene_peaks VALUES (?,?,?,?,?)',
                           ('human', target.gene_id, 'ambiguous-peak', 'ambiguous', 'symbol+transcript'))
    result = resolve_tss(target, organism, strategy, fantom, transcripts)
    assert result.status == 'identity_ambiguous'
    assert result.fallback_reason is None
    assert not result.selected_sites


def test_unknown_identity_status_is_a_data_error(selection_inputs):
    organism, target, strategy, fantom, transcripts = selection_inputs
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute("UPDATE fantom_gene_peaks SET status='corrupt'")
    result = resolve_tss(target, organism, strategy, fantom, transcripts)
    assert result.status == 'identity_data_unavailable'
    assert result.fallback_reason is None


def test_fantom_mapping_failure_never_triggers_fallback(selection_inputs):
    organism, target, strategy, fantom, transcripts = selection_inputs
    with sqlite3.connect(fantom.database_path) as connection:
        connection.execute("UPDATE peaks SET liftover_status='unmapped'")
    result = resolve_tss(target, organism, strategy, fantom, transcripts)
    assert result.status == 'invalid_tss_mapping'
    assert not result.selected_sites
    assert result.fallback_reason is None
    assert result.attempts[0] == ('fantom5', 'invalid_tss_mapping')
    result = resolve_tss(
        target, organism, strategy.model_copy(update={'allow_tss_fallback': False}), fantom, transcripts,
    )
    assert result.status == "invalid_tss_mapping"
    assert result.fallback_reason is None


def test_invalid_expression_is_not_low_activity(selection_inputs):
    organism, target, strategy, fantom, transcripts = selection_inputs
    matrix = np.load(fantom.matrix_path)
    matrix[:] = np.inf
    np.save(fantom.matrix_path, matrix)
    result = resolve_tss(target, organism, strategy, fantom, transcripts)
    assert result.status == "invalid_expression_evidence"
    assert result.fallback_reason is None
    assert not result.selected_sites


def test_mapping_failure_with_invalid_expression_remains_blocked(selection_inputs):
    organism, target, strategy, fantom, transcripts = selection_inputs
    with sqlite3.connect(fantom.database_path) as connection:
        connection.execute("UPDATE peaks SET liftover_status='unmapped'")
    matrix = np.load(fantom.matrix_path)
    matrix[:] = np.inf
    np.save(fantom.matrix_path, matrix)
    result = resolve_tss(target, organism, strategy, fantom, transcripts)
    assert result.status == 'invalid_expression_evidence'
    assert result.fallback_reason is None
    assert not result.selected_sites


@pytest.mark.parametrize('failure', ['activity', 'identity', 'mapping'])
@pytest.mark.parametrize('generic', ['canonical', 'none', 'missing_resource'])
def test_existing_annotation_failures_do_not_consult_generic_sources(selection_inputs, failure, generic, monkeypatch):
    from app.design.pipeline import _target_evidence_result
    from app.design.results import TssEvidenceResult

    organism, target, strategy, fantom, transcripts = selection_inputs
    if failure == 'identity':
        with sqlite3.connect(transcripts.database_path) as connection:
            connection.execute("UPDATE fantom_gene_peaks SET status='ambiguous'")
    elif failure == 'mapping':
        with sqlite3.connect(fantom.database_path) as connection:
            connection.execute("UPDATE peaks SET liftover_status='unmapped'")
    else:
        strategy = strategy.model_copy(update={'minimum_tpm': 10000.0})
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute("DELETE FROM transcript_tss WHERE source='mane_select'")
        if generic == 'none':
            connection.execute('DELETE FROM transcript_tss')
        elif generic == 'missing_resource':
            connection.execute("DELETE FROM transcript_tss_sources WHERE source='mane_select'")
    def unexpected_generic_lookup(*args):
        pytest.fail('Existing FANTOM annotation must not trigger generic lookup')

    monkeypatch.setattr(transcripts, 'select', unexpected_generic_lookup)
    result = resolve_tss(target, organism, strategy, fantom, transcripts)
    assert result.fallback_reason is None
    assert result.status == {
        'activity': 'no_active_tss', 'identity': 'identity_ambiguous', 'mapping': 'invalid_tss_mapping',
    }[failure]
    assert not result.selected_sites
    if failure == 'identity':
        assert result.identity_conflicts and result.context_name
        assert result.attempts[0] == ('fantom5', 'identity_ambiguous')
    evidence = _target_evidence_result(result)
    restored = TssEvidenceResult.model_validate_json(evidence.model_dump_json())
    assert restored.fallback_reason == result.fallback_reason
    assert restored.identity_conflicts == result.identity_conflicts
    assert restored.selection_attempts == result.attempts


def test_identity_failure_still_validates_expression_context(selection_inputs):
    organism, target, strategy, fantom, transcripts = selection_inputs
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute("UPDATE fantom_gene_peaks SET status='ambiguous'")
    with pytest.raises(LookupError):
        resolve_tss(target, organism, strategy.model_copy(update={'context_id': 'missing'}), fantom, transcripts)


def test_missing_annotation_can_reach_canonical_or_exhaust_annotation(selection_inputs):
    organism, target, strategy, fantom, transcripts = selection_inputs
    with sqlite3.connect(fantom.database_path) as connection:
        connection.execute("DELETE FROM peaks")
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute("DELETE FROM transcript_tss WHERE source='mane_select'")
    result = resolve_tss(target, organism, strategy, fantom, transcripts)
    assert result.selected_sites[0].source == "gencode_canonical"
    assert result.fallback_reason == "FANTOM_ANNOTATION_MISSING"
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute("DELETE FROM transcript_tss")
    exhausted = resolve_tss(target, organism, strategy, fantom, transcripts)
    assert exhausted.status == "no_usable_annotation"
    assert exhausted.fallback_reason == "FANTOM_ANNOTATION_MISSING"


@pytest.mark.parametrize("canonical", [False, True])
@pytest.mark.parametrize('failure', ['missing', 'activity', 'identity', 'mapping'])
def test_mouse_fallback_requires_missing_annotation(reference_data_dir, canonical, failure):
    registry = ReferenceRegistry(reference_data_dir)
    database = registry.file_for("annotation.gencode", "query_database")
    install_catalog(database)
    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE transcript_tss SET gene_id='ENSMUSG00000053093' WHERE species='mouse'"
        )
        if canonical:
            connection.execute("DELETE FROM transcript_tss WHERE source='refseq_select'")
        if failure == 'identity':
            connection.execute("UPDATE fantom_gene_peaks SET status='ambiguous' WHERE species='mouse'")
    if failure == 'mapping':
        with sqlite3.connect(registry.file_for('expression.fantom5', 'query_database')) as connection:
            connection.execute("UPDATE peaks SET liftover_status='unmapped' WHERE species='mouse'")
    if failure == 'missing':
        with sqlite3.connect(registry.file_for('expression.fantom5', 'query_database')) as connection:
            connection.execute("DELETE FROM peaks WHERE species='mouse'")
    payload = valid_payload()
    payload["organism"] = {"species": "mouse", "assembly": "mm10"}
    payload["targets"][0].update(
        input_value="Myh7", gene_id="ENSMUSG00000053093", gene_symbol="Myh7", species="mouse", tax_id=10090
    )
    payload["strategy"].update(
        context_id="mouse:cardiomyocyte-abcd1234", minimum_cage_activity=10000.0 if failure == 'activity' else 1.0,
    )
    data = DesignInput.model_validate({key: payload[key] for key in ("organism", "experiment", "targets", "strategy")})
    report = analyze_preflight(data, PreflightResourcePaths(
        gene_catalog=database,
        fantom_catalog=registry.file_for("expression.fantom5", "query_database"),
        human_expression_matrix=None,
        mouse_expression_matrix=registry.file_for("expression.fantom5", "mouse_tpm_matrix"),
    ))
    if failure == 'missing':
        assert report.blocker_count == 0
        assert report.targets[0].source == ("ensembl_canonical" if canonical else "refseq_select")
        assert report.targets[0].fallback_reason == 'FANTOM_ANNOTATION_MISSING'
        assert "GENERIC_TSS_FALLBACK" in report.required_warning_codes
    else:
        assert report.blocker_count == 1
        assert report.targets[0].source is None
        assert report.targets[0].fallback_reason is None
        assert report.targets[0].issue_code == {
            'activity': 'NO_ACTIVE_TSS', 'identity': 'FANTOM_IDENTITY_AMBIGUOUS',
            'mapping': 'FANTOM_TSS_MAPPING_INVALID',
        }[failure]
        assert 'GENERIC_TSS_FALLBACK' not in report.required_warning_codes


def test_absent_fantom_annotation_uses_generic_without_expression_metrics(selection_inputs):
    organism, target, strategy, fantom, transcripts = selection_inputs
    with sqlite3.connect(fantom.database_path) as connection:
        connection.execute("DELETE FROM peaks")
    result = resolve_tss(target, organism, strategy, fantom, transcripts)
    assert result.status == "selected"
    assert result.fallback_reason == "FANTOM_ANNOTATION_MISSING"
    site = result.selected_sites[0]
    assert site.source == "mane_select"
    assert site.transcript_id == "TX_TEST.1"
    assert site.median_tpm is site.detection_fraction is site.promoter_usage_fraction is None
    assert not site.context_specific
    assert (
        resolve_tss(
            target, organism, strategy.model_copy(update={"allow_tss_fallback": False}), fantom, transcripts
        ).status
        == "no_annotated_peak"
    )


@pytest.mark.parametrize(
    "species,assembly,primary,canonical",
    [
        ("human", "hg38", "mane_select", "gencode_canonical"),
        ("mouse", "mm10", "refseq_select", "ensembl_canonical"),
    ],
)
def test_primary_and_canonical_source_order(selection_inputs, species, assembly, primary, canonical):
    _, target, _, _, transcripts = selection_inputs
    organism = Organism(species=species, assembly=assembly)
    if species == "mouse":
        target = target.model_copy(update={"gene_id": "ENSMUSG_TEST"})
    assert transcripts.select(organism, target).record.source == primary
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute("UPDATE transcript_tss SET status='unmapped_contig' WHERE source=?", (primary,))
    selected = transcripts.select(organism, target)
    assert selected.record.source == canonical
    assert selected.attempts == ((primary, "unmapped_contig"), (canonical, "selected"))
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute("DELETE FROM transcript_tss WHERE source=?", (canonical,))
    assert transcripts.select(organism, target).record is None


def test_ambiguous_transcripts_are_not_selected_arbitrarily(selection_inputs):
    organism, target, _, _, transcripts = selection_inputs
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute("INSERT INTO transcript_tss SELECT * FROM transcript_tss WHERE source='mane_select'")
    result = transcripts.select(organism, target)
    assert result.record.source == "gencode_canonical"
    assert result.attempts[0] == ("mane_select", "ambiguous")


def test_missing_source_is_resource_failure_not_gene_absence(selection_inputs):
    organism, target, strategy, fantom, transcripts = selection_inputs
    with sqlite3.connect(fantom.database_path) as connection:
        connection.execute("DELETE FROM peaks")
    with sqlite3.connect(transcripts.database_path) as connection:
        connection.execute("DELETE FROM transcript_tss_sources WHERE source='mane_select'")
    assert resolve_tss(target, organism, strategy, fantom, transcripts).status == "fallback_data_unavailable"


def test_invalid_context_and_custom_bed_never_use_generic(selection_inputs):
    organism, target, strategy, fantom, transcripts = selection_inputs
    with pytest.raises(LookupError):
        resolve_tss(target, organism, strategy.model_copy(update={"context_id": "missing"}), fantom, transcripts)
    custom = strategy.model_copy(
        update={"tss_policy": TssPolicy.USER_DEFINED, "custom_tss_bed": "chr14\t200\t201\tMYH7\t.\t-"}
    )
    result = resolve_tss(target, organism, custom, fantom, transcripts)
    assert result.selected_sites[0].source == "user_defined"
    assert result.fallback_reason is None
    # A user-supplied BED without this gene is not missing FANTOM annotation.
    result = resolve_tss(
        target,
        organism,
        custom.model_copy(update={"custom_tss_bed": "chr14\t200\t201\tOTHER\t.\t-"}),
        fantom,
        transcripts,
    )
    assert not result.selected_sites
    assert result.fallback_reason is None


@pytest.mark.parametrize("missing", [True, False])
def test_preflight_shares_resolution_and_only_warns_for_missing_annotation(selection_inputs, missing):
    organism, target, strategy, fantom, transcripts = selection_inputs
    payload = valid_payload()
    if missing:
        with sqlite3.connect(fantom.database_path) as connection:
            connection.execute("DELETE FROM peaks")
    else:
        payload["strategy"]["minimum_tpm"] = 10000.0
        strategy = strategy.model_copy(update={"minimum_tpm": 10000.0})
    data = DesignInput.model_validate({key: payload[key] for key in ("organism", "experiment", "targets", "strategy")})
    paths = PreflightResourcePaths(transcripts.database_path, fantom.database_path, fantom.matrix_path, None)
    report = analyze_preflight(data, paths)
    selected = resolve_tss(target, organism, strategy, fantom, transcripts)
    if missing:
        assert report.blocker_count == 0
        assert report.targets[0].source == selected.selected_sites[0].source
        assert report.targets[0].fallback_reason == "FANTOM_ANNOTATION_MISSING"
        assert "GENERIC_TSS_FALLBACK" in report.required_warning_codes
    else:
        assert report.blocker_count == 1
        assert selected.status == 'no_active_tss'
        assert report.targets[0].source is None
        assert report.targets[0].issue_code == 'NO_ACTIVE_TSS'
        assert report.targets[0].fallback_reason is None
        assert report.skipped_targets[0].issue_code == 'NO_ACTIVE_TSS'
        assert "GENERIC_TSS_FALLBACK" not in report.required_warning_codes
    assert len(report.required_warning_codes) == len(set(report.required_warning_codes))
