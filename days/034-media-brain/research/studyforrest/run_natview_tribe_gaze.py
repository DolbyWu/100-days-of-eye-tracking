"""Score real NATVIEW Monkey1 TRIBE and eye tracking against held-out measured BOLD."""

import argparse
import hashlib
import json
from pathlib import Path
import re

import numpy as np
from scipy.stats import false_discovery_control

from prepare_natview import TR
from run_comparison import pearson, ridge_path
from run_tribe_gaze import GAZE_FEATURES, calibrate, collapse_vertices, sample_tribe, sha256

SOURCE_MD5 = 'efeab24caba9a245fe9ab58ace71e801'
TARGET_OFFSET = 5.0
TRAIN_WINDOW = (25.2, 75.6)
TEST_WINDOW = (94.5, 145.0)
GAZE_LAGS = np.array([2, 3, 4])
SHIFT = 8
RESIDUAL_RIDGE = .3
MIN_ROWS = 12
MIN_PEOPLE = 10
CONDS = ('raw_tribe', 'calibrated_tribe', 'tribe_aligned_gaze', 'tribe_shifted_gaze')


def project_predictions(raw_path, provenance_path, vertex_parcel_ids, clip_path=None, original_path=None):
    provenance = json.loads(provenance_path.read_text())
    if provenance.get('model', provenance.get('checkpoint')) != 'facebook/tribev2':
        raise ValueError('Expected real outputs of the released facebook/tribev2 checkpoint.')
    if provenance.get('original_media_md5', provenance.get('source_media_md5')) != SOURCE_MD5:
        raise ValueError('Expected inference provenance for the original NATVIEW Monkey1 movie MD5.')
    if not re.fullmatch(r'[0-9a-f]{40}', str(provenance.get('model_hub_revision', ''))):
        raise ValueError('Expected a pinned TRIBE checkpoint revision in the inference provenance.')
    raw_digest = sha256(raw_path)
    if provenance.get('native_predictions_sha256') != raw_digest:
        raise ValueError('Numerical predictions archive SHA-256 differs from inference provenance.')
    if clip_path is not None and sha256(clip_path) != provenance.get('stimulus_sha256'):
        raise ValueError('Exact inference clip SHA-256 differs from inference provenance.')
    if original_path is not None:
        with original_path.open('rb') as source:
            if hashlib.file_digest(source, 'md5').hexdigest() != SOURCE_MD5:
                raise ValueError('The original Monkey1 movie differs from the official MD5.')
    with np.load(raw_path, allow_pickle=False) as archive:
        stimulus = np.asarray(archive['time_seconds'], dtype=float)
        target = np.asarray(archive['bold_target_seconds'], dtype=float)
        values = np.asarray(archive['predictions'], dtype=np.float32)
    if (stimulus.ndim != 1 or len(stimulus) < 2 or not np.isfinite(stimulus).all()
            or stimulus[0] < 0 or stimulus[0] > 2.5 or not (np.diff(stimulus) > 0).all()
            or target.shape != stimulus.shape or not np.allclose(target, stimulus + TARGET_OFFSET, rtol=0, atol=.001)
            or values.shape != (len(stimulus), 20484) or not np.isfinite(values).all()):
        raise ValueError('Expected finite 20,484-vertex TRIBE predictions, ascending clip times and +5 s target times.')
    if target[-1] < TEST_WINDOW[1] - TR:
        raise ValueError('Predictions do not cover the prespecified held-out window through movie time 145 s.')
    projected, ids = collapse_vertices(values, vertex_parcel_ids)
    n_vertices = np.bincount(vertex_parcel_ids)[1:]
    result_checks = {
        'predictions_sha256': raw_digest, 'prediction_provenance_sha256': sha256(provenance_path),
        'local_inference_clip_sha256_verified': clip_path is not None,
        'local_original_movie_md5_verified': original_path is not None,
        'surface_array_shape': list(values.shape), 'projected_array_shape': list(projected.shape),
        'stimulus_time_span_seconds': [float(stimulus[0]), float(stimulus[-1])],
        'bold_target_time_span_seconds': [float(target[0]), float(target[-1])],
        'shortest_longest_vertices_per_parcel': [int(n_vertices.min()), int(n_vertices.max())],
        'min_max_parcel_prediction_temporal_sd': [float(projected.std(axis=0).min()), float(projected.std(axis=0).max())],
    }
    if np.any(projected.std(axis=0) <= 1e-8):
        raise ValueError('At least one projected parcel has a constant predicted response.')
    return target, projected, ids, provenance, result_checks


