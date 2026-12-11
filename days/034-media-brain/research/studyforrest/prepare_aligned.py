"""Align measured public StudyForrest gaze and parcel responses on the scanner TR grid."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import numpy as np
import pandas as pd

TR = 2.0
EYE_RATE = 1000
PROJECTOR_DELAY = 0.100
G_NAMES = (
    'x_median_norm', 'y_median_norm', 'x_std_norm', 'y_std_norm',
    'gaze_speed_mean_px_s', 'pupil_median_raw', 'pupil_std_raw',
    'valid_fraction', 'x_median_px', 'y_median_px', 'recorded_fraction',
)


def process(root, csv_path):
    subject = csv_path.parts[-3]
    run = int(csv_path.stem.split('_run-')[1].split('_')[0])
    stem = f'{subject}_ses-movie_task-movie_run-{run}'
    directory = root / 'openneuro' / subject / 'ses-movie' / 'func'
    eye_path = directory / f'{stem}_recording-eyegaze_physio.tsv.gz'
    event_path = directory / f'{stem}_events.tsv'
    fmri = pd.read_csv(csv_path, dtype=np.float32)
    eye = pd.read_csv(eye_path, sep='\t', header=None, dtype=np.float32).to_numpy()
    events = pd.read_csv(event_path, sep='\t')
    frames = eye[:, 3].astype(np.int32)
    frame_changes = np.flatnonzero(np.r_[True, frames[1:] != frames[:-1]])
    event_frames = events.frameidx.to_numpy(dtype=np.int32)
    if (np.diff(frames[frame_changes]) <= 0).any() or (np.diff(event_frames) <= 0).any():
        raise ValueError(f'non-increasing movie frame index in {stem}')
    frame_first, indices_eye, indices_event = np.intersect1d(
        frames[frame_changes], event_frames, assume_unique=True, return_indices=True,
    )
    eye_anchors = frame_changes[indices_eye]
    scanner_anchors = events.onset.to_numpy()[indices_event] + PROJECTOR_DELAY
    if len(eye_anchors) < 2 or np.any(np.diff(scanner_anchors) <= 0):
        raise ValueError(f'invalid scanner anchors in {stem}')
    eye_row = np.arange(len(eye), dtype=np.float64)
    # The tracker and stimulus machines wrote frame indexes to their own logs.
    scanner_eye = np.interp(eye_row, eye_anchors, scanner_anchors)
    start = eye_anchors[0]
    stop = eye_anchors[-1] + 1
    scanner_eye[:start] = scanner_anchors[0] + (eye_row[:start] - eye_anchors[0]) / EYE_RATE
    scanner_eye[stop:] = scanner_anchors[-1] + (eye_row[stop:] - eye_anchors[-1]) / EYE_RATE
    n_tr = len(fmri.index)
    scanner = np.arange(n_tr, dtype=np.float64) * TR
    boundaries = np.searchsorted(scanner_eye, np.arange(n_tr + 1) * TR)
    movie_seconds = np.interp(
        scanner + TR / 2, events.onset.to_numpy() + PROJECTOR_DELAY,
        events.videotime.to_numpy(), left=np.nan, right=np.nan,
    )
    reported_video_seconds = np.interp(
        scanner + TR / 2, events.onset.to_numpy(), events.videotime.to_numpy(),
        left=np.nan, right=np.nan,
    )
    xy = eye[:, :2]
    pupil = eye[:, 2]
    valid = np.isfinite(xy).all(axis=1) & np.isfinite(pupil) & (pupil > 0)
    # Use 10 ms displacement to limit near-sample coordinate jitter.
    lag = 10
    diffs = xy[lag:] - xy[:-lag]
    speed = np.full(len(eye), np.nan, dtype=np.float32)
    speed[lag:] = np.where(valid[lag:] & valid[:-lag], np.hypot(diffs[:, 0], diffs[:, 1]) * (EYE_RATE / lag), np.nan)
    gaze = np.full((n_tr, len(G_NAMES)), np.nan, dtype=np.float32)
    expected_samples = int(EYE_RATE * TR)
    for tr, (left, right) in enumerate(zip(boundaries[:-1], boundaries[1:])):
        good = valid[left:right]
        n_valid = np.count_nonzero(good)
        gaze[tr, 7] = min(n_valid / expected_samples, 1)
        gaze[tr, 10] = min((right - left) / expected_samples, 1)
        if n_valid < expected_samples * 0.25:
            continue
        xy_good = xy[left:right][good]
        pupil_good = pupil[left:right][good]
        median_x, median_y = np.median(xy_good, axis=0)
        std_x, std_y = np.std(xy_good, axis=0)
        speed_in_tr = speed[left:right]
        finite_speed = speed_in_tr[np.isfinite(speed_in_tr)]
        gaze[tr, :7] = (
            median_x / 1280.0, median_y / 546.0, std_x / 1280.0, std_y / 546.0,
            np.mean(finite_speed) if len(finite_speed) else np.nan,
            np.median(pupil_good), np.std(pupil_good),
        )
        gaze[tr, 8:10] = (median_x, median_y)
    info = {
        'subject': subject, 'run': run, 'n_tr': n_tr, 'eye_rows': len(eye),
        'eye_frame_count': int(len(frame_changes)), 'event_frame_count': len(event_frames),
        'matched_frame_count': len(frame_first), 'last_eye_frame': int(frames[-1]),
        'last_event_frame': int(event_frames[-1]), 'first_event_seconds': float(events.onset.iloc[0]),
        'present_parcels': int(len(fmri.columns)),
        'mean_gaze_valid_fraction': float(np.mean(gaze[:, 7])),
        'trs_under_25_percent_valid_gaze': int(np.count_nonzero(gaze[:, 7] < 0.25)),
        'clock_delta_s_at_last_eye_anchor': float(scanner_anchors[-1] - scanner_anchors[0] - (eye_anchors[-1] - eye_anchors[0]) / EYE_RATE),
    }
    return (subject, run, fmri.to_numpy(), np.asarray(fmri.columns, dtype=np.int32),
            scanner, movie_seconds, reported_video_seconds, gaze, info)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data_dir', type=Path, help='Download directory from fetch_inputs.py')
    parser.add_argument('--workers', type=int, default=6, help='Concurrent recording parsers')
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('--workers must be at least 1')
    root = args.data_dir.expanduser().resolve()
    paths = sorted((root / 'fmri').glob('sub-*/shen_fconn/*_bold.csv'))
    if len(paths) != 120:
        raise RuntimeError(f'Expected 120 BOLD CSV files; found {len(paths)}')
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        records = []
        futures = [executor.submit(process, root, path) for path in paths]
        for future in futures:
            record = future.result()
            records.append(record)
            print(json.dumps(record[-1]), flush=True)
    subjects = sorted(set(record[0] for record in records))
    runs = sorted(set(record[1] for record in records))
    parcel_ids = np.unique(np.concatenate([record[3] for record in records]))
    max_tr = max(len(record[4]) for record in records)
    shape = (len(subjects), len(runs), max_tr)
    lengths = np.zeros(shape[:2], dtype=np.int32)
    bold = np.full((*shape, len(parcel_ids)), np.nan, dtype=np.float32)
    gaze = np.full((*shape, len(G_NAMES)), np.nan, dtype=np.float32)
    scanner_seconds = np.full(shape, np.nan)
    movie_seconds = np.full(shape, np.nan)
    reported_video_seconds = np.full(shape, np.nan)
    for subject, run, fmri, labels, scanner, movie, reported, gaze_features, _ in records:
        sub_idx, run_idx = subjects.index(subject), runs.index(run)
        n_tr = len(scanner)
        lengths[sub_idx, run_idx] = n_tr
        run_bold = bold[sub_idx, run_idx, :n_tr]
        run_bold[:, np.searchsorted(parcel_ids, labels)] = fmri
        gaze[sub_idx, run_idx, :n_tr] = gaze_features
        scanner_seconds[sub_idx, run_idx, :n_tr] = scanner
        movie_seconds[sub_idx, run_idx, :n_tr] = movie
        reported_video_seconds[sub_idx, run_idx, :n_tr] = reported
    info = {
        'sources': {
            'aggregate_commit': 'https://github.com/psychoinformatics-de/studyforrest-data-aggregate/tree/9f0f805d39506f89aabbb51bee831799b1f37136',
            'raw_phase2_commit': 'https://github.com/psychoinformatics-de/studyforrest-data-phase2/tree/01ed46012d5a6bcb384e8a5e6b0be62824cb09a3',
            'raw_openneuro': 'https://openneuro.org/datasets/ds000113',
            'paper': 'https://doi.org/10.1038/sdata.2016.92',
        },
        'bold_description': 'Official Phase2 3T Shen parcel mean, 4 mm FWHM, motion-regressed, detrended and standardized by source extraction. Absent parcels, absent TRs as NaN.',
        'time_description': 'Scanner TR starts from acquisition first trigger at i*2 s (BIDS nominal 2.00000061 s). Integer frameidx joins 1-kHz eye frame changes to scanner events onset plus 100 ms display correction documented in official eye conversion. Linear interpolation is within frame anchors, and nominal 1 kHz extrapolation at ends. movie_seconds maps scanner midpoints to the published events videotime with the display adjustment; reported_video_seconds independently interpolates videotime without display adjustment.',
        'gaze_description': 'One eye reported by dataset; x and y are movie-relative pixel coordinates after source gray-bar offset. Normalization divides x by 1280 and y by 546, the official content dimensions excluding bars. 10 ms gaze displacement divided by duration; pupil in raw unequated eye-tracker values. valid_fraction is finite x/y and positive finite pupil divided by expected 2000 samples and clipped to 1. Gaze measurements (medians, dispersions, speed, pupil) use >=25% valid samples; otherwise NaN.',
        'subjects': subjects, 'runs': runs, 'shape_bold': list(bold.shape),
        'shape_gaze': list(gaze.shape), 'gaze_feature_names': list(G_NAMES),
        'n_scanner_trs': int(lengths.sum()), 'parcel_ids': parcel_ids.tolist(),
        'all_subjects_parcel_ids': parcel_ids[np.isfinite(bold[:, :, 0, :]).all(axis=(0, 1))].tolist(),
        'pairs': [record[-1] for record in records],
    }
    temporary = root / 'aligned.preparing.npz'
    np.savez(temporary, subjects=subjects, runs=runs, parcel_ids=parcel_ids, bold=bold,
             gaze=gaze, gaze_feature_names=G_NAMES, lengths=lengths,
             scanner_seconds=scanner_seconds, movie_seconds=movie_seconds,
             reported_video_seconds=reported_video_seconds)
    temporary.replace(root / 'aligned.npz')
    (root / 'aligned.json').write_text(json.dumps(info, indent=2) + '\n')


if __name__ == '__main__':
    main()
