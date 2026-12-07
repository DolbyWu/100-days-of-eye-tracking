"""Pack coronal planes from the same public T1 volume used in Day 23."""
from hashlib import sha256
import json
from pathlib import Path

import cv2
import nibabel as nib
import numpy as np

from window import ATLAS_COLUMNS, CORONAL_LEVELS, SLICE_SIZE, TILE

ROOT = Path(__file__).resolve().parent
PREVIOUS = ROOT.parent / '023-unfolding-neural-film'
SOURCE = ROOT.parent / '019-atlas-alignment/assets/mri'


def prepare():
    previous = json.loads((PREVIOUS / 'assets/mri.json').read_text())
    source = SOURCE / previous['source']
    checksum = sha256(source.read_bytes()).hexdigest()
    if checksum != previous['source_sha256']:
        raise ValueError('The T1 source differs from the verified Day 23 volume.')
    scan = nib.as_closest_canonical(nib.load(source))
    voxels = scan.get_fdata(dtype=np.float32)
    labels_source = SOURCE / 'tpl-MNI152NLin2009cSym_res-1_atlas-CerebrA_dseg.nii.gz'
    labels = nib.as_closest_canonical(nib.load(labels_source))
    if labels.shape != scan.shape or not np.allclose(labels.affine, scan.affine):
        raise ValueError('CerebrA must share the original T1 voxel grid.')
    brain = np.asanyarray(labels.dataobj) > 0
    white = np.percentile(voxels[voxels > 0.], 99.8) * 1.04
    indices = np.rint((CORONAL_LEVELS - scan.affine[1, 3]) / scan.affine[1, 1]).astype(int)
    atlas = np.zeros((ATLAS_COLUMNS * TILE, ATLAS_COLUMNS * TILE), dtype=np.uint8)
    mask = np.zeros_like(atlas)
    for index, layer in enumerate(indices):
        plane = voxels[:, layer, :].T[::-1]
        gray = np.clip((plane / white - .035) / .965, 0., 1.)
        image = cv2.resize(np.rint(gray * 255.).astype(np.uint8), (SLICE_SIZE, SLICE_SIZE),
                           interpolation=cv2.INTER_AREA)
        x, y = (index % ATLAS_COLUMNS) * TILE, (index // ATLAS_COLUMNS) * TILE
        atlas[y:y + TILE, x:x + TILE] = np.pad(image, (1, TILE - SLICE_SIZE - 1), mode='edge')
        tissue = cv2.resize(brain[:, layer, :].T[::-1].astype(np.uint8) * 255,
                            (SLICE_SIZE, SLICE_SIZE), interpolation=cv2.INTER_AREA)
        mask[y+1:y+1+SLICE_SIZE, x+1:x+1+SLICE_SIZE] = tissue
    folder = ROOT / 'assets'
    folder.mkdir(exist_ok=True)
    if not cv2.imwrite(str(folder / 'coronal.png'), atlas):
        raise OSError('Could not write the coronal atlas.')
    if not cv2.imwrite(str(folder / 'coronal-mask.png'), mask):
        raise OSError('Could not write the coronal brain mask.')
    meta = {key: previous[key] for key in ('source', 'source_url', 'source_sha256', 'affine', 'voxel_spacing_mm')}
    meta.update(coronal_indices=indices.tolist(), mni_y_mm=CORONAL_LEVELS.tolist(),
                source_plane_shape=[193, 193], texture_plane_shape=[SLICE_SIZE, SLICE_SIZE])
    meta['brain_mask'] = {
        'source': labels_source.name,
        'source_url': f'https://templateflow.s3.amazonaws.com/tpl-MNI152NLin2009cSym/{labels_source.name}',
        'source_sha256': sha256(labels_source.read_bytes()).hexdigest(),
        'reference': 'https://doi.org/10.1038/s41597-020-0557-9',
        'dataset': 'https://doi.org/10.12751/g-node.be5e62',
    }
    (folder / 'mri.json').write_text(json.dumps(meta, indent=2) + '\n')
    (folder / 'MRI-LICENSE.txt').write_text((SOURCE / 'LICENSE').read_text().rstrip() + '\n')


if __name__ == '__main__':
    prepare()
