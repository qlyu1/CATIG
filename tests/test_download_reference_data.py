import gzip
import hashlib
import io
import json

import pytest

from scripts import download_reference_data as module


class Response(io.BytesIO):
    def __init__(self, body, status=200, **headers):
        super().__init__(body)
        self.status = status
        self.headers = {'Content-Length': str(len(body)), **headers}


@pytest.fixture
def source():
    return {'role': 'example', 'group': 'core', 'path': 'genomes/example.fa',
            'url': 'https://example.org/example.fa', 'version': '1',
            'sha256': hashlib.sha256(b'>chr1\nACGT\n').hexdigest()}


def test_download_and_verified_cache(tmp_path, monkeypatch, source):
    calls = []
    def request(*args, **kwargs):
        calls.append(args)
        return Response(b'>chr1\nACGT\n')
    monkeypatch.setattr(module, 'urlopen', request)
    record = module.download(source, tmp_path, None)
    assert module.download(source, tmp_path, record) == record
    assert len(calls) == 1
    assert record['checksum_basis'] == 'catalog'
    assert (tmp_path / source['path']).read_bytes() == b'>chr1\nACGT\n'


@pytest.mark.parametrize('payload', [b'<html>not found</html>', b'changed', b''])
def test_failed_refresh_preserves_previous_file(tmp_path, monkeypatch, source, payload):
    target = tmp_path / source['path']
    target.parent.mkdir()
    target.write_bytes(b'previous file')
    monkeypatch.setattr(module, 'urlopen', lambda *a, **k: Response(payload))
    with pytest.raises(RuntimeError):
        module.download(source, tmp_path, None, refresh=True, attempts=1)
    assert target.read_bytes() == b'previous file'


def test_resume_with_matching_validator(tmp_path, monkeypatch, source):
    target = tmp_path / source['path']
    target.parent.mkdir()
    target.with_name(target.name + '.part').write_bytes(b'>chr1\n')
    module.atomic_json(target.with_name(target.name + '.part.json'), {'url': source['url'], 'etag': 'version1'})
    def request(req, **kwargs):
        assert req.get_header('Range') == 'bytes=6-'
        assert req.get_header('If-range') == 'version1'
        return Response(b'ACGT\n', status=206, **{'Content-Range': 'bytes 6-10/11', 'ETag': 'version1'})
    monkeypatch.setattr(module, 'urlopen', request)
    module.download(source, tmp_path, None)
    assert target.read_bytes() == b'>chr1\nACGT\n'


def test_server_ignoring_range_restarts(tmp_path, monkeypatch, source):
    target = tmp_path / source['path']
    target.parent.mkdir()
    target.with_name(target.name + '.part').write_bytes(b'partial')
    module.atomic_json(target.with_name(target.name + '.part.json'), {'url': source['url']})
    monkeypatch.setattr(module, 'urlopen', lambda *a, **k: Response(b'>chr1\nACGT\n'))
    module.download(source, tmp_path, None)
    assert target.read_bytes() == b'>chr1\nACGT\n'


def test_retry_incomplete_response(tmp_path, monkeypatch, source):
    responses = iter([Response(b'>chr1\n', **{'Content-Length': '11', 'ETag': 'v1'}),
                      Response(b'ACGT\n', 206, **{'Content-Range': 'bytes 6-10/11', 'ETag': 'v1'})])
    monkeypatch.setattr(module, 'urlopen', lambda *a, **k: next(responses))
    monkeypatch.setattr(module.time, 'sleep', lambda _: None)
    module.download(source, tmp_path, None, attempts=2)
    assert (tmp_path / source['path']).read_bytes() == b'>chr1\nACGT\n'


def test_unrecorded_dynamic_file_requires_explicit_refresh(tmp_path, source):
    source.pop('sha256')
    target = tmp_path / source['path']
    target.parent.mkdir()
    target.write_text('unrecorded')
    with pytest.raises(ValueError, match='--refresh'):
        module.download(source, tmp_path, None)


def test_bad_gzip_rejected_without_expected_hash(tmp_path, monkeypatch, source):
    source.pop('sha256')
    source['path'] += '.gz'
    monkeypatch.setattr(module, 'urlopen', lambda *a, **k: Response(gzip.compress(b'data')[:-4]))
    with pytest.raises(RuntimeError, match='gzip'):
        module.download(source, tmp_path, None, attempts=1)
    assert not (tmp_path / source['path']).exists()


def test_path_escape_rejected(tmp_path, source):
    source['path'] = '../outside'
    with pytest.raises(ValueError, match='Unsafe'):
        module.download(source, tmp_path, None)


