"""Two post-gain scopes. Only the display uses compression and a noise floor."""
import cv2
import numpy as np

def draw(img,root):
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
        rms=float(np.sqrt(np.mean(a*a)))
        on=rms>0.0001
        db=f'{20*np.log10(rms):.1f} dBFS' if on else 'SILENT'
        def tint(amount):
            return tuple(min(255,round(v*amount)) for v in color)+(255,)
        lit=min(1.,.67+3.5*np.sqrt(rms)) if on else .29
        panel[:]=((24,16,11,250) if ch==0 else (5,21,33,250)) if on else (8,14,20,240)
        def xy(u,v):return (round(u*k),round(v*k))
        cv2.rectangle(panel,(0,0),(width-1,height-1),tint(.57 if on else .16),max(1,round(k)))
        cv2.circle(panel,xy(16,17),max(2,round(k*4)),tint(lit),-1,cv2.LINE_AA)
        for label,u,scale in [(title,30,.53),(f'{ms:.0f} ms',150,.4),(db,232,.46)]:
            cv2.putText(panel,label,xy(u,23),cv2.FONT_HERSHEY_SIMPLEX,scale*k,tint(lit) if on else (92,110,121,255),max(1,round(k)),cv2.LINE_AA)
        for j in range(1,10):
            cv2.line(panel,xy(10+33*j,34),xy(10+33*j,105),tint(.14 if on else .065))
        for v in [48,69,90]:
            cv2.line(panel,xy(10,v),xy(341,v),tint(.31 if v==69 else .14) if on else (30,43,53,255))
        if not on:
            cv2.line(panel,xy(10,69),xy(341,69),tint(.32),max(1,round(k)),cv2.LINE_AA)
            continue
        # Soft limiting keeps loud peaks distinct, without touching recorded audio.
        xx=np.linspace(10*k,341*k,size)
        yy=k*(69-35*np.tanh(a*gain*1.7))
        pts=np.rint(np.column_stack((xx,yy))).astype(np.int32)
        for thickness,brightness in [(10,.19),(6,.40),(2.6,lit)]:
            cv2.polylines(panel,[pts],False,tint(brightness),max(1,round(k*thickness)),cv2.LINE_AA)
        core=tuple(round((.54*v+117)*lit) for v in color)+(255,)
        cv2.polylines(panel,[pts],False,core,1,cv2.LINE_AA)
