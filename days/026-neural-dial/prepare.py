"""Build traceable, lightweight Day 26 surfaces in the shared head coordinate frame."""
from hashlib import sha256, md5
from io import BytesIO
import json
from pathlib import Path
import shutil
from zipfile import ZipFile

import nibabel as nib
import numpy as np
from scipy.ndimage import gaussian_filter
from skimage.measure import marching_cubes
import trimesh

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'assets'
LIBRARY = ROOT.parents[2] / 'neuroscience-asset-library/shared-assets/neuroscience'
PREVIOUS = ROOT.parent / '020-visual-pathways/assets'
MRI = PREVIOUS / 'mri'
ATLAS = nib.as_closest_canonical(nib.load(MRI / 'tpl-MNI152NLin2009cSym_res-1_atlas-CerebrA_dseg.nii.gz'))
LABELS = np.asarray(ATLAS.dataobj, np.uint8)
GEOMETRY = json.loads((MRI / 'atlas.json').read_text())
CENTER = np.asarray(GEOMETRY['center'])
SCALE = GEOMETRY['scale']
OUTPUTS = {}


def aligned(voxels):
    return (voxels - CENTER)[:, [0, 2, 1]] * [-SCALE, SCALE, SCALE] + [0., .32, -.08]


def export(name, mesh, faces=18000):
    mesh.remove_unreferenced_vertices()
    if len(mesh.faces) > faces:
        mesh = mesh.simplify_quadric_decimation(face_count=faces)
    path = ASSETS / (name + '.obj')
    mesh.export(path, include_normals=True)
    OUTPUTS[name] = dict(vertices=len(mesh.vertices), triangles=len(mesh.faces),
                         sha256=sha256(path.read_bytes()).hexdigest())


def surface(name, ids, faces=18000):
    mask = np.isin(LABELS, ids).astype(np.float32)
    smooth = gaussian_filter(mask, .65)
    v, f, _, _ = marching_cubes(smooth, .43, step_size=1, allow_degenerate=False)
    export(name, trimesh.Trimesh(aligned(v), f[:, ::-1], process=False), faces)


def tube_mesh(lines, radius=.002, sides=4):
    points = np.asarray(lines, np.float32)
    tangent = np.gradient(points, axis=1)
    tangent /= np.maximum(np.linalg.norm(tangent, axis=2, keepdims=True), 1e-8)
    basis = np.cross(tangent, (0., 1., 0.))
    vertical = np.linalg.norm(basis, axis=2) < .02
    basis[vertical] = np.cross(tangent[vertical], (1., 0., 0.))
    basis /= np.maximum(np.linalg.norm(basis, axis=2, keepdims=True), 1e-8)
    cross = np.cross(tangent, basis)
    phase = np.arange(sides) * 2 * np.pi / sides
    rings = points[:, :, None] + radius * (np.cos(phase)[None, None, :, None] * basis[:, :, None] +
                                           np.sin(phase)[None, None, :, None] * cross[:, :, None])
    a = np.arange(points.shape[1] - 1)[:, None] * sides + np.arange(sides)
    b = a // sides * sides + (a % sides + 1) % sides
    c, d = b + sides, a + sides
    faces = np.stack((np.stack((a, b, c), -1), np.stack((a, c, d), -1)), -2).reshape(-1, 3)
    faces = (faces[None] + np.arange(len(points))[:, None, None] * points.shape[1] * sides).reshape(-1, 3)
    return trimesh.Trimesh(rings.reshape(-1, 3), faces, process=False)


def tractograms():
    archive = ASSETS / 'source/Atlas_80_Bundles.zip'
    assert md5(archive.read_bytes()).hexdigest() == '78331d527a10ec000d4f33bac472e099'
    groups = [[], [], []]
    native = []
    with ZipFile(archive) as bundle:
        (ASSETS / 'HCP842-LICENSE.txt').write_bytes(bundle.read('Atlas_80_Bundles/LICENSE'))
        for name in sorted(bundle.namelist()):
            if '/bundles/' not in name or not name.endswith('.trk'):
                continue
            tracks = nib.streamlines.TrkFile.load(BytesIO(bundle.read(name))).tractogram.streamlines
            for index in np.linspace(0, len(tracks) - 1, min(32, len(tracks)), dtype=int):
                track = tracks[index]
                t = np.r_[0., np.linalg.norm(np.diff(track, axis=0), axis=1).cumsum()]
                points = np.column_stack([np.interp(np.linspace(0, t[-1], 28), t, track[:, axis]) for axis in range(3)])
                native.append(points)
                world = aligned(nib.affines.apply_affine(np.linalg.inv(ATLAS.affine), points))
                direction = np.abs(np.diff(points, axis=0)).sum(axis=0)
                groups[int(direction.argmax())].append(world)
    for name, lines in zip(('fibers_lr', 'fibers_ap', 'fibers_si'), groups):
        export(name, tube_mesh(lines, radius=.00165), faces=180000)
    np.savez_compressed(ASSETS / 'tractogram-source-points.npz', ras_mm=np.float32(native))
    return dict(streamlines=len(native), sample_points=28, source_sha256=sha256(archive.read_bytes()).hexdigest(),
                spatial_note='HCP842 in ICBM 2009a, displayed with the common MNI-to-head transform. Cross-atlas artistic overlay.')


