"""Prepare public NATVIEW Monkey1 measured BOLD and eye features for TRIBE validation."""

import argparse
import json
from pathlib import Path

import nibabel as nib
import numpy as np
import pandas as pd

TR = 2.1
CLIP_DURATION = 300.0
FULL_CLIP_DURATION = 339.442491
GAZE_FEATURES = ('x_median_norm', 'y_median_norm', 'x_std_norm', 'y_std_norm',
                 'gaze_speed_mean_px_s', 'pupil_median_raw', 'pupil_std_raw',
                 'valid_fraction', 'blink_fraction', 'saccade_fraction')


def load_atlas(root):
    rows = []
    for line in (root / 'schaefer_lut.txt').read_text().splitlines():
        fields = line.split()
        if len(fields) > 1 and fields[1].startswith('7Networks_'):
            rows.append((int(fields[0]), fields[1]))
    ordered = [name for _, name in sorted(rows)]
    if len(set(ordered)) != 100:
        raise ValueError('Expected 100 unique Schaefer parcel names in the official LUT.')
    vertex_parcels = []
    for hemi in ('lh', 'rh'):
        path = root / f'{hemi}.Schaefer2018_100Parcels_7Networks_order.annot'
        data, _, labels = nib.freesurfer.read_annot(path)
        label_to_target = np.array([ordered.index(name.decode()) + 1 if name.decode() in ordered else 0 for name in labels])
        if data.shape != (10242,) or np.count_nonzero(label_to_target) != 50:
            raise ValueError(f'Expected fsaverage5 ordered Schaefer labels in {path}.')
        vertex_parcels.append(np.where(data >= 0, label_to_target[data], 0))
    cortical = np.concatenate(vertex_parcels)
    if not np.array_equal(np.unique(cortical), np.arange(101)):
        raise ValueError('Surface atlas is missing Schaefer parcels.')
    return np.asarray(ordered), cortical


def clip_duration_allowed(duration):
    return min(abs(duration - CLIP_DURATION), abs(duration - FULL_CLIP_DURATION)) <= 1.5


def matched_events(path, n_volumes):
    events = pd.read_csv(path, sep='\t')
    codes = events.value.str.replace(' ', '')
    scanner_starts = events.loc[codes == 'R128', 'onset'].to_numpy(dtype=float)
    starts = events.loc[codes == 'S1', 'onset'].to_numpy(dtype=float)
    markers = events.loc[codes == 'S5', 'onset'].to_numpy(dtype=float)
    stops = events.loc[codes == 'S99', 'onset'].to_numpy(dtype=float)
    if len(scanner_starts) != n_volumes or not np.allclose(np.diff(scanner_starts), TR, rtol=0, atol=.01):
        raise ValueError('Scanner event count/cadence does not match preprocessed volumes.')
    if len(starts) != 1 or abs(starts[0]) > .01 or len(stops) != 1 or not clip_duration_allowed(stops[0]):
        raise ValueError('Task start/end markers differ from the scheduled clip or full source.')
    if len(markers) not in (299, 338) or not ((np.diff(markers) > .9) & (np.diff(markers) < 1.12)).all():
        raise ValueError('Expected consecutive approximately one-second video playback markers.')
    # Playback rate is 1 in released stimulus code. First marker is about one second into playback.
    # Later markers count display callbacks, with ~0.32 s cumulative drift, rather than video PTS.
    clip_start = float(markers[0] - 1)
    return scanner_starts, clip_start, float(stops[0]), len(markers)