def prepare_run(movie_time, bold, eye, target, predicted):
    sample = np.arange(SHIFT + GAZE_LAGS.max(), len(movie_time))
    lags = sample[:, None] - GAZE_LAGS
    # Movie time includes scanner volume midpoint and task-to-clip start correction.
    raw = sample_tribe(target, predicted, movie_time[sample])
    aligned = eye[lags].reshape(len(sample), -1)
    shifted = eye[lags - SHIFT].reshape(len(sample), -1)
    observed = bold[sample]
    shared = np.logical_and.reduce([np.isfinite(x).all(axis=1) for x in (raw, aligned, shifted, observed)])
    row_time = movie_time[sample]
    def take(window):
        keep = shared & (row_time >= window[0]) & (row_time < window[1])
        return tuple(x[keep] for x in (raw, aligned, shifted, observed))
    return take(TRAIN_WINDOW), take(TEST_WINDOW)


def score_participant(fit_runs, test_runs):
    fit_tribe, fit_eye, fit_shifted, fit_measured = map(np.concatenate, zip(*fit_runs))
    measured_scores = []
    for raw, eye, shifted, observed in test_runs:
        fit_base, calibrated = calibrate(fit_tribe, fit_measured, raw)
        residual = fit_measured - fit_base
        eye_correction, = ridge_path(fit_eye, residual, eye, [RESIDUAL_RIDGE])
        shift_correction, = ridge_path(fit_shifted, residual, shifted, [RESIDUAL_RIDGE])
        estimates = (raw, calibrated, calibrated + eye_correction, calibrated + shift_correction)
        measured_scores.append(np.stack([pearson(prediction, observed) for prediction in estimates]))
    return np.mean(measured_scores, axis=0)


def evaluate(measured_path, raw_path, provenance_path, clip_path=None, original_path=None):
    with np.load(measured_path, allow_pickle=False) as source:
        measured = dict(source)
    target, predicted, atlas_ids, provenance, checks = project_predictions(
        raw_path, provenance_path, measured['vertex_parcel_ids'], clip_path, original_path,
    )
    if not np.array_equal(atlas_ids, measured['parcel_ids']):
        raise ValueError('The projected cortical Schaefer IDs must exactly match all measured columns.')
    eyes = measured['gaze'][..., [measured['gaze_feature_names'].tolist().index(feature) for feature in GAZE_FEATURES]].astype(float)
    eyes[..., -1] = np.log1p(eyes[..., -1])
    scores, included, counts, exclusions = [], [], {}, {}
    for index, name in enumerate(measured['subjects'].tolist()):
        fit_runs = []
        test_runs = []
        for r, run in enumerate(measured['runs'].tolist()):
            length = measured['lengths'][index, r]
            key = f'{name}/run-{run:02}'
            if length == 0:
                exclusions[key] = 'No paired measured run after acquisition QA.'
                continue
            t = measured['movie_seconds'][index, r, :length]
            bold = measured['bold'][index, r, :length]
            fit, test = prepare_run(t, bold, eyes[index, r, :length], target, predicted)
            tr_count, te_count = len(fit[-1]), len(test[-1])
            counts[key] = {'fit': tr_count, 'held_out': te_count}
            if tr_count < MIN_ROWS or te_count < MIN_ROWS:
                exclusions[key] = 'Insufficient shared fit/held-out samples.'
                continue
            fit_runs.append(fit)
            test_runs.append(test)
        if fit_runs:
            scores.append(score_participant(fit_runs, test_runs))
            included.append(name)
    if len(scores) < MIN_PEOPLE:
        raise ValueError(f'Only {len(scores)} participants have enough matched measured and predicted data.')
    return np.stack(scores), measured['parcel_names'], counts, exclusions, included, provenance, checks, (target, predicted)


def contrasts(scores):
    comparisons = scores[:, 2:3] - scores[:, [1, 3]]
    n_people, _, n_targets = comparisons.shape
    rng = np.random.default_rng(341501)
    boot_idx = rng.integers(n_people, size=(5000, n_people))
    intervals = np.percentile(comparisons[boot_idx].mean(axis=1), [2.5, 97.5], axis=0)
    # Shared subject sign flips retain each participant's correlation difference across all targets.
    flips = rng.choice([-1., 1.], size=(30000, n_people))
    nulls = flips @ comparisons.reshape(n_people, -1)
    p = (1 + (nulls >= comparisons.sum(axis=0).reshape(-1) - 1e-12).sum(axis=0)) / (len(flips) + 1)
    return p.reshape(2, n_targets).max(axis=0), intervals


