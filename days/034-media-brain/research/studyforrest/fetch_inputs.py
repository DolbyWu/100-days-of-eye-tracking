"""Fetch the paired public StudyForrest 3T parcel, eye and event inputs."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
from pathlib import Path
import re
import subprocess
import time
import urllib.request

OPENNEURO = 'https://s3.amazonaws.com/openneuro.org/ds000113/'
PHASE2_REPO = 'https://github.com/psychoinformatics-de/studyforrest-data-phase2.git'
PHASE2_REVISION = '01ed46012d5a6bcb384e8a5e6b0be62824cb09a3'
AGGREGATE_REPO = 'https://github.com/psychoinformatics-de/studyforrest-data-aggregate.git'
AGGREGATE_REVISION = '9f0f805d39506f89aabbb51bee831799b1f37136'
ANNEX_KEY = re.compile(r'MD5E-s([0-9]+)--([0-9a-f]{32})\.')


def checkout_pinned(destination, repo_url, revision):
    """Reuse an exact checkout, or fetch only the pinned revision."""
    if destination.exists():
        current = subprocess.run(
            ['git', '-C', str(destination), 'rev-parse', '--verify', 'HEAD'],
            capture_output=True, check=True, text=True,
        ).stdout.strip()
        if current != revision:
            raise ValueError(f'{destination} is at {current}; expected {revision}')
        return
    staging = destination.with_name(destination.name + '.fetching')
    subprocess.run(['git', 'init', '--quiet', str(staging)], check=True)
    subprocess.run(['git', '-C', str(staging), 'fetch', '--depth=1', repo_url, revision], check=True)
    subprocess.run(['git', '-C', str(staging), 'checkout', '--quiet', '--detach', 'FETCH_HEAD'], check=True)
    staging.rename(destination)


def check_payload(payload, size, checksum):
    # MD5 is the public Git-annex content identifier, not an authenticity assertion.
    return len(payload) == size and hashlib.md5(payload).hexdigest() == checksum


def fetch_file(root, pointer):
    key = ANNEX_KEY.search(pointer.readlink().name)
    if key is None:
        raise ValueError(f'Unrecognized Git-annex key for {pointer}')
    size, checksum = int(key[1]), key[2]
    relative = pointer.relative_to(root / 'phase2')
    destination = root / 'openneuro' / relative
    if destination.is_file() and destination.stat().st_size == size:
        if check_payload(destination.read_bytes(), size, checksum):
            return f'reused {relative}'
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + '.part')
    for attempt in range(3):
        try:
            with urllib.request.urlopen(OPENNEURO + relative.as_posix(), timeout=24) as response:
                payload = response.read()
            if not check_payload(payload, size, checksum):
                raise ValueError(f'Invalid size ({len(payload)}, expected {size}) or Git-annex checksum')
            partial.write_bytes(payload)
            partial.replace(destination)
            return f'fetched {relative}'
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data_dir', type=Path, help='Local directory for public dataset files')
    parser.add_argument('--workers', type=int, default=12, help='Concurrent public S3 requests')
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('--workers must be at least 1')
    root = args.data_dir.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    checkout_pinned(root / 'phase2', PHASE2_REPO, PHASE2_REVISION)
    checkout_pinned(root / 'fmri', AGGREGATE_REPO, AGGREGATE_REVISION)
    phase2 = root / 'phase2'
    paths = sorted(phase2.glob('sub-*/ses-movie/func/*_recording-eyegaze_physio.tsv.gz'))
    paths += sorted(phase2.glob('sub-*/ses-movie/func/*_events.tsv'))
    if len(paths) != 240:
        raise RuntimeError(f'Expected 120 gaze and 120 event table pointers; found {len(paths)} total')
    errors = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        pending = {executor.submit(fetch_file, root, path): path for path in paths}
        for future in as_completed(pending):
            try:
                print(future.result(), flush=True)
            except (OSError, ValueError) as error:
                errors.append(f'{pending[future]}: {error}')
    if errors:
        raise SystemExit('\n'.join(errors))


if __name__ == '__main__':
    main()