def bin_gaze(path, scanner_starts):
    meta = json.loads((path / 'gaze.json').read_text())
    fs = float(meta['SamplingFrequency'])
    raw = pd.read_csv(path / 'gaze.tsv.gz', sep='\t', header=None, names=meta['Columns'],
                      na_values=['.', 'n/a'])
    timestamps = raw.Time.to_numpy(dtype=float)
    if not np.isfinite(timestamps).all() or (np.diff(timestamps) < 0).any():
        raise ValueError('EyeLink Time column must be finite and nondecreasing.')
    task_events = timestamps[raw.Task_Start_End_Trigger == 1]
    if len(task_events) != 2 or abs(task_events[0]) > .015 or not clip_duration_allowed(task_events[1]):
        raise ValueError('EyeLink task markers differ from the scheduled clip or full source.')
    eye_trs = timestamps[raw.fMRI_Volume_Trigger == 1]
    near = np.searchsorted(scanner_starts, eye_trs).clip(1, len(scanner_starts) - 1)
    sync_errors = np.minimum(np.abs(eye_trs - scanner_starts[near]), np.abs(eye_trs - scanner_starts[near-1]))
    if len(sync_errors) < 130 or np.quantile(sync_errors, .95) > .08:
        raise ValueError('EyeLink interpolated volume triggers do not match task-relative EEG scanner events.')
    xy = raw[['Gaze_X', 'Gaze_Y']].to_numpy(dtype=float)
    pupil = raw.Pupil_Area.to_numpy(dtype=float)
    blinks = raw.Blinks.to_numpy() == 1
    saccades = raw.Saccades.to_numpy() == 1
    valid = np.isfinite(xy).all(axis=1) & np.isfinite(pupil) & (pupil > 0) & ~blinks
    left, top, right, bottom = meta['DisplayCoordinates']
    origin = np.array([left, top])
    dimensions = np.array([right - left + 1, bottom - top + 1])
    lag = max(1, round(.012 * fs))
    deltas = timestamps[lag:] - timestamps[:-lag]
    displacement = np.linalg.norm(xy[lag:] - xy[:-lag], axis=1)
    speed = np.full(len(raw), np.nan)
    # The published TSV rounds timestamps. Use the nominal rate for nearby eye samples.
    speed[lag:] = np.where(valid[lag:] & valid[:-lag] & (deltas <= .025), displacement * fs / lag, np.nan)
    features = np.full((len(scanner_starts), len(GAZE_FEATURES)), np.nan, dtype=np.float32)
    volume_bounds = np.r_[scanner_starts, scanner_starts[-1] + TR]
    bounds = np.searchsorted(timestamps, volume_bounds)
    for index, (start, end) in enumerate(zip(bounds[:-1], bounds[1:])):
        hit = valid[start:end]
        coverage = min(np.count_nonzero(hit) / (TR * fs), 1.0)
        features[index, 7] = coverage
        if end > start:
            features[index, 8:] = (blinks[start:end].mean(), saccades[start:end].mean())
        if coverage < .25:
            continue
        xy_norm = (xy[start:end][hit] - origin) / dimensions
        speeds = speed[start:end]
        features[index, :7] = (*np.median(xy_norm, axis=0), *np.std(xy_norm, axis=0),
                                np.nanmean(speeds) if np.any(np.isfinite(speeds)) else np.nan,
                                np.median(pupil[start:end][hit]), np.std(pupil[start:end][hit]))
    return features, {
        'eye_sampling_hz': fs, 'eye_to_scanner_trigger_p95_seconds': float(np.quantile(sync_errors, .95)),
        'mean_gaze_valid_fraction': float(features[:, 7].mean()),
        'trs_with_gaze_25_percent_valid': int(np.count_nonzero(features[:, 7] >= .25)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path, help='Public NATVIEW measurement and Schaefer atlas cache')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    names, vertex_parcels = load_atlas(args.cache)
    root = args.cache / 'measured'
    subjects = sorted(child.name for child in root.glob('sub-*') if child.is_dir())
    records, qc, errors = {}, {}, {}
    for participant in subjects:
        for run in (1, 2):
            path = root / participant / f'run-{run:02}'
            key = f'{participant}/run-{run:02}'
            try:
                bold = np.loadtxt(path / 'bold.tsv', dtype=np.float32).T
                metadata = json.loads((path / 'bold.json').read_text())
                if bold.ndim != 2 or bold.shape[1] != 100 or metadata['TaskName'] != 'monkey1' or metadata['RepetitionTime'] != TR:
                    raise ValueError('Unexpected task, scanner TR or Schaefer parcel count.')
                scanner, onset, stop, n_markers = matched_events(path / 'events.tsv', len(bold))
                eyes, summary = bin_gaze(path, scanner)
                records[participant, run] = (bold, eyes, scanner, scanner + TR / 2 - onset)
                qc[key] = {**summary, 'n_volumes': len(bold), 'clip_start_from_first_display_marker_seconds': onset,
                           'task_stop_seconds': stop, 'n_playback_markers': n_markers}
            except (OSError, ValueError) as exc:
                errors[key] = str(exc)
    if not records:
        parser.error('No matching measured NATVIEW Monkey1 fMRI and eye data passed timing checks.')
    subjects = sorted({participant for participant, _ in records})
    max_tr = max(len(record[0]) for record in records.values())
    shape = (len(subjects), 2, max_tr)
    bold = np.full((*shape, 100), np.nan, dtype=np.float32)
    gaze = np.full((*shape, len(GAZE_FEATURES)), np.nan, dtype=np.float32)
    scanner_seconds = np.full(shape, np.nan)
    movie_seconds = np.full(shape, np.nan)
    lengths = np.zeros(shape[:2], dtype=int)
    for (participant, run), (y, x, scanner, movie) in records.items():
        loc = subjects.index(participant), run - 1
        n = len(y)
        lengths[loc] = n
        bold[loc][:n] = y
        gaze[loc][:n] = x
        scanner_seconds[loc][:n] = scanner
        movie_seconds[loc][:n] = movie
    if args.output.suffix != '.npz':
        parser.error('Output must end in .npz')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    provisional = args.output.with_suffix('.preparing.npz')
    np.savez_compressed(provisional, subjects=subjects, runs=np.arange(1, 3), bold=bold, gaze=gaze,
                        gaze_feature_names=GAZE_FEATURES, parcel_names=names, parcel_ids=np.arange(1, 101),
                        vertex_parcel_ids=vertex_parcels, scanner_seconds=scanner_seconds,
                        movie_seconds=movie_seconds, lengths=lengths)
    provisional.replace(args.output)
    manifest = {
        'dataset': 'NATVIEW_EEGFMRI task-monkey1', 'papers': ['https://doi.org/10.1038/s41597-023-02458-8'],
        'base_url': 'https://fcp-indi.s3.amazonaws.com/data/Projects/NATVIEW_EEGFMRI/',
        'atlas': 'Schaefer2018 100 parcels / 7 networks, official NKI volume signal in MNI152Lin and CBIG fsaverage5 same-name cortical mapping',
        'bold': 'Official NKI no global signal regression sm0 output, parcel means. No acquired volumes removed.',
        'scanner_seconds': 'Scanner volume-start trigger events R128, relative to task trigger S1. Each time row matches one released BOLD volume in acquisition order.',
        'movie_seconds': 'Scanner volume midpoints, minus clip onset inferred from first 1-second display marker. Playback rate = 1. The file includes a few before/after clip scanner volumes for transparency.',
        'gaze': 'EyeLink TSV Time obeys task-zero directly; sidecar StartTime relates to EEG recording and is not added. Display-normalized positions, 12-ms speed, pupil area arbitrary units. Invalid or blinking samples removed; position/speed features require at least 25% coverage.',
        'measured_shape_bold': list(bold.shape), 'measured_shape_gaze': list(gaze.shape),
        'participants': len(subjects), 'included_runs': len(records), 'quality': qc, 'excluded_runs': errors,
    }
    args.output.with_suffix('.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print(f'Packed {len(records)} paired runs over {len(subjects)} participants, {int(lengths.sum())} BOLD volumes.')


if __name__ == '__main__':
    main()
