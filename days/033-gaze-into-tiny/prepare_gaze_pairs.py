"""Prepare synchronized ZuCo 2.0 gaze and frozen Tiny EEG register targets."""
import argparse
import csv
import json
from pathlib import Path

import mne
import numpy as np
import torch

from gaze_adapter import REVISION, STEPS, load_tiny


def mount_eeg(header):
    raw = mne.io.read_raw_brainvision(header, verbose="ERROR")
    subject = header.name.split("_", 1)[0]
    basis = header.parent / f"{subject}_space-CapTrak"
    with basis.with_name(basis.name + "_electrodes.tsv").open() as file:
        positions = {row["name"]: tuple(float(row[axis]) for axis in ("x", "y", "z"))
                     for row in csv.DictReader(file, delimiter="\t") if row["name"] in raw.ch_names}
    coords = json.loads(basis.with_name(basis.name + "_coordsystem.json").read_text())
    if coords["EEGCoordinateUnits"] != "m":
        raise ValueError("The CapTrak montage must be in meters.")
    landmarks = coords["AnatomicalLandmarkCoordinates"]
    montage = mne.channels.make_dig_montage(
        ch_pos=positions, nasion=landmarks["NAS"], lpa=landmarks["LPA"], rpa=landmarks["RPA"], coord_frame="head"
    )
    raw.set_montage(montage, on_missing="raise")
    return raw, subject


def match_gaze(header, recording_duration):
    base = header.name.removesuffix("_eeg.vhdr") + "_recording-eyetrack_physio"
    metadata = json.loads((header.parent / (base + ".json")).read_text())
    if metadata["Columns"][:3] != ["eye1_x_coordinate", "eye1_y_coordinate", "eye1_pupil_size"]:
        raise ValueError(f"Unexpected gaze column order in {base}")
    gaze = np.loadtxt(header.parent / (base + ".tsv.gz"), delimiter="\t")
    rate, offset = metadata["SamplingFrequency"], metadata["StartTime"]
    # The dataset aligns the gaze sample clock to the start of the EEG run.
    starts = np.arange(max(0, np.ceil(offset)),
                       np.floor(min(recording_duration, (len(gaze) - 1) / rate + offset)))
    tick_grid = starts[:, None] + np.arange(STEPS) / STEPS
    sample = np.rint((tick_grid - offset) * rate).astype(np.int64)
    if sample.size == 0 or sample.min() < 0 or sample.max() >= len(gaze):
        raise ValueError(f"No valid time overlap with EEG: {base}")
    registered = gaze[sample]
    xy = registered[..., :2] / np.array([800, 600])
    valid = np.isfinite(registered[..., :3]).all(axis=-1) & (registered[..., 2] > 0)
    valid &= ((0 <= xy) & (xy <= 1)).all(axis=-1)
    windows = np.concatenate((np.where(valid[..., None], xy, 0), valid[..., None]), axis=-1)
    keep = valid.mean(axis=1) >= 0.8
    return starts[keep], windows[keep].astype(np.float32)


def main():
    from universal_brain import load_processor

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--max-per-run", type=int, default=64)
    args = parser.parse_args()
    torch.set_num_threads(4)
    encoder = load_tiny()
    encoder.representation = "registers"
    processor = load_processor("tiny", device="eeg", revision=REVISION)
    archive = []
    for header in sorted(args.dataset.glob("sub-*/eeg/*_eeg.vhdr")):
        print("Preparing", header.name, flush=True)
        raw, subject = mount_eeg(header)
        starts, gaze = match_gaze(header, raw.n_times / raw.info["sfreq"])
        if len(starts) > args.max_per_run:
            indices = np.linspace(0, len(starts) - 1, args.max_per_run, dtype=int)
            starts, gaze = starts[indices], gaze[indices]
        if not len(starts):
            continue
        inputs = processor(raw, starts=starts, duration=1.0)
        if inputs["x"].shape[0] != len(gaze):
            raise RuntimeError("Eye and EEG window counts differ after processing.")
        with torch.inference_mode():
            outputs = torch.cat([encoder(**{key: val[i:i + 12] for key, val in inputs.items()})
                                 for i in range(0, len(gaze), 12)]).numpy()
        archive.append((gaze, outputs, [subject] * len(gaze), [header.stem] * len(gaze), starts))
        print(f"  {len(gaze)} paired windows, teacher {outputs.shape}", flush=True)
    if not archive:
        raise ValueError(f"No synchronous eye/EEG runs in {args.dataset}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    columns = ["gaze", "registers", "participants", "runs", "start_seconds"]
    np.savez_compressed(args.output, **{key: np.concatenate(values) for key, values in zip(columns, zip(*archive))})
    print("Saved", args.output, flush=True)


if __name__ == "__main__":
    main()
