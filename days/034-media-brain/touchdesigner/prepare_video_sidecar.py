"""Convert the first 24 seconds of the archived NATVIEW predictions for Day 34."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from import_tribe import convert


ROOT = Path(__file__).resolve().parent
DURATION = 24


def main():
    assets = ROOT / "assets"
    media = assets / "natview-monkey1.mp4"
    archive = ROOT.parent / "research" / "natview" / "monkey1_0-150_tribe_pilot.npz"
    with np.load(archive, allow_pickle=False) as data, TemporaryDirectory() as scratch:
        times = data["time_seconds"]
        excerpt = times < DURATION
        predictions = Path(scratch) / "predictions.npz"
        np.savez(predictions, predictions=data["predictions"][excerpt], time_seconds=times[excerpt])
        print(convert(media, predictions, assets / "tribe-geometry.npz", media.with_suffix(".tribe.npz")))


if __name__ == "__main__":
    main()
