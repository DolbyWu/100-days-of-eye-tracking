"""Prepare the eight browser examples and serve them on the loopback interface."""
from argparse import ArgumentParser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'scripts'))

from catalog import ROOT, acquire, attribution, entry_for, load_catalog
from convert_mesh import load_mesh, sample_points
from convert_skeleton import read_skeleton
from process_mri import grayscale, intensity_window, plane, read_volume


def build(output):
    from PIL import Image
    import numpy as np

    output.mkdir(parents=True, exist_ok=True)
    for name in ('demo.html', 'demo.js'):
        shutil.copy2(HERE / name, output / ('index.html' if name == 'demo.html' else name))
    entries = load_catalog()
    assets = [entry_for(entries, key) for key in ('mni152-2009c-t1w', 'microns-v661-example-skeleton',
                                                   'day20-brain-l', 'day20-brain-r')]
    paths = [acquire(item) for item in assets]
    data, affine, _, _ = read_volume(paths[0])
    low, high = intensity_window(data)
    slices = []
    for i, index in enumerate(np.linspace(30, data.shape[2] - 30, 17, dtype=int)):
        name = f'mri-{i:02d}.png'
        Image.fromarray(grayscale(plane(data, 2, index), low, high, 8)).save(output / name)
        slices.append({'file': name, 'index': int(index), 'ras_z_mm': round(float(affine[2, 2]*index + affine[2, 3]), 2)})
    graph = read_skeleton(paths[1])
    nodes = {item['id']: [item[d] for d in 'xyz'] for item in graph['nodes']}
    coords = np.array(list(nodes.values()))
    center = coords.mean(0)
    scale = np.ptp(coords, axis=0).max()
    branches = []
    for branch in graph['branches']:
        selected = [*branch[:-1:3], branch[-1]]
        branches.append(np.round((np.asarray([nodes[i] for i in selected]) - center)/scale, 5).tolist())
    hemispheres = [sample_points(load_mesh(p), 1500) for p in paths[2:]]
    full = np.vstack(hemispheres)
    center, scale = full.mean(0), np.ptp(full, axis=0).max()
    clouds = [np.round((points - center) / scale, 5).tolist() for points in hemispheres]
    (output / 'data.json').write_text(json.dumps({'slices': slices, 'branches': branches, 'brain': clouds}), encoding='utf-8')
    (output / 'ATTRIBUTION.md').write_text(attribution(
        [(asset, 'Educational interaction demonstration.') for asset in assets],
        transformation='MRI display window and selected axial sections. Surface sampling and normalized display coordinates. '
        'Skeleton vertices subsampled within branches for drawing.'), encoding='utf-8')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'cache' / 'demo')
    parser.add_argument('--port', type=int, default=8241)
    parser.add_argument('--build-only', action='store_true')
    args = parser.parse_args()
    build(args.output)
    if not args.build_only:
        with ThreadingHTTPServer(('127.0.0.1', args.port), partial(SimpleHTTPRequestHandler, directory=args.output)) as server:
            print(f'http://127.0.0.1:{args.port}', flush=True)
            server.serve_forever()
