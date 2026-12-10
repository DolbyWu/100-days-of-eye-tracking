#!/usr/bin/env python3
"""Nested held-out-person audit of ZuCo eye measures and concurrent Tiny EEG targets."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

RATE = 50
SIZE = np.array([800.0, 600.0])
TIME = np.arange(RATE) / RATE
ALPHAS = np.array([0.1, 1.0, 10.0, 100.0, 1000.0, 10000.0])


def summary(values):
    values = np.asarray(values)
    if not values.size:
        return [0.0] * 6
    return [float(np.mean(values)), float(np.std(values)), *np.quantile(values, [0.25, 0.5, 0.75, 0.9]).tolist()]


def durations(mask):
    boundaries = np.diff(np.r_[False, mask, False].astype(np.int8))
    return np.flatnonzero(boundaries == -1) - np.flatnonzero(boundaries == 1)


def pupil_features(pupil, pupil_ok, baseline):
    values = pupil[pupil_ok]
    median = np.median(values)
    deltas = np.diff(pupil)[pupil_ok[:-1] & pupil_ok[1:]] / median
    halves = np.array_split(values, 2)
    return {
        'pupil_level': summary(values),
        'pupil_relative': summary(values / baseline - 1.0),
        'pupil_dynamics': [*summary(np.abs(deltas)), *summary(deltas),
                           float((np.median(halves[1]) - np.median(halves[0])) / median),
                           float(np.ptp(values) / median)],
    }


def gaze_features(xy, good):
    locations = xy[good]
    filled = np.column_stack([np.interp(TIME, TIME[good], axis) for axis in locations.T])
    good_pair = good[:-1] & good[1:]
    steps = np.diff(xy, axis=0)[good_pair]
    speed = np.linalg.norm(steps, axis=1) * RATE
    fast = np.zeros(RATE - 1, dtype=bool)
    fast[good_pair] = speed >= 1.25
    fast_run_lengths = durations(fast)
    drift = xy[good][-1] - xy[good][0]
    gaps = durations(~good)
    dwell_runs = []
    length = 0
    for point, valid in zip(xy, good):
        if not valid:
            if length:
                dwell_runs.append(length)
            length = 0
            continue
        if length and np.linalg.norm(point - anchor) <= 0.023:
            length += 1
            continue
        if length:
            dwell_runs.append(length)
        anchor, length = point, 1
    if length:
        dwell_runs.append(length)
    directional = steps / np.maximum(np.linalg.norm(steps, axis=1, keepdims=True), 1e-8)
    return {
        'gaze_x': filled[:, 0].tolist(),
        'gaze_y': filled[:, 1].tolist(),
        'validity': [good.mean(), float(good[-5:].mean()), float(good[:5].mean()), float(len(gaps)),
                     float(gaps.max(initial=0) / RATE), *good.astype(float).tolist()],
        'speed': [*summary(speed), *summary(np.linalg.norm(np.diff(filled[-10:], axis=0), axis=1) * RATE),
                  float(speed.sum() / RATE), float(fast.mean())],
        'direction': [*summary(steps[:, 0] * RATE), *summary(steps[:, 1] * RATE),
                      *summary(directional[:, 0]), *summary(directional[:, 1]), *drift.tolist()],
        'dwell_proxy': [float(len(dwell_runs)), max(dwell_runs, default=0) / RATE, (length / RATE),
                        *summary(np.array(dwell_runs) / RATE)],
        'saccade_proxy': [float(len(fast_run_lengths)), float(fast_run_lengths.max(initial=0) / RATE),
                          *summary(np.array(fast_run_lengths) / RATE), float(fast.mean())],
    }


def tsv_rows(path):
    with path.open(encoding='utf-8-sig') as file:
        for row in csv.DictReader(file, delimiter='\t'):
            yield row


def read_events(path):
    table = defaultdict(list)
    for row in tsv_rows(path):
        kind = row['trial_type']
        if kind in ('fixation', 'saccade', 'blink'):
            table[kind].append((float(row['onset']), float(row['duration']), row))
    blink_intervals = [(t, t + d) for t, d, _ in table['blink']]
    good_saccades = []
    for t, d, row in table['saccade']:
        try:
            start = np.array([float(row['gaze_x']), float(row['gaze_y'])])
            end = np.array([float(row['sacc_endx']), float(row['sacc_endy'])])
        except ValueError:
            continue
        path_finite = (((start >= 0) & (start <= SIZE)) & ((end >= 0) & (end <= SIZE))).all()
        if 0.008 <= d <= 0.12 and path_finite and not any(t < end_b and t + d > start_b for start_b, end_b in blink_intervals):
            good_saccades.append((t, d, tuple((end - start) / SIZE)))
    table['saccade'] = good_saccades
    return table


def event_features(table, time):
    end = time + 1.0
    values = {}
    for kind in ('fixation', 'saccade', 'blink'):
        events = table[kind]
        overlaps = [(min(end, t + d) - max(time, t)) for t, d, _ in events if t < end and t + d > time]
        onsets = sum(time <= t < end for t, _, _ in events)
        complete = [(d, extra) for t, d, extra in events if time <= t and t + d <= end]
        durations = [duration for duration, _ in complete]
        features = [float(onsets), float(len(overlaps)), float(len(complete)), float(sum(overlaps)),
                    *summary(overlaps), *summary(durations)]
        if kind == 'saccade':
            moves = np.array([move for _, move in complete], dtype=float).reshape(-1, 2)
            features.extend([*summary(moves[:, 0]), *summary(moves[:, 1]), *summary(np.linalg.norm(moves, axis=1))])
        values[kind + '_event'] = features
    return values


def prepare(root):
    with np.load(root / 'paired_registers.npz', allow_pickle=False) as pairs:
        gaze = pairs['gaze']
        labels = pairs['registers'].astype(np.float64)
        participants, runs, starts = (pairs[key] for key in ('participants', 'runs', 'start_seconds'))
    rows = {}
    source_info = {}
    for run in np.unique(runs):
        use = runs == run
        participant = participants[use][0]
        base = str(run).removesuffix('_eeg')
        directory = root / 'nm000279-v1.0.0' / str(participant) / 'eeg'
        eye_file = directory / (base + '_recording-eyetrack_physio.tsv.gz')
        sidecar = json.loads(eye_file.with_name(eye_file.name.removesuffix('.tsv.gz') + '.json').read_text())
        hz, offset = sidecar['SamplingFrequency'], sidecar['StartTime']
        if hz != 500:
            raise ValueError(f'Unexpected source gaze sampling rate {hz} at {eye_file}')
        src = np.loadtxt(eye_file, delimiter='\t')
        source_pupil_ok = np.isfinite(src[:, 2]) & (src[:, 2] > 0)
        events = read_events(directory / (base + '_events.tsv'))
        run_id = int(base.split('_run-')[-1])
        source_info[str(run)] = {'gaze_start': offset, 'native_hz': hz,
                                 'pupil_units': sidecar[sidecar['Columns'][2]]['Units'],
                                 'observed_events': {key: len(events[key]) for key in ('fixation', 'saccade', 'blink')}}
        for index in np.flatnonzero(use):
            start = starts[index]
            indices = np.rint((start + TIME - offset) * hz).astype(int)
            if indices.min() < 0 or indices.max() >= len(src):
                raise ValueError(f'Paired window outside raw eye recording {run} at {start}')
            eye = src[indices]
            xy = eye[:, :2] / SIZE
            pupil_ok = source_pupil_ok[indices]
            valid = pupil_ok & np.isfinite(xy).all(axis=1) & ((xy >= 0) & (xy <= 1)).all(axis=1)
            if not np.array_equal(valid, gaze[index, :, 2] == 1) or not np.allclose(xy[valid], gaze[index, valid, :2], atol=1e-7):
                raise ValueError(f'Archived gaze and timestamp-joined raw gaze disagree for {run} at {start}')
            prior_lo = max(0, int(np.ceil((start - 8 - offset) * hz - 1e-7)))
            prior_hi = max(0, int(np.ceil((start - offset) * hz - 1e-7)))
            prior = src[prior_lo:prior_hi, 2][source_pupil_ok[prior_lo:prior_hi]]
            if len(prior) < 250:
                continue
            baseline = float(np.median(prior))
            elapsed = float((start - offset) * hz / len(src))
            rows[index] = {**gaze_features(xy, valid), **pupil_features(eye[:, 2], pupil_ok, baseline),
                           **event_features(events, start),
                           'nuisance_time': [float(start), elapsed, elapsed**2, *[float(run_id == r) for r in (1, 6, 7)]]}
    keep = np.array(sorted(rows))
    if not len(keep):
        raise ValueError('No windows with enough preceding valid pupil samples.')
    keys = list(rows[keep[0]])
    X = {name: np.asarray([rows[index][name] for index in keep], dtype=float) for name in keys}
    Y = {'all_768_registers': labels[keep].reshape(-1, 768),
         'four_register_rms': np.sqrt(np.mean(labels[keep] ** 2, axis=-1)),
         'four_register_means': np.mean(labels[keep], axis=-1)}
    for name, group in X.items():
        if not np.isfinite(group).all():
            raise ValueError(f'Non-finite {name} features')
    return X, Y, participants[keep], source_info, len(participants)


def compare(train_x, train_y, val_x, val_y):
    """Fit all ridge penalties with one training-only standardized SVD."""
    xm = train_x.mean(axis=0)
    xs = train_x.std(axis=0)
    xs[xs < 1e-12] = 1
    u, singular, v = np.linalg.svd((train_x - xm) / xs, full_matrices=False)
    projection = ((val_x - xm) / xs) @ v.T
    center = train_y.mean(axis=0)
    scale = np.maximum(train_y.std(axis=0, ddof=1), max(1e-4, 0.03 * train_y.std(ddof=1)))
    coefficients = (u.T @ (train_y - center)) / scale
    target = (val_y - center) / scale
    constant = float(np.mean(target ** 2))
    scores = []
    for alpha in ALPHAS:
        predicted = (projection * (singular / (singular**2 + alpha))) @ coefficients
        scores.append(float(np.mean((predicted - target) ** 2)))
    return np.asarray(scores), constant


def audit(X, Y, participants):
    source = list(np.unique(participants))
    if len(source) != 3:
        raise ValueError('This audit is defined for the three available ZuCo participants.')
    motion = ['speed', 'direction', 'validity', 'dwell_proxy', 'saccade_proxy']
    detected = ['fixation_event', 'saccade_event', 'blink_event']
    pupil = ['pupil_level', 'pupil_relative', 'pupil_dynamics']
    gaze = ['gaze_x', 'gaze_y']
    groups = {name: [name] for name in X}
    groups.update({'gaze_xy': gaze, 'gaze_xy_validity': gaze + ['validity'], 'all_gaze_motion': gaze + motion,
                   'all_detected_events': detected, 'all_pupil': pupil, 'gaze_motion_events': gaze + motion + detected,
                   'gaze_pupil': gaze + pupil, 'motion_events_pupil': motion + detected + pupil,
                   'all_eye_features': gaze + motion + detected + pupil})
    report = {}
    for name, components in groups.items():
        values = np.column_stack([X[field] for field in components])
        outputs = {}
        for target_name, target in Y.items():
            fold_rows = {}
            for outer in source:
                inner = [p for p in source if p != outer]
                inner_scores = []
                for val_person in inner:
                    train_person = next(p for p in inner if p != val_person)
                    train = participants == train_person
                    val = participants == val_person
                    scores, reference = compare(values[train], target[train], values[val], target[val])
                    inner_scores.append(scores / reference)
                chosen = int(np.argmin(np.mean(inner_scores, axis=0)))
                test = participants == outer
                scores, reference = compare(values[~test], target[~test], values[test], target[test])
                metric = float(scores[chosen])
                fold_rows[str(outer)] = {'n': int(np.sum(test)), 'alpha': float(ALPHAS[chosen]),
                                         'nmse': metric, 'constant_nmse': reference, 'skill': 1 - metric/reference}
            skills = [item['skill'] for item in fold_rows.values()]
            outputs[target_name] = {'macro_skill': float(np.mean(skills)), 'improved_folds': sum(s > 0 for s in skills),
                                    'heldout_folds': fold_rows}
        report[name] = {'features': components, 'feature_count': int(values.shape[1]), 'targets': outputs}
        main = outputs['all_768_registers']
        print(f'{name}: full-register macro skill {main["macro_skill"]:+.3%}, better on {main["improved_folds"]}/3', flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    X, Y, who, sources, original_n = prepare(args.data)
    print('Aligned and selected', len(who), '/', original_n, 'windows', Counter(who), flush=True)
    report = {
        'source': 'ZuCo 2.0 screen reading (NEMAR nm000279), same-window scalp EEG encoded by Meta Tiny',
        'sample_join': 'Run plus archived window start; BIDS gaze StartTime and 500 Hz offset to 50 Hz. Reconstructed x/y and validity checked against all 448 archived windows.',
        'cohort': 'One common cohort across every variant requiring at least 250 finite positive native pupil samples in the prior eight seconds, never using future samples for the pupil baseline.',
        'windows_original': original_n,
        'windows_evaluated': len(who),
        'heldout_counts': dict(Counter(who)),
        'target_evaluation': 'Full 4×192 register tensor flattened (primary), per-register RMS and per-register feature-coordinate mean (exploratory secondary).',
        'validation': 'Outer leave-one-participant-out. Each alpha chosen using two inner participant-held-out comparisons and mean ratio of normalized MSE to inner training-mean baseline. Standardization, regression, output scales and baseline fitted only on each training fold.',
        'alphas': ALPHAS.tolist(),
        'skill': '1 minus test normalized MSE divided by held-out normalized MSE of the training target mean. Positive is an improvement. Macro skill averages equally by participant.',
        'event_handling': 'ZuCo EyeLink event onsets and occupancy observed within each same-time window. Durations of crossing events are clipped for occupancy, and full durations/saccade endpoints are only taken from events completed within the window. Implausible-duration, off-screen and blink-overlapping saccades removed.',
        'not_covered': 'Neon-specific bilateral diameter/asymmetry, eyelid aperture, per-eye eyeball pose, IMU, world/eye camera, and wearable surface/head motion were not recorded alongside this public EEG. ZuCo pupil is left-eye area in arbitrary units, and algorithms/hardware differ.',
        'limitations': 'Three participants in one reading task. Contemporaneous descriptive associations can include shared stimulus or ocular artifacts and do not validate Neon-to-EEG transfer. Secondary outcomes/groups are exploratory.',
        'sources': sources,
        'results': audit(X, Y, who),
    }
    args.output.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
