# Each hand drives an independent source. Ear gating happens after the stereo sum.
hrirs={}
delay_lines=[None,None]
last_filters=[None,None]
def bank_for(rate):
    if rate not in hrirs:
        from pathlib import Path
        raw=np.load(Path(project.folder)/'music/kemar_stereo.npy')
        if rate!=44100:
            pos=np.arange(0,128,44100/rate)
            raw=np.array([np.interp(pos,np.arange(128),x) for x in raw.reshape(-1,128)],np.float32).reshape(14,37,2,-1)
        hrirs[rate]=raw
    return hrirs[rate]

def hrtf(bank,az,el):
    x=min(35.999999,abs(az)/5.)
    y=min(12.999999,max(0.,(el+40.)/10.))
    ix,iy=int(x),int(y)
    a,b=x-ix,y-iy
    top=(1-a)*bank[iy,ix]+a*bank[iy,ix+1]
    bottom=(1-a)*bank[iy+1,ix]+a*bank[iy+1,ix+1]
    filt=(1-b)*top+b*bottom
    if az<0:filt=filt[::-1]
    return filt/max(.001,float(np.linalg.norm(filt)))

def relative_angles(point,attitude,depth):
    from math import radians,degrees,atan2,hypot,sin,cos
    x,y=point
    pitch,yaw,roll=map(radians,attitude)
    z=depth
    x,z=x*cos(yaw)+z*sin(yaw),z*cos(yaw)-x*sin(yaw)
    y,z=y*cos(pitch)-z*sin(pitch),z*cos(pitch)+y*sin(pitch)
    x,y=x*cos(roll)+y*sin(roll),y*cos(roll)-x*sin(roll)
    return degrees(atan2(x,z)),degrees(atan2(y,hypot(x,z)))

def render_pair(data,rate,gains,angles,enabled):
    grid=bank_for(rate)
    taps=grid.shape[-1]
    n=data.shape[1]
    mixed=np.zeros_like(data)
    ramp=np.linspace(0.,1.,n,dtype=np.float32)
    for i in range(2):
        if delay_lines[i] is None or delay_lines[i].size!=taps-1 or not enabled[i]:
            delay_lines[i]=np.zeros(taps-1,np.float32)
            last_filters[i]=np.zeros((2,taps),np.float32)
        if not enabled[i]:continue
        buf=np.concatenate((delay_lines[i],data[i]))
        delay_lines[i]=buf[1-taps:].copy()
        old=last_filters[i]
        target=hrtf(grid,*angles[i])*(.84*gains[i])
        new=target+(old-target)*np.exp(-n/(rate*.022)) if gains[i] else target
        for ear in range(2):
            if not enabled[ear]:
                new[ear]=0
                continue
            mixed[ear]+=np.convolve(buf,old[ear],'valid')*(1-ramp)+np.convolve(buf,new[ear],'valid')*ramp
        last_filters[i]=new
    data[:]=.42*np.tanh(mixed/.42)
