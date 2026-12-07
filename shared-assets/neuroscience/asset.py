#!/usr/bin/env python3
"""Discover, acquire and prepare reusable neuroscience assets."""
import argparse
import csv
import json
import shutil
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.error import URLError

sys.path.insert(0, str(Path(__file__).resolve().parent / 'scripts'))

from catalog import (REPO, ROOT, acquire, attribution, entry_for, json_write,
                     load_catalog, matches, pinned_path, validate)

TARGETS = ('touchdesigner', 'blender', 'unity')


def show_list(items, machine_readable):
    if machine_readable:
        print(json.dumps(items, ensure_ascii=False, indent=2))
    else:
        for item in items:
            print(f'{item["id"]:<39} {item["category"]:<20} {item["access"]:<9} {item["name"]}')
        if not items:
            print('No matching assets.')


def prepare(item, args):
    from convert_mesh import MESH_FORMATS, convert as mesh
    from convert_skeleton import convert as skeleton
    from process_mri import prepare as volume
    from generate_preview import preview

    path = acquire(item)
    target = args.target
    ext = path.suffix.lower()
    dest = (args.output or ROOT / 'processed' / item['id'] / target).resolve()
    if dest.exists():
        raise ValueError(f'Output already exists: {dest}. Choose a new --output.')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.prepare-', dir=dest.parent) as directory:
        output = Path(directory) / 'result'
        output.mkdir()
        if ext[1:] in MESH_FORMATS:
            name = 'mesh.obj' if target == 'touchdesigner' else 'mesh.glb'
            mesh(path, output / name, faces=args.faces, normalize=args.normalize,
                 units=item['units'], frame=item['coordinate_system'])
            if args.points is not None:
                mesh(path, output / 'points.ply', faces=args.faces, points=args.points,
                     normalize=args.normalize, units=item['units'], frame=item['coordinate_system'])
            description = 'Mesh conversion with coordinate map and input fingerprint in the JSON sidecar.'
        elif ext in ('.swc', '.csv') and item.get('kind') == 'skeleton':
            graph = skeleton(path, output / 'skeleton.json', units=item['units'],
                             frame=item['coordinate_system'], mesh=target != 'touchdesigner')
            from convert_skeleton import KEYS
            with (output / 'nodes.csv').open('w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, KEYS)
                writer.writeheader()
                writer.writerows(graph['nodes'])
            with (output / 'edges.csv').open('w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(('parent', 'child'))
                writer.writerows(graph['edges'])
            description = 'Exact SWC coordinates and parent links. GLB, when present, is a six-sided tube visualization.'
        elif ext == '.swc':
            raise ValueError('Register this SWC with kind=skeleton before preparing it')
        elif ext == '.csv' and item.get('kind') == 'points':
            import trimesh
            with path.open(encoding='utf-8') as f:
                coordinates = [[float(row[d]) for d in 'xyz'] for row in csv.DictReader(f)]
            trimesh.points.PointCloud(coordinates).export(output / 'points.ply', file_type='ply')
            shutil.copy2(path, output / 'points.csv')
            json_write(output / 'points.json', {'units': item['units'], 'coordinate_system': item['coordinate_system'],
                                               'source_sha256': item['sha256'], 'count': len(coordinates)})
            description = 'Native annotation coordinates in PLY. CSV retains exact identifiers and positions.'
        elif path.name.lower().endswith(('.nii', '.nii.gz')) or item.get('kind') == 'volume':
            volume(path, output, target=target, axis=args.axis, start=args.start, stop=args.stop,
                   step=args.step, frame=args.frame, coordinate_system=item['coordinate_system'])
            description = 'Display window, voxel geometry, slice indices and output packing are recorded in volume.json.'
        elif ext in ('.png', '.tif', '.tiff', '.jpg', '.jpeg', '.mp4'):
            preview(path, output / 'preview.png')
            description = 'Presentation preview, using the first page or frame when applicable.'
        else:
            raise ValueError(f'No prepare workflow for {path.name}')
        (output / 'ATTRIBUTION.md').write_text(
            attribution([(item, args.use)], transformation=description), encoding='utf-8')
        json_write(output / 'asset-use.json', {'assets': [{'id': item['id'], 'use': args.use}],
                                                'target': target})
        output.replace(dest)
    print(dest)


def write_day_attribution(entries, args):
    day = args.day.resolve()
    if day.parent != REPO / 'days' or not day.is_dir():
        raise ValueError('Use the path to an existing days/ project directory')
    manifest = day / 'asset-uses.json'
    if args.ids:
        uses = [{'id': i, 'use': args.use} for i in args.ids]
        items = [(entry_for(entries, row['id']), row['use']) for row in uses]
        json_write(manifest, {'assets': uses})
    else:
        uses = json.loads(manifest.read_text(encoding='utf-8'))['assets']
        items = [(entry_for(entries, row['id']), row['use']) for row in uses]
    path = day / 'ASSET-ATTRIBUTION.md'
    path.write_text(attribution(items), encoding='utf-8')
    print(path)


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    sub = root.add_subparsers(dest='command', required=True)
    for name in ('search', 'list'):
        command = sub.add_parser(name, help='Find assets' if name == 'search' else 'List matching assets')
        if name == 'search':
            command.add_argument('query')
        command.add_argument('--category')
        command.add_argument('--species')
        command.add_argument('--json', action='store_true')
    for name in ('info', 'download', 'prepare', 'preview'):
        command = sub.add_parser(name)
        command.add_argument('id')
        if name == 'prepare':
            command.add_argument('--target', choices=TARGETS, required=True)
            command.add_argument('--output', type=Path)
            command.add_argument('--faces', type=int)
            command.add_argument('--points', type=int)
            command.add_argument('--normalize', action='store_true')
            command.add_argument('--axis', choices=('axial', 'coronal', 'sagittal'), default='axial')
            command.add_argument('--start', type=int)
            command.add_argument('--stop', type=int)
            command.add_argument('--step', type=int, default=1)
            command.add_argument('--frame', type=int)
            command.add_argument('--use', default='Prepared for interactive visualization.')
        elif name == 'preview':
            command.add_argument('--output', type=Path)
            command.add_argument('--frame', type=int)
    command = sub.add_parser('validate')
    command.add_argument('--metadata-only', action='store_true')
    command = sub.add_parser('attribute')
    command.add_argument('--day', type=Path, required=True)
    command.add_argument('ids', nargs='*')
    command.add_argument('--use', default='Used in the daily visualization.')
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    command = args.command
    try:
        if command == 'validate':
            entries = validate(json.loads((ROOT / 'catalog.json').read_text(encoding='utf-8')), not args.metadata_only)
            print(f'Validated {len(entries)} catalog entries.')
            return 0
        entries = load_catalog()
        if command in ('search', 'list'):
            show_list(matches(entries, getattr(args, 'query', ''), args.category, args.species), args.json)
        elif command == 'attribute':
            write_day_attribution(entries, args)
        else:
            item = entry_for(entries, args.id)
            if command == 'info':
                detail = dict(item)
                if item['local_path'] is not None:
                    local = pinned_path(item)
                    detail['resolved_path'] = str(local) if local.is_file() else None
                    if item['access'] == 'http' and local.is_file():
                        detail['download_status'] = 'cached'
                print(json.dumps(detail, ensure_ascii=False, indent=2))
            elif command == 'download':
                print(acquire(item))
            elif command == 'prepare':
                prepare(item, args)
            else:
                from generate_preview import preview
                source = acquire(item)
                path = (args.output or ROOT / 'previews' / f'{item["id"]}.png').resolve()
                preview(source, path, frame=args.frame)
                path.with_suffix('.attribution.md').write_text(
                    attribution([(item, 'Display preview generated from the source.')]), encoding='utf-8')
                print(path)
    except (ValueError, OSError, ImportError, KeyError, TypeError, URLError) as exc:
        print(f'asset.py: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
