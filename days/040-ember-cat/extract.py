import bpy,numpy as np
s=bpy.data.scenes['The Cat']
print(s.frame_start,s.frame_end,s.render.fps)
for o in s.objects:
 if o.type!='MESH' or len(o.data.vertices)<10000:continue
 d=o.data;n=len(d.vertices);print(o.name,n,o.matrix_world)
 r={}
 for a in d.attributes:
  if a.name.startswith(('f_rest','.')):continue
  print(a.name,a.data_type)
  if a.data_type not in ('FLOAT','FLOAT_VECTOR'):continue
  z=np.empty(n*(3 if a.data_type=='FLOAT_VECTOR' else 1),'f')
  a.data.foreach_get('vector' if z.size>n else 'value',z)
  r[a.name]=z.reshape(n,-1)
 np.savez('/tmp/cattr.npz',**r)