def test_temp_symlink_rejected(tmp_path, source):
    target = tmp_path / source['path']
    target.parent.mkdir()
    outside = tmp_path / 'protected'
    outside.write_text('keep')
    target.with_name(target.name + '.part').symlink_to(outside)
    with pytest.raises(ValueError, match='symbolic'):
        module.download(source, tmp_path, None)
    assert outside.read_text() == 'keep'


def test_shipped_catalog_complete_and_dry_run_has_no_side_effects(tmp_path, capsys):
    from scripts.reference_tss import REQUIRED_ROLES
    catalog = module.load_catalog(module.CATALOG, 'linux.x86_64')
    sources = catalog['sources']
    assert set(REQUIRED_ROLES) <= {s['role'] for s in sources if s['group'] == 'tss'}
    assert len([s for s in sources if s['group'] == 'fantom']) == 6
    assert len([s for s in sources if s['group'] == 'identifiers']) == 4
    assert all(s.get('sha256') for s in sources if s['role'].startswith('crispritz_'))
    args = module.parser().parse_args(['--list', '--raw-dir', str(tmp_path / 'absent')])
    module.run(args)
    assert not (tmp_path / 'absent').exists()
    assert 'hg38.fa.gz' in capsys.readouterr().out


def test_inventory_is_saved_after_each_success(tmp_path, monkeypatch, source):
    catalog = tmp_path / 'catalog.json'
    second = {**source, 'path': 'second.fa', 'role': 'second'}
    catalog.write_text(json.dumps({'schema_version': 1, 'kind': 'reference_download_catalog',
                                  'sources': [source, second]}))
    responses = iter([Response(b'>chr1\nACGT\n'), Response(b'bad')])
    monkeypatch.setattr(module, 'urlopen', lambda *a, **k: next(responses))
    args = module.parser().parse_args(['--catalog', str(catalog), '--raw-dir', str(tmp_path / 'raw'), '--retries', '0'])
    with pytest.raises(RuntimeError):
        module.run(args)
    inventory = json.loads((tmp_path / 'raw/download-inventory.json').read_text())
    assert len(inventory['sources']) == 1
    assert inventory['sources'][0]['role'] == 'example'


def test_pinned_download_uses_fallback_after_network_failure(tmp_path, monkeypatch, source):
    source['fallback_urls'] = ['https://api.github.com/example']
    calls = []
    def request(req, **kwargs):
        calls.append(req.full_url)
        if len(calls) == 1:
            raise OSError('primary unavailable')
        assert req.get_header('Accept') == 'application/vnd.github.raw+json'
        return Response(b'>chr1\nACGT\n')
    monkeypatch.setattr(module, 'urlopen', request)
    monkeypatch.setattr(module.time, 'sleep', lambda _: None)
    record = module.download(source, tmp_path, None, attempts=2)
    assert calls == [source['url'], source['fallback_urls'][0]]
    assert record['url'] == source['fallback_urls'][0]
    assert record['sha256'] == source['sha256']


@pytest.mark.parametrize('headers,body', [
    ({'Content-Range': 'bytes 6-10/11', 'ETag': 'changed'}, b'ACGT\n'),
    ({'Content-Range': 'bytes 6-8/11', 'ETag': 'v1'}, b'ACG'),
])
def test_invalid_resume_restarts_dynamic_payload(tmp_path, monkeypatch, source, headers, body):
    source.pop('sha256')
    target = tmp_path / source['path']
    target.parent.mkdir()
    target.with_name(target.name + '.part').write_bytes(b'>chr1\n')
    module.atomic_json(target.with_name(target.name + '.part.json'), {'url': source['url'], 'etag': 'v1'})
    calls = []
    def request(req, **kwargs):
        calls.append(req)
        if len(calls) == 1:
            return Response(body, status=206, **headers)
        assert req.get_header('Range') is None
        return Response(b'>chr1\nACGT\n')
    monkeypatch.setattr(module, 'urlopen', request)
    monkeypatch.setattr(module.time, 'sleep', lambda _: None)
    module.download(source, tmp_path, None, attempts=2)
    assert target.read_bytes() == b'>chr1\nACGT\n'


def test_cached_tool_restores_execute_permission(tmp_path, monkeypatch, source):
    source['executable'] = True
    monkeypatch.setattr(module, 'urlopen', lambda *a, **k: Response(b'>chr1\nACGT\n'))
    record = module.download(source, tmp_path, None)
    target = tmp_path / source['path']
    target.chmod(0o644)
    module.download(source, tmp_path, record)
    assert target.stat().st_mode & 0o111
