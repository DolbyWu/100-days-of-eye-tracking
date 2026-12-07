"""Convert triangle geometry and sample points in the original coordinate frame."""
import argparse
from pathlib import Path

from catalog import file_digest, json_write

MESH_FORMATS = ('obj', 'stl', 'ply', 'glb')


def load_mesh(path):
    import numpy as np
    import trimesh

    if path.suffix.lower()[1:] not in MESH_FORMATS:
        raise ValueError('Input must be OBJ, STL, triangle PLY or GLB')
    scene = trimesh.load_scene(path, process=False)
    mesh = scene.to_mesh()
    if not len(mesh.faces) or not np.isfinite(mesh.vertices).all():
        raise ValueError('Input must contain finite triangle geometry')
    return mesh


def sample_points(mesh, count):
    import numpy as np

    areas = mesh.area_faces
    if areas.sum() <= 0:
        raise ValueError('Cannot sample a zero-area mesh')
    rng = np.random.default_rng(47)
    triangles = mesh.triangles[rng.choice(len(areas), count, p=areas / areas.sum())]
    uv = rng.random((count, 2))
    uv[uv.sum(axis=1) > 1] = 1 - uv[uv.sum(axis=1) > 1]
    return triangles[:, 0] + (uv[..., None] * (triangles[:, 1:] - triangles[:, :1])).sum(axis=1)


def convert(source, output, faces=None, points=None, normalize=False, units=None, frame=None):
    import numpy as np
    import trimesh

    if source.resolve() == output.resolve():
        raise ValueError('Choose a different output path')
    mesh = load_mesh(source)
    input_faces = len(mesh.faces)
    if faces is not None:
        if faces < 4:
            raise ValueError('--faces must be at least 4')
        if faces < input_faces:
            mesh = mesh.simplify_quadric_decimation(face_count=faces)
    transform = np.eye(4)
    if normalize:
        extent = mesh.extents.max()
        if extent <= 0:
            raise ValueError('Cannot normalize a zero-extent mesh')
        transform[:3, :3] /= extent
        transform[:3, 3] = -mesh.bounds.mean(axis=0) / extent
        mesh.apply_transform(transform)
    output.parent.mkdir(parents=True, exist_ok=True)
    ext = output.suffix.lower()[1:]
    if points is not None:
        if not 1 <= points <= 1_000_000:
            raise ValueError('--points must be between 1 and 1000000')
        cloud = sample_points(mesh, points)
        if ext == 'ply':
            trimesh.points.PointCloud(cloud).export(output, file_type=ext)
        elif ext == 'csv':
            np.savetxt(output, cloud, delimiter=',', header='x,y,z', comments='', fmt='%.12g')
        elif ext == 'xyz':
            np.savetxt(output, cloud, fmt='%.12g')
        else:
            raise ValueError('Point clouds can be exported as PLY, CSV or XYZ')
    elif ext in MESH_FORMATS:
        mesh.export(output, file_type=ext)
    else:
        raise ValueError('Mesh output must be OBJ, STL, PLY or GLB')
    metadata = {
        'input': source.name, 'source_sha256': file_digest(source), 'output': output.name,
        'input_face_count': input_faces, 'mesh_face_count_after_simplification': len(mesh.faces),
        'surface_sample_count': points, 'sample_seed': 47 if points is not None else None,
        'source_to_output': transform.tolist(), 'source_units': units, 'source_coordinate_system': frame,
        'output_units': 'normalized scene units' if normalize else units,
        'output_coordinate_system': 'centered on bounds, original axis order' if normalize else frame,
        'note': 'Scene transforms were applied before export. Appearance may vary by format and importer.',
    }
    json_write(output.with_suffix(output.suffix + '.json'), metadata)
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--faces', type=int)
    parser.add_argument('--points', type=int)
    parser.add_argument('--normalize', action='store_true')
    parser.add_argument('--units')
    parser.add_argument('--frame')
    args = parser.parse_args()
    convert(**vars(args))


if __name__ == '__main__':
    main()
