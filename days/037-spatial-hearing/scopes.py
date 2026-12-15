"""Two post-gain scopes. Fixed waveform scale and a slower per-source RMS meter."""
import cv2
import numpy as np

from time import monotonic
meters=[0.,0.]
last=0.

def draw(img,root):
    global last
    now=monotonic();dt=min(.2,now-last);last=now
    p=root.par
    if not p.Scopes.eval():return
    h,w=img.shape[:2]
    k=w/1280
    width,height=round(352*k),round(112*k)
    y=round(p.Scopey.eval()*(h-height))
    data=root.op('stereo_source').module.samples
    rate=root.op('stereo_stimulus').rate or 48000
    ms=p.Windowms.eval()
    size=min(data.shape[1],max(2,round(ms*rate*.001)))
    gain=p.Scopegain.eval()
    for ch,(title,color) in enumerate([('L   LEFT',(255,150,45)),('R   RIGHT',(42,196,255))]):
        x=round((418+370*ch)*k)
        panel=img[y:y+height,x:x+width]
        a=data[ch,-size:]
        window=data[ch,-min(data.shape[1],round(.08*rate)):]
        raw=float(np.sqrt(np.mean(window*window)))
        tau=.045 if raw>meters[ch] else .16
        meters[ch]+=(raw-meters[ch])*(1-np.exp(-dt/tau))
        if raw<.0001:meters[ch]=0.
        rms=meters[ch]
        level=min(1.,rms/.105)
        on=rms>0.0001
        db=f'{20*np.log10(rms):.1f} dBFS' if on else 'SILENT'
        def tint(amount):
            return tuple(min(255,round(v*amount)) for v in color)+(255,)
        lit=min(1.,.42+.65*level) if on else .29
        panel[:]=((24,16,11,250) if ch==0 else (5,21,33,250)) if on else (8,14,20,240)
        def xy(u,v):return (round(u*k),round(v*k))
        cv2.rectangle(panel,(0,0),(width-1,height-1),tint(.57 if on else .16),max(1,round(k)))
        cv2.circle(panel,xy(16,17),max(2,round(k*4)),tint(lit),-1,cv2.LINE_AA)
        for label,u,scale in [(title,30,.53),(f'{ms:.0f} ms',150,.4),(db,232,.46)]:
            cv2.putText(panel,label,xy(u,23),cv2.FONT_HERSHEY_SIMPLEX,scale*k,tint(lit) if on else (92,110,121,255),max(1,round(k)),cv2.LINE_AA)
        for j in range(1,10):
            cv2.line(panel,xy(10+33*j,32),xy(10+33*j,91),tint(.14 if on else .065))
        for v in [46,61,76]:
            cv2.line(panel,xy(10,v),xy(341,v),tint(.31 if v==61 else .14) if on else (30,43,53,255))
        for j in range(44):
            x0=11+j*7.55
            bright=(.65+.35*level) if j<round(level*44) else .13
            cv2.rectangle(panel,xy(x0,97),xy(x0+5,104),tint(bright),-1)
        if not on:
            cv2.line(panel,xy(10,61),xy(341,61),tint(.32),max(1,round(k)),cv2.LINE_AA)
            continue
        # One scale for both hands. Only out-of-range peaks clip on screen.
        xx=np.linspace(10*k,341*k,size)
        yy=k*(61-27*np.clip(a*gain,-1.,1.))
        pts=np.rint(np.column_stack((xx,yy))).astype(np.int32)
        for thickness,brightness in [(7,.17*lit),(4,.48*lit),(1.8,lit)]:
            cv2.polylines(panel,[pts],False,tint(brightness),max(1,round(k*thickness)),cv2.LINE_AA)
        core=tuple(round((.54*v+117)*lit) for v in color)+(255,)
        cv2.polylines(panel,[pts],False,core,1,cv2.LINE_AA)
