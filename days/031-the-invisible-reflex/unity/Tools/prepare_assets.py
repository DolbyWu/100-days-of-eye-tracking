"""Create Unity resources from the pinned upstream MRI, label maps and model surfaces."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

import nibabel as nib
import numpy as np
from PIL import Image

REVISION = "75d8774d109406e7353b310e5f1f9d10e1e99dbc"
PREFIX = f"https://raw.githubusercontent.com/DolbyWu/100-days-of-eye-tracking/{REVISION}/days/019-atlas-alignment"
MODELS = {
    "brain_L.obj": "atlas-brain-L.obj", "brain_R.obj": "atlas-brain-R.obj",
    "eye_L.obj": "z-eye-L.obj", "eye_R.obj": "z-eye-R.obj",
    "chiasm.obj": "z-chiasm.obj", "tract_L.obj": "z-tract-L.obj", "tract_R.obj": "z-tract-R.obj",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_mri(source, out):
    scan_source = next(source.glob("*_T1w.nii.gz"))
    label_source = next(source.glob("*_dseg.nii.gz"))
    scan = nib.as_closest_canonical(nib.load(scan_source))
    atlas = nib.as_closest_canonical(nib.load(label_source))
    voxel = np.asarray(atlas.dataobj)
    t1 = scan.get_fdata(dtype=np.float32)
    assert scan.shape == atlas.shape and np.allclose(scan.affine, atlas.affine, rtol=0, atol=1e-6)
    assert nib.aff2axcodes(scan.affine) == ('R', 'A', 'S')
    assert np.isfinite(t1).all() and all(np.any(voxel == label) for label in (6, 57))
    lo, hi = (f(np.where(voxel > 0), axis=1) for f in (np.min, np.max))
    center = (lo + hi) / 2
    gray = np.uint8(255 * np.clip(t1 / np.percentile(t1[voxel > 0], 99.5), 0, 1) ** .92)
    cache = np.load(source / "atlas-slices.npz")
    manifest = dict(sourceCommit=REVISION, shape=list(scan.shape), affine=scan.affine.tolist(),
                    voxelAxes=["Right", "Anterior", "Superior"], cerebraLabels={"left": 57, "right": 6},
                    modelCenter=center.tolist(), modelScale=float(1.52 / (hi[1] - lo[1])),
                    modelOffset=[0, .32, -.08], views=[],
                    inputSha256={p.name: digest(p) for p in (scan_source, label_source, source / "atlas-slices.npz")})
    for axis, plane in enumerate(("sagittal", "coronal", "axial")):
        reduce = tuple(i for i in range(3) if i != axis)
        left = np.count_nonzero(voxel == 57, axis=reduce)
        right = np.count_nonzero(voxel == 6, axis=reduce)
        if axis == 0:
            indices = (int(left.argmax()), int(center[0]), int(right.argmax()))
        else:
            peak = int((left + right).argmax())
            indices = tuple(int(np.clip(peak + offset, lo[axis], hi[axis])) for offset in (-12, 0, 12))
        for slot, index in enumerate(indices):
            name = f"{plane}-{slot}"
            tile = np.take(gray, index, axis=axis).T[::-1]
            labels = np.take(voxel, index, axis=axis).T[::-1]
            assert np.array_equal(tile, cache[plane + "_mri"][index - lo[axis]])
            assert np.array_equal(labels, cache[plane + "_labels"][index - lo[axis]])
            Image.fromarray(tile).save(out / f"{name}.png")
            for side, label, color in (("left", 57, (255, 190, 91)), ("right", 6, (122, 212, 230))):
                mask = labels == label
                if not mask.any():
                    continue
                interior = mask.copy()
                p = np.pad(mask, 1)
                for neighbour in (p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]):
                    interior &= neighbour
                overlay = np.zeros((*mask.shape, 4), np.uint8)
                overlay[mask, :3] = color
                overlay[mask, 3] = 208
                overlay[interior, 3] = 112
                Image.fromarray(overlay).save(out / f"{name}-{side}.png")
            mm = scan.affine[axis, axis] * index + scan.affine[axis, 3]
            manifest["views"].append(dict(id=name, plane=plane.capitalize(), index=index, rasMm=float(mm),
                                          edge=["P/A/S", "L/R/S", "L/R/A"][axis], hasOverlay=bool(np.isin(labels, (6, 57)).any())))
    (out / "index.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[1])
    args = cli.parse_args()
    source = args.source
    out = args.project / "Assets/Resources/Imaging"
    models = args.project / "Assets/Resources/Models"
    out.mkdir(exist_ok=True, parents=True)
    models.mkdir(exist_ok=True, parents=True)
    make_mri(source, out)
    for name, renamed in MODELS.items():
        shutil.copyfile(source / name, models / renamed)
    print(f"Prepared {len(MODELS)} surfaces and 9 calibrated MRI slices.")


if __name__ == "__main__":
    main()

