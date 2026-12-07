"""Prepare display slices, volumes and atlases while recording voxel geometry."""
import argparse
from pathlib import Path

from catalog import file_digest, json_write

AXES = {'sagittal': 0, 'coronal': 1, 'axial': 2}


def read_dicom(folder):
    import numpy as np
    import pydicom
    from pydicom.errors import InvalidDicomError

    stack = []
    for path in sorted(folder.iterdir()):
        if not path.is_file():
            continue
        try:
            ds = pydicom.dcmread(path)
        except InvalidDicomError:
            continue
        if 'PixelData' in ds:
            stack.append((path, ds))
    if len(stack) < 2 or len({str(ds.SeriesInstanceUID) for _, ds in stack}) != 1:
        raise ValueError('Supply a directory with one regular DICOM image series and at least two slices')
    if any(int(getattr(ds, 'NumberOfFrames', 1)) != 1 or int(ds.SamplesPerPixel) != 1 for _, ds in stack):
        raise ValueError('DICOM reader supports single-frame monochrome slices')
    ds = stack[0][1]
    directions = np.asarray(ds.ImageOrientationPatient, dtype=float).reshape(2, 3)
    normal = np.cross(*directions)
    spacing = np.asarray(ds.PixelSpacing, dtype=float)
    if not np.all(np.isfinite(normal)) or not np.isclose(np.linalg.norm(normal), 1.) or np.any(spacing <= 0):
        raise ValueError('Invalid DICOM orientation or pixel spacing')
    if any(not np.allclose(other.ImageOrientationPatient, directions.ravel(), atol=1e-5) or
           not np.allclose(other.PixelSpacing, spacing) for _, other in stack):
        raise ValueError('DICOM orientation or pixel spacing changed within the series')
    stack.sort(key=lambda pair: np.dot(normal, pair[1].ImagePositionPatient))
    positions = np.array([item.ImagePositionPatient for _, item in stack], dtype=float)
    steps = np.diff(positions, axis=0)
    delta = steps.mean(axis=0)
    if not np.allclose(steps, delta, atol=.03, rtol=.005) or np.dot(delta, normal) <= .01:
        raise ValueError('DICOM slice spacing is irregular or positions are repeated')
    lps = np.eye(4)
    lps[:3, 0] = directions[0] * spacing[1]
    lps[:3, 1] = directions[1] * spacing[0]
    lps[:3, 2] = delta
    lps[:3, 3] = positions[0]
    voxels = np.stack([item.pixel_array.T.astype(np.float32) * float(getattr(item, 'RescaleSlope', 1))
                       + float(getattr(item, 'RescaleIntercept', 0)) for _, item in stack], axis=2)
    return voxels, np.diag((-1., -1., 1., 1.)) @ lps, 'mm', [file_digest(p) for p, _ in stack]


def read_volume(path, frame=None, native=False):
    import nibabel as nib
    import numpy as np

    if path.is_dir():
        voxels, affine, units, inputs = read_dicom(path)
        image = nib.Nifti1Image(voxels, affine)
    elif path.name.lower().endswith(('.nii', '.nii.gz')):
        image = nib.load(path)
        units = image.header.get_xyzt_units()[0]
        if units == 'unknown':
            units = None
        inputs = [file_digest(path)]
    elif path.suffix.lower() in ('.tif', '.tiff'):
        import tifffile

        with tifffile.TiffFile(path) as handle:
            series = handle.series[0]
            axes = series.axes
            data = series.asarray()
        if axes not in ('ZYX', 'IYX', 'QYX') or data.ndim != 3 or frame is not None:
            raise ValueError('Use a single monochrome 3D TIFF page stack')
        return np.asarray(data.transpose(2, 1, 0), dtype=np.float32), None, 'voxel', [file_digest(path)]
    else:
        raise ValueError('Supply a NIfTI, TIFF stack or DICOM series directory')
    if len(image.shape) == 4:
        if frame is None or not 0 <= frame < image.shape[-1]:
            raise ValueError('Select a valid --frame for a 4D NIfTI')
        image = image.slicer[..., frame]
    elif len(image.shape) != 3 or frame is not None:
        raise ValueError('Expected a 3D volume or a selected frame of a 4D NIfTI')
    image = image if native else nib.as_closest_canonical(image)
    return image.get_fdata(dtype=np.float32), image.affine, units, inputs


def intensity_window(volume):
    import numpy as np

    finite = volume[np.isfinite(volume)]
    if not len(finite):
        raise ValueError('Volume has no finite voxels')
    nonzero = finite[finite != 0]
    low, high = np.percentile(nonzero if len(nonzero) else finite, (.5, 99.5))
    return float(low), float(high if high > low else low + 1)


