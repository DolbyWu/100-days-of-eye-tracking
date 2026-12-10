#!/usr/bin/env python3
"""Smoke-test Meta Tiny with synchronized public Pupil Core and real EEG."""

import argparse
import hashlib
import json
from pathlib import Path

import mne
import numpy as np
import pyxdf
import torch
from universal_brain import load_encoder, load_processor


REVISION = "ff11aae548ba58e318f041e2aed581ee69f85383"
SOURCE = "https://s3.amazonaws.com/openneuro.org/ds007262/sourcedata/xdf/001_arithmetic.xdf"
CONFIDENCE_THRESHOLD = 0.6


def channel_metadata(stream):
    return stream["info"]["desc"][0]["channels"][0]["channel"]


def pick_by_name(streams, name):
    matches = [stream for stream in streams if stream["info"]["name"] == [name]]
    if len(matches) != 1:
        raise ValueError(f"Expected one {name} stream, found {len(matches)}")
    return matches[0]


def stream_details(stream):
    timestamps = stream["time_stamps"]
    return {
        "name": stream["info"]["name"][0],
        "type": stream["info"]["type"][0],
        "shape": list(np.shape(stream["time_series"])),
        "nominal_hz": float(stream["info"]["nominal_srate"][0]),
        "clock_correction_samples": len(stream["clock_times"]),
        "duration_seconds": float(timestamps.max() - timestamps.min()),
    }


def build_raw_eeg(stream):
    channels = channel_metadata(stream)
    picks = [i for i, channel in enumerate(channels) if channel.get("type") == ["eeg"]]
    if not picks or any(channels[i]["unit"] != ["microvolts"] for i in picks):
        raise ValueError("The XDF EEG channels must have named microvolt units")
    names = [channels[i]["label"][0].replace("FP", "Fp") for i in picks]
    rate = float(stream["info"]["nominal_srate"][0])
    corrected = stream["time_stamps"]
    steps = np.diff(corrected)
    if min(steps) < 0.5 / rate or max(steps) > 1.5 / rate:
        raise ValueError("This script needs contiguous EEG samples on the synchronized clock")
    microvolts = stream["time_series"][:, picks].astype(np.float64)
    info = mne.create_info(names, rate, "eeg")
    raw = mne.io.RawArray(microvolts.T * 1e-6, info, verbose="ERROR")
    raw.set_montage(mne.channels.make_standard_montage("standard_1020"), on_missing="raise")
    return raw, corrected


