"""Build display layers in the coordinates of the existing cortical point cloud."""

import argparse
import json
from pathlib import Path

import mne
import numpy as np
from scipy.spatial import cKDTree

from prepare_brain_cloud import HERE, MESHES, load_hemisphere, sample_surface


EXTRA_CORTEX_POINTS = 24_000
HEAD_POINTS = 10_000


def prepare(source, atlas_transform, original, head_surface, output):
    rng = np.random.default_rng(84542)
    meshes = tuple(load_hemisphere(source / f"brain_{side}.obj") for side in ("L", "R"))
    bounds = np.concatenate([vertices[np.unique(faces)] for vertices, faces in meshes])
    low, high = bounds.min(axis=0), bounds.max(axis=0)
    center = (low + high) / 2
    scale = 2 / (high - low).max()

    with np.load(original, allow_pickle=False) as asset:
        base_points = asset["points"]
        hemisphere = asset["hemisphere"]

    points, normals, parents = [], [], []
    for side, mesh in enumerate(meshes):
        extra, directions = sample_surface(*mesh, EXTRA_CORTEX_POINTS // 2, rng)
        extra = ((extra - center) * scale).astype(np.float32)
        base_indices = np.flatnonzero(hemisphere == side)
        _, nearest = cKDTree(base_points[base_indices]).query(extra)
        points.append(extra)
        normals.append(directions.astype(np.float32))
        parents.append(base_indices[nearest].astype(np.int32))

    transform = json.loads(atlas_transform.read_text())
    surface, = mne.read_bem_surfaces(head_surface, verbose="ERROR")
    # The distributed fsaverage head is in FreeSurfer surface RAS (MNI305).
    # Treat its millimeter coordinates as approximate MNI152 world coordinates
    # for this display-only overlay, then use the same voxel/model transforms
    # as the brain cloud. This is not a template registration.
    head_mm = np.asarray(surface["rr"], dtype=np.float64) * 1000
    inverse = np.linalg.inv(np.asarray(transform["affine"]))
    voxels = head_mm @ inverse[:3, :3].T + inverse[:3, 3]
    # Restore the recorded Day 19 scene offset from left/up/anterior to RAS.
    scene_offset = np.asarray(transform["model_offset"])[[0, 2, 1]] * [-1, 1, 1]
    head = (voxels - transform["center"]) * transform["scale"] + scene_offset
    head = (head - center) * scale
    exterior, outward = sample_surface(head, surface["tris"], HEAD_POINTS * 2, rng)
    # Drop the lowest neck segment to keep the face readable in the TD panel.
    keep = np.flatnonzero(exterior[:, 2] >= -1.55)[:HEAD_POINTS]
    if len(keep) != HEAD_POINTS:
        raise ValueError("Not enough points above the visualization neck cut.")

    np.savez_compressed(
        output,
        brain_points=np.concatenate(points),
        brain_normals=np.concatenate(normals),
        brain_parent=np.concatenate(parents),
        head_points=exterior[keep].astype(np.float32),
        head_normals=outward[keep].astype(np.float32),
    )
    print(f"Saved {EXTRA_CORTEX_POINTS:,} extra cortical points and {HEAD_POINTS:,} head points to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=MESHES)
    parser.add_argument("--atlas-transform", type=Path, default=MESHES.parent / "mri/atlas.json")
    parser.add_argument("--original", type=Path, default=HERE / "brain_cloud.npz")
    parser.add_argument("--head-surface", type=Path,
                        default=Path(mne.__file__).parent / "data/fsaverage/fsaverage-head.fif")
    parser.add_argument("--output", type=Path, default=HERE / "head_layers.npz")
    args = parser.parse_args()
    prepare(args.source, args.atlas_transform, args.original, args.head_surface, args.output)