def grayscale(values, low, high, bits=16):
    import numpy as np

    scaled = np.clip((values - low) / (high - low), 0, 1)
    return np.rint(np.nan_to_num(scaled) * ((1 << bits) - 1)).astype('<u2' if bits == 16 else 'u1')


def plane(data, axis, index):
    return data.take(index, axis=axis).T[::-1]


def prepare(source, output, target='touchdesigner', axis='axial', start=None, stop=None, step=1,
            frame=None, native=False, window=None, coordinate_system=None):
    from PIL import Image
    import nibabel as nib
    import numpy as np

    data, affine, units, hashes = read_volume(source, frame=frame, native=native)
    index_axis = AXES[axis]
    size = data.shape[index_axis]
    first, end = (0 if start is None else start), (size if stop is None else stop)
    if not 0 <= first < end <= size or step < 1:
        raise ValueError(f'Require 0 <= start < stop <= {size} and step >= 1')
    low, high = window or intensity_window(data)
    if not np.isfinite([low, high]).all() or high <= low:
        raise ValueError('The display window needs two increasing finite values')
    if output.resolve() == source.resolve():
        raise ValueError('Choose a different output directory')
    output.mkdir(parents=True, exist_ok=True)
    shape = plane(data, index_axis, first).shape
    rows, columns = (1280 // shape[0], 1280 // shape[1]) if target == 'touchdesigner' else (0, 0)
    capacity = rows * columns
    sheet = None
    slices, atlases = [], []
    for number, index in enumerate(range(first, end, step)):
        pixels = grayscale(plane(data, index_axis, index), low, high)
        filename = f'{axis}-{index:04d}.png'
        Image.fromarray(pixels).save(output / filename)
        item = {'index': index, 'file': filename}
        if capacity:
            page, slot = divmod(number, capacity)
            row, column = divmod(slot, columns)
            if slot == 0:
                sheet = Image.new('L', (columns * shape[1], rows * shape[0]))
                atlases.append(f'atlas-{page:03d}.png')
            xy = (column * shape[1], row * shape[0])
            sheet.paste(Image.fromarray(grayscale(plane(data, index_axis, index), low, high, bits=8)), xy)
            item.update(atlas=atlases[-1], tile_origin_top_left=list(xy))
            if slot == capacity - 1 or index + step >= end:
                sheet.save(output / atlases[-1])
        slices.append(item)
    if affine is not None:
        clean = nib.Nifti1Image(data, affine)
        if units in ('meter', 'mm', 'micron'):
            clean.header.set_xyzt_units(units)
        nib.save(clean, output / 'volume.nii.gz')
    np.savez_compressed(output / 'volume.npz', voxels=data)
    if target == 'unity':
        (output / 'volume-r16.raw').write_bytes(grayscale(data, low, high).tobytes(order='F'))
    metadata = {
        'source': source.name, 'source_file_sha256': hashes, 'target': target, 'frame': frame,
        'voxel_shape': list(data.shape), 'voxel_to_world': affine.tolist() if affine is not None else None,
        'axis_codes': list(nib.aff2axcodes(affine)) if affine is not None else None,
        'units': units, 'coordinate_system': coordinate_system if affine is not None else None,
        'slice_axis': index_axis, 'slice_plane': axis, 'slice_shape': list(shape), 'slices': slices,
        'display_window': [low, high], 'atlas_pages': atlases,
        'raw': {'type': 'uint16-le', 'fastest_axis': 'x', 'order': 'F'} if target == 'unity' else None,
        'slice_pixel_mapping': 'display column follows first remaining axis; row reverses second remaining axis',
        'transformations': [
            'DICOM LPS converted to RAS when applicable',
            'Closest canonical axis permutation/flips unless native requested; no resampling',
            'Display data clipped and quantized; volume.npz retains float32 intensities',
        ],
    }
    json_write(output / 'volume.json', metadata)
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--target', choices=('touchdesigner', 'blender', 'unity'), default='touchdesigner')
    parser.add_argument('--axis', choices=AXES, default='axial')
    parser.add_argument('--start', type=int)
    parser.add_argument('--stop', type=int)
    parser.add_argument('--step', type=int, default=1)
    parser.add_argument('--frame', type=int)
    parser.add_argument('--native', action='store_true')
    parser.add_argument('--window', type=float, nargs=2)
    parser.add_argument('--coordinate-system')
    prepare(**vars(parser.parse_args()))


if __name__ == '__main__':
    main()
