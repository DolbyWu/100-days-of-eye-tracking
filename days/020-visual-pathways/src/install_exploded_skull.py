"""Install into the Day17 TouchDesigner project from its Textport."""
import json
from pathlib import Path

root = op('/project1/seeing_brain')
folder = Path(project.folder)
assert folder.name == '017-neural-silk', folder
assets = folder/'assets/exploded_skull'
parts = json.loads((assets/'parts.json').read_text())
source = root.op('hand_input').par.callbacks.eval()
initial_pose = root.op('hand_input').fetch('pose',(1.,0.))
prefix = source.text.split('"""Two-palm latch',1)[0]
prefix = prefix.split('values=[1.,0.]',1)[0]
gesture = (folder/'src/explode_gesture.py').read_text()
placement = (folder/'src/placement_controls.py').read_text()
interaction = (folder/'src/hand_interaction.py').read_text()
updated = '\n\n'.join((prefix,gesture,placement,f'INITIAL_POSE = {tuple(initial_pose)!r}',interaction))
compile(updated, source.path, 'exec')
source.text = updated

piece_paths = []
for key, part in parts.items():
    name = 'explode_'+key
    geo = root.op(name)
    if geo is None:
        geo = root.create(geometryCOMP,name)
        for node in geo.children:
            node.destroy()
        mesh = geo.create(fileinSOP,'surface')
        mesh.display = mesh.render = True
    geo.op('surface').par.file.expr = f"project.folder+'/assets/exploded_skull/{key}.obj'"
    geo.par.material = root.op('mat_skull').path
    geo.par.parentxformsrc = 'specify'
    geo.par.parentobject = root.op('anatomy_transform').path
    for axis,distance in zip('xyz',part['offset']):
        getattr(geo.par,'t'+axis).expr = f"{distance*.78} * op('hand_transform')['b'].eval()"
    piece_paths.append(geo.path)

pieces = ' '.join(piece_paths)
amount = "op('hand_transform')['b'].eval()"
for name, original in [('render_skull','skull'),('render_face','face_dense')]:
    root.op(name).par.geometry.expr = f"{pieces!r} if {amount} > .003 else op({original!r}).path"
root.op('scan').par.vec0valuey.expr = f"parent().par.Brain.eval() * (1.+.58*{amount})"
scan = root.op('scan')
scan.par.pixeldat.eval().text = (folder/'src/scan_composite.glsl').read_text()
scan.par.vec1valuey.expr = amount
root.op('render_skull').par.bgcolora = 0
root.op('out_scan').cook(force=True)
assert not root.errors(recurse=True),root.errors(recurse=True)
project.save(str(folder/'Day17-Neural-Silk.toe'))
