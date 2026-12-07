"""Catalog validation, search, verified storage, and attribution."""
import hashlib
import json
import re
from datetime import date
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
FIELDS = {
    'id', 'name', 'category', 'description', 'species', 'anatomical_region',
    'imaging_modality', 'source', 'source_url', 'download_url', 'citation',
    'doi', 'license', 'license_url', 'commercial_use', 'redistribution_allowed',
    'formats', 'local_path', 'preview_path', 'download_status', 'file_size_bytes',
    'sha256', 'coordinate_system', 'units', 'tags', 'potential_applications',
    'scientific_limitations', 'last_verified', 'access', 'license_status',
}
ID = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*\Z')
SHA = re.compile(r'[a-f0-9]{64}\Z')
MAX_DOWNLOAD = 32 * 1024 * 1024


def json_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + '\n', encoding='utf-8')


def file_digest(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            digest.update(chunk)
    return digest.hexdigest()


def repo_path(value):
    if not isinstance(value, str) or '\\' in value:
        raise ValueError(f'Invalid repository path {value!r}')
    path = PurePosixPath(value)
    target = (REPO / path).resolve()
    if path.is_absolute() or not path.parts or '..' in path.parts or not target.is_relative_to(REPO):
        raise ValueError(f'Path escapes repository: {value}')
    return target


def https(value):
    parsed = urlsplit(value) if isinstance(value, str) else None
    return bool(parsed and parsed.scheme == 'https' and parsed.hostname and not parsed.username)


def pinned_path(entry):
    return repo_path(entry['local_path'])


def validate(data, verify_files=False):
    if not isinstance(data, dict) or data.get('schema_version') != 1 or not isinstance(data.get('assets'), list):
        raise ValueError('Expected schema_version 1 and an assets array')
    seen = set()
    for item in data['assets']:
        if not isinstance(item, dict) or FIELDS - item.keys():
            raise ValueError(f'Missing catalog fields: {sorted(FIELDS - item.keys()) if isinstance(item, dict) else item}')
        key = item['id']
        if not isinstance(key, str) or not ID.fullmatch(key) or key in seen:
            raise ValueError(f'Invalid or duplicate asset ID: {key!r}')
        seen.add(key)
        def require(condition, message):
            if not condition:
                raise ValueError(f'{key}: {message}')
        for field in ('name', 'category', 'description', 'source', 'citation', 'license', 'scientific_limitations'):
            require(isinstance(item[field], str) and bool(item[field].strip()), f'{field} must be non-empty text')
        for field in ('formats', 'tags', 'potential_applications'):
            value = item[field]
            require(isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value),
                    f'{field} must contain text')
        for field in ('species', 'anatomical_region', 'imaging_modality', 'doi', 'coordinate_system', 'units'):
            require(item[field] is None or isinstance(item[field], str), f'{field} must be text or null')
        for name in ('commercial_use', 'redistribution_allowed'):
            require(item[name] is None or type(item[name]) is bool, f'{name} must be a boolean or null')
        require(https(item['source_url']), 'source_url must be HTTPS')
        require(item['license_url'] is None or https(item['license_url']), 'license_url must be HTTPS or null')
        require(item['license_status'] in {'verified', 'unverified', 'conditional'}, 'invalid license_status')
        require(item['license_status'] != 'verified' or https(item['license_url']), 'verified license needs evidence')
        require(item['access'] in {'local', 'http', 'manual', 'reference'}, 'invalid access')
        require(item['download_status'] in {'bundled', 'not_downloaded', 'external', 'unavailable'}, 'invalid status')
        if item['last_verified'] is not None:
            verified = date.fromisoformat(item['last_verified'])
            require(verified.isoformat() == item['last_verified'], 'last_verified must be YYYY-MM-DD')
        for name in ('local_path', 'preview_path', 'license_notice', 'provenance_path'):
            if item.get(name) is not None:
                referenced_path = repo_path(item[name])
                if verify_files and name in ('license_notice', 'provenance_path'):
                    require(referenced_path.is_file(), f'missing {name}')
        if item['access'] in ('local', 'http'):
            require(item['license_status'] == 'verified' and item['last_verified'], 'asset needs verified reuse terms')
            require(isinstance(item['sha256'], str) and SHA.fullmatch(item['sha256']), 'missing SHA-256 digest')
            require(type(item['file_size_bytes']) is int and 0 < item['file_size_bytes'], 'missing positive byte size')
            require(item['local_path'], 'missing local_path')
            path = pinned_path(item)
            if item['access'] == 'local' or path.exists() and verify_files:
                require(path.is_file(), f'missing {path}')
                if verify_files:
                    verify_pin(item, path)
        else:
            require(item['local_path'] is None and item['sha256'] is None and item['file_size_bytes'] is None,
                    'references must leave file fields null')
        if item['access'] == 'http':
            require(https(item['download_url']), 'download_url must be HTTPS')
            require(path.is_relative_to(ROOT / 'cache') and item['file_size_bytes'] <= MAX_DOWNLOAD,
                    'HTTP downloads must use cache/ and fit the single-file limit')
        else:
            require(item['download_url'] is None, 'download_url is only for verified single-file downloads')
        if verify_files and item['preview_path'] is not None:
            require(repo_path(item['preview_path']).is_file(), 'preview file is missing')
    return data['assets']


