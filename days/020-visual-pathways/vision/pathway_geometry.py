"""Generate schematic fibers with existing Z-Anatomy landmarks as anchors."""
import json
from pathlib import Path
import numpy as np

root=Path(__file__).resolve().parents[1]
assets=root/'assets'
meta=json.loads((assets/'manifest.json').read_text())['objects']
def center(key):
    return np.array(meta[key]['center'])

def curve(anchors):
    p=np.array(anchors)
    t=np.linspace(0,1,24,endpoint=False)[:,None]
    padded=np.concatenate([p[:1],p,p[-1:]])
    parts=[]
    for a,b,c,d in zip(padded,padded[1:],padded[2:],padded[3:]):
        parts.append(.5*((2*b)+(-a+c)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t*t*t))
    return np.vstack([*parts,p[-1:]])

def tube(line,radius,vertices,faces):
    start=len(vertices)
    for i,point in enumerate(line):
        axis=line[min(i+1,len(line)-1)]-line[max(i-1,0)]
        axis/=np.linalg.norm(axis)
        u=np.cross(axis,[0,1,0])
        if np.linalg.norm(u)<1e-4: u=np.cross(axis,[1,0,0])
        u/=np.linalg.norm(u)
        v=np.cross(axis,u)
        for angle in np.arange(8)*np.pi/4:
            vertices.append(point+radius*(np.cos(angle)*u+np.sin(angle)*v))
    for i in range(len(line)-1):
        for j in range(8):
            a=start+i*8+j+1
            b=start+i*8+(j+1)%8+1
            faces.append((a,b,b+8,a+8))

out=assets/'visual_pathway'
out.mkdir(exist_ok=True)
atlas=json.loads((assets/'mri/atlas.json').read_text())
def voxel(p):
    x,y,z=(p-np.array(atlas['model_offset']))/atlas['scale']
    return (np.array([-x,z,y])+atlas['center']).tolist()

markers={'chiasm':voxel(center('chiasm')),
         'centralleft':voxel(center('eye_L')+[0,0,-.075])}
for side,sign in [('L',1),('R',-1)]:
    eye=center('eye_'+side)
    chiasm=center('chiasm')
    lgn=center('LGN_'+side)
    v1_vertices=np.loadtxt(assets/'atlas_meshes'/f'V1_{side}.obj',usecols=(1,2,3),comments='f')
    v1=np.mean(v1_vertices,axis=0)
    vertices,faces=[],[]
    for line in (assets/'meshes'/f'LGN_{side}.obj').read_text().splitlines():
        if line.startswith('v '):
            vertices.append(tuple(map(float,line.split()[1:4])))
        elif line.startswith('f '):
            ids=[int(v.split('/')[0]) for v in line.split()[1:]]
            faces.extend((ids[0],ids[i],ids[i+1],ids[i+1]) for i in range(1,len(ids)-1))
    nerve=curve([eye+[0,0,-.06],eye+[-sign*.05,.06,-.20],chiasm+[sign*.023,0,.02]])
    tube(nerve,.013,vertices,faces)
    tube(curve([chiasm+[sign*.018,0,-.015],lgn+[sign*.006,.01,.075],lgn]),.010,vertices,faces)
    for lift in (-.07,-.035,0,.035,.07):
        line=curve([lgn,lgn+[sign*.12,lift+.015,.045 if lift<0 else -.06],
                    [sign*.32,v1[1]+lift+.04,v1[2]+.17],v1+[sign*.018,lift*.38,0]])
        tube(line,.006,vertices,faces)
        if side=='R' and abs(lift)==.07:
            name,mode=('meyer_R','rightmeyer') if lift<0 else ('parietal_R','rightparietal')
            rv,rf=[],[]
            tube(line[:49],.011,rv,rf)
            with (out/f'{name}.obj').open('w') as f:
                np.savetxt(f,rv,fmt='v %.6f %.6f %.6f')
                np.savetxt(f,rf,fmt='f %d %d %d %d')
            markers[mode]=voxel(line[23])
    with (out/f'fibers_{side}.obj').open('w') as f:
        np.savetxt(f,vertices,fmt='v %.6f %.6f %.6f')
        for face in faces:
            f.write('f '+' '.join(map(str,dict.fromkeys(face)))+'\n')
    markers[('left' if side=='L' else 'right')+'tract']=voxel(center('tract_'+side))
(out/'markers.json').write_text(json.dumps(markers,indent=2))
