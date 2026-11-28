"""Prepare an approximate anatomical overlay in canonical T1 voxel coordinates."""
import hashlib
import json
from pathlib import Path
import sys

import nibabel as nib
import numpy as np

from geometry import intersect, load_obj

root = Path(__file__).resolve().parents[1]
folder = root/'assets/mri'
manifest = json.loads((folder/'manifest.json').read_text())
mask_path = Path(sys.argv[1])
mask = nib.as_closest_canonical(nib.load(mask_path))
assert np.allclose(mask.affine,manifest['affine'])
brain = np.argwhere(np.asarray(mask.dataobj)>0)
t1_shape = tuple(len_axis for len_axis in (193,229,193))
assert mask.shape == t1_shape
mesh_dir = root/'assets/meshes'
reference = np.concatenate([load_obj(mesh_dir/f'{key}.obj')[0].reshape(-1,3)
                            for key in ('brain_L','brain_R','brainstem','cerebellum')])
# The model uses left/superior/anterior. Canonical MRI uses right/anterior/superior.
def orient(points):
    return points[..., [0,2,1]] * [-1,1,1]

ref = orient(reference)
scale = np.ptp(brain,axis=0)/np.ptp(ref,axis=0)
offset = brain.min(axis=0) - ref.min(axis=0)*scale
arrays={}
for path in sorted(list(mesh_dir.glob('*.obj'))+list((root/'assets/emotion_regions').glob('*.obj'))):
    key = ('emotion_' if path.parent.name=='emotion_regions' else '')+path.stem
    if not key.startswith(('FEF_','IPS_','LGN_','MT_MST_','SC_','V1_','emotion_')) and key not in ('brainstem','cerebellum'):
        continue
    triangles = orient(load_obj(path)[0])*scale+offset
    for name,axis in [('sagittal',0),('coronal',1),('axial',2)]:
        u,v = [i for i in range(3) if i!=axis]
        for index,voxel in enumerate(manifest['indices'][name]):
            section = intersect(triangles,axis,voxel)
            if len(section):
                pixel = section[..., [u,v]].copy()
                pixel[...,1] = mask.shape[v]-1-pixel[...,1]
                arrays[f'{name}/{index}/{key}'] = pixel.astype(np.float32)
np.savez_compressed(folder/'regional-overlay.npz',**arrays)
registration = dict(method='Axis-aligned brain bounds fit, approximate visualization alignment',
                    mask='TemplateFlow MNI152NLin2009cAsym res-01 desc-brain mask',
                    mask_sha256=hashlib.sha256(mask_path.read_bytes()).hexdigest(),
                    scale=scale.tolist(),offset=offset.tolist(),
                    source_axes='left/superior/anterior',target_axes='right/anterior/superior')
(folder/'overlay-registration.json').write_text(json.dumps(registration,indent=2))
print(len(arrays),'nonempty region sections')
