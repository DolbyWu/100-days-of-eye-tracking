"""Apply the Day17 brain color and remove rotation trails from the output."""
from pathlib import Path

root = op('/project1/seeing_brain')
folder = Path(project.folder)
assert folder.name == '017-neural-silk', folder
scan = root.op('scan')
scan.par.pixeldat.eval().text = (folder/'src/scan_composite.glsl').read_text()
scan.par.vec1valuey.expr = "op('hand_transform')['b'].eval()"
root.op('with_history').inputConnectors[0].connect(root.op('with_clear_eyes'))
for name in ('silk_particles','silk_lines','render_gauze'):
    root.op(name).par.render = False
root.op('hand_overlay').par.callbacks.eval().text = (folder/'src/skull_trail_overlay.py').read_text()
root.op('out_scan').cook(force=True)
assert not root.errors(recurse=True), root.errors(recurse=True)
project.save(str(folder/'Day17-Neural-Silk.toe'))
