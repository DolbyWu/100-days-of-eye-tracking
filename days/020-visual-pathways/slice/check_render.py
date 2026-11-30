"""Exercise the shipped capture renderer without a headset or TouchDesigner."""
from pathlib import Path
from types import SimpleNamespace
import json
from time import monotonic

import numpy as np
from PIL import Image
from capture import CaptureGate

root = Path(__file__).resolve().parents[1]
ns = dict(CaptureGate=CaptureGate, Path=Path, json=json, monotonic=monotonic,
          project=SimpleNamespace(folder=str(root)))
exec((root/'slice/runtime.py').read_text(),ns)
def par(value):
    return SimpleNamespace(eval=lambda:value)
controls=SimpleNamespace(Sliceorientation=par('axial'), Slicedepth=par(.5),
                         Slicemax=24, Slicestep=par(.02))
ns['capture'](SimpleNamespace(par=controls),
              {'emission':{'FEF_L':(1.,.31,.055)}},'offline validation')
_, tile, meta = ns['archive'][-1]
assert meta['highlighted_regions']==['FEF_L']
assert (tile[:,:,0]>tile[:,:,2]).any()
p=root/'media'
p.mkdir(exist_ok=True)
Image.fromarray(tile).resize((768,696),Image.Resampling.NEAREST).save(p/'alignment-test.png')
print(meta['orientation'],meta['voxel_index'],meta['highlighted_regions'])
