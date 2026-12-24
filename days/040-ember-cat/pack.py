import numpy as np
r=np.load('/tmp/cattr.npz')
def vec(k,n=3):return np.hstack([r[k+'_'+str(i)] for i in range(n)])
p=r['position']
mask=(p[:,1]>.017)&(p[:,1]<.74)&(np.linalg.norm(p[:,[0,2]]-[.31,-.58],axis=1)<.59)
idx=np.where(mask)[0]
idx=idx[:len(idx)//256*256]
n=len(idx)
def group(a):return np.asarray(a[idx],dtype='f').reshape(-1,256,a.shape[1])
ranges=[]
def enc(a,bits):
 a=group(a);lo=a.min(1);hi=a.max(1);ranges.extend([lo,hi])
 v=np.rint((a-lo[:,None])/np.maximum((hi-lo)[:,None],1e-10)*np.array([2**i-1 for i in bits])).astype('I').reshape(n,-1)
 z=np.zeros(n,'I')
 for i,b in enumerate(bits):z=(z<<b)|v[:,i]
 return z
k=.51
xyz=enc((p-[.31,.258,-.58])*k+[.044,1.32,-.096],[11,10,11])
sc=enc(vec('scale')+np.log(k),[11,10,11])
col=enc(np.clip(.5+.282095*vec('f_dc'),0,1),[8]*3)*256+np.rint(255/(1+np.exp(-r['opacity'][idx,0]))).astype('I')
vel=enc(vec('motion')*k,[11,10,11])
t=(enc(r['t_scale'],[11])<<21)|(enc(r['ttt'],[10])<<11)
q=vec('rot',4)[idx];q/=np.linalg.norm(q,axis=1)[:,None]
i=np.argmax(abs(q),axis=1)
q*=np.sign(q[np.arange(n),i])[:,None]
v=np.rint((q[np.arange(4)!=i[:,None]].reshape(n,3)/np.sqrt(2)+.5)*1023).astype('I')
u=(i.astype('I')<<30)|(v[:,0]<<20)|(v[:,1]<<10)|v[:,2]
with open('Assets/StreamingAssets/Cat.bin','wb') as f:
 np.array([n],'i').tofile(f);np.hstack(ranges).astype('f').tofile(f)
 np.stack([xyz,u,sc,col,vel,t],1).astype('I').tofile(f)
print(n)
