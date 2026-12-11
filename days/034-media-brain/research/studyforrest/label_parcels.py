"""Annotate StudyForrest Shen parcels with approximate structural atlas overlaps."""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import nibabel as nib
from nibabel.processing import resample_from_to
import numpy as np


def atlas_labels(directory, name, target):
    source = nib.load(directory / f"{name}.nii.gz")
    values = np.asarray(resample_from_to(source, target, order=0).dataobj, dtype=int)
    xml = ET.parse(directory / f"{name}.xml")
    labels = {int(label.attrib["index"]) + 1: label.text for label in xml.findall(".//label")}
    return values, labels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("atlas_directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    shen = nib.load(args.atlas_directory / "shen.nii.gz")
    atlas = np.asarray(shen.dataobj, dtype=int)
    named = {
        name: atlas_labels(args.atlas_directory, name, (shen.shape, shen.affine))
        for name in ("cortex", "sub", "cerebellum")
    }
    results = {}
    for number in np.unique(atlas[atlas != 0]):
        mask = atlas == number
        centroid = nib.affines.apply_affine(shen.affine, np.argwhere(mask).mean(axis=0))
        best_overlap = 0.0
        best_name = ""
        for region, (vol, names) in named.items():
            counts = np.bincount(vol[mask])
            for code in np.flatnonzero(counts[1:]) + 1:
                label = names.get(code, "")
                if not label or "Cerebral" in label or "Ventricle" in label:
                    continue
                overlap = counts[code] / mask.sum()
                if overlap > best_overlap:
                    best_overlap = overlap
                    best_name = label
        hemisphere = "L" if centroid[0] < -2 else "R" if centroid[0] > 2 else "Midline"
        best_name = best_name.removeprefix("Left ").removeprefix("Right ")
        label = f"{hemisphere} {best_name}" if best_overlap >= 0.12 else f"{hemisphere} Shen parcel {number}"
        results[str(number)] = {
            "label": label,
            "mni": centroid.round(1).tolist(),
            "atlas_overlap": round(float(best_overlap), 3),
        }
    args.output.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
