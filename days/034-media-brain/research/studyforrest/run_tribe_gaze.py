"""Test whether synchronized gaze improves held-out StudyForrest TRIBE v2 predictions."""

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd

from run_comparison import (
    DISPLAY_LATENCY_SECONDS, MIN_SUBJECTS, RESPONSE_LAGS, RIDGE_STRENGTHS, SHIFT, TEST_RUNS,
    TR_SECONDS, paired_statistics, pearson, ridge_path,
)

RUNS = tuple(range(1, 9))
TRAIN_RUNS = tuple(run for run in RUNS if run not in TEST_RUNS)
CONDITIONS = ('tribe', 'tribe_aligned_gaze', 'tribe_shifted_gaze')
GAZE_FEATURES = ('x_median_norm', 'y_median_norm', 'x_std_norm', 'y_std_norm', 'gaze_speed_mean_px_s')
MIN_TRS = 120
TARGET_OFFSET_SECONDS = 5.0
MAX_INTERPOLATION_GAP_SECONDS = 2.5
MIN_VERTICES_PER_PARCEL = 10


@dataclass
class Run:
    tribe: np.ndarray
    gaze: np.ndarray
    shifted: np.ndarray
    bold: np.ndarray


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def load_vertex_map(path):
    with np.load(path, allow_pickle=False) as data:
        labels = data['vertex_parcel_ids']
        if str(data['surface_order'].item()) != 'fsaverage5-lh-rh':
            raise ValueError('Vertex map must use fsaverage5 numbering, left then right.')
        provenance = str(data['mapping_provenance'].item()).strip()
    if (labels.shape != (20484,) or labels.dtype.kind not in 'iu'
            or np.min(labels) < 0 or np.max(labels) > 278 or not provenance):
        raise ValueError('Vertex map must contain 20484 integer StudyForrest Shen IDs (0 = unmapped) and provenance.')
    return labels, provenance


def collapse_vertices(values, labels):
    ids, counts = np.unique(labels[labels != 0], return_counts=True)
    supported = ids[counts >= MIN_VERTICES_PER_PARCEL]
    if not len(supported):
        raise ValueError('The vertex map has no Shen parcels with adequate surface coverage.')
    return np.column_stack([values[:, labels == identifier].mean(axis=1) for identifier in supported]), supported


