"""Convert an ICBM152 T1w NIfTI to display slices and a full axial contact sheet."""
import hashlib
import json
from pathlib import Path
import sys

import nibabel as nib
import numpy as np
from PIL import Image, ImageDraw

source = Path(sys.argv[1])
folder = Path(__file__).resolve().parents[1]/'assets/mri'
folder.mkdir(exist_ok=True)
scan = nib.as_closest_canonical(nib.load(source))
volume = scan.get_fdata(dtype=np.float32)
foreground = volume > np.percentile(volume[volume > 0], 55)
upper = np.percentile(volume[foreground], 99)
bounds = [(int(i.min()),int(i.max())) for i in np.where(foreground)]
atlas = np.uint8(255*np.clip(volume/upper,0,1)**.85)
arrays = {}
indices = {}
for orientation, axis in [('sagittal',0),('coronal',1),('axial',2)]:
    lo,hi = bounds[axis]
    ids = list(range(lo,hi+1))
    images = np.stack([np.take(atlas,i,axis=axis).T[::-1] for i in ids])
    arrays[orientation] = images
    indices[orientation] = ids
np.savez_compressed(folder/'slices.npz',**arrays)
meta=dict(source='TemplateFlow MNI152NLin2009cAsym res-01 T1w', sha256=hashlib.sha256(source.read_bytes()).hexdigest(), affine=scan.affine.tolist(), indices=indices)
(folder/'manifest.json').write_text(json.dumps(meta,indent=2))
images = arrays['axial']
size=128
cols=12
sheet=Image.new('L',(cols*size,((len(images)+cols-1)//cols)*size))
draw=ImageDraw.Draw(sheet)
for i, plane in enumerate(images):
    x,y=i%cols*size,i//cols*size
    img=Image.fromarray(plane)
    img.thumbnail((size-6,size-15),Image.Resampling.LANCZOS)
    sheet.paste(img,(x+(size-img.width)//2,y+2+(size-15-img.height)//2))
    draw.rectangle((x,y,x+size-1,y+size-1),outline=64)
    draw.text((x+5,y+size-13),f'{i+1:03}',fill=200)
sheet.save(folder/'axial-contact-sheet.png')
print(volume.shape, {k:len(v) for k,v in arrays.items()})
