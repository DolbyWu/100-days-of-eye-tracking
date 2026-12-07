"""Make a local PNG preview of a mesh, morphology, volume, texture or movie."""
import argparse
from pathlib import Path
import csv
import subprocess
from tempfile import TemporaryDirectory


def preview(source, output, frame=None):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from matplotlib.colors import LightSource
    from PIL import Image
    import numpy as np

    from convert_mesh import MESH_FORMATS, load_mesh
    from convert_skeleton import read_skeleton
    from process_mri import grayscale, intensity_window, plane, read_volume

    if output.suffix.lower() != '.png' or source.resolve() == output.resolve():
        raise ValueError('Choose a separate .png output')
    output.parent.mkdir(parents=True, exist_ok=True)
    ext = source.suffix.lower()
    if ext in ('.tif', '.tiff'):
        import tifffile

        with tifffile.TiffFile(source) as handle:
            series = handle.series[0]
            if series.axes in ('YX', 'CYX'):
                data = series.asarray()
                index = 0 if frame is None else frame
                if not 0 <= index < (data.shape[0] if data.ndim == 3 else 1):
                    raise ValueError('TIFF channel index is out of range')
                image = data[index] if data.ndim == 3 else data
                Image.fromarray(grayscale(image, *intensity_window(image), bits=8)).save(output)
                return
    if ext in ('.png', '.jpg', '.jpeg'):
        with Image.open(source) as photo:
            photo.thumbnail((1200, 1200))
            photo.convert('RGB').save(output)
        return
    if ext == '.mp4':
        with TemporaryDirectory() as folder:
            temporary = Path(folder) / 'preview.png'
            subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-i', str(source),
                            '-frames:v', '1', str(temporary)], check=True, timeout=30)
            with Image.open(temporary) as photo:
                photo.thumbnail((1200, 1200))
                photo.save(output)
        return
    figure = plt.figure(figsize=(8, 4), facecolor='#101419')
    if ext[1:] in MESH_FORMATS:
        axes = figure.add_subplot(projection='3d')
        mesh = load_mesh(source)
        if len(mesh.faces) > 18000:
            mesh = mesh.simplify_quadric_decimation(face_count=18000)
        axes.plot_trisurf(mesh.vertices[:,0], mesh.vertices[:,1], mesh.vertices[:,2],
                          triangles=mesh.faces, color='#c8dce5', linewidth=0,
                          lightsource=LightSource(azdeg=315, altdeg=44))
        axes.set_box_aspect(np.maximum(mesh.extents, max(mesh.extents) * .03))
        axes.view_init(elev=16, azim=118)
        axes.set_axis_off()
        axes.set_facecolor('#101419')
    elif ext == '.csv' and 'relationship' in source.read_text(encoding='utf-8').splitlines()[0]:
        with source.open(encoding='utf-8') as f:
            records = list(csv.DictReader(f))
        axes = figure.add_subplot()
        for direction, color in (('incoming', '#66ccca'), ('outgoing', '#f9c67a')):
            cloud = [[float(row[d]) for d in 'xy'] for row in records if row['relationship'] == direction]
            if cloud:
                axes.scatter(*np.asarray(cloud).T, s=5, c=color, label=direction)
        axes.set_aspect('equal')
        axes.legend()
        axes.set_axis_off()
    elif ext in ('.swc', '.csv', '.json'):
        axes = figure.add_subplot()
        graph = read_skeleton(source)
        nodes = graph['nodes']
        points = np.array([[n[d] for d in 'xyz'] for n in nodes])
        dimensions = sorted(np.argsort(np.ptp(points, axis=0))[-2:])
        by_id = {node['id']: p[dimensions] for node, p in zip(nodes, points)}
        axes.scatter(*np.array(list(by_id.values())).T, s=.1, c='#dfe4ea')
        axes.add_collection(LineCollection([[by_id[a], by_id[b]] for a, b in graph['edges']],
                                           colors='#dfe4ea', linewidths=.45))
        axes.autoscale()
        axes.set_aspect('equal', adjustable='datalim')
        axes.set_axis_off()
    else:
        volume, _, _, _ = read_volume(source, frame=frame)
        low, high = intensity_window(volume)
        for axis, name in enumerate(('Sagittal', 'Coronal', 'Axial')):
            axes = figure.add_subplot(1, 3, axis + 1)
            axes.imshow(grayscale(plane(volume, axis, volume.shape[axis] // 2), low, high, 8), cmap='gray')
            axes.set_title(name, color='white')
            axes.set_axis_off()
    figure.tight_layout()
    figure.savefig(output, dpi=125, facecolor=figure.get_facecolor())
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--frame', type=int)
    preview(**vars(parser.parse_args()))


if __name__ == '__main__':
    main()
