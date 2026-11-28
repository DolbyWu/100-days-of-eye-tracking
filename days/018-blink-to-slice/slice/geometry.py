"""Mesh-plane intersection in the inherited anatomical coordinate space.
Only closed, degree-two contours of globally watertight meshes may be filled.
Open/nonmanifold source geometry remains exact intersection segments.
"""
from pathlib import Path
import hashlib
import json
import numpy as np

ORIENTATIONS = {'coronal': (2, 0, 1), 'axial': (1, 0, 2), 'sagittal': (0, 2, 1)}


def load_obj(path):
    vertices, faces = [], []
    for line in Path(path).read_text().splitlines():
        fields = line.split()
        if not fields: continue
        if fields[0] == 'v': vertices.append(list(map(float, fields[1:4])))
        elif fields[0] == 'f':
            ids = [int(s.split('/')[0]) for s in fields[1:]]
            ids = [i - 1 if i > 0 else len(vertices) + i for i in ids]
            faces.extend((ids[0], ids[i], ids[i+1]) for i in range(1, len(ids)-1))
    v, f = np.asarray(vertices, dtype=np.float64), np.asarray(faces, dtype=np.int32)
    if v.size == 0 or f.size == 0: raise ValueError(f'Empty mesh: {path}')
    if not np.isfinite(v).all() or f.min() < 0 or f.max() >= len(v): raise ValueError(f'Invalid mesh: {path}')
    # OBJ exports can duplicate vertices along source object boundaries.
    _, weld = np.unique(np.round(v, 6), axis=0, return_inverse=True)
    wf = weld[f]
    edges = np.sort(np.concatenate((wf[:,[0,1]],wf[:,[1,2]],wf[:,[2,0]])), axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    watertight = bool(np.all(counts == 2) and np.all(edges[:,0] != edges[:,1]))
    return v[f], {'watertight':watertight, 'triangles':len(f),
                 'sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest()}


def intersect(triangles, axis, depth, eps=1e-9):
    d = triangles[:,:,axis] - depth
    # Half-open edge rule avoids duplicate segments at vertices; coplanar faces omitted.
    chosen = (np.min(d,axis=1) <= 0) & (np.max(d,axis=1) > 0)
    t, d = triangles[chosen], d[chosen]
    if len(t) == 0: return np.empty((0,2,3),np.float32)
    hits = np.zeros((len(t),3,3),np.float64)
    crossing = np.zeros((len(t),3),bool)
    for k,(a,b) in enumerate(((0,1),(1,2),(2,0))):
        cross = (d[:,a] > 0) != (d[:,b] > 0)
        crossing[:,k] = cross
        denom = np.where(cross,d[:,a]-d[:,b],1.)
        hits[:,k] = t[:,a] + (d[:,a]/denom)[:,None]*(t[:,b]-t[:,a])
    good = crossing.sum(axis=1)==2
    segments=hits[good][crossing[good]].reshape(-1,2,3)
    segments=segments[np.linalg.norm(segments[:,1]-segments[:,0],axis=1)>eps]
    if not len(segments): return np.empty((0,2,3),np.float32)
    quant=np.round(segments/1e-6).astype(np.int64)
    swap=np.array([tuple(x[0])>tuple(x[1]) for x in quant])
    segments[swap]=segments[swap,::-1]
    _,unique=np.unique(np.round(segments.reshape(-1,6),6),axis=0,return_index=True)
    return segments[unique].astype(np.float32)


def closed_loops(segments):
    if not len(segments): return []
    points, inv=np.unique(np.round(segments.reshape(-1,3),5),axis=0,return_inverse=True)
    edges=inv.reshape(-1,2)
    graph={}
    for a,b in edges:
        if a==b: continue
        graph.setdefault(int(a),set()).add(int(b));graph.setdefault(int(b),set()).add(int(a))
    if any(len(n)!=2 for n in graph.values()): return []
    unseen=set(graph); loops=[]
    while unseen:
        first=next(iter(unseen)); prev=None; curr=first; chain=[]
        while curr in unseen:
            unseen.remove(curr);chain.append(curr)
            nxt=next(n for n in graph[curr] if n!=prev)
            prev,curr=curr,nxt
        if curr!=first or len(chain)<3: return []
        loops.append(points[chain].astype(np.float32))
    return loops


def build_cache(folder, steps=49):
    folder=Path(folder); meshes={}; meta={}
    files=[p for p in (folder/'assets/meshes').glob('*.obj') if p.stem.startswith(('brain_','FEF_','IPS_','LGN_','MT_MST_','SC_','V1_')) or p.stem in ('brainstem','cerebellum','chiasm')]
    files+=list((folder/'assets/emotion_regions').glob('*.obj'))
    for path in sorted(files):
        key=('emotion_' if path.parent.name=='emotion_regions' else '')+path.stem
        meshes[key],meta[key]=load_obj(path)
        meta[key]['file']=str(path.relative_to(folder))
    brains=np.concatenate([meshes[k].reshape(-1,3) for k in ('brain_L','brain_R','brainstem','cerebellum')])
    low,high=brains.min(axis=0),brains.max(axis=0)
    info={'version':1,'steps':steps,'regions':meta,'bounds':[low.tolist(),high.tolist()],
          'space':'Z-Anatomy normalized head coordinates; x=left, y=superior, z=anterior; not MNI or MRI',
          'source_manifest_sha256':hashlib.sha256((folder/'assets/manifest.json').read_bytes()).hexdigest()}
    arrays={}
    for orient,(axis,u,v) in ORIENTATIONS.items():
        for index,depth in enumerate(np.linspace(low[axis]+1e-4,high[axis]-1e-4,steps)):
            for key,tri in meshes.items():
                segments=intersect(tri,axis,depth)
                prefix=f'{orient}/{index}/{key}'
                arrays[prefix]=segments
                if meta[key]['watertight']:
                    for i,loop in enumerate(closed_loops(segments)):
                        arrays[prefix+f'/loop{i}']=loop
    dest=folder/'assets/slice_cache';dest.mkdir(exist_ok=True)
    np.savez_compressed(dest/'contours.npz',**arrays)
    (dest/'manifest.json').write_text(json.dumps(info,indent=2))
    return info

if __name__=='__main__':
    import time
    start=time.perf_counter(); info=build_cache(Path(__file__).resolve().parents[1])
    print('Prepared',len(info['regions']),'structures in',round(time.perf_counter()-start,2),'seconds')
    print('Watertight:',[k for k,v in info['regions'].items() if v['watertight']])