def load_predictions(manifest_path, mapping_path, allow_fixture):
    manifest = json.loads(manifest_path.read_text())
    dataset = manifest.get('dataset')
    is_fixture = dataset == 'synthetic_fixture'
    if is_fixture and not allow_fixture:
        raise ValueError('Synthetic manifest refused. Pass --allow-fixture only to test the code.')
    if dataset != 'studyforrest_phase2' and not is_fixture:
        raise ValueError('Manifest dataset must be studyforrest_phase2.')
    if manifest.get('model') != 'facebook/tribev2' and not is_fixture:
        raise ValueError('Use archived numeric output of the released facebook/tribev2 checkpoint.')
    if not is_fixture and not str(manifest.get('model_revision', '')).strip():
        raise ValueError('Record the official checkpoint revision in the manifest.')
    if manifest.get('timestamp_reference') != 'clip_local_stimulus_seconds':
        raise ValueError('Manifest must declare clip-local stimulus time before the model’s +5 s target shift.')
    space = manifest['space']
    if space == 'fsaverage5':
        if mapping_path is None:
            raise ValueError('Cortical predictions require a registered fsaverage5-to-Shen --mapping.')
        labels, mapping_provenance = load_vertex_map(mapping_path)
    elif space == 'shen_studyforrest':
        if mapping_path is not None:
            raise ValueError('Pre-mapped Shen predictions do not use --mapping.')
        mapping_provenance = str(manifest.get('mapping_provenance', '')).strip()
        if not mapping_provenance:
            raise ValueError('Pre-mapped predictions require mapping provenance.')
    else:
        raise ValueError('Manifest space must be fsaverage5 or shen_studyforrest.')
    predictions = {}
    evidence = {}
    for item in manifest['runs']:
        number = item['run']
        if type(number) is not int or number in predictions:
            raise ValueError(f'Duplicate or invalid run: {number}')
        path = manifest_path.parent / item['predictions']
        digest = item['stimulus_sha256']
        if not re.fullmatch(r'[0-9a-f]{64}', digest) or not item['stimulus_identity'].strip():
            raise ValueError(f'Run {number} requires exact stimulus provenance and lowercase SHA-256.')
        exact_reference = item.get('verification_reference')
        if not is_fixture and not str(exact_reference or '').strip():
            raise ValueError(f'Run {number} requires original stimulus or verified reconstruction evidence.')
        prediction_digest = sha256(path)
        if (not is_fixture or 'predictions_sha256' in item) and item.get('predictions_sha256') != prediction_digest:
            raise ValueError(f'Run {number} requires a matching SHA-256 for its raw predictions archive.')
        media_verified = 'stimulus' in item
        if media_verified and sha256(manifest_path.parent / item['stimulus']) != digest:
            raise ValueError(f'Stimulus SHA-256 mismatch in run {number}.')
        with np.load(path, allow_pickle=False) as archive:
            stimulus_time = np.asarray(archive['time_seconds'], dtype=float)
            values = np.asarray(archive['predictions' if 'predictions' in archive else 'preds'], dtype=np.float32)
            target_time = np.asarray(archive['bold_target_seconds'], dtype=float) if 'bold_target_seconds' in archive else stimulus_time + TARGET_OFFSET_SECONDS
            if 'stimulus_sha256' in archive and str(archive['stimulus_sha256'].item()) != digest:
                raise ValueError(f'Stimulus hash in the TRIBE archive differs from manifest for run {number}.')
            if space == 'shen_studyforrest':
                parcel_ids = archive['parcel_ids']
        if (stimulus_time.ndim != 1 or len(stimulus_time) < 2 or not np.isfinite(stimulus_time).all()
                or stimulus_time[0] < 0 or not (np.diff(stimulus_time) > 0).all()
                or target_time.shape != stimulus_time.shape
                or not np.allclose(target_time, stimulus_time + TARGET_OFFSET_SECONDS, rtol=0, atol=0.001)
                or values.ndim != 2 or len(values) != len(stimulus_time) or not np.isfinite(values).all()):
            raise ValueError(f'Run {number} contains invalid numeric predictions or inconsistent stimulus/BOLD timing.')
        if space == 'fsaverage5':
            if values.shape[1] != 20484:
                raise ValueError(f'Run {number} needs 20,484 raw cortical vertices (left then right).')
            values, parcel_ids = collapse_vertices(values, labels)
        if (parcel_ids.shape != (values.shape[1],) or parcel_ids.dtype.kind not in 'iu'
                or not len(parcel_ids) or len(np.unique(parcel_ids)) != len(parcel_ids)
                or not np.isin(parcel_ids, np.arange(1, 279)).all()):
            raise ValueError(f'Run {number} prediction columns need unique integer StudyForrest Shen IDs.')
        predictions[number] = target_time, values, parcel_ids
        evidence[number] = {
            'stimulus_identity': item['stimulus_identity'], 'stimulus_sha256': digest,
            'verification_reference': exact_reference,
            'local_stimulus_hash_checked': media_verified, 'predictions_sha256': prediction_digest,
            'samples': len(stimulus_time), 'stimulus_seconds': [float(stimulus_time[0]), float(stimulus_time[-1])],
        }
    if tuple(sorted(predictions)) != RUNS:
        raise ValueError('Supply exactly eight complete StudyForrest runs, numbered 1–8.')
    return predictions, {'model': manifest['model'], 'model_revision': manifest.get('model_revision'),
                         'source': manifest.get('source'), 'mapping': mapping_provenance,
                         'prediction_space': space, 'inputs': evidence}, is_fixture


def sample_tribe(target_time, values, query_time):
    """Interpolate in stimulus-clock BOLD target space, where TRIBE already carries the lag."""
    indices = np.searchsorted(target_time, query_time, side='right')
    earlier = np.clip(indices - 1, 0, len(target_time) - 1)
    later = np.clip(indices, 0, len(target_time) - 1)
    gap = target_time[later] - target_time[earlier]
    exact = query_time == target_time[earlier]
    valid = (query_time >= target_time[0]) & (query_time <= target_time[-1]) & (exact | (gap <= MAX_INTERPOLATION_GAP_SECONDS))
    out = np.full((len(query_time), values.shape[1]), np.nan)
    offsets = np.divide(query_time[valid] - target_time[earlier[valid]], gap[valid],
                        out=np.zeros(np.count_nonzero(valid)), where=gap[valid] > 0)
    out[valid] = values[earlier[valid]] + (values[later[valid]] - values[earlier[valid]]) * offsets[:, None]
    return out


