"""Render a simulated pulse on the real MICrONS tutorial skeleton."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'scripts'))

from catalog import acquire, entry_for, file_digest, json_write, load_catalog
from convert_skeleton import read_skeleton


def render(output):
    import numpy as np
    from PIL import Image, ImageDraw

    asset = entry_for(load_catalog(), 'microns-v661-example-skeleton')
    source = acquire(asset)
    graph = read_skeleton(source)
    nodes = graph['nodes']
    positions = np.array([[row['x'], row['y'], row['z']] for row in nodes], dtype=float)
    center = (positions.max(0) + positions.min(0)) / 2
    scale = np.ptp(positions, axis=0).max()
    width, height = 400, 264
    xy = (positions[:, [0, 1]] - center[[0,1]]) * (210. / scale) + (width / 2, height / 2)
    by_id = {node['id']: point for node, point in zip(nodes, xy)}
    branches = [[tuple(by_id[i]) for i in branch] for branch in graph['branches']]
    base = Image.new('RGB', (width, height), '#151b20')
    draw = ImageDraw.Draw(base)
    for branch in branches:
        draw.line(branch, fill='#71868b')
    draw.text((12, 12), 'SIMULATED PULSE / MICrONS MOUSE NEURON', fill='#e8efef')
    output.parent.mkdir(parents=True, exist_ok=True)
    args = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo',
            '-pix_fmt', 'rgb24', '-s', f'{width}x{height}', '-r', '24', '-i', '-',
            '-an', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '26',
            '-threads', '1', '-movflags', '+faststart', str(output)]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as task:
        phases = np.linspace(0., 1., 48)
        for t in phases:
            frame = base.copy()
            ink = ImageDraw.Draw(frame)
            if .03 < t < .96:
                for i, branch in enumerate(branches):
                    j = int((t * 1.2 - i % 11 / 55.) * len(branch))
                    if 0 <= j < len(branch):
                        x, y = branch[j]
                        ink.ellipse((x-1.5, y-1.5, x+1.5, y+1.5), fill='#ffdc83')
            task.stdin.write(frame.tobytes())
        task.stdin.close()
        if task.wait():
            raise RuntimeError('FFmpeg encoding failed')
    json_write(output.with_suffix('.json'), {
        'source_asset_id': asset['id'], 'source_sha256': file_digest(source), 'frames': 48, 'fps': 24,
        'projection': 'XY orthographic, centered and uniformly scaled',
        'animation': 'Synthetic moving highlights on anatomical branches. No recorded neural activity.',
    })


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.suffix != '.mp4':
        parser.error('Output must be MP4')
    render(args.output)
