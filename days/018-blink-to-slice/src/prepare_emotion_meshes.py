"""Export the selected same-atlas anatomical parcels in Day17 coordinates."""
import json
from pathlib import Path

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
assets = root / "assets"
atlas = root.parent / "017-seeing-brain/assets/raw/Startup.blend"
bpy.ops.wm.open_mainfile(filepath=str(atlas), use_scripts=False)
manifest = json.loads((assets / "manifest.json").read_text())
origin = np.array(manifest["transform"]["origin"])
scale = manifest["transform"]["scale"]
regions = json.loads((root / "config/emotion_activation.json").read_text())["regions"]
output = assets / "emotion_regions"
output.mkdir(exist_ok=True)

for key, region in regions.items():
    obj = bpy.data.objects[region["object"]]
    mesh = obj.data
    coords = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", coords)
    transform = np.array(obj.matrix_world)
    xyz = coords.reshape(-1, 3) @ transform[:3, :3].T + transform[:3, 3]
    xyz = ((xyz - origin) * scale)[:, [0, 2, 1]]
    xyz[:, 2] *= -1
    mesh.calc_loop_triangles()
    indices = np.empty(len(mesh.loop_triangles) * 3, np.int32)
    mesh.loop_triangles.foreach_get("vertices", indices)
    with (output / f"{key}.obj").open("w") as file:
        np.savetxt(file, xyz, "v %.7f %.7f %.7f")
        np.savetxt(file, indices.reshape(-1, 3) + 1, "f %d %d %d")
    print(key, len(xyz), len(indices) // 3)