def target_queries(events_root, subject, run, scanner_starts, fixture_movie):
    scanner_midpoints = scanner_starts + TR_SECONDS / 2
    stimulus_scanner = scanner_midpoints - TARGET_OFFSET_SECONDS
    if events_root is None:
        anchors = np.isfinite(fixture_movie)
        clip_stimulus = np.interp(stimulus_scanner, scanner_midpoints[anchors],
                                  fixture_movie[anchors], left=np.nan, right=np.nan)
    else:
        path = events_root / subject / 'ses-movie' / 'func' / f'{subject}_ses-movie_task-movie_run-{run}_events.tsv'
        events = pd.read_csv(path, sep='\t', usecols=['onset', 'videotime', 'frameidx'])
        onsets = events.onset.to_numpy(dtype=float) + DISPLAY_LATENCY_SECONDS
        frame_index = events.frameidx.to_numpy(dtype=int)
        if (len(onsets) < 2 or not (np.diff(onsets) > 0).all() or frame_index[0] != 1
                or not (np.diff(frame_index) > 0).all()
                or not np.allclose(events.videotime, frame_index / 25, rtol=0, atol=0.001)):
            raise ValueError(f'Expected StudyForrest scanner-onset and 25 fps frame events in {path}.')
        clip_stimulus = np.interp(stimulus_scanner, onsets, (frame_index - 1) / 25,
                                  left=np.nan, right=np.nan)
    return clip_stimulus + TARGET_OFFSET_SECONDS


def matched_rows(tribe, gaze, bold):
    sample = np.arange(SHIFT + RESPONSE_LAGS.max(), len(tribe))
    history = sample[:, None] - RESPONSE_LAGS
    aligned = gaze[history].reshape(len(sample), gaze.shape[1] * len(RESPONSE_LAGS))
    shifted = gaze[history - SHIFT].reshape(aligned.shape)
    valid = np.isfinite(tribe[sample]).all(axis=1) & np.isfinite(aligned).all(axis=1) & np.isfinite(shifted).all(axis=1)
    return Run(tribe[sample[valid]], aligned[valid], shifted[valid], bold[sample[valid]])


def calibrate(train_tribe, train_bold, evaluate_tribe):
    """Fit one intercept and nonnegative TRIBE gain per parcel, using fit runs only."""
    mean_tribe = train_tribe.mean(axis=0)
    mean_bold = train_bold.mean(axis=0)
    centered = train_tribe - mean_tribe
    ss = np.square(centered).sum(axis=0)
    gain = np.divide((centered * (train_bold - mean_bold)).sum(axis=0), ss,
                     out=np.zeros_like(mean_bold), where=ss > 1e-12).clip(min=0)
    return (train_tribe - mean_tribe) * gain + mean_bold, (evaluate_tribe - mean_tribe) * gain + mean_bold


def concatenate(runs):
    return Run(*(np.concatenate([getattr(run, name) for run in runs]) for name in ('tribe', 'gaze', 'shifted', 'bold')))


def evaluate_subject(designs):
    strengths = np.asarray(RIDGE_STRENGTHS)
    validation = np.empty((len(TRAIN_RUNS), 2, len(strengths)))
    for index, held in enumerate(TRAIN_RUNS):
        fit = concatenate([designs[run] for run in TRAIN_RUNS if run != held])
        test = designs[held]
        fit_base, test_base = calibrate(fit.tribe, fit.bold, test.tribe)
        for arm, name in enumerate(('gaze', 'shifted')):
            residuals = ridge_path(getattr(fit, name), fit.bold - fit_base, getattr(test, name), strengths)
            validation[index, arm] = [pearson(test_base + residual, test.bold).mean() for residual in residuals]
    chosen = strengths[np.argmax(validation.mean(axis=0), axis=1)]
    fit = concatenate([designs[run] for run in TRAIN_RUNS])
    scores = {}
    for held in TEST_RUNS:
        test = designs[held]
        fit_base, test_base = calibrate(fit.tribe, fit.bold, test.tribe)
        predictions = [test_base]
        for name, penalty in zip(('gaze', 'shifted'), chosen):
            residual, = ridge_path(getattr(fit, name), fit.bold - fit_base, getattr(test, name), [penalty])
            predictions.append(test_base + residual)
        scores[held] = np.stack([pearson(prediction, test.bold) for prediction in predictions])
    return scores, chosen.tolist()


