"""Pack the native sagittal planes from the registered Day 19 MRI reference."""
from hashlib import sha256
from pathlib import Path
import json
import shutil

import cv2
import nibabel as nib
import numpy as np
from scipy.ndimage import gaussian_filter
from geometry import ATLAS_GRID, ATLAS_TILE, SLICES, TAG_LEVELS, particle_seeds

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent/'019-atlas-alignment/assets/mri'
TEMPLATE_ID = 'MNI152NLin2009cSym'
SOURCE_NAME = f'tpl-{TEMPLATE_ID}_res-1_T1w.nii.gz'
SOURCE_URL = f'https://templateflow.s3.amazonaws.com/tpl-{TEMPLATE_ID}/{SOURCE_NAME}'
GRID, TILE = ATLAS_GRID, ATLAS_TILE


def mri_card(plane,white_point):
    # Transpose into display order and preserve the native in-plane proportions.
    gray=np.clip((plane.T[::-1]/white_point-.035)/.965,0.,1.)
    card=np.zeros((256,256),dtype=np.uint8)
    h,w=gray.shape
    x,y=(card.shape[1]-w)//2,(card.shape[0]-h)//2
    card[y:y+h,x:x+w]=np.rint(gray*255.).astype(np.uint8)
    return card


def prepare():
    scan_path = SOURCE/SOURCE_NAME
    atlas_path = next(SOURCE.glob('*dseg.nii.gz'))
    scan, atlas = (nib.as_closest_canonical(nib.load(path)) for path in (scan_path, atlas_path))
    if scan.shape != atlas.shape or not np.allclose(scan.affine, atlas.affine):
        raise ValueError('The T1 and atlas must be registered to the same grid.')
    voxels = scan.get_fdata(dtype=np.float32)
    mask = np.asarray(atlas.dataobj)>0
    points = np.where(mask)
    lower = np.array([p.min()-3 for p in points]).clip(min=0)
    upper = np.minimum([p.max()+4 for p in points], scan.shape)
    crop = tuple(slice(a,b) for a,b in zip(lower,upper))
    brain = voxels[crop]
    intensity = np.percentile(brain[mask[crop]],98.5)
    density = gaussian_filter(mask[crop].astype('float32'),1.35)
    material = np.clip(brain/intensity,0.,1.)**.92*density
    material = material.transpose(0,2,1)
    directory = ROOT/'assets'
    directory.mkdir(exist_ok=True)
    if len(material)!=SLICES or len(material)>GRID*GRID:
        raise ValueError(f'Expected {SLICES} native sagittal planes for this atlas crop, found {len(material)}.')
    if not np.array_equal(np.flatnonzero(mask[crop].any(axis=(1,2))),TAG_LEVELS):
        raise ValueError('The numbered tags must cover every sagittal plane with brain tissue.')
    atlas_image = np.zeros((GRID*TILE,GRID*TILE),np.uint8)
    for index,section in enumerate(material):
        plane = cv2.resize(section.T[::-1],(TILE-2,TILE-2),interpolation=cv2.INTER_AREA)
        row,col = (GRID-1-index//GRID)*TILE,index%GRID*TILE
        atlas_image[row:row+TILE,col:col+TILE] = np.uint8(np.pad(plane,1,mode='edge')*255)
    if not cv2.imwrite(str(directory/'sagittal.png'),atlas_image):
        raise OSError('Could not write the sagittal texture atlas.')
    np.save(directory/'particle-seeds.npy',particle_seeds(atlas_image))
    mri_white=np.percentile(voxels[voxels>0.],99.8)*1.04
    cards = np.stack([mri_card(voxels[lower[0]+index],mri_white) for index in TAG_LEVELS])
    np.savez_compressed(directory/'sagittal-cards.npz',levels=TAG_LEVELS,images=cards)

    (directory/'grain.obj').write_text(
        'v -1 -1 0\nv 1 -1 0\nv 1 1 0\nv -1 1 0\nf 1 2 3\nf 1 3 4\n')

    spacing = np.linalg.norm(scan.affine[:3,:3],axis=0)
    meta = dict(source=scan_path.name, source_url=SOURCE_URL,
                source_sha256=sha256(scan_path.read_bytes()).hexdigest(),
                orientation='RAS+', affine=scan.affine.tolist(),
                voxel_spacing_mm=spacing.tolist(), crop_origin=lower.tolist(),
                source_shape=list(scan.shape), crop_shape=(upper-lower).tolist(),
                slices=SLICES, grid=GRID, tile=TILE,
                sagittal_tissue_planes=int(np.count_nonzero(mask.any(axis=(1,2)))),
                sagittal_indices=list(range(int(lower[0]),int(upper[0]))))
    (directory/'mri.json').write_text(json.dumps(meta,indent=2)+'\n')
    shutil.copyfile(SOURCE/'LICENSE',directory/'MRI-LICENSE.txt')


if __name__=='__main__':
    prepare()
