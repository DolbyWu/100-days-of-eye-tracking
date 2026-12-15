# MIT Media Lab, Gardner & Martin, KEMAR compact impulse responses.
filters={}
tails=[None,None]
previous=[None,None]
def spatial(data,rate,state):
    if rate not in filters:
        from pathlib import Path
        raw=np.load(Path(project.folder)/'music/elevation.npy')
        grid=np.arange(0,128,44100./rate)
        ir=np.stack([np.interp(grid,np.arange(128),a) for a in raw])
        filters[rate]=np.float32(ir/np.linalg.norm(ir,axis=1,keepdims=True))
    ir=filters[rate]
    n=data.shape[1]
    for i,(amp,angle) in enumerate(state):
        a=(angle+40.)/10;idx=min(10,int(a));f=a-idx
        kernel=ir[idx]*(1-f)+ir[idx+1]*f
        kernel*=amp/max(.001,np.linalg.norm(kernel))
        if tails[i] is None or len(tails[i])!=len(kernel)-1:
            tails[i]=np.zeros(len(kernel)-1,np.float32)
            previous[i]=np.zeros_like(kernel)
        buf=np.concatenate((tails[i],data[i]))
        tails[i]=buf[1-len(kernel):].copy()
        old=previous[i]
        end=kernel+(old-kernel)*np.exp(-n/(rate*.045)) if amp else kernel
        u=np.linspace(0,1,n,dtype=np.float32)
        data[i]=np.convolve(buf,old,'valid')*(1-u)+np.convolve(buf,end,'valid')*u
        previous[i]=end
    np.clip(data,-.6,.6,out=data)
