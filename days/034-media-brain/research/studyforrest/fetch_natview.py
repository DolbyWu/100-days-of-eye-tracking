"""Download compact NATVIEW Monkey1 paired BOLD, eye and atlas files."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import time
import urllib.error
import urllib.request

BASE = 'https://fcp-indi.s3.amazonaws.com/data/Projects/NATVIEW_EEGFMRI/'
CBIG_REVISION = '634f676630929a71297852d01dd92a287103e861'
ATLAS = (f'https://raw.githubusercontent.com/ThomasYeoLab/CBIG/{CBIG_REVISION}/'
         'stable_projects/brain_parcellation/Schaefer2018_LocalGlobal/Parcellations/')
ATLAS_STEM = 'Schaefer2018_100Parcels_7Networks_order'


def requests_for_run(root, subject, run):
    stem = f'{subject}_ses-01_task-monkey1_run-{run:02}'
    destination = root / 'measured' / subject / f'run-{run:02}'
    raw = f'{BASE}raw_data/{subject}/ses-01'
    preproc = f'{BASE}preproc_data/{subject}/ses-01/func/{stem}_bold/func_atlas'
    return {
        destination / 'gaze.tsv.gz': f'{raw}/eeg/{stem}_recording-eyetracking_physio.tsv.gz',
        destination / 'gaze.json': f'{raw}/eeg/{stem}_recording-eyetracking_physio.json',
        destination / 'events.tsv': f'{raw}/eeg/{stem}_events.tsv',
        destination / 'events.json': f'{raw}/eeg/{stem}_events.json',
        destination / 'bold.json': f'{raw}/func/{stem}_bold.json',
        destination / 'bold.tsv': f'{preproc}/{stem}_space-MNI152Lin_res-3mm_atlas-Schaefer2018_dens-100parcels7networks_desc-sm0_bold.tsv',
    }


def fetch(pair):
    destination, url = pair
    if destination.is_file() and destination.stat().st_size > 0:
        return 'reused', destination
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=25) as response:
                payload = response.read()
                if 'Content-Length' in response.headers and int(response.headers['Content-Length']) != len(payload):
                    raise OSError(f'Truncated transfer: {url}')
            destination.parent.mkdir(parents=True, exist_ok=True)
            partial = destination.with_suffix(destination.suffix + '.part')
            partial.write_bytes(payload)
            partial.replace(destination)
            return 'fetched', destination
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return 'absent', destination
            if attempt == 2:
                raise
        except OSError:
            if attempt == 2:
                raise
        time.sleep(attempt + 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--workers', type=int, default=12)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('--workers must be at least 1')
    root = args.cache.expanduser().resolve()
    atlas_files = {root / 'schaefer_lut.txt': f'{ATLAS}project_to_individual/{ATLAS_STEM}_LUT.txt'}
    for hemi in ('lh', 'rh'):
        name = f'{hemi}.{ATLAS_STEM}.annot'
        atlas_files[root / name] = f'{ATLAS}FreeSurfer5.3/fsaverage5/label/{name}'
    jobs = {}
    for index in range(1, 23):
        for run in (1, 2):
            jobs.update(requests_for_run(root, f'sub-{index:02}', run))
    jobs.update(atlas_files)
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        for state, path in executor.map(fetch, jobs.items()):
            if state == 'absent' and path in atlas_files:
                raise FileNotFoundError(path)
            print(state, path.relative_to(root), flush=True)


if __name__ == '__main__':
    main()
