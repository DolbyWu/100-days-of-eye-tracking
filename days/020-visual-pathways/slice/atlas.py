"""Generate 3D surfaces and 2D label tiles from the same atlas voxels."""
import json
from pathlib import Path

import nibabel as nib
import numpy as np
from skimage.measure import marching_cubes

root = Path(__file__).resolve().parents[1]
data = root/'assets/mri'
atlas = nib.as_closest_canonical(nib.load(next(data.glob('*dseg.nii.gz'))))
scan = nib.as_closest_canonical(nib.load(next(data.glob('*T1w.nii.gz'))))
assert atlas.shape == scan.shape and np.allclose(atlas.affine,scan.affine)
labels = np.asarray(atlas.dataobj).astype(np.uint8)
t1 = scan.get_fdata(dtype=np.float32)
mapping = {
    'FEF_L':[93], 'FEF_R':[42], 'V1_L':[57], 'V1_R':[6],
    'IPS_L':[60], 'IPS_R':[9], 'MT_MST_L':[79], 'MT_MST_R':[28],
    'brainstem':[11,62], 'cerebellum':[39,46,90,97],
    'emotion_stg_r':[45], 'emotion_mfg_l':[52], 'emotion_amygdala_l':[70],
    'emotion_ifg_l':[58], 'emotion_insula_r':[23], 'emotion_auditory_l':[65],
}
assert all(np.isin(ids,np.unique(labels)).all() for ids in mapping.values())
extent = np.argwhere(labels>0)
lo,hi = extent.min(0),extent.max(0)
center = (lo+hi)/2
# Uniform scale and proper handedness: voxel RAS to model left/superior/anterior.
scale = 1.52/(hi[1]-lo[1])
def model(vertices):
    return (vertices-center)[:,[0,2,1]] * [-scale,scale,scale] + [0,.32,-.08]

out = root/'assets/atlas_meshes'
out.mkdir(exist_ok=True)
for key, ids in mapping.items():
    mask = np.isin(labels,ids)
    vertices,faces,_,_ = marching_cubes(mask.astype(np.float32),.5,allow_degenerate=False)
    vertices = model(vertices)
    with (out/f'{key}.obj').open('w') as file:
        np.savetxt(file,vertices,fmt='v %.6f %.6f %.6f')
        np.savetxt(file,faces[:,::-1]+1,fmt='f %d %d %d')
for key, hemisphere in [('brain_L',np.arange(labels.shape[0])[:,None,None]<center[0]),
                        ('brain_R',np.arange(labels.shape[0])[:,None,None]>=center[0])]:
    mask=(labels>0)&~np.isin(labels,mapping['cerebellum']+mapping['brainstem'])&hemisphere
    v,f,_,_=marching_cubes(mask.astype(np.float32),.5,step_size=2,allow_degenerate=False)
    with (out/f'{key}.obj').open('w') as file:
        np.savetxt(file,model(v),fmt='v %.6f %.6f %.6f')
        np.savetxt(file,f[:,::-1]+1,fmt='f %d %d %d')
gray=np.uint8(255*np.clip(t1/np.percentile(t1[labels>0],99.5),0,1)**.92)
images={}
indices={}
for angle,axis in [('sagittal',0),('coronal',1),('axial',2)]:
    ids=list(range(int(lo[axis]),int(hi[axis])+1))
    indices[angle]=ids
    for name,volume in [('mri',gray),('labels',labels)]:
        images[f'{angle}_{name}']=np.stack([np.take(volume,i,axis=axis).T[::-1] for i in ids])
np.savez_compressed(data/'atlas-slices.npz',**images)
(data/'atlas.json').write_text(json.dumps(dict(indices=indices,mapping=mapping,affine=atlas.affine.tolist(),
    center=center.tolist(),scale=scale,model_offset=[0,.32,-.08]),indent=2))
print('Aligned',atlas.shape,len(mapping),'channels', {k:len(v) for k,v in indices.items()})