def neurons():
    source = LIBRARY / 'cellular/neurons/microns-m1300-pyramidal-lod3.ply'
    mesh = trimesh.load_mesh(source, process=False)
    bounds = mesh.bounds
    center = np.median(mesh.vertices, axis=0)
    extent = np.ptp(mesh.vertices, axis=0)
    # MICrONS cortical depth is the second source axis. Show the apical arbor upright.
    transform = np.eye(4)
    transform[:3, :3] = np.diag((1., -1., 1.)) * (1.82 / extent.max())
    transform[:3, 3] = -transform[:3, :3] @ center + (0., -.06, .32)
    mesh.apply_transform(transform)
    mesh.vertices += mesh.vertex_normals * .0024
    export('pyramidal', mesh, faces=42000)
    skeleton = LIBRARY / 'cache/microns-v661-example-skeleton/864691135122603047_292685.swc'
    rows = np.loadtxt(skeleton)
    lookup = {int(row[0]): i for i, row in enumerate(rows)}
    pairs = [(lookup[int(row[6])], i) for i, row in enumerate(rows) if int(row[6]) in lookup]
    xyz = rows[:, 2:5]
    midpoint = np.median(xyz, axis=0)
    cell_scale = 1.98 / np.ptp(xyz, axis=0).max()
    normalized = (xyz - midpoint) * cell_scale
    normalized[:, 1] *= -1.
    normalized += (0., -.06, .32)
    segments = normalized[np.asarray(pairs)]
    export('neuron', tube_mesh(segments, radius=.0034, sides=5), faces=90000)
    return dict(pyramidal=dict(id='microns-v1300-pyramidal-mesh', source_to_display=transform.tolist(),
                                source_sha256=sha256(source.read_bytes()).hexdigest(), species='Mus musculus',
                                display_surface_inflation=.0024),
                neuron=dict(id='microns-v661-example-skeleton', native_units='micrometers',
                            source_sha256=sha256(skeleton.read_bytes()).hexdigest(), species='Mus musculus',
                            source_segment='864691135122603047', branches=len(pairs),
                            source_origin=midpoint.tolist(), display_scale=float(cell_scale),
                            display_axis_signs=[1,-1,1], display_offset=[0,-.06,.32],
                            display_tube_radius=.0034))


def main():
    ASSETS.mkdir(exist_ok=True)
    export('skull', trimesh.load_mesh(PREVIOUS / 'meshes/skull.obj', process=False), 36000)
    for name in ('brain_L', 'brain_R', 'cerebellum', 'brainstem'):
        export(name, trimesh.load_mesh(PREVIOUS / 'atlas_meshes' / (name + '.obj'), process=False), 20000)
    for name, ids in {
        'thalamus': [91, 40], 'striatum': [100, 49, 72, 21, 78, 27, 55, 4],
        'hippocampus': [99, 48], 'amygdala': [70, 19],
        'ventricles': [80, 29, 88, 37, 92, 41, 56, 5],
    }.items():
        surface(name, ids)
    tract = tractograms()
    cells = neurons()
    (ASSETS / 'manifest.json').write_text(json.dumps(dict(
        meshes=OUTPUTS, source_atlas='CerebrA / MNI152NLin2009cSym',
        atlas_to_head=GEOMETRY, tractogram=tract, cells=cells,
        stages=['Skull', 'Human Brain & Subcortical Structures', 'Ventricular System', 'Tractograms'],
    ), indent=2) + '\n')
    print(json.dumps({name: value['triangles'] for name, value in OUTPUTS.items()}, indent=2))


if __name__ == '__main__':
    main()
