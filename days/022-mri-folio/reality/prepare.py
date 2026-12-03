"""Build MRI cards and mesh surfaces from the same registered atlas parcels."""
import json
from pathlib import Path

import cv2
import nibabel as nib
import numpy as np
from skimage.measure import marching_cubes

from studies import PARCELS, STUDIES

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent/'019-atlas-alignment/assets/mri'


def select_slice(masks):
    candidates = []
    for axis in (1,2):
        other_axes = tuple(i for i in range(3) if i!=axis)
        coverage = [mask.sum(axis=other_axes) for mask in masks]
        score = sum(area/max(1,area.max()) for area in coverage)
        index = int(np.argmax(score))
        candidates.append((float(score[index]),axis,index))
    _,axis,index = max(candidates)
    return axis,index


def main():
    registration = json.loads((SOURCE/'atlas.json').read_text())
    t1 = nib.as_closest_canonical(nib.load(next(SOURCE.glob('*T1w.nii.gz'))))
    atlas = nib.as_closest_canonical(nib.load(next(SOURCE.glob('*dseg.nii.gz'))))
    assert t1.shape == atlas.shape
    assert np.allclose(t1.affine,atlas.affine) and np.allclose(atlas.affine,registration['affine'])
    labels = np.asarray(atlas.dataobj)
    gray = t1.get_fdata(dtype=np.float32)
    scale = np.percentile(gray[labels>0],99.5)
    gray = np.uint8(np.clip(gray/scale,0.,1.)**.92*255)
    out = ROOT/'assets'
    masks = {key:np.isin(labels,ids) for key,ids in PARCELS.items()}
    for key,mask in masks.items():
        vertices, faces, *_ = marching_cubes(mask.astype(np.float32),.5,allow_degenerate=False)
        vertices = ((vertices-registration['center'])[:,[0,2,1]]
                    *[-registration['scale'],registration['scale'],registration['scale']]
                    +registration['model_offset'])
        with (out/f'study-{key}.obj').open('w') as file:
            np.savetxt(file,vertices,fmt='v %.6f %.6f %.6f')
            np.savetxt(file,faces[:,::-1]+1,fmt='f %d %d %d')
    tiles, metadata = {}, {}
    for key,study in STUDIES.items():
        preferred,idx = select_slice([masks[name] for name,_ in study.regions])
        image = np.repeat(np.take(gray,idx,axis=preferred).T[::-1,:,None],3,axis=2)
        for name,color in study.regions:
            section = np.take(masks[name],idx,axis=preferred).T[::-1]
            image[section] = .26*image[section]+.74*np.asarray(color)
            edge = section & ~cv2.erode(section.astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)
            image[edge] = color
        tiles[key] = image
        metadata[key] = {'axis': preferred, 'slice': idx, 'doi': study.doi,
                         'regions': {name: {'ids': PARCELS[name], 'rgb': rgb} for name,rgb in study.regions}}
    np.savez_compressed(out/'study-atlas.npz',**tiles)
    (out/'study-atlas.json').write_text(json.dumps(metadata,indent=2)+'\n')


if __name__ == '__main__':
    main()
