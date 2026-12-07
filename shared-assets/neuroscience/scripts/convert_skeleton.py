"""Extract nodes, parent connectivity and branches from SWC, CSV or JSON."""
import argparse
import csv
import json
import math
from pathlib import Path

from catalog import file_digest, json_write

KEYS = ('id', 'type', 'x', 'y', 'z', 'radius', 'parent')


def meshwork_rows(path):
    """Read the exported skeleton graph from a MICrONS meshwork HDF5."""
    import h5py
    with h5py.File(path, 'r') as volume:
        skeleton = volume['skeleton']
        xyz = skeleton['vertices'][:]
        edges = skeleton['edges'][:]
        root = int(skeleton['root'][()])
    if (xyz.ndim != 2 or xyz.shape[1] != 3 or edges.shape != (len(xyz) - 1, 2)
            or not 0 <= root < len(xyz) or (edges < 0).any() or (edges >= len(xyz)).any()):
        raise ValueError('Expected a rooted meshwork tree')
    neighbors = [[] for _ in xyz]
    for a, b in edges:
        neighbors[a].append(int(b))
        neighbors[b].append(int(a))
    parent = {root: -1}
    queue = [root]
    while queue:
        i = queue.pop()
        for child in neighbors[i]:
            if child not in parent:
                parent[child] = i
                queue.append(child)
    if len(parent) != len(xyz):
        raise ValueError('A meshwork vertex has no path to the root')
    return [[i, 0, *point, 0., parent[i]] for i, point in enumerate(xyz)]


def read_skeleton(path):
    ext = path.suffix.lower()
    comments = []
    if ext in ('.h5', '.hdf5'):
        raw = meshwork_rows(path)
        comments.append('# Meshwork skeleton vertices and edges. Node types and radii were unavailable.')
    else:
        raw, comments = read_text_rows(path)
    nodes = {}
    for values in raw:
        i, kind, x, y, z, radius, parent = values
        i, kind, parent = int(i), int(kind), int(parent)
        x, y, z, radius = map(float, (x, y, z, radius))
        if i < 0 or i in nodes or radius < 0 or not all(map(math.isfinite, (x, y, z, radius))):
            raise ValueError(f'Invalid or duplicate skeleton node {i}')
        nodes[i] = dict(zip(KEYS, (i, kind, x, y, z, radius, parent)))
    return extract_branches(nodes, comments)


def read_text_rows(path):
    ext = path.suffix.lower()
    comments = []
    with path.open(encoding='utf-8-sig') as f:
        if ext == '.json':
            data = json.load(f)
            rows = data['nodes'] if isinstance(data, dict) else data
            raw = [[row[key] for key in KEYS] for row in rows]
        elif ext == '.csv':
            raw = [[row[key] for key in KEYS] for row in csv.DictReader(f)]
        elif ext == '.swc':
            raw = []
            for line in f:
                if line.lstrip().startswith('#'):
                    comments.append(line.rstrip())
                    continue
                text = line.split('#', 1)[0].split()
                if text:
                    raw.append(text)
        else:
            raise ValueError('Use a SWC, CSV or JSON skeleton')
    return raw, comments


def extract_branches(nodes, comments):
    if not nodes:
        raise ValueError('The skeleton is empty')
    children = {key: [] for key in nodes}
    roots = []
    edges = []
    for i, node in nodes.items():
        parent = node['parent']
        if parent == -1:
            roots.append(i)
        elif parent in nodes:
            children[parent].append(i)
            edges.append([parent, i])
        else:
            raise ValueError(f'Missing parent {parent} for node {i}')
    branches = []
    visited = set(roots)
    queue = roots.copy()
    while queue:
        start = queue.pop()
        for tip in children[start]:
            chain = [start, tip]
            visited.add(tip)
            while len(children[tip]) == 1:
                tip = children[tip][0]
                chain.append(tip)
                visited.add(tip)
            branches.append(chain)
            queue.append(tip)
    if len(visited) != len(nodes):
        raise ValueError('A parent cycle has no path to a root')
    return {'nodes': list(nodes.values()), 'edges': edges, 'branches': branches, 'roots': roots,
            'source_comments': comments}


def skeleton_mesh(graph, output):
    """Export a presentation mesh, while the graph retains exact topology and radii."""
    import numpy as np
    import trimesh

    nodes = {row['id']: row for row in graph['nodes']}
    rings = np.linspace(0, 2 * np.pi, 7)[:-1]
    meshes = []
    for parent, child in graph['edges']:
        a, b = nodes[parent], nodes[child]
        first = np.array([a[d] for d in 'xyz'])
        second = np.array([b[d] for d in 'xyz'])
        delta = second - first
        length = np.linalg.norm(delta)
        if length == 0 or max(a['radius'], b['radius']) == 0:
            continue
        axis = delta / length
        basis = np.eye(3)[np.argmin(np.abs(axis))]
        u = np.cross(axis, basis)
        u /= np.linalg.norm(u)
        v = np.cross(axis, u)
        circle = np.cos(rings[:, None]) * u + np.sin(rings[:, None]) * v
        vertices = np.vstack((first + circle * a['radius'], second + circle * b['radius']))
        meshes.append(vertices)
    if not meshes:
        raise ValueError('There are no non-degenerate edges with positive radius')
    i = np.arange(6)
    j = (i + 1) % 6
    faces = np.vstack((np.column_stack((i, j, i + 6)), np.column_stack((j, j + 6, i + 6))))
    faces = (faces + 12 * np.arange(len(meshes))[:, None, None]).reshape(-1, 3)
    trimesh.Trimesh(np.vstack(meshes), faces, process=False).export(output, file_type='glb')


def convert(source, output, units=None, frame=None, mesh=False):
    if not output.suffix or output.suffix.lower() not in ('.csv', '.json', '.swc'):
        raise ValueError('Skeleton output must be JSON, CSV or SWC')
    if source.resolve() == output.resolve():
        raise ValueError('Choose a different output path')
    graph = read_skeleton(source)
    graph.update(units=units, coordinate_system=frame, source_sha256=file_digest(source))
    output.parent.mkdir(parents=True, exist_ok=True)
    suffix = output.suffix.lower()
    if suffix == '.json':
        json_write(output, graph)
    else:
        with output.open('w', newline='', encoding='utf-8') as f:
            if suffix == '.csv':
                writer = csv.DictWriter(f, KEYS)
                writer.writeheader()
                writer.writerows(graph['nodes'])
            else:
                for comment in graph['source_comments']:
                    f.write(comment + '\n')
                for row in graph['nodes']:
                    f.write(' '.join(str(row[key]) for key in KEYS) + '\n')
        json_write(output.with_suffix(suffix + '.json'), dict(graph, nodes=None))
    if mesh:
        skeleton_mesh(graph, output.with_suffix('.glb'))
    return graph


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--units')
    parser.add_argument('--frame')
    parser.add_argument('--mesh', action='store_true')
    convert(**vars(parser.parse_args()))


if __name__ == '__main__':
    main()
