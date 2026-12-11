"""Generate the display mesh and Desikan–Killiany labels from FreeSurfer data."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

import nibabel as nib
from nibabel.freesurfer.io import read_annot, read_geometry
import numpy as np


NILEARN_REVISION = "0073a0803abb74520942793e79641b5b2f06cf6b"
NILEARN_BASE = (
    f"https://raw.githubusercontent.com/nilearn/nilearn/{NILEARN_REVISION}"
    "/nilearn/datasets/data/fsaverage5"
)
NILEARN_FILES = {
    "pial_left.gii.gz": "1e76fe43ac194c15fd272643f7ae7995621e2a496b3102b2d6175f0f8e6d7fc8",
    "pial_right.gii.gz": "fdfae008bc10acf7cba82737ea5db9a7298948c41884a2d3330a785783a60a91",
    "sphere_left.gii.gz": "1047fe84e0055f40896afaba320edcc791e84f459daadc4b0002850baf8e79f3",
    "sphere_right.gii.gz": "08899ce6022b739ceb4e5f925e947a79041fc505007c46ace3454ad02587ea6b",
}
VERTICES_PER_HEMISPHERE = 10242
FACES_PER_HEMISPHERE = 20480


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fetch_surfaces(cache):
    for filename in NILEARN_FILES:
        with urlopen(f"{NILEARN_BASE}/{filename}", timeout=30) as response:
            (cache / filename).write_bytes(response.read())


def load_surface(path):
    return tuple(array.data for array in nib.load(path).darrays)


def prepare(surface_dir, fsaverage, output_dir):
    for name, expected in NILEARN_FILES.items():
        if sha256(surface_dir / name) != expected:
            raise ValueError(f"Unexpected bytes in pinned fsaverage5 input {name}.")

    geometry, atlas, high_res_sources = {}, {}, {}
    for hemi, side in (("lh", "left"), ("rh", "right")):
        vertices, faces = load_surface(surface_dir / f"pial_{side}.gii.gz")
        sphere, sphere_faces = load_surface(surface_dir / f"sphere_{side}.gii.gz")
        sphere_path = fsaverage / "surf" / f"{hemi}.sphere"
        annotation_path = fsaverage / "label" / f"{hemi}.aparc.annot"
        full_sphere, _ = read_geometry(sphere_path)
        annotation, _, names = read_annot(annotation_path)
        if (
            vertices.shape != (VERTICES_PER_HEMISPHERE, 3)
            or faces.shape != (FACES_PER_HEMISPHERE, 3)
            or not np.isfinite(vertices).all()
            or faces.min() < 0
            or faces.max() >= len(vertices)
            or not np.array_equal(faces, sphere_faces)
            or not np.array_equal(sphere, full_sphere[:len(vertices)])
            or len(annotation) != len(full_sphere)
        ):
            raise ValueError(f"Incompatible FreeSurfer surface or atlas order for {side}.")

        a, b, c = annotation[faces].T
        face_labels = np.where((a == b) | (a == c), a, np.where(b == c, b, -1))
        geometry[f"{hemi}_vertices"] = vertices.astype(np.float32)
        geometry[f"{hemi}_faces"] = faces.astype(np.int32)
        atlas[f"{hemi}_names"] = np.asarray([name.decode("utf-8") for name in names])
        atlas[f"{hemi}_labels"] = face_labels.astype(np.int32)
        for path in (sphere_path, annotation_path):
            high_res_sources[str(path.relative_to(fsaverage))] = sha256(path)

    geometry_path = output_dir / "tribe-geometry.npz"
    atlas_path = output_dir / "tribe-aparc.npz"
    np.savez_compressed(geometry_path, **geometry)
    np.savez_compressed(atlas_path, **atlas)
    metadata = {
        "template": "FreeSurfer fsaverage5, native pial surfaces, millimeter coordinates",
        "atlas": "Desikan–Killiany aparc from the FreeSurfer fsaverage distribution",
        "license": "../../licenses/FreeSurfer.txt",
        "upstream_license": "https://surfer.nmr.mgh.harvard.edu/registration.html",
        "template_documentation": "https://surfer.nmr.mgh.harvard.edu/fswiki/FsAverage",
        "atlas_publication": "https://doi.org/10.1016/j.neuroimage.2006.01.021",
        "nilearn_revision": NILEARN_REVISION,
        "nilearn_sources": {name: {"url": f"{NILEARN_BASE}/{name}", "sha256": digest}
                            for name, digest in NILEARN_FILES.items()},
        "high_resolution_source": "FreeSurfer fsaverage shipped in the public MNE sample dataset",
        "high_resolution_files": high_res_sources,
        "high_resolution_source_url": "https://mne.tools/stable/documentation/datasets.html#sample",
        "modifications": "Pial geometry repackaged as float32 XYZ and int32 face indices with original ordering. "
                         "The first 10,242 fsaverage sphere vertices exactly match the fsaverage5 sphere. "
                         "Each pial face receives its majority aparc vertex label; all-different faces remain unassigned.",
        "vertices_per_hemisphere": VERTICES_PER_HEMISPHERE,
        "faces_per_hemisphere": FACES_PER_HEMISPHERE,
        "model_output_order": "Native fsaverage5 vertices, left hemisphere then right.",
        "output_sha256": {path.name: sha256(path) for path in (geometry_path, atlas_path)},
    }
    (output_dir / "tribe-geometry.source.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fsaverage", type=Path, help="FreeSurfer or MNE full-resolution fsaverage subject directory")
    parser.add_argument("--surface-dir", type=Path, help="Use cached files from the pinned Nilearn source")
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).with_name("assets"))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if args.surface_dir is not None:
        prepare(args.surface_dir, args.fsaverage, args.output_dir)
    else:
        with TemporaryDirectory(prefix="day34-fsaverage5-") as cache:
            fetch_surfaces(Path(cache))
            prepare(Path(cache), args.fsaverage, args.output_dir)