def gaze_summary(stream, eeg_times, eeg_rate, window_count):
    source_times = stream["time_stamps"]
    names = [channel["label"][0] for channel in channel_metadata(stream)]
    values = stream["time_series"]
    if len(names) != values.shape[1]:
        raise ValueError("Eye channel metadata does not match sample width")
    order = np.argsort(source_times, kind="stable")
    times = source_times[order]
    ordered = values[order]
    gaze = ordered[:, [names.index("norm_pos_x"), names.index("norm_pos_y")]]
    confidence = ordered[:, names.index("confidence")]
    diameter = ordered[:, [names.index("diameter0_3d"), names.index("diameter1_3d")]]
    eye_valid = (
        np.isfinite(gaze).all(axis=1)
        & ((gaze >= 0) & (gaze <= 1)).all(axis=1)
        & (confidence >= CONFIDENCE_THRESHOLD)
    )
    pupil_valid = np.isfinite(diameter) & (diameter > 0)
    windows = []
    sample_count = int(eeg_rate)
    candidates = np.linspace(10, len(eeg_times) / eeg_rate - 11, window_count * 3)
    for candidate in candidates:
        i = int(round(candidate * eeg_rate))
        lower, upper = np.searchsorted(times, (eeg_times[i], eeg_times[i + sample_count]))
        valid = eye_valid[lower:upper]
        if valid.size < 30 or valid.mean() < 0.65:
            continue
        pupil_mask = pupil_valid[lower:upper] & valid[:, None]
        windows.append({
            "start_seconds_eeg": i / eeg_rate,
            "eye_samples": int(valid.size),
            "valid_gaze_samples": int(valid.sum()),
            "has_valid_diameter_in_both_columns": bool(pupil_mask.any(axis=0).all()),
        })
        if len(windows) == window_count:
            break
    if not windows:
        raise ValueError("No synchronized one-second EEG/gaze windows with sufficient gaze data")
    return windows, {
        "channels": names,
        "nonincreasing_timestamps_before_sort": int((np.diff(source_times) <= 0).sum()),
        "valid_gaze_samples": int(eye_valid.sum()),
        "positive_finite_pupil_diameter_samples_by_raw_columns_0_1": pupil_valid.sum(axis=0).tolist(),
        "first_gaze_minus_first_eeg_seconds": float(times[0] - eeg_times[0]),
        "overlap_seconds": float(min(times[-1], eeg_times[-1]) - max(times[0], eeg_times[0])),
        "confidence_threshold_for_window_qc": CONFIDENCE_THRESHOLD,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xdf", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--windows", type=int, default=8)
    args = parser.parse_args()
    if args.windows < 1:
        parser.error("--windows must be positive")
    torch.set_num_threads(4)
    streams, _ = pyxdf.load_xdf(str(args.xdf), synchronize_clocks=True, dejitter_timestamps=True)
    eeg = pick_by_name(streams, "EEGStream")
    eye = pick_by_name(streams, "pupil_capture")
    raw, times = build_raw_eeg(eeg)
    windows, eye_details = gaze_summary(eye, times, raw.info["sfreq"], args.windows)
    starts = [item["start_seconds_eeg"] for item in windows]
    processor = load_processor("tiny", device="eeg", revision=REVISION)
    inputs = processor(raw, starts=starts, duration=1.0)
    encoder = load_encoder("tiny", device="eeg", revision=REVISION, progress=False).eval()
    with torch.inference_mode():
        tokens = encoder(**inputs)
        encoder.representation = "registers"
        registers = encoder(**inputs)
    if not (torch.isfinite(tokens).all() and torch.isfinite(registers).all()):
        raise ValueError("Tiny returned nonfinite values")
    if len(tokens) != len(windows) or registers.shape != (len(windows), 4, 192):
        raise ValueError("Tiny output batch or register dimensions did not match the selected windows")
    with args.xdf.open("rb") as recording:
        source_hash = hashlib.file_digest(recording, "sha256").hexdigest()
    report = {
        "dataset": "OpenNeuro ds007262 v1.1.0, CC0, Pupil Core + EEG arithmetic, sub-001",
        "xdf_download": SOURCE,
        "xdf_size_bytes": args.xdf.stat().st_size,
        "xdf_sha256": source_hash,
        "synchronization": "pyxdf LSL clock-offset correction and regular-stream dejittering",
        "streams": [stream_details(stream) for stream in streams],
        "pupil_capture": eye_details,
        "eeg_channels": raw.ch_names,
        "eeg_montage": "MNE standard_1020 template, participant electrode locations not measured",
        "model": "facebook/universal-brain-tiny",
        "revision": REVISION,
        "model_input": "measured EEG only via official device=eeg processor",
        "native_eeg_shapes": {key: list(value.shape) for key, value in inputs.items()},
        "token_shape": list(tokens.shape),
        "register_shape": list(registers.shape),
        "register_adjacent_rms_difference": (
            float((registers[1:] - registers[:-1]).square().mean().sqrt()) if len(registers) > 1 else None
        ),
        "selected_windows": {
            "count": len(windows),
            "seconds_per_window": 1,
            "eye_samples": sum(item["eye_samples"] for item in windows),
            "valid_gaze_samples": sum(item["valid_gaze_samples"] for item in windows),
            "windows_with_valid_diameter_in_both_columns": sum(
                item["has_valid_diameter_in_both_columns"] for item in windows
            ),
        },
        "scope": "Single recording smoke test. Paired gaze and pupil summaries; no eye-to-brain model or accuracy evaluated.",
    }
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(args.report)
    print(json.dumps({key: report[key] for key in ("native_eeg_shapes", "token_shape", "register_shape")}))


if __name__ == "__main__":
    main()