def result_row(scores, interval, p):
    raw, baseline, aligned, shifted = scores.mean(axis=0)
    return {
        'pearson_r': dict(zip(CONDS, (float(raw), float(baseline), float(aligned), float(shifted)))),
        'aligned_vs_calibrated_r_delta': float(aligned - baseline), 'aligned_vs_shifted_r_delta': float(aligned - shifted),
        'aligned_vs_calibrated_bootstrap_ci95': interval[:, 0].tolist(),
        'aligned_vs_shifted_bootstrap_ci95': interval[:, 1].tolist(), 'paired_both_controls_p': float(p),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measured', type=Path, required=True)
    parser.add_argument('--prediction', type=Path, required=True)
    parser.add_argument('--provenance', type=Path, required=True)
    parser.add_argument('--clip', type=Path, help='Verify the SHA-256 of the actual inference clip')
    parser.add_argument('--original-stimulus', type=Path, help='Verify the MD5 of the original public Movie1.avi')
    parser.add_argument('--projected-output', type=Path, help='Optional Schaefer parcel projection NPZ')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        scores, names, counts, exclusions, participants, provenance, projection, projected = evaluate(
            args.measured, args.prediction, args.provenance, args.clip, args.original_stimulus,
        )
    except (KeyError, OSError, ValueError) as exc:
        parser.exit(2, f'{exc}\n')
    parcels = []
    probabilities, intervals = contrasts(scores)
    adjusted = false_discovery_control(probabilities, method='bh')
    for index, name in enumerate(names.tolist()):
        row = result_row(scores[:, :, index], intervals[:, :, index], probabilities[index])
        row['q_bh'] = float(adjusted[index])
        row['passes_both_controls'] = bool(adjusted[index] < .05 and row['aligned_vs_calibrated_r_delta'] > 0 and row['aligned_vs_shifted_r_delta'] > 0)
        parcels.append({'id': index + 1, 'name': name, **row})
    visual = np.array([bool(re.match(r'7Networks_(LH|RH)_Vis_', name)) for name in names])
    visual_scores = scores[:, :, visual].mean(axis=2, keepdims=True)
    p_vis, ci_vis = contrasts(visual_scores)
    primary = result_row(visual_scores[:, :, 0], ci_vis[:, :, 0], p_vis[0])
    primary['parcel_count'] = int(visual.sum())
    report = {
        'status': 'NATVIEW Monkey1 retrospective held-out clip pilot',
        'primary': {'endpoint': 'Mean of the Schaefer visual-network parcel held-out Pearson correlations', **primary},
        'n_participants': len(participants), 'n_repeats': len(counts.keys() - exclusions.keys()),
        'participants': participants, 'row_counts_per_repeat': counts, 'excluded_repeats': exclusions,
        'protocol': {
            'fit_movie_seconds': TRAIN_WINDOW, 'held_out_movie_seconds': TEST_WINDOW,
            'target_offset_seconds': TARGET_OFFSET, 'measured_TR_seconds': TR, 'shifted_gaze_seconds': -SHIFT * TR,
            'gaze_lags_seconds': tuple(float(lag) for lag in GAZE_LAGS * TR), 'gaze_features': GAZE_FEATURES,
            'residual_ridge': RESIDUAL_RIDGE, 'min_common_TRs_per_window_and_repeat': MIN_ROWS,
            'calibration': 'Shared nonnegative affine calibration fitted by participant and parcel on pooled training-time repeats.',
            'scoring': 'Same observed rows for all arms. Pearson correlations per held-out repeat, averaged within participant and then across participants. Participant bootstrap CIs and one-sided paired sign flips against both controls. BH correction over secondary parcels.',
            'scope': 'One movie, short chronological holdout and dedicated calibrated gaze correction. Observational evidence for the recorded cohort only.',
        },
        'raw_prediction_checks': projection, 'source_prediction_provenance': provenance,
        'measured_sha256': sha256(args.measured), 'parcels': parcels,
        'secondary_parcels_passing_both_controls': sum(parcel['passes_both_controls'] for parcel in parcels),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix('.tmp')
    temporary.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    temporary.replace(args.output)
    if args.projected_output:
        args.projected_output.parent.mkdir(parents=True, exist_ok=True)
        target, values = projected
        np.savez_compressed(args.projected_output, predictions=values, time_seconds=target - TARGET_OFFSET,
                            bold_target_seconds=target, parcel_names=names, parcel_ids=np.arange(1, len(names) + 1))
    print(f'{len(participants)} participants / {report["n_repeats"]} scored repeats')
    print(json.dumps(report['primary'], indent=2))
    print('Secondary parcels passing both controls:', report['secondary_parcels_passing_both_controls'])


if __name__ == '__main__':
    main()
