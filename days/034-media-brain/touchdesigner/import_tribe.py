"""Create a Day 34 sidecar from an actual TRIBE v2 fsaverage5 prediction."""
import argparse
import hashlib
from pathlib import Path

import numpy as np


VERTICES_PER_HEMISPHERE = 10242


def colorize(values, limit):
    """Render signed predictions with one clip-wide scale for all frames."""
    relative = np.clip(values / limit, -1, 1)
    neutral = np.array([149, 152, 156], dtype=np.float32)
    low = np.array([43, 124, 217], dtype=np.float32)
    high = np.array([255, 96, 49], dtype=np.float32)
    destination = np.where((relative > 0)[..., None], high, low)
    opacity = abs(relative)[..., None]
    return np.rint(neutral * (1 - opacity) + destination * opacity).astype(np.uint8)


def convert(media, source, geometry, output):
    with np.load(source, allow_pickle=False) as raw:
        samples = raw["predictions"] if "predictions" in raw else raw["preds"]
        times = raw["time_seconds"]
    if samples.ndim != 2 or samples.shape[1] != 2 * VERTICES_PER_HEMISPHERE:
        raise ValueError("Expected T by 20484 cortical predictions (fsaverage5; left vertices then right)")
    if (times.shape != (len(samples),) or len(times) < 1 or times[0] < 0
            or (np.diff(times) <= 0).any()
            or not np.isfinite(samples).all() or not np.isfinite(times).all()):
        raise ValueError("Use finite, ascending, playback-aligned timestamps and finite predictions")
    limit = max(1e-8, float(np.quantile(abs(samples), .98)))
    hemispheres = {}
    with np.load(geometry, allow_pickle=False) as mesh:
        for side, values in zip(("lh", "rh"), np.split(samples, 2, axis=1)):
            triangles = mesh[side + "_faces"].astype(np.int64)
            if triangles.shape != (20480, 3) or triangles.min() < 0 or triangles.max() >= VERTICES_PER_HEMISPHERE:
                raise ValueError("Invalid fsaverage5 surface ordering")
            # Each triangle averages exactly its three modeled vertices.
            face_values = values[:, triangles].mean(axis=2)
            hemispheres["color_" + side] = colorize(face_values, limit)
    digest = hashlib.sha256()
    with media.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    media_sha256 = digest.hexdigest()
    if output.resolve() in (media.resolve(), source.resolve(), geometry.resolve()):
        raise ValueError("The sidecar must be separate from the input files")
    with output.open("wb") as sidecar:
        np.savez_compressed(sidecar, **hemispheres, time_seconds=times, media_sha256=media_sha256,
                            kind="tribe_v2_inference", color_limit=limit)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path)
    parser.add_argument("prediction", type=Path,
                        help="NPZ containing predictions or preds and time_seconds in stimulus playback time")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--geometry", type=Path,
                        default=Path(__file__).parent / "assets" / "tribe-geometry.npz")
    options = parser.parse_args()
    print(convert(options.media, options.prediction, options.geometry,
                  options.output or options.media.with_suffix(".tribe.npz")))
