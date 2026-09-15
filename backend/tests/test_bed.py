import pytest

from app.design.bed import parse_tss_bed, validate_bed_coordinates
from app.design.models import DesignInput, RegulatoryStrategy
from app.design.preflight import PreflightResourcePaths, analyze_preflight
from app.resources import ReferenceRegistry
from tests.factories import valid_payload


@pytest.mark.parametrize('bed', ['chr1 1 2 GENE', 'chr1 1 2 GENE . ?', 'chr1 -1 2 GENE . +', 'chr1 2 2 GENE . -'])
def test_invalid_bed_is_rejected_at_the_request_boundary(bed):
    with pytest.raises(ValueError):
        RegulatoryStrategy(context_id='test', tss_policy='user_defined_tss', custom_tss_bed=bed)


def test_intervals_require_a_real_contig_and_fit_its_length():
    assert parse_tss_bed('chr1 1 10 GENE . -')[0].strand == '-'
    validate_bed_coordinates('chr1 1 10 GENE . -', {'chr1': 10})
    for text in ['chr2 1 2 GENE . -', 'chr1 1 11 GENE . +']:
        with pytest.raises(ValueError):
            validate_bed_coordinates(text, {'chr1': 10})


@pytest.mark.parametrize(('bed', 'missing_index', 'expected_code'), [
    ('chrNOTREAL 100 101 MYH7 . -', False, 'CUSTOM_TSS_INVALID'),
    ('chr14 999999999 1000000000 MYH7 . -', False, 'CUSTOM_TSS_INVALID'),
    ('chr14 100 101 MYH7 . -', True, 'CUSTOM_TSS_REFERENCE_UNAVAILABLE'),
])
def test_preflight_blocks_invalid_or_unverifiable_coordinates(reference_data_dir, bed, missing_index, expected_code):
    registry = ReferenceRegistry(reference_data_dir)
    payload = valid_payload()
    payload['strategy'] = {**payload['strategy'], 'tss_policy':'user_defined_tss', 'custom_tss_bed':bed}
    data = DesignInput.model_validate({k:payload[k] for k in ('organism','experiment','targets','strategy')})
    paths = PreflightResourcePaths(
        registry.file_for('annotation.gencode','query_database'),
        registry.file_for('expression.fantom5','query_database'),
        registry.file_for('expression.fantom5','human_tpm_matrix'), None,
        None if missing_index else registry.file_for('genome.human.hg38','fai'), None,
    )
    result = analyze_preflight(data, paths)
    assert result.blocker_count == 1
    assert result.findings[0].code == expected_code
    assert result.targets[0].readiness == 'blocked'
