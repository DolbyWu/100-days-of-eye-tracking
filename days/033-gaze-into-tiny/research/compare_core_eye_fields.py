#!/usr/bin/env python3
"""Compare eye field groups with a fixed forward-blocked EEG register baseline."""

import argparse
import json
from pathlib import Path

import numpy as np
import pyxdf
import torch
from sklearn.preprocessing import RobustScaler
from universal_brain import load_encoder, load_processor

from check_pupil_core_eeg import REVISION, SOURCE, build_raw_eeg, channel_metadata, pick_by_name


ALPHA = 100.0
GAP_SECONDS = 5
FILTER_EDGE_MARGIN = 18
MIN_CONFIDENCE = 0.6
MIN_VALID_SHARE = 0.75
MIN_SAMPLES_PER_QUARTER = 15


def window_summary(values, quarters):
    center = np.median(values, axis=0)
    dispersion = np.median(np.abs(values - center), axis=0)
    medians = np.stack([np.median(values[quarters == i], axis=0) for i in range(4)])
    slope = np.array([-1.2, -0.4, 0.4, 1.2]) @ medians
    return np.concatenate((center, dispersion, slope))


def eye_features(stream, eeg_times, rate):
    names = [x["label"][0] for x in channel_metadata(stream)]
    order = np.argsort(stream["time_stamps"], kind="stable")
    times = stream["time_stamps"][order]
    values = stream["time_series"][order]
    # An irregular device stream can arrive out of order or repeat a sample timestamp.
    unique = np.r_[True, np.diff(times) > 0]
    times, values = times[unique], values[unique]

    def channels(labels):
        return values[:, [names.index(label) for label in labels]]

    gaze = channels(["norm_pos_x", "norm_pos_y"])
    confidence = channels(["confidence"])[:, 0]
    pupils = channels(["diameter0_3d", "diameter1_3d"])
    rays = channels([f"gaze_normal{side}_{axis}" for side in range(2) for axis in "xyz"])
    origins = channels([f"eye_center{side}_3d_{axis}" for side in range(2) for axis in "xyz"])
    ray_norms = np.linalg.norm(rays.reshape(-1, 2, 3), axis=2)
    origin_norms = np.linalg.norm(origins.reshape(-1, 2, 3), axis=2)
    valid = (
        (confidence >= MIN_CONFIDENCE)
        & ((gaze >= 0) & (gaze <= 1)).all(axis=1)
        & ((pupils >= 1) & (pupils <= 9)).all(axis=1)
        & ((ray_norms >= 0.95) & (ray_norms <= 1.05)).all(axis=1)
        & ((origin_norms >= 1) & (origin_norms <= 100)).all(axis=1)
    )
    pupil_with_difference = np.column_stack((pupils, pupils[:, 0] - pupils[:, 1]))
    geometry = np.column_stack((rays, origins))
    rate = int(rate)
    kept = []
    feature_groups = {key: [] for key in ("gaze", "pupil", "geometry")}
    # The end margins avoid edge transients. The forward split is predeclared in seconds.
    for second in range(10, len(eeg_times) // rate - 10):
        i = second * rate
        t0, t1 = eeg_times[i], eeg_times[i + rate]
        lo, hi = np.searchsorted(times, [t0, t1])
        good = valid[lo:hi]
        if not good.size or np.mean(good) < MIN_VALID_SHARE:
            continue
        quarters = np.minimum(((times[lo:hi][good] - t0) / (t1 - t0) * 4).astype(int), 3)
        if np.any(np.bincount(quarters, minlength=4) < MIN_SAMPLES_PER_QUARTER):
            continue
        for key, data in (("gaze", gaze), ("pupil", pupil_with_difference), ("geometry", geometry)):
            feature_groups[key].append(window_summary(data[lo:hi][good], quarters))
        kept.append(second)
    return np.array(kept), {key: np.array(data) for key, data in feature_groups.items()}


def predict_ridge(train, test, y_train):
    center = train.mean(axis=0)
    scale = np.maximum(train.std(axis=0), 1e-6)
    x = (train - center) / scale
    x_test = (test - center) / scale
    weights = np.linalg.solve(x.T @ x + np.eye(x.shape[1]) * ALPHA, x.T @ y_train)
    return x_test @ weights


def compare(starts, groups, labels, run_seconds):
    groups_to_use = {
        "mean": (),
        "gaze_2d": ("gaze",),
        "gaze_2d_pupil_3d": ("gaze", "pupil"),
        "gaze_2d_ray_origin": ("gaze", "geometry"),
        "gaze_2d_pupil_3d_ray_origin": ("gaze", "pupil", "geometry"),
    }
    totals = dict.fromkeys(groups_to_use, 0.0)
    folds = []
    for train_end, test_end in ((0.55, 0.75), (0.75, 1.0)):
        cut = int(run_seconds * train_end)
        end = int(run_seconds * test_end)
        train = starts < cut - GAP_SECONDS
        test = (starts >= cut) & (starts < end)
        if train.sum() < 30 or test.sum() < 15:
            raise ValueError("Too few common complete windows for the predefined temporal blocks")
        center = labels[train].mean(axis=0)
        variance = labels[train].std(axis=0)
        scale = np.maximum(variance, np.median(variance) * 0.05)
        train_y = (labels[train] - center) / scale
        test_y = (labels[test] - center) / scale
        sums = {}
        for label, names in groups_to_use.items():
            if names:
                features = np.column_stack([groups[group] for group in names])
                pred = predict_ridge(features[train], features[test], train_y)
            else:
                pred = 0
            sums[label] = float(np.square(test_y - pred).sum())
            totals[label] += sums[label]
        folds.append({
            "train_window_count": int(train.sum()),
            "test_window_count": int(test.sum()),
            "train_before_seconds": cut - GAP_SECONDS,
            "test_interval_seconds": [cut, end],
            "mse_relative_to_each_training_mean_baseline": {key: value / sums["mean"] for key, value in sums.items()},
        })
    return {
        "folds": folds,
        "pooled_relative_mse": {key: value / totals["mean"] for key, value in totals.items()},
    }


def independent_eeg_inputs(raw, starts, features):
    rate = int(raw.info["sfreq"])
    duration = raw.n_times // rate
    boundaries = (0, int(duration * 0.55), int(duration * 0.75), duration)
    processor = load_processor("tiny", device="eeg", revision=REVISION)
    if processor.neuro.scaler != "RobustScaler" or processor.neuro.clamp != 20.0:
        raise ValueError("Tiny EEG preprocessing no longer matches the scaler replacement")
    # Fit the checkpoint's robust scaling recipe on an early calibration only.
    # Filter/resample segments separately so held-out EEG cannot influence training EEG.
    processor.neuro.scaler = None
    processor.neuro.clamp = None
    blocks, cohorts = [], []
    for block_index, (left, right) in enumerate(zip(boundaries, boundaries[1:])):
        raw_block = raw.copy().crop(tmin=left, tmax=right - 1 / rate)
        eligible = (starts >= left + FILTER_EDGE_MARGIN) & (starts < right - FILTER_EDGE_MARGIN)
        cohorts.append(eligible)
        samples = starts[eligible] - left
        if block_index == 0:
            calibration = np.arange(20, 80)
            batch = processor(raw_block, starts=np.r_[calibration, samples], duration=1.0)
            eeg_calibration = batch["x"][:len(calibration)].numpy().transpose(0, 2, 1).reshape(-1, len(raw.ch_names))
            scaler = RobustScaler().fit(eeg_calibration)
            batch = {key: value[len(calibration):] for key, value in batch.items()}
        else:
            batch = processor(raw_block, starts=samples, duration=1.0)
        center = torch.as_tensor(scaler.center_, dtype=batch["x"].dtype)[None, :, None]
        scale = torch.as_tensor(scaler.scale_, dtype=batch["x"].dtype)[None, :, None]
        batch["x"] = ((batch["x"] - center) / scale).clamp(-20, 20)
        blocks.append(batch)
    cohort = np.logical_or.reduce(cohorts)
    inputs = {key: torch.cat([block[key] for block in blocks]) for key in blocks[0]}
    return inputs, starts[cohort], {key: value[cohort] for key, value in features.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xdf", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(4)
    streams, _ = pyxdf.load_xdf(str(args.xdf), synchronize_clocks=True, dejitter_timestamps=True)
    raw, eeg_times = build_raw_eeg(pick_by_name(streams, "EEGStream"))
    starts, features = eye_features(pick_by_name(streams, "pupil_capture"), eeg_times, raw.info["sfreq"])
    print(f"{starts.size} eligible paired seconds", flush=True)
    inputs, starts, features = independent_eeg_inputs(raw, starts, features)
    print(f"{starts.size} windows after independent EEG preprocessing edge margins", flush=True)
    encoder = load_encoder("tiny", device="eeg", revision=REVISION, progress=False).eval()
    encoder.representation = "registers"
    with torch.inference_mode():
        outputs = torch.cat([
            encoder(**{name: item[i:i + 24] for name, item in inputs.items()})
            for i in range(0, len(starts), 24)
        ])
    if outputs.shape != (len(starts), 4, 192) or not torch.isfinite(outputs).all():
        raise ValueError("Native Tiny EEG register outputs were incomplete")
    result = compare(starts, features, outputs.flatten(1).numpy(), raw.n_times // int(raw.info["sfreq"]))
    report = {
        "source": SOURCE,
        "sample": "one OpenNeuro ds007262 (CC0) participant, Pupil Core + measured 19-channel EEG",
        "revision": REVISION,
        "target": "Official Tiny device=eeg, template standard_1020, four 192-dim registers per 1 s",
        "common_nonoverlapping_window_count": len(starts),
        "window_seconds": 1,
        "feature_dimensions": {key: arr.shape[1] for key, arr in features.items()},
        "feature_summary": "Median, MAD, and slope of four quarter medians per variable. Pupil uses both raw mm diameters and their within-sample difference. Rays and eye origins use both raw 3D vectors.",
        "quality_gate": "Aligned source timestamps sorted and deduplicated; confidence >=0.6, in-frame gaze, both diameters 1–9 mm, both ray norm 0.95–1.05, both origin norms 1–100 mm. >=75% jointly valid and >=15 valid samples per quarter in each window.",
        "regularization_alpha": ALPHA,
        "temporal_gap_seconds": GAP_SECONDS,
        "eeg_preprocessing": "Official band/notch/resampling on each chronological block separately, omitting 18 seconds at each edge. The official robust scaler and clamp are reproduced using only calibration seconds 20–79 from the first training block.",
        "notes": "Single-person exploratory feasibility analysis; fixed forward folds, feature/target standardization fits each training block only, baseline is its mean target. Quarter summaries use whole window, with no forecasting or cross-person generalization assessed. Ratios below one favor that model.",
        **result,
    }
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
