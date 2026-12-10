"""Sample the Day 19 CerebrA hemisphere meshes in anatomical RAS axes."""
import argparse
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components


HERE = Path(__file__).resolve().parent
MESHES = HERE.parents[1] / "019-atlas-alignment/assets/atlas_meshes"
SEED = 7619
COUNT = 18_000


def load_hemisphere(path):
    vertices = []
    faces = []
    with path.open() as obj:
        for line in obj:
            fields = line.split()
            if fields and fields[0] == "v":
                vertices.append([float(value) for value in fields[1:4]])
            elif fields and fields[0] == "f":
                if len(fields) != 4:
                    raise ValueError(f"Expected triangular faces in {path}")
                faces.append([int(field.split("/")[0]) - 1 for field in fields[1:]])

    # Day 19 exports model-left / superior / anterior. Its source is canonical
    # RAS; restore those axes before calculating normals and framing the cloud.
    xyz = np.asarray(vertices, dtype=np.float64)[:, [0, 2, 1]] * [-1, 1, 1]
    faces = np.asarray(faces, dtype=np.int32)
    if not len(faces) or faces.min() < 0 or faces.max() >= len(xyz):
        raise ValueError(f"Invalid face indices in {path}")
    edges = np.vstack((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]))
    graph = coo_matrix((np.ones(len(edges), dtype=bool), edges.T), shape=(len(xyz), len(xyz)))
    _, components = connected_components(graph, directed=False)
    primary = np.bincount(components).argmax()
    faces = faces[components[faces[:, 0]] == primary]
    return xyz, faces


def sample_surface(xyz, faces, count, rng):
    a, b, c = np.moveaxis(xyz[faces], 1, 0)
    face_normals = np.cross(b - a, c - a)
    # Closed atlas contours use one orientation per hemisphere. Positive signed
    # volume chooses their outward direction independent of the source winding.
    if np.einsum("ij,ij->", a, face_normals) < 0:
        face_normals *= -1
    areas = np.linalg.norm(face_normals, axis=1)
    selected = rng.choice(len(faces), size=count, p=areas / areas.sum())
    u, v = rng.random((2, count))
    r = np.sqrt(u)
    weights = np.column_stack((1 - r, r * (1 - v), r * v))
    corners = faces[selected]
    samples = np.einsum("ij,ijk->ik", weights, xyz[corners])
    vertex_normals = np.zeros_like(xyz)
    for column in faces.T:
        np.add.at(vertex_normals, column, face_normals)
    vertex_normals /= np.maximum(np.linalg.norm(vertex_normals, axis=1, keepdims=True), 1e-9)
    normals = np.einsum("ij,ijk->ik", weights, vertex_normals[corners])
    norms = np.linalg.norm(normals, axis=1, keepdims=True)
    if (norms <= 1e-9).any():
        unstable = (norms <= 1e-9)[:, 0]
        normals[unstable] = face_normals[selected[unstable]]
        norms = np.linalg.norm(normals, axis=1, keepdims=True)
    return samples, normals / norms


def prepare(source, output):
    rng = np.random.default_rng(SEED)
    left, right = (load_hemisphere(source / f"brain_{side}.obj") for side in ("L", "R"))
    bounds = np.concatenate((left[0][left[1].ravel()], right[0][right[1].ravel()]))
    low, high = bounds.min(axis=0), bounds.max(axis=0)
    center = (low + high) / 2
    scale = 2.0 / np.max(high - low)
    points, normals = zip(*(sample_surface(*mesh, COUNT // 2, rng) for mesh in (left, right)))
    xyz = ((np.concatenate(points) - center) * scale).astype(np.float32)
    directions = np.concatenate(normals).astype(np.float32)
    hemisphere = np.repeat(np.array([0, 1], dtype=np.uint8), COUNT // 2)

    if not np.isfinite(xyz).all() or not np.isfinite(directions).all():
        raise ValueError("Non-finite samples found in the prepared cloud.")
    np.savez_compressed(output, points=xyz, normals=directions, hemisphere=hemisphere)
    print(f"Saved {len(xyz):,} points to {output} with RAS extent {np.ptp(xyz, axis=0)}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=MESHES)
    parser.add_argument("--output", type=Path, default=HERE / "brain_cloud.npz")
    args = parser.parse_args()
    prepare(args.source, args.output)
