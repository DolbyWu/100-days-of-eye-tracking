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
        left, top = round(w*.025), round(h*.315)
        panel_width = round(w*.28)
        cols, rows, gap = 5, 5, 3
        sw = min((panel_width-gap*(cols-1))//cols,
                 int(((h-top-12-gap*(rows-1))/rows)*256/232))
        sh = round(sw*232/256)
        for i,(born,tile,meta) in enumerate(entries):
            x = left+(i%cols)*(sw+gap)
            y = top+(i//cols)*(sh+gap)
            t = max(0.,min(1.,(monotonic()-born)/.45))
            ease = t*t*(3-2*t)
            tw, th = sw, sh
            y -= round(10*(1-ease))
            card=cv2.resize(tile,(tw,th),interpolation=cv2.INTER_AREA if tw<256 else cv2.INTER_LINEAR)
            area=img[y:y+th,x:x+tw]
            mask=card[:,:,3]>0
            area[mask]=np.round(card[mask]*np.array([1,1,1,ease])).astype(np.uint8)
        cv2.putText(img,f'MRI ARCHIVE  {len(entries):02d}',(left,top-8),
                    cv2.FONT_HERSHEY_SIMPLEX,.48,(216,238,246,255),1,cv2.LINE_AA)
    scriptOp.copyNumpyArray(img[::-1].copy())