def load_catalog(path=ROOT / 'catalog.json'):
    return validate(json.loads(path.read_text(encoding='utf-8')))


def entry_for(entries, asset_id):
    return next((item for item in entries if item['id'] == asset_id), None) or missing(asset_id)


def missing(asset_id):
    raise ValueError(f'Unknown asset ID: {asset_id}')


def matches(entries, query='', category=None, species=None):
    words = query.casefold().split()
    keys = ('id', 'name', 'category', 'description', 'species', 'anatomical_region',
            'source', 'formats', 'tags', 'potential_applications')
    return [item for item in entries if
            (category is None or category.casefold() == item['category'].casefold())
            and (species is None or species.casefold() in (item['species'] or '').casefold())
            and all(word in ' '.join(str(item[key] or '') for key in keys).casefold() for word in words)]


def verify_pin(item, path):
    if path.stat().st_size != item['file_size_bytes'] or file_digest(path) != item['sha256']:
        raise ValueError(f'Checksum or size mismatch for {path}')


class HTTPSRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, url):
        if not https(url):
            raise ValueError(f'Refusing a non-HTTPS download redirect: {url}')
        return super().redirect_request(req, fp, code, msg, headers, url)


def acquire(item, allow_download=True):
    if item['access'] not in {'local', 'http'}:
        raise ValueError(f'{item["id"]}: {item["access"]} access. Follow {item["source_url"]}')
    path = pinned_path(item)
    if path.exists():
        verify_pin(item, path)
        return path
    if not allow_download or item['access'] != 'http':
        raise ValueError(f'{item["id"]} is missing. Run asset.py download {item["id"]}.')
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix='.download-', delete=False) as f:
        temporary = Path(f.name)
    try:
        request = Request(item['download_url'], headers={'User-Agent': 'EyeTracking-Neuroscience-Assets/1'})
        with build_opener(HTTPSRedirect()).open(request, timeout=30) as remote, temporary.open('wb') as output:
            limit = item['file_size_bytes']
            received = 0
            for chunk in iter(lambda: remote.read(65536), b''):
                received += len(chunk)
                if received > limit:
                    raise ValueError(f'{item["id"]} exceeds its registered size')
                output.write(chunk)
        verify_pin(item, temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def attribution(items, transformation=None):
    lines = ['# Neuroscience asset attribution', '']
    for item, note in items:
        lines.extend([
            f'## {item["name"]}', '',
            f'- Catalog ID `{item["id"]}`.',
            f'- {item["citation"]} [Source]({item["source_url"]}).',
            f'- License and access terms. {item["license"]}' +
            (f' [Terms]({item["license_url"]}).' if item['license_url'] else '.'),
            f'- Use in this work. {note}',
        ])
        if item['doi']:
            lines.append(f'- [DOI](https://doi.org/{item["doi"]}).')
        if item['sha256']:
            lines.append(f'- Source SHA-256 `{item["sha256"]}`.')
        if item.get('license_notice'):
            lines.append(f'- Upstream notices in `{item["license_notice"]}`.')
        lines.append('')
    if transformation:
        lines.extend(['## Transformations', '', transformation, ''])
    return '\n'.join(lines)
