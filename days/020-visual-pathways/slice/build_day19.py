"""Build Day19 from the published Day18 MRI Activation project on macOS."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
mapping = json.loads((root/'assets/mri/atlas.json').read_text())['mapping']
tools = Path('/Applications/TouchDesigner 2025.33230.app/Contents/MacOS')
source = Path(sys.argv[1]).resolve()
output = root/'Day19-Atlas-Alignment.toe'
with tempfile.TemporaryDirectory() as directory:
    folder = Path(directory)
    project = folder/output.name
    shutil.copy2(source,project)
    subprocess.run([tools/'toeexpand',project.name],cwd=folder)
    scene = folder/(project.name+'.dir')/'project1/seeing_brain'
    def edit_dat(name, edit):
        path=scene/(name+'.text')
        raw=path.read_bytes()
        assert int.from_bytes(raw[23:27],'big')==len(raw)-27
        code=edit(raw[27:].decode())
        compile(code,str(path),'exec')
        body=code.encode()
        path.write_bytes(raw[:23]+len(body).to_bytes(4,'big')+body)

    def feature_runtime(code):
        a=code.index('import cv2',code.index('class CaptureGate'))
        b=code.index('slice_materials =',a)
        return code[:a]+(root/'slice/runtime.py').read_text()+'\n'+code[b:]

    edit_dat('features_source',feature_runtime)
    edit_dat('slice_overlay_callbacks',lambda _: (root/'slice/overlay.py').read_text())
    def hand_runtime(code):
        original = '    previous_sample = stamp\n    lines = []'
        assert original in code
        replacement = """    previous_sample = stamp
    if explode.controls_paused or explode.active:
        emotion_flip.reset()
    elif fresh and emotion_flip.update(np.asarray(hands.get('right')),stamp):
        turn_emotion_page(scriptOp.parent())
    lines = []"""
        return code.replace(original,replacement,1)+'\n'+(root/'src/emotion_swipe.py').read_text()
    edit_dat('hand_callbacks',hand_runtime)

    def reset_callback(code):
        marker = "    elif par.name=='Sliceclear':"
        assert marker in code
        code = code.replace(marker, """    elif par.name=='Slicereset':
        reset_slice_session(root, features, mod)
"""+marker,1)
        return code+'\n'+(root/'slice/reset_controls.py').read_text()
    edit_dat('slice_controls',reset_callback)
    params = scene.parent/'seeing_brain.cparm'
    lines = params.read_text().splitlines()
    position = next(i for i,line in enumerate(lines) if ' Sliceexport ' in line)
    lines.insert(position+1,'772804869 Slicereset "Reset Session" 1 1 0 0 1 1 1 2 0 "" "" "Slice Mode" 69')
    params.write_text('\n'.join(lines)+'\n')
    callbacks = scene/'slice_controls.parm'
    callbacks.write_text(callbacks.read_text().replace('Slicecapture Sliceclear Sliceexport',
                                                        'Slicecapture Sliceclear Sliceexport Slicereset'))
    for key in [*mapping,'brain_L','brain_R']:
        name=key.replace('emotion_','emotion_region_',1) if key.startswith('emotion_') else key
        p=scene/name/'surface.parm'
        s=p.read_text()
        s,count=re.subn(r"project.folder\+'/assets/(meshes|emotion_regions)/[^']+\.obj'",
                        f"project.folder+'/assets/atlas_meshes/{key}.obj'",s)
        assert count==1,(key,s)
        p.write_text(s)
    p=scene/'render_activity.parm'
    p.write_text(re.sub(r' /project1/seeing_brain/(?:LGN|SC)_[LR]', '', p.read_text()))
    project.unlink()
    subprocess.run([tools/'toecollapse',project.name],cwd=folder,check=True)
    shutil.copy2(project,output)
