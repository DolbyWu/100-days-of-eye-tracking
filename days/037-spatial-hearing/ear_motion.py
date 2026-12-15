from pathlib import Path
import json,time,math
path=Path.home()/'Library/Caches/day36-motion.json'
last=0
zero=None
prev=None
growth=[0.,0.]
pose=[0.,0.,0.]
known=[-1,-1]
held=[(0.,0.,0.),(0.,0.,0.)]
wrist=[None,None]
def tick(r):
    global last,zero,prev
    now=time.monotonic()
    dt=min(.08,now-last);last=now
    try:
        packet=json.loads(path.read_text())
        if abs(time.time()-packet['time'])>.7:packet={}
    except Exception:packet={}
    mode=r.par.Earpreview.eval()
    flags=packet.get('wear',[-1,-1])
    angle=packet.get('angles')
    sensor=packet.get('sensor',0)
    if mode!='auto':
        flags=[int(mode in ('left','both')),int(mode in ('right','both'))]
    if prev!=sensor and sensor:zero=None
    prev=sensor
    if angle is not None and zero is None:zero=angle
    tau=r.par.Imusmooth.eval()/1000.
    alpha=1. if tau<=0 else 1-math.exp(-dt/tau)
    reverse=r.par.Flipimu.eval()
    for j in range(3):
        v=((angle[j]-zero[j]+180)%360-180) if angle else 0.
        if reverse and j!=0:v=-v
        pose[j]=v if alpha==1. else pose[j]+((v-pose[j]+180)%360-180)*alpha
    live_pose=angle and mode=='auto' and sensor in (1,2) and flags[sensor-1]==1
    r.store('headpose',(tuple(pose),sensor if live_pose else 0,now))
    r.store('wear',tuple(flags))
    r.store('imusource',sensor if angle else 0)
    for i in range(2):
        if flags[i]!=-1:known[i]=flags[i]
        active=known[i]==1
        detached=known[i]==0
        live=angle is not None and sensor==i+1
        readings,stamp=r.fetch('wrist_roll',((None,None),0))
        value=readings[i]
        fallback=detached and not live and r.par.Wristfallback.eval() and value is not None and now-stamp<.25
        if fallback:
            if wrist[i] is not None:
                delta=(value-wrist[i]+180)%360-180
                x,y,z=held[i]
                held[i]=(x,y,z+(delta if r.par.Mirrorcam.eval() else -delta))
            wrist[i]=value
        else:wrist[i]=None
        if live or (active and angle is not None and flags[i]==1):
            held[i]=tuple(pose)
        growth[i]=max(0.,min(1.,growth[i]+dt*(1.6 if active else -3.5)))
        g=growth[i]**2*(3-2*growth[i])
        free=(1.-g) if detached else 0.
        r.store('pinna'+str(i),(g,*held[i],free))
        r.store('detached'+str(i),('IMU' if live else 'HAND' if fallback else 'HOLD') if detached else '')
        key='earpos'+str(i)
        home=(.5+(2*i-1)*1.39/4.5,.5-.07*16/40.5)
        pos=r.fetch(key,home)
        tips,ts=r.fetch('grips',((None,None),0.))
        palms,ps=r.fetch('palm_points',((None,None),0.))
        point=tips[i] if now-ts<.23 else None
        origin='GRIP'
        if point is None:
            point=palms[i] if now-ps<.23 else None
            origin='PALM'
        if not detached:pos=home
        elif point is not None:
            u,v=point
            if r.par.Mirrorcam.eval():u=1-u
            target=(max(.075,min(.925,u)),max(.18,min(.82,1-v)))
            pos=tuple(x+(y-x)*(1-math.exp(-dt*36)) for x,y in zip(pos,target))
        r.store(key,pos)
        r.store('posmode'+str(i),origin if point is not None else 'HOLD')
    r.store('connected',tuple(bool(flags[j]==1 and growth[j]>=1.) for j in range(2)))