def analyze(aligned_path, by_run, events_root):
    with np.load(aligned_path, allow_pickle=False) as data:
        subjects, runs, measured_ids = data['subjects'], tuple(data['runs'].tolist()), data['parcel_ids']
        gaze_columns = [data['gaze_feature_names'].tolist().index(name) for name in GAZE_FEATURES]
        bold, gaze, lengths, scanner, movie = [
            data[key] for key in ('bold', 'gaze', 'lengths', 'scanner_seconds', 'movie_seconds')
        ]
    if runs != RUNS:
        raise ValueError('Aligned input must contain scanner runs 1–8 in order.')
    sample_ids = sorted(set(measured_ids.tolist()).intersection(*(entry[2].tolist() for entry in by_run.values())))
    if not sample_ids:
        raise ValueError('No shared measured and predicted Shen parcel IDs across all runs.')
    measured_columns = [np.flatnonzero(measured_ids == identifier).item() for identifier in sample_ids]
    score_grid = np.full((len(subjects), len(TEST_RUNS), len(CONDITIONS), len(sample_ids)), np.nan)
    counts, exclusions, selected = {}, {}, {}
    for subject_index, subject in enumerate(subjects.tolist()):
        designs = {}
        for run_index, run in enumerate(runs):
            length = lengths[subject_index, run_index]
            target, values, ids = by_run[run]
            predicted_columns = [np.flatnonzero(ids == identifier).item() for identifier in sample_ids]
            clock = target_queries(events_root, subject, run, scanner[subject_index, run_index, :length],
                                   movie[subject_index, run_index, :length])
            scanned = sample_tribe(target, values[:, predicted_columns], clock)
            eye = gaze[subject_index, run_index, :length][:, gaze_columns].astype(float)
            eye[:, -1] = np.log1p(eye[:, -1])
            measured = bold[subject_index, run_index, :length][:, measured_columns].astype(float)
            designs[run] = matched_rows(scanned, eye, measured)
        n_rows = {run: len(design.bold) for run, design in designs.items()}
        if min(n_rows.values()) < MIN_TRS:
            exclusions[subject] = n_rows
            continue
        usable = np.logical_and.reduce([
            np.isfinite(run.bold).all(axis=0) & (run.bold.std(axis=0) > 1e-8) & (run.tribe.std(axis=0) > 1e-8)
            for run in designs.values()
        ])
        if not usable.any():
            exclusions[subject] = n_rows
            continue
        filtered = {index: Run(run.tribe[:, usable], run.gaze, run.shifted, run.bold[:, usable]) for index, run in designs.items()}
        scores, selected[subject] = evaluate_subject(filtered)
        for index, run in enumerate(TEST_RUNS):
            score_grid[subject_index, index][:, usable] = scores[run]
        counts[subject] = n_rows
    included = [index for index, name in enumerate(subjects.tolist()) if name in counts]
    if len(included) < MIN_SUBJECTS:
        raise ValueError(f'Only {len(included)} participants met the shared-row QC threshold; need {MIN_SUBJECTS}.')
    return np.asarray(sample_ids), score_grid[included], counts, exclusions, selected


