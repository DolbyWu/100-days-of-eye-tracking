import cv2
import numpy as np
from time import monotonic

def onCook(scriptOp):
    root = scriptOp.parent()
    base = scriptOp.inputs[0]
    _ = absTime.frame
    img = np.zeros((base.height,base.width,4),np.uint8)
    if root.par.Slicemode.eval():
        features = root.op('features')
        features.cook()
        mod = features.par.callbacks.eval().module
        del mod.archive[:-int(root.par.Slicemax)]
        entries = mod.archive
        w,h = base.width,base.height
        sw = max(32,round(w*.073))
        sh = round(sw*232/256)
        for i,(born,tile,meta) in enumerate(entries):
            x = round(w*.035)+(i%8)*(sw+5)
            y = round(h*.61)+(i//8)*(sh+3)
            t = min(1.,(monotonic()-born)/.72)
            ease = t*t*(3-2*t)
            scale = .30*(1-ease)+.073*ease
            tw = min(w,max(1,round(w*scale)))
            th = min(h,max(1,round(tw*232/256)))
            x = max(0,min(w-tw,round((w*.50-tw*.5)*(1-ease)+x*ease)))
            y = max(0,min(h-th,round((h*.36-th*.5)*(1-ease)+y*ease)))
            card=cv2.resize(tile,(tw,th),interpolation=cv2.INTER_AREA if tw<256 else cv2.INTER_LINEAR)
            area=img[y:y+th,x:x+tw]
            mask=card[:,:,3]>0
            area[mask]=card[mask]
        cv2.putText(img,f'SLICE ARCHIVE   {len(entries):02d}   {mod.gate.reason.encode("ascii","replace").decode()}',(round(w*.035),round(h*.59)),cv2.FONT_HERSHEY_SIMPLEX,.48,(216,238,246,255),1,cv2.LINE_AA)
    scriptOp.copyNumpyArray(img[::-1].copy())
