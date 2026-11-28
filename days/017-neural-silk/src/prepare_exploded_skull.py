"""Run in Blender background mode with --python to export the Day17 bone groups."""
import json
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
manifest = json.loads((ASSETS / 'manifest.json').read_text())
source = ROOT.parent / '016-seeing-brain/assets/raw/Startup.blend'
bpy.ops.wm.open_mainfile(filepath=str(source), use_scripts=False)
original = manifest['objects']['skull']
origin = np.array(manifest['transform']['origin'])
scale = manifest['transform']['scale']
dest = ASSETS / 'exploded_skull'
dest.mkdir(exist_ok=True)
groups = {
    'frontal': (['Frontal bone'], (0, .43, .43)),
    'occipital': (['Occipital bone'], (0, -.10, -.74)),
    'base': (['Ethmoid bone','Sphenoid bone'], (0, -.42, -.32)),
    'nose': (['Nasal bone.l','Nasal bone.r','Vomer'], (0, .02, .63)),
    'mandible': (['Mandible']+[n for n in original['objects'] if n.startswith('Lower ')], (0, -.73, .19)),
}
for side, sign in [('l',1),('r',-1)]:
    groups['parietal_'+side] = (['Parietal bone.'+side], (sign*.52,.52,-.12))
    groups['temporal_'+side] = (['Temporal bone.'+side], (sign*.68,-.13,-.27))
    groups['cheek_'+side] = (['Zygomatic bone.'+side,'Lacrimal bone.'+side], (sign*.62,.03,.33))
    groups['maxilla_'+side] = ([n+'.'+side for n in ('Maxilla','Palatine bone','Inferior nasal concha')]
                               +[n for n in original['objects'] if n.startswith('Upper ') and n.endswith('.'+side)],
                               (sign*.38,-.40,.44))
groups = {key: ([n for n in names if n in original["objects"]], direction)
          for key, (names, direction) in groups.items()}

assert sorted(n for names, _ in groups.values() for n in names) == original['objects']
parts = {}
for key,(names, direction) in groups.items():
    vertices, faces = [], []
    offset = 1
    for name in sorted(names):
        obj = bpy.data.objects[name]
        mesh = obj.data
        coords = np.empty(len(mesh.vertices)*3,np.float32)
        mesh.vertices.foreach_get('co',coords)
        transform = np.array(obj.matrix_world)
        xyz = np.einsum('ij,nj->ni',transform[:3,:3],coords.reshape(-1,3))+transform[:3,3]
        xyz = ((xyz-origin)*scale)[:,[0,2,1]]
        xyz[:,2] *= -1
        mesh.calc_loop_triangles()
        indices = np.empty(len(mesh.loop_triangles)*3,np.int32)
        mesh.loop_triangles.foreach_get('vertices',indices)
        faces.append(indices.reshape(-1,3)+offset)
        vertices.append(xyz)
        offset += len(xyz)
    triangles = np.concatenate(faces)
    with (dest/(key+'.obj')).open('w') as file:
        np.savetxt(file,np.concatenate(vertices),'v %.7f %.7f %.7f')
        np.savetxt(file,triangles,'f %d %d %d')
    parts[key] = dict(offset=direction, triangles=len(triangles), objects=names)
assert sum(part['triangles'] for part in parts.values()) == original['triangles']
(dest/'parts.json').write_text(json.dumps(parts,indent=2)+'\n')
print(f"Exported {len(parts)} groups, {original['triangles']} triangles")
