from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from app.design.models import DesignSpecification
from app.design.result_index import (
    read_gene_detail, read_gene_page, read_overview, write_result_csv, write_result_index,
)
from app.design.results import DesignResultDocument
from tests.factories import valid_payload


def documents(count=1):
    payload = valid_payload()
    payload['experiment']['mode'] = 'CRISPR-KO'
    payload['strategy'] = {'kind': 'knockout', 'transcript_policy': 'all_coding_transcripts'}
    payload['targets'] = [dict(payload['targets'][0], gene_id=f'GENE_{i}', gene_symbol=f'Gene{i}',
                               input_value='=HYPERLINK("https://example.org")' if i == 0 else f'Gene{i}') for i in range(count)]
    payload['skipped_targets'] = [{'gene_id': 'SKIPPED', 'gene_symbol': 'Skipped', 'issue_code': 'NO_CODING_CDS'}]
    specification = DesignSpecification.model_validate(payload)
    guide = {
        'id': 'guide_first', 'sequence': 'ACGTACGTACGTACGTACGT', 'pam': 'TGG', 'strand': '-', 'contig': 'chr1',
        'protospacer_start_0based': 100, 'protospacer_end_0based': 120, 'cut_position_0based': 103,
        'targeting_context': {'kind': 'cds', 'transcript_ids': ['TX1'], 'transcript_coverage_fraction': 1,
                              'relative_cds_position': 0.2, 'cds_region': 'early', 'last_exon_fraction': 0, 'position_score': 1},
        'gc_fraction': 0.5, 'sequence_activity_score': 0, 'local_rank_score': 0, 'local_rank': 1,
        'hard_filter_pass': True, 'specificity': None, 'final_rank_score': 0, 'decision': 'selected',
        'selection_rank': 1, 'reason_codes': [],
    }
    genes = [{
        'gene_id': f'GENE_{i}', 'gene_symbol': f'Gene{i}', 'status': 'partial', 'failure_code': 'GUIDE_QUOTA_NOT_MET',
        'candidate_count': 3, 'eligible_candidate_count': 2, 'shortlist_count': 2, 'selected_guide_count': 1,
        'target_evidence': {'kind': 'cds', 'transcript_policy': 'all_coding_transcripts',
                            'selection_method': 'all_coding_transcripts', 'annotated_transcript_count': 1,
                            'coding_transcript_count': 1, 'selected_transcripts': []},
        # Source order deliberately differs from final selection order.
        'guides': [dict(guide, id='backup', decision='backup', selection_rank=None, backup_rank=1),
                   dict(guide, id='rejected', decision='rejected', selection_rank=None), guide],
    } for i in range(count)]
    result = DesignResultDocument.model_validate({
        'task_id': 'tsk_0123456789abcdef', 'scientific_status': 'partial',
        'algorithm_profile_id': 'contexttss-crispr-v2', 'algorithm_profile_version': '0.6.0', 'reference_release_id': 'test-release',
        'summary': {'target_count': count, 'designed_target_count': 0, 'partial_target_count': count,
                    'failed_target_count': 0, 'candidate_count': count * 3, 'shortlist_count': count * 2,
                    'selected_guide_count': count, 'coverage_fraction': 1, 'qc_status': 'review'},
        'off_target': {'status': 'not_run', 'maximum_mismatches': 3, 'searched_guide_count': 0},
        'limitations': [], 'genes': genes, 'skipped_targets': payload['skipped_targets'],
    })
    return specification, result


def test_large_result_queries_are_bounded_and_keep_skips(tmp_path):
    specification, result = documents(10000)
    index = tmp_path / 'index.sqlite3'
    write_result_index(index, specification, result)
    overview = read_overview(index)
    assert overview.checked_target_count == 10001 and overview.skipped_target_count == 1
    page = read_gene_page(index, query='', status='all', page=50, page_size=20)
    assert page.total == 10001 and len(page.items) == 20 and page.items[0].gene_id == 'GENE_980'
    assert len(page.model_dump_json()) < 20000
    assert 'guides' not in page.items[0].model_dump()
    assert read_gene_page(index, query='gene9999', status='partial', page=1, page_size=20).total == 1
    assert read_gene_page(index, query='%', status='all', page=1, page_size=20).total == 0
    assert read_gene_page(index, query="' OR 1=1 --", status='all', page=1, page_size=20).total == 0
    assert read_gene_page(index, query='', status='all', page=99999, page_size=20).items == []
    detail = read_gene_detail(index, 'GENE_0')
    assert [guide.decision for guide in detail.guides] == ['selected', 'backup']


