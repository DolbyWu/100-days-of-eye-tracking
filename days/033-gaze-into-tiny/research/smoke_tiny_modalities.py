#!/usr/bin/env python3
"""Check the official Universal Brain Tiny inference paths on a CPU.

Run with Python 3.12+ and universal-brain==0.1.1. The official Tiny release
must already exist locally; pass its directory or use the pinned Hub cache.
Use an existing MNE public fsaverage subject for the iEEG/fNIRS atlas. This
avoids downloading MNE's entire fsaverage package just to read aparc+aseg.
With --mne-fif, also test the official processor on public MNE EEG and MEG.
The fMRI encoder may fetch small official atlas files into a temporary cache.
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import sys
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch


REVISION = "ff11aae548ba58e318f041e2aed581ee69f85383"
SYNTHETIC_SHAPES = {
    "eeg": (12, 1600),
    "meg": (8, 1600),
    "ieeg": (12, 4000),
    "fnirs": (8, 80),
    "fmri": (91282, 16),
}
UNSUPPORTED_DEVICES = ("gaze", "pupil", "imu", "scene", "stimulus", "dino")


def synthetic_inputs(torch, modality):
    channels, samples = SYNTHETIC_SHAPES[modality]
    inputs = {"x": torch.randn(1, channels, samples)}
    if modality == "fmri":
        return inputs

    if modality == "fnirs":
        angles = torch.arange(channels // 2) * 1.15
        midpoints = torch.stack(
            (.075 * angles.cos(), .075 * angles.sin(), torch.full_like(angles, .03)), dim=-1
        )
        positions = midpoints.repeat_interleave(2, dim=0).unsqueeze(0)
    else:
        positions = torch.randn(1, channels, 3)
        direction = positions / positions.norm(dim=-1, keepdim=True)
        positions = direction * (.30 if modality == "ieeg" else .08)
        if modality == "meg":
            kinds = torch.nn.functional.one_hot(torch.arange(channels) % 2, 2).float()
            positions = torch.cat((positions, direction, kinds.unsqueeze(0)), dim=-1)
    inputs["channel_positions"] = positions
    return inputs


def record_forward(torch, encoder, inputs, modality, source, started):
    with torch.inference_mode():
        output = encoder(**inputs)
    finite = bool(output.isfinite().all())
    return {
        "modality": modality,
        "input_source": source,
        "input_shape": list(inputs["x"].shape),
        "output_shape": list(output.shape),
        "finite": finite,
        "passed": finite and output.ndim == 3 and output.shape[0] == 1 and output.shape[-1] == 192,
        "elapsed_seconds": round(perf_counter() - started, 3),
    }


def audit(args):
    # Do not create bytecode, write global MNE settings, or fetch model weights.
    sys.dont_write_bytecode = True
    os.environ["MNE_DONTWRITE_HOME"] = "true"
    os.environ["HF_HUB_OFFLINE"] = "1"
    import mne
    import torch
    from huggingface_hub import snapshot_download
    from loguru import logger
    from safetensors import safe_open
    from universal_brain import load_encoder, load_processor

    logger.remove()
    mne.set_log_level("ERROR")
    torch.set_num_threads(2)
    torch.manual_seed(9)
    release = args.checkpoint
    if release is None:
        release = Path(snapshot_download("facebook/universal-brain-tiny",
                                         revision=REVISION, local_files_only=True))
    for filename in ("config.json", "model.safetensors"):
        if not (release / filename).is_file():
            raise ValueError(f"Tiny release is missing {filename}")
    with safe_open(release / "model.safetensors", framework="pt") as weights:
        tokenizers = sorted({key.split(".")[1] for key in weights.keys()
                             if key.startswith("tokenizers.")})
    report = {
        "release": "facebook/universal-brain-tiny",
        "expected_revision": REVISION,
        "checkpoint_tokenizers": tokenizers,
        "runtime": {
            "system": platform.system(),
            "architecture": platform.machine(),
            "compute": "CPU",
            "torch": str(torch.__version__),
            "universal_brain": version("universal-brain"),
        },
        "native_checks": [],
        "unsupported_device_checks": [],
    }
    with TemporaryDirectory(prefix="tiny-official-atlases-") as cache, patch.object(
        mne.datasets, "fetch_fsaverage", return_value=args.fsaverage
    ):
        torch.hub.set_dir(cache)
        for modality in SYNTHETIC_SHAPES:
            started = perf_counter()
            try:
                encoder = load_encoder(release, device=modality, progress=False).eval()
                inputs = synthetic_inputs(torch, modality)
                row = record_forward(torch, encoder, inputs, modality, "synthetic", started)
                del encoder, inputs
            except Exception as error:
                row = {"modality": modality, "input_source": "synthetic",
                       "passed": False, "error_type": type(error).__name__}
            report["native_checks"].append(row)
            gc.collect()

        if args.mne_fif is not None:
            for modality in ("eeg", "meg"):
                started = perf_counter()
                try:
                    processor = load_processor(release, device=modality)
                    inputs = processor(args.mne_fif, starts=[10.0], duration=1.0)
                    encoder = load_encoder(release, device=modality, progress=False).eval()
                    row = record_forward(torch, encoder, inputs, modality, "MNE public sample", started)
                    del processor, encoder, inputs
                except Exception as error:
                    row = {"modality": modality, "input_source": "MNE public sample",
                           "passed": False, "error_type": type(error).__name__}
                report["native_checks"].append(row)
                gc.collect()

        for device in UNSUPPORTED_DEVICES:
            try:
                load_encoder(release, device=device, progress=False)
            except Exception as error:
                row = {"device": device, "rejected": True, "error_type": type(error).__name__}
                if isinstance(error, KeyError) and error.args == ("neuro",):
                    row["missing_key"] = "neuro"
            else:
                row = {"device": device, "rejected": False}
            report["unsupported_device_checks"].append(row)
    report["passed"] = (
        tokenizers == sorted(SYNTHETIC_SHAPES)
        and all(row["passed"] for row in report["native_checks"])
        and all(row["rejected"] for row in report["unsupported_device_checks"])
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, help="Local official Tiny release (defaults to pinned Hub cache)")
    parser.add_argument("--fsaverage", required=True, type=Path, help="Existing MNE public fsaverage subject folder")
    parser.add_argument("--mne-fif", type=Path, help="Optional public MNE sample_audvis_raw.fif")
    parser.add_argument("--out", type=Path, help="Write the same JSON that is printed to stdout")
    args = parser.parse_args()
    if not (args.fsaverage / "mri" / "aparc+aseg.mgz").is_file():
        parser.error("--fsaverage must contain mri/aparc+aseg.mgz")
    if args.mne_fif is not None and not args.mne_fif.is_file():
        parser.error("--mne-fif must be an existing FIF file")
    try:
        report = audit(args)
    except Exception as error:
        report = {"passed": False, "error_type": type(error).__name__}
    payload = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if args.out is not None:
        args.out.write_text(payload, encoding="utf-8")
    print(payload, end="")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
