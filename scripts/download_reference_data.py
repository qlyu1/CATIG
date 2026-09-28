#!/usr/bin/env python3
"""Download CATIG reference inputs. Standard library only; no runtime data is modified."""
from __future__ import annotations

import argparse
import fcntl
import gzip
import hashlib
from http.client import IncompleteRead
import json
import os
import platform
import re
import tempfile
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'scripts/data/sources.json'
CHUNK = 1024 * 1024
GROUPS = ('all', 'core', 'fantom', 'tss', 'identifiers', 'tools')


def digest(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, prefix='.' + path.name,
                                     suffix='.tmp', encoding='utf-8', delete=False) as stream:
        pending = Path(stream.name)
        try:
            json.dump(payload, stream, indent=2, ensure_ascii=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            pending.unlink(missing_ok=True)
            raise
    try:
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def contained(root: Path, name: str) -> Path:
    relative = Path(name)
    target = (root / relative).resolve()
    if relative.is_absolute() or '..' in relative.parts or not target.is_relative_to(root.resolve()):
        raise ValueError(f'Unsafe download path: {name}')
    return target


def host_platform() -> str:
    pair = (platform.system(), platform.machine().lower())
    names = {('Linux', 'x86_64'): 'linux.x86_64', ('Linux', 'aarch64'): 'linux.aarch64',
             ('Darwin', 'arm64'): 'macOSX.arm64', ('Darwin', 'x86_64'): 'macOSX.x86_64'}
    if pair not in names:
        raise ValueError(f'Unsupported preparation host: {pair}; use Linux or macOS')
    return names[pair]


def load_catalog(path: Path, host: str) -> dict:
    catalog = json.loads(path.read_text())
    if catalog.get('schema_version') != 1 or catalog.get('kind') != 'reference_download_catalog':
        raise ValueError('Unsupported download catalog')
    paths, roles = set(), set()
    for item in catalog['sources']:
        if item['path'] in paths or item['role'] in roles:
            raise ValueError('Duplicate source path or role')
        contained(ROOT, item['path'])
        paths.add(item['path'])
        roles.add(item['role'])
        item['url'] = item['url'].replace('{platform}', host)
        if any(not url.startswith('https://') for url in [item['url'], *item.get('fallback_urls', [])]) or item['group'] not in GROUPS[1:]:
            raise ValueError(f'Invalid source: {item["role"]}')
        if item.get('sha256') and not re.fullmatch('[0-9a-f]{64}', item['sha256']):
            raise ValueError(f'Invalid SHA-256: {item["role"]}')
    return catalog


def check_payload(path: Path, item: dict) -> str:
    if path.stat().st_size == 0:
        raise ValueError('Empty download')
    if item.get('size_bytes') is not None and path.stat().st_size != item['size_bytes']:
        raise ValueError(f'Size mismatch: {item["path"]}')
    checksum = digest(path)
    if item.get('sha256') and checksum != item['sha256']:
        raise ValueError(f'SHA-256 mismatch: {item["path"]}')
    with path.open('rb') as stream:
        prefix = stream.read(512).lstrip().lower()
    if prefix.startswith((b'<!doctype html', b'<html')):
        raise ValueError(f'Server returned HTML instead of data: {item["path"]}')
    if item['path'].endswith('.gz'):
        try:
            with gzip.open(path, 'rb') as stream:
                while stream.read(CHUNK):
                    pass
        except (gzip.BadGzipFile, EOFError, zlib.error) as error:
            raise ValueError(f'Invalid gzip payload: {item["path"]}') from error
    return checksum


def transfer(item: dict, target: Path, *, timeout: float, attempts: int) -> tuple[str, dict]:
    """Resume only a pinned payload or one guarded by an HTTP validator."""
    part = target.with_name(target.name + '.part')
    state_path = target.with_name(target.name + '.part.json')
    if part.is_symlink() or state_path.is_symlink():
        raise ValueError('Download temporary files must not be symbolic links')
    urls = [item['url'], *item.get('fallback_urls', [])]
    for attempt in range(attempts):
        try:
            url = urls[min(attempt, len(urls) - 1)]
            state = json.loads(state_path.read_text()) if state_path.exists() else {}
            size = part.stat().st_size if part.exists() else 0
            validator = state.get('etag') or state.get('last_modified')
            resume = size > 0 and state.get('url') == url and bool(validator or item.get('sha256'))
            headers = {'User-Agent': 'CATIG-reference-preparation/1', 'Accept-Encoding': 'identity',
                       'Accept': 'application/vnd.github.raw+json'}
            if resume:
                headers['Range'] = f'bytes={size}-'
                if validator:
                    headers['If-Range'] = validator
            with urlopen(Request(url, headers=headers), timeout=timeout) as response:
                status = response.status
                if status not in (200, 206):
                    raise ValueError(f'Unexpected HTTP status: {status}')
                append = resume and status == 206
                if status == 206:
                    content_range = response.headers.get('Content-Range', '')
                    match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', content_range)
                    if not append or not match or int(match[1]) != size or int(match[2]) != int(match[3]) - 1:
                        raise ValueError('Invalid HTTP resume range')
                    if validator and (response.headers.get('ETag') or response.headers.get('Last-Modified')) != validator:
                        raise ValueError('Remote file changed during resume')
                state = {'url': url, 'etag': response.headers.get('ETag'),
                         'last_modified': response.headers.get('Last-Modified')}
                atomic_json(state_path, state)
                expected = response.headers.get('Content-Length')
                received = 0
                with part.open('ab' if append else 'wb') as output:
                    while chunk := response.read(CHUNK):
                        output.write(chunk)
                        received += len(chunk)
                if expected is not None and received != int(expected):
                    raise OSError('Incomplete HTTP response')
                if status == 206 and received != int(match[3]) - size:
                    raise OSError('Incomplete HTTP resume response')
            checksum = check_payload(part, item)
            return checksum, state
        except (OSError, URLError, ValueError, EOFError, IncompleteRead) as error:
            # A corrupt/changed response must restart, not append to invalid bytes.
            if isinstance(error, (ValueError, EOFError)) or getattr(error, 'code', None) == 416:
                part.unlink(missing_ok=True)
                state_path.unlink(missing_ok=True)
            if attempt + 1 == attempts:
                raise RuntimeError(f'Download failed: {item["path"]}: {error}') from error
            print(f'Retrying {item["path"]}: {error}', flush=True)
            time.sleep(min(2 ** attempt, 8))
    raise AssertionError('Unreachable')


def download(item: dict, root: Path, previous: dict | None, *, refresh=False,
             timeout=60, attempts=3) -> dict:
    target = contained(root, item['path'])
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not refresh:
        pinned = item.get('sha256')
        recorded = previous and previous.get('source_url') == item['url'] and previous.get('path') == item['path']
        expected = pinned or (previous.get('sha256') if recorded else None)
        if not expected or digest(target) != expected:
            raise ValueError(f'Existing file is unrecorded or changed: {item["path"]}; use --refresh to replace it')
        check_payload(target, item)
        print(f'Cached: {item["path"]}', flush=True)
        if item.get('executable'):
            target.chmod(target.stat().st_mode | 0o111)
        if recorded:
            return previous
        state = {}
        checksum = expected
    else:
        print(f'Downloading: {item["path"]}', flush=True)
        checksum, state = transfer(item, target, timeout=timeout, attempts=attempts)
        part = target.with_name(target.name + '.part')
        if item.get('executable'):
            part.chmod(part.stat().st_mode | 0o111)
        part.replace(target)
        target.with_name(target.name + '.part.json').unlink(missing_ok=True)
    if item.get('executable'):
        target.chmod(target.stat().st_mode | 0o111)
    return {'role': item['role'], 'group': item['group'], 'path': item['path'],
            'source_url': item['url'], 'version': item['version'],
            'size_bytes': target.stat().st_size, 'sha256': checksum,
            'recorded_on': datetime.now(timezone.utc).isoformat(),
            'checksum_basis': 'catalog' if item.get('sha256') else 'observed_https_download', **state}


def run(args) -> None:
    catalog = load_catalog(args.catalog, host_platform())
    selected = [item for item in catalog['sources'] if args.group == 'all' or item['group'] == args.group]
    if args.list:
        for item in selected:
            print(f'{item["group"]}: {item["path"]}\n  {item["url"]}')
        return
    root = args.raw_dir.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    if any((root / name).is_symlink() for name in ('.download.lock', 'download-inventory.json', 'sources.json')):
        raise ValueError('Download metadata must not be symbolic links')
    with (root / '.download.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError('Another download is using this raw directory') from error
        inventory_path = root / 'download-inventory.json'
        inventory = json.loads(inventory_path.read_text()) if inventory_path.exists() else {'schema_version': 1, 'sources': []}
        entries = {item['role']: item for item in inventory['sources']}
        for item in selected:
            entries[item['role']] = download(item, root, entries.get(item['role']), refresh=args.refresh,
                                             timeout=args.timeout, attempts=args.retries + 1)
            inventory['sources'] = list(entries.values())
            inventory['catalog_sha256'] = digest(args.catalog)
            atomic_json(inventory_path, inventory)
        tss = [item for item in catalog['sources'] if item['group'] == 'tss']
        if tss and all(item['role'] in entries and entries[item['role']]['path'] == item['path']
                       and entries[item['role']]['source_url'] == item['url'] for item in tss):
            metadata = catalog['release_metadata'].copy()
            mapping = entries['mouse_gene_id_to_ensembl_gene_id_cross_references']
            metadata['mouse_gene_mapping'] = {'snapshot_date': mapping['recorded_on'][:10], 'required_taxon': '10090'}
            atomic_json(root / 'sources.json', {'schema_version': 1, 'kind': 'raw_annotation_download_inventory',
                        'release_metadata': metadata, 'sources': [entries[item['role']] for item in tss]})
    print(f'Inputs recorded in {inventory_path}; run prepare_reference_data.py next.')


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument('--raw-dir', type=Path, default=ROOT / 'raw-data')
    result.add_argument('--catalog', type=Path, default=CATALOG)
    result.add_argument('--group', choices=GROUPS, default='all')
    result.add_argument('--list', action='store_true', help='Print the plan without downloading or creating files')
    result.add_argument('--refresh', action='store_true', help='Explicitly replace selected files after validation')
    result.add_argument('--timeout', type=float, default=60, help='Network timeout in seconds')
    result.add_argument('--retries', type=int, default=3, help='Retries after the first attempt')
    return result


def main() -> int:
    command = parser()
    args = command.parse_args()
    if args.timeout <= 0 or not 0 <= args.retries <= 10:
        command.error('--timeout must be positive and --retries must be between 0 and 10')
    try:
        run(args)
    except (OSError, ValueError, RuntimeError) as error:
        command.exit(1, f'error: {error}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