def test_csv_is_complete_ranked_safe_and_preserves_zero_and_coordinates(tmp_path):
    specification, result = documents(2)
    index = tmp_path / 'index.sqlite3'
    write_result_index(index, specification, result)
    for kind, include_backups, count in [('genes', False, 3), ('guides', False, 2), ('guides', True, 4)]:
        output = tmp_path / f'{kind}-{include_backups}.csv'
        write_result_csv(index, output, kind=kind, include_backups=include_backups)
        assert output.read_bytes().startswith(b'\xef\xbb\xbf')
        with output.open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == count
        assert rows[0]['input_id'].startswith("'=HYPERLINK")
        assert 'mit_score' not in rows[0] and 'grna_seq' not in rows[0]
        if kind == 'genes':
            assert rows[0]['guide_id'] == 'guide_first'
            assert rows[-1]['status'] == 'skipped' and rows[-1]['spacer_20nt'] == ''
            assert rows[-1]['input_id'] == ''  # Absent original input is not invented.
        else:
            assert rows[0]['strand'] == '-'
            assert rows[0]['protospacer_start_0based'] == '100'
            assert rows[0]['protospacer_end_0based_exclusive'] == '120'
            assert float(rows[0]['final_rank_score']) == 0
            assert rows[0]['specificity_status'] == 'not_assessed' and rows[0]['cfd_specificity_score'] == ''
            assert rows[0]['transcript_ids'] == 'TX1' and rows[0]['tss_source'] == ''


def test_cached_integrity_verification_detects_modified_artifact(tmp_path):
    from app.db import DesignTaskRecord, TaskArtifactRecord
    from app.tasks.artifacts import ArtifactPayload, publish_artifacts
    from app.tasks.result_queries import get_result_index
    from app.tasks.service import TaskServiceError

    specification, result = documents()
    task = DesignTaskRecord(public_id=result.task_id, specification=specification.model_dump(mode='json'),
                            specification_checksum='a' * 64)
    registrations = publish_artifacts(tmp_path, task, (ArtifactPayload('result', 'result', 'result.json',
                                                                       'application/json', result.model_dump_json().encode()),))
    artifacts = [TaskArtifactRecord(artifact_key=r.artifact_key, relative_path=r.relative_path, filename=r.filename,
                                    sha256=r.sha256, size_bytes=r.size_bytes) for r in registrations]
    first = get_result_index(tmp_path, task, artifacts)
    assert get_result_index(tmp_path, task, artifacts) == first
    path = tmp_path / 'tasks' / task.public_id / artifacts[0].relative_path
    payload = json.loads(path.read_text())
    payload['task_id'] = 'tsk_abcdef0123456789'
    path.write_text(json.dumps(payload))
    with pytest.raises(TaskServiceError) as error:
        get_result_index(tmp_path, task, artifacts)
    assert error.value.code == 'ARTIFACT_UNAVAILABLE'
    with pytest.raises(TaskServiceError) as empty:
        get_result_index(tmp_path, task, [])
    assert empty.value.code == 'TASK_RESULT_NOT_READY'


def test_pool_qc_failures_are_in_drawer_but_not_selected_or_backup_exports(tmp_path):
    specification, result = documents()
    original = result.genes[0]
    guides = tuple(g.model_copy(update={'shortlist_rank': rank})
                   for rank, g in enumerate(original.guides, 1))
    extra = guides[0].model_copy(update={'id': 'eligible', 'decision': 'eligible', 'backup_rank': None,
                                        'qc_passed': True, 'shortlist_rank': 4})
    outside = guides[0].model_copy(update={'id': 'outside', 'decision': 'not_assessed', 'backup_rank': None,
                                          'shortlist_rank': None})
    gene = original.model_copy(update={'guides': (*guides, extra, outside),
                                       'position_windows': {'standard': (-50, 300)}})
    result = result.model_copy(update={'genes': (gene,)})
    index = tmp_path / 'index.sqlite3'
    write_result_index(index, specification, result)
    detail = read_gene_detail(index, gene.gene_id)
    assert {g.id for g in detail.guides} == {'guide_first', 'backup', 'rejected', 'eligible'}
    assert detail.position_windows == {'standard': (-50, 300)}
    assert next(g for g in detail.guides if g.id == 'eligible').qc_passed is True
    for include_backups in (False, True):
        output = tmp_path / f'details-{include_backups}.csv'
        write_result_csv(index, output, kind='guides', include_backups=include_backups)
        with output.open(encoding='utf-8-sig') as stream:
            rows = list(csv.DictReader(stream))
        assert {row['guide_id'] for row in rows} == ({'guide_first', 'backup'} if include_backups else {'guide_first'})
        assert all(row['mit_specificity_score'] == '' for row in rows)