def export_results(output, aligned, manifest, mapping, predictions, provenance, fixture, events_root):
    ids, score_grid, counts, exclusions, selected = analyze(aligned, predictions, events_root)
    scores = score_grid.mean(axis=1)
    q, intervals, tested = paired_statistics(scores)
    if not tested.any():
        raise ValueError('No cortical parcel has enough complete measured and predicted participant results.')
    results = []
    for parcel in np.flatnonzero(tested):
        values = np.nanmean(scores[:, :, parcel], axis=0)
        base, gaze, shifted = values
        results.append({
            'parcel_id': int(ids[parcel]), 'participants': int(np.isfinite(scores[:, 0, parcel]).sum()),
            'pearson_r': dict(zip(CONDITIONS, values.tolist())),
            'held_out_run_pearson_r': {
                run: dict(zip(CONDITIONS, np.nanmean(score_grid[:, index, :, parcel], axis=0).tolist()))
                for index, run in enumerate(TEST_RUNS)
            },
            'delta_r_vs_tribe': float(gaze - base), 'delta_r_vs_shifted': float(gaze - shifted),
            'delta_r_vs_tribe_bootstrap_ci95': intervals[:, parcel].tolist(), 'q': float(q[parcel]),
            'passes_both_controls': bool(q[parcel] < 0.05 and gaze > max(base, shifted)),
        })
    report = {
        'schema_version': 1, 'status': 'synthetic_fixture_only' if fixture else 'studyforrest_measured_heldout',
        'protocol': {
            'train_runs': TRAIN_RUNS, 'held_out_runs': TEST_RUNS, 'target_offset_seconds': TARGET_OFFSET_SECONDS,
            'gaze_lags_seconds': (RESPONSE_LAGS * TR_SECONDS).tolist(), 'gaze_control_offset_seconds': -SHIFT * TR_SECONDS,
            'ridge_strengths': RIDGE_STRENGTHS.tolist(), 'gaze_features': GAZE_FEATURES,
            'calibration': 'Shared fit-only nonnegative affine calibration of TRIBE per participant and parcel. Add a gaze-only residual ridge on the same samples. Tune residual penalties separately by leave-one-training-run-out, using the same grid.',
            'clock': 'For scanner TR midpoint t, map t−5 s to the zero-based 25-fps clip clock using presentation events with +100 ms display delay, then add 5 s to index the supplied TRIBE BOLD target clock. Interpolate within observed timestamps only; gaps >2.5 s are excluded.',
            'scoring': 'Pearson r averaged equally over held-out runs, then paired participants. Constant predictions have r=0. Exact one-sided paired sign flips; must beat both controls (intersection–union), then BH across tested parcels.',
        },
        'provenance': {**provenance, 'aligned_sha256': sha256(aligned), 'manifest_sha256': sha256(manifest),
                       'mapping_sha256': sha256(mapping) if mapping else None},
        'matched_trs_per_participant_run': counts, 'excluded_participants': exclusions,
        'selected_residual_ridge': {name: dict(zip(CONDITIONS[1:], penalties)) for name, penalties in selected.items()},
        'tested_parcels': len(results), 'parcels_passing_both_controls': sum(row['passes_both_controls'] for row in results),
        'parcels': results,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(f'{report["status"]}: {len(counts)} participants, {len(results)} tested parcels, '
          f'{report["parcels_passing_both_controls"]} passed both controls.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--aligned', type=Path, required=True, help='NPZ created by prepare_aligned.py')
    parser.add_argument('--manifest', type=Path, required=True, help='Manifest of raw numeric TRIBE predictions on the exact eight study clips')
    parser.add_argument('--events', type=Path, help='BIDS scanner event root, required for real StudyForrest runs')
    parser.add_argument('--mapping', type=Path, help='Registered fsaverage5-to-Shen integer vertex map NPZ')
    parser.add_argument('--output', type=Path, required=True, help='Aggregate held-out scores and provenance JSON')
    parser.add_argument('--allow-fixture', action='store_true', help='Allow an explicitly synthetic manifest to test the pipeline')
    args = parser.parse_args()
    try:
        predictions, provenance, fixture = load_predictions(args.manifest, args.mapping, args.allow_fixture)
        if not fixture and args.events is None:
            raise ValueError('Pass --events with real synchronized StudyForrest scanner event files.')
        export_results(args.output, args.aligned, args.manifest, args.mapping, predictions, provenance, fixture, args.events)
    except (KeyError, OSError, ValueError) as exc:
        parser.exit(2, f'{exc}\n')


if __name__ == '__main__':
    main()
