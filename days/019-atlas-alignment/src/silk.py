from pathlib import Path
from time import monotonic
import numpy as np
base=None
history=[]
last=-1
burst=0
previous_blink=None
def onCook(scriptOp):
    global base,history,last,burst,previous_blink
    _=absTime.frame
    r=scriptOp.parent()
    t=absTime.seconds
    now=monotonic()
    if base is None:base=np.load(Path(project.folder)/'assets/surface.npy')
    feature=r.op('features')
    direction=np.array([feature['look_x'].eval(),feature['look_y'].eval()])
    osc=r.op('neon')
    count=osc['blink'].eval() if osc['blink'] is not None else 0
    if previous_blink is not None and count>previous_blink:burst=1
    previous_blink=count
    dt=min(.05,max(0,now-last)) if last>=0 else .016
    last=now
    burst*=np.exp(-dt/ .65)
    focus=np.exp(-((base[:,0]-.50*direction[0])**2+(base[:,1]-.36-.38*direction[1])**2)/.065)
    strength=.012+.035*focus+.055*burst
    x,y,z=base.T
    flow=np.column_stack((np.sin(12*y+5*z+t*1.1),np.sin(11*z+4*x-t*.85),np.cos(10*x+5*y+t*.9)))
    pos=base+flow*strength[:,None]
    if not history or now-history[-1][0]>.035:
        history.append((now,pos[:1200].copy()))
        history=history[-12:]
    scriptOp.clear()
    scriptOp.numSamples=len(pos)
    for i,k in enumerate('xyz'):scriptOp.appendChan(k).vals=pos[:,i].tolist()
    color=np.column_stack((.48+.29*focus,.60+.26*focus,.62+.24*focus))
    for i,k in enumerate('rgb'):scriptOp.appendChan(k).vals=color[:,i].tolist()
