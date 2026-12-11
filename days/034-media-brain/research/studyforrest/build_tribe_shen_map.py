"""Assign fsaverage5 cortical vertices to an independently registered Shen atlas."""

import argparse
import hashlib
import json
from pathlib import Path

import nibabel as nib
import numpy as np


def read_mesh(path):
    image = nib.load(path)
    vertices, = image.get_arrays_from_intent('pointset')
    triangles, = image.get_arrays_from_intent('triangle')
    if vertices.data.shape != (10242, 3) or not np.isfinite(vertices.data).all():
        raise ValueError(f'Expected 10,242 finite fsaverage5 vertices in {path}')
    return vertices.data, triangles.data


def ordered_triangles(triangles):
    if triangles.shape != (20480, 3):
        raise ValueError('Expected 20,480 triangles per fsaverage5 hemisphere')
    canonical = np.sort(triangles, axis=1)
    return canonical[np.lexsort(canonical.T)]


def assign_labels(pial, white, atlas):
    # Five nearest-label samples inside the cortical ribbon; reject ambiguous vertices.
    depths = np.linspace(.1, .9, 5)
    samples = (1 - depths[:, None, None]) * pial + depths[:, None, None] * white
    voxels = np.rint(nib.affines.apply_affine(np.linalg.inv(atlas.affine), samples)).astype(int)
    image = np.asarray(atlas.dataobj)
    in_bounds = ((0 <= voxels) & (voxels < np.asarray(image.shape))).all(axis=-1)
    labels = np.zeros(samples.shape[:2], dtype=np.int16)
    labels[in_bounds] = image[tuple(voxels[in_bounds].T)]
    assigned = np.zeros(len(pial), dtype=np.int16)
    for candidate in labels:
        count = (labels == candidate).sum(axis=0)
        accepted = (candidate != 0) & (count >= 3)
        assigned[accepted] = candidate[accepted]
    return assigned


def file_hash(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--atlas', type=Path, required=True, help='StudyForrest Shen labels registered to the mesh MNI space by nearest-neighbor')
    parser.add_argument('--surfaces', type=Path, required=True, help='Directory with lh/rh.{pial,white}.fsaverage5.gii (registered in atlas space)')
    parser.add_argument('--geometry', type=Path, required=True, help='Verified TRIBE geometry NPZ with lh_faces/rh_faces')
    parser.add_argument('--registration-reference', required=True, help='Document the exact template and validated Shen-to-template registration')
    parser.add_argument('--output', type=Path, required=True, help='NPZ consumed by run_tribe_gaze.py --mapping')
    args = parser.parse_args()
    if not args.registration_reference.strip() or args.output.suffix != '.npz':
        parser.error('Provide a registration reference and an .npz output path')
    atlas = nib.load(args.atlas)
    image = np.asarray(atlas.dataobj)
    if image.ndim != 3 or not np.isin(image, np.arange(279)).all() or not np.any(image > 0):
        parser.error('Atlas must be 3D with integer StudyForrest Shen values 0–278')
    hashes = {'atlas': file_hash(args.atlas), 'geometry': file_hash(args.geometry)}
    hemispheres = []
    with np.load(args.geometry, allow_pickle=False) as geometry:
        for hemi in ('lh', 'rh'):
            meshes = []
            expected_triangles = ordered_triangles(geometry[f'{hemi}_faces'])
            for surface in ('pial', 'white'):
                path = args.surfaces / f'{hemi}.{surface}.fsaverage5.gii'
                vertices, triangles = read_mesh(path)
                if not np.array_equal(ordered_triangles(triangles), expected_triangles):
                    raise ValueError(f'{path} does not match TRIBE topology in fsaverage5 vertex order')
                hashes[path.name] = file_hash(path)
                meshes.append(vertices)
            hemispheres.append(assign_labels(*meshes, atlas))
    combined = np.concatenate(hemispheres)
    if not np.count_nonzero(combined):
        raise ValueError('No registered cortical vertices matched the supplied Shen atlas')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    provenance = json.dumps({'registration': args.registration_reference, 'input_sha256': hashes,
                             'method': 'Majority of 5 nearest-neighbor samples along each white-to-pial cortical ribbon'},
                            sort_keys=True)
    np.savez_compressed(args.output, vertex_parcel_ids=combined, surface_order='fsaverage5-lh-rh', mapping_provenance=provenance)
    counts = np.bincount(combined, minlength=279)
    print(f'Assigned {int(counts[1:].sum())} of {len(combined)} vertices; {int(np.count_nonzero(counts[1:] >= 10))} parcels have ≥10 vertices.')


if __name__ == '__main__':
    main()
