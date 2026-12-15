"""Stereo cue synthesis and time-aligned model envelopes."""
import numpy as np
from time import monotonic
origin=None
prevpan=.5
handgain=np.ones(2)
song=None
def musicblock(start,count,rate,mode,volume,period):
    global song
    if song is None:
        from pathlib import Path
        song=np.memmap(Path(project.folder)/'music/EDM.pcm',dtype='<i2',mode='r').reshape(-1,2)
    seconds=(start+np.arange(count))/rate
    z=(seconds+135)*44100
    i=z.astype(np.int64)%len(song)
    f=(z-np.floor(z))[:,None]
    a=((1-f)*song[i]+f*song[(i+1)%len(song)]).T*(volume*2.8/32768)
    if mode=='both':return np.ascontiguousarray(a,dtype=np.float32)
    mono=a.mean(axis=0)
    if mode=='alternate':pan=.5-.5*np.tanh(22*np.sin(np.pi*seconds/period))
    elif mode=='sweep':pan=.5-.5*np.cos(np.pi*seconds/period)
    else:pan=float(mode=='right')
    return np.array([mono*np.sqrt(1-pan),mono*np.sqrt(pan)],dtype=np.float32)
from collections import deque
history=deque()
samples=np.zeros((2,4096),np.float32)
pos=0
phase=0.
def block(count,rate,mode,hz,level,period):
    global pos,phase
    seconds=(pos+np.arange(count))/rate
    pos+=count
    u=seconds%period
    env=np.clip(np.minimum(u,.55-u)/.035,0,1)
    wave=np.sin(phase+np.arange(count)*(2*np.pi*hz/rate))*env*(.08*level)
    phase=(phase+count*2*np.pi*hz/rate)%(2*np.pi)
    if mode=='alternate':pan=np.floor(seconds/period)%2
    elif mode=='sweep':pan=.5-.5*np.cos(np.pi*seconds/period)
    else:pan=np.full(count,{'left':0.,'right':1.,'both':.5}[mode])
    return np.array([np.sqrt(1-pan)*wave,np.sqrt(pan)*wave],dtype=np.float32)
def onCook(n):
    global pos,phase,prevpan,origin
    c=n.inputs[0];p=n.parent().par
    count=c.numSamples
    if count<1:n.clear();return
    enabled=n.parent().fetch('connected',(False,False))
    if p.Playtones.eval() and any(enabled):
        mode=p.Soundmode.eval()
        if hasattr(p,'Music') and p.Music.eval():
            data=musicblock(pos,count,c.rate,mode,p.Volume.eval(),p.Interval.eval())
            pos+=count
        else:data=block(count,c.rate,'left' if mode=='gaze' else mode,p.Pitchhz.eval(),p.Volume.eval(),p.Interval.eval())
        if mode=='gaze':
            x,y,valid,t=n.parent().fetch('eargaze',(.5,.5,0,0))
            target=x if valid and monotonic()-t<.2 else .5
            pan=np.linspace(prevpan,target,count)
            prevpan=target
            data[1]=data[0]*np.sqrt(pan)
            data[0]*=np.sqrt(1-pan)
    else:
        data=np.zeros((2,count),np.float32)
        if not p.Playtones.eval() and not n.parent().fetch("paused",False):pos=0;phase=0
        history.clear()
    pair,stamp=n.parent().fetch('hand_pair',(((0.,0.),(0.,0.)),0.))
    if not p.Playtones.eval() or monotonic()-stamp>.26:pair=((0.,0.),(0.,0.))
    pair=tuple(pair[i] if enabled[i] else (0.,0.) for i in range(2))
    points,ts=n.parent().fetch('sources',((None,None),0.))
    pose,sensor,t=n.parent().fetch('headpose',((0.,0.,0.),0,0.))
    attitude=(0.,0.,0.)
    if sensor and p.Headtrack.eval() and p.Playtones.eval() and monotonic()-t<.25:
        if origin is None or origin[0]!=sensor:origin=(sensor,pose)
        attitude=tuple(a-b for a,b in zip(pose,origin[1]))
    else:origin=None
    angles=tuple(relative_angles(pt if pt and monotonic()-ts<.26 else (2*i-1,0),attitude,p.Sourcedepth.eval()) for i,pt in enumerate(points))
    n.store('direction',angles)
    # Drive graphics with each hand's source before either ear receives crossfeed.
    gains=[v[0] for v in pair]
    visual=data*np.asarray(gains,np.float32)[:,None]
    render_pair(data,c.rate,gains,angles,enabled)
    for i,connected in enumerate(enabled):
        if not connected:
            data[i].fill(0)
        if not gains[i]:samples[i].fill(0)
    if not all(gains) and history:
        history_copy=[(t,l if gains[0] else 0.,r if gains[1] else 0.) for t,l,r in history]
        history.clear()
        history.extend(history_copy)
    if not p.Playtones.eval():samples.fill(0)
    elif count>=4096:samples[:]=visual[:,-4096:]
    else:
        samples[:,:-count]=samples[:,count:]
        samples[:,-count:]=visual
    # The scope reads this module buffer directly. Never pickle arrays in OP storage.
    n.copyNumpyArray(data,baseName='ear')
    n.rate=c.rate;n.start=c.start
    now=pos/c.rate
    power=np.sqrt(np.mean(data*data,axis=1))
    n.store("blockstats",(monotonic(),now,float(power[0]),float(power[1])))
    power=np.sqrt(np.mean(visual*visual,axis=1))
    history.append((now,float(power[0]),float(power[1])))
    while history and now-history[0][0]>2:history.popleft()
    levels=[]
    for k in range(7):
        t=now-.09*k-p.Visualdelay.eval()/1000
        vals=[max((v[ch] for v in history if t-.12<=v[0]<=t),default=0.) for ch in (1,2)]
        levels.extend(min(1.,v*10) for v in vals)
    n.store('levels',tuple(levels))
