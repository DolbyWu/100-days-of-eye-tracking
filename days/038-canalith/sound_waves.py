"""Screen-space particles advected along a palm-to-pinna wave."""
import cv2
import numpy as np
from time import monotonic
rng=np.random.default_rng(36)
seed=rng.random((5,400))
last=0.
hands=[None,None]
power=[0.,0.]

dust=rng.random((6,810))
def vortex(mask,center,k,side,t,e,bass):
    # Persistent spiral arms with an inclined, slowly precessing orbital plane.
    a,b,c,j,f,q=dust
    span=k*(31+16*e+14*bass)
    radius=np.sqrt(a)*(.75+.28*j)
    phi=2.094*np.floor(3*b)+radius*5.8+side*(1.8*t+.28*np.sin(t*2.2))+.4*(c-.5)+1.45*(q>.78)*(j-.5)
    tilt=.64+.19*np.sin(t*1.4)
    x=radius*np.cos(phi)
    y=radius*np.sin(phi)*tilt+.14*(j-.5)+.13*np.sin(3*phi+t)*radius
    z=radius*np.sin(phi)
    ang=.68*side+.42*np.sin(t*.86)
    xx=x*np.cos(ang)-y*np.sin(ang)
    yy=y*np.cos(ang)+x*np.sin(ang)
    coords=np.rint(center+np.column_stack((xx,yy))*span).astype(np.int32)
    bright=np.clip((.42+.55*f+.24*z)*(.75+.25*np.sin(4*t+12*q))*(.64+.56*e),.13,1.)
    for (u,v),s,l in zip(coords,f,bright):
        cv2.circle(mask,(int(u),int(v)),max(1,round(k*(1.1+1.3*(s>.94)))),int(l*255),-1,cv2.LINE_AA)
    for k0 in range(4):
        theta=t*1.8*side+k0*1.57
        radial=span*(.55+.36*np.sin(k0+t*1.2))
        u,v=np.rint(center+radial*np.array([np.cos(theta),np.sin(theta)*.75])).astype(int)
        m=round(k*(3+3*bass))
        cv2.line(mask,(u-m,v),(u+m,v),180,1,cv2.LINE_AA)
        cv2.line(mask,(u,v-m),(u,v+m),215,1,cv2.LINE_AA)
        cv2.circle(mask,(u,v),max(1,round(1.5*k)),255,-1,cv2.LINE_AA)

def draw(img,r):
    global last
    now=monotonic()
    dt=min(.1,now-last);last=now
    if not r.par.Soundwaves.eval() or not r.par.Playtones.eval():return
    pts,stamp=r.fetch('fingertips',((None,None),0.))
    if now-stamp>.26:return
    h,w=img.shape[:2];k=w/1280
    audio=r.op('stereo_source').module.samples
    zoom=r.par.Zoom.eval()
    scale=r.op('anatomy_transform').par.scale.eval()
    for i,col in enumerate([(255,141,31),(33,187,255)]):
        if pts[i] is None:
            hands[i]=None;power[i]=0.;continue
        u,v=pts[i]
        dest=np.array([(1-u if r.par.Mirrorcam.eval() else u)*w,(1-v)*h])
        if hands[i] is None:hands[i]=dest
        hands[i]+=(dest-hands[i])*(1-np.exp(-dt*65))
        start=hands[i]
        side=(2*i-1)
        detached=r.fetch('pinna'+str(i),(0,0,0,0,0))[4]
        attached=np.array([.5+side*(1 if r.par.Mirrorhead.eval() else -1)*.66*scale*zoom/4.5,.5+.219*scale*zoom*w/(4.5*h)])
        free=np.array(r.fetch('earpos'+str(i),(.5+side*1.39/4.5,.5-.07*w/(4.5*h))))
        end=(attached*(1-detached)+free*detached)*[w,h]
        d=end-start;length=float(np.linalg.norm(d))
        length=max(1.,length)
        normal=np.array([-d[1],d[0]])/length
        a=audio[i,-1024:]
        rms=float(np.sqrt(np.mean(a*a)))
        if rms<.0001:power[i]=0.;continue
        val=min(1.,(rms*50)**.55)
        power[i]+=(val-power[i])*(1-np.exp(-dt*(40 if val>power[i] else 13)))
        e=power[i]
        t=now*r.par.Wavespeed.eval()
        count=min(400,max(90,int(length/k*.85)))
        s,b,c,j,f=seed[:,:count]
        pos=(s+t*(.83+.26*f)*235*k/max(120*k,length))%1
        phase=pos*length/(85*k)-t*2.6
        taper=np.sin(np.pi*pos)**.65
        amp=min(length*.19,k*(10+32*e))
        band=np.where(b<.55,0.,np.where(b<.84,1.,2.))
        offset=np.sin(phase*6.283+band*1.05)*(1.-.22*band)+.15*np.sin(phase*3.14+t)+(.12+1.25*(b>.84))*(j-.5)
        xy=start+pos[:,None]*d+(amp*taper*offset)[:,None]*normal
        margin=int(80*k)+3
        left,top=np.maximum(0,np.floor(np.minimum(start,end)).astype(int)-margin)
        right,bottom=np.minimum([w,h],np.ceil(np.maximum(start,end)).astype(int)+margin)
        if right<=left or bottom<=top:continue
        mask=np.zeros((bottom-top,right-left),np.uint8)
        line=np.linspace(0,1,120)
        curve=line*length/(85*k)-t*2.6
        sw=(np.sin(curve*6.283)+.15*np.sin(curve*3.14+t))*amp*np.sin(np.pi*line)**.65
        spine=start+line[:,None]*d+sw[:,None]*normal
        cv2.polylines(mask,[np.rint(spine-[left,top]).astype(np.int32)],False,round(60+65*e),max(1,round(k)),cv2.LINE_AA)
        coords=np.rint(xy-[left,top]).astype(np.int32)
        strength=(np.clip((.38+.62*c)*(.45+.55*e)*(.85+.15*np.cos(phase*6.283)),0,1)*255).astype(int)
        for (x,y),lum,bright in zip(coords,strength,c):
            cv2.circle(mask,(int(x),int(y)),max(1,round(k*(1+1.25*(bright>.88)))),int(lum),-1,cv2.LINE_AA)
        bass=min(1.,float(np.std(a.reshape(16,-1).mean(axis=1)))*49)
        vortex(mask,start-[left,top],k,side,t,e,bass)
        for pt in (end,):
            center=tuple(np.rint(pt-[left,top]).astype(int))
            cv2.circle(mask,center,round(8*k),175,1,cv2.LINE_AA)
            cv2.circle(mask,center,round(3*k),245,-1,cv2.LINE_AA)
        glow=cv2.GaussianBlur(mask,(0,0),max(.8,3*k))
        light=cv2.addWeighted(mask,1.,glow,1.65,0)
        roi=img[top:bottom,left:right]
        pixels=light>4
        tone=light[pixels].astype(np.float32)/255
        ink=np.empty((len(tone),4),np.uint8)
        ink[:,:3]=np.minimum(255,np.array(col)+np.maximum(0,tone[:,None]-.73)*500)
        ink[:,3]=np.minimum(255,light[pixels].astype(float)*1.45)
        roi[pixels]=ink
