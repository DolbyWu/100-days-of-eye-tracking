"""Pack every native coronal slice for the Day 26 live scanner."""

from hashlib import sha256
import json
from pathlib import Path

import cv2
import nibabel as nib
import numpy as np


ROOT = Path(__file__).resolve().parent
SOURCE_DIR = ROOT.parent / '019-atlas-alignment/assets/mri'
REFERENCE = ROOT.parent / '024-mri-window/assets/mri.json'
ATLAS_COLUMNS = 8
ATLAS_ROWS = 8
SLICE_SIZE = 158
BORDER = 1
TILE_SIZE = SLICE_SIZE + 2 * BORDER


def prepare():
    reference = json.loads(REFERENCE.read_text())
    source = SOURCE_DIR / reference['source']
    checksum = sha256(source.read_bytes()).hexdigest()
    if checksum != reference['source_sha256']:
        raise ValueError('The T1 volume differs from the verified Day 24 source.')
    volume = nib.as_closest_canonical(nib.load(source))
    if not np.allclose(volume.affine, reference['affine']):
        raise ValueError('The T1 volume does not use the expected MNI voxel grid.')

    voxels = volume.get_fdata(dtype=np.float32)
    white = np.percentile(voxels[voxels > 0.], 99.8) * 1.04
    slice_count = volume.shape[1]
    slices_per_page = ATLAS_COLUMNS * ATLAS_ROWS
    page_names = []
    folder = ROOT / 'assets'
    for first_slice in range(0, slice_count, slices_per_page):
        page = np.zeros((ATLAS_ROWS * TILE_SIZE, ATLAS_COLUMNS * TILE_SIZE), dtype=np.uint8)
        for tile, index in enumerate(range(first_slice, min(first_slice + slices_per_page, slice_count))):
            plane = voxels[:, index, :].T[::-1]
            gray = np.clip((plane / white - .035) / .965, 0., 1.)
            image = cv2.resize(np.rint(gray * 255.).astype(np.uint8), (SLICE_SIZE, SLICE_SIZE),
                               interpolation=cv2.INTER_AREA)
            row, column = divmod(tile, ATLAS_COLUMNS)
            y, x = row * TILE_SIZE, column * TILE_SIZE
            page[y:y + TILE_SIZE, x:x + TILE_SIZE] = np.pad(image, BORDER, mode='edge')
        page_name = f'scanner-coronal-{len(page_names)}.png'
        if not cv2.imwrite(str(folder / page_name), page):
            raise OSError(f'Could not write atlas page {page_name}')
        page_names.append(page_name)

    metadata = {key: reference[key] for key in ('source', 'source_url', 'source_sha256',
                                                'affine', 'voxel_spacing_mm')}
    metadata.update(
        volume_shape=list(volume.shape),
        coronal_indices=list(range(slice_count)),
        mni_y_mm=(volume.affine[1, 3] + np.arange(slice_count) * volume.affine[1, 1]).tolist(),
        source_plane_shape=[volume.shape[0], volume.shape[2]],
        texture_plane_shape=[SLICE_SIZE, SLICE_SIZE],
        atlas=dict(columns=ATLAS_COLUMNS, rows=ATLAS_ROWS, tile_size=TILE_SIZE,
                   border=BORDER, pages=page_names),
    )
    (folder / 'scanner-mri.json').write_text(json.dumps(metadata, indent=2) + '\n')


if __name__ == '__main__':
    prepare()
