"""Make a focused Day22 project using the Day20 TouchDesigner nodes as templates."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT.parent/'020-visual-pathways/Day20-MRI-Insert.toe'
APP = Path('/Applications/TouchDesigner 2025.33230.app/Contents/MacOS')
OUT = ROOT/'Day22-MRI-Folio.toe'


def update_dat(filename, script):
    data = filename.read_bytes()
    if len(data)<27 or len(data)-27 != int.from_bytes(data[23:27],'big'):
        raise ValueError(f'Invalid DAT format: {filename}')
    compile(script,str(filename),'exec')
    body = script.encode('utf-8')
    filename.write_bytes(data[:23]+len(body).to_bytes(4,'big')+body)


def controls():
    page = 'MRI Folio'
    rows = [('79','Foliosource','Source','1 1 0 0 1 1 1 2 0 camera ""', '4097 2 camera "Mac Camera" demo "Demo Loop"'),
            ('67','Foliomirror','Mirror Camera','1 1 0 0 1 1 1 2 1 "" ""',''),
            ('65','Folioopacity','Skull Opacity','1 3 0 0 3 1 1 2 0.94 "" ""',''),
            ('65','Foliofit','Head Fit','1 3 0.65 0.5 3 1.45 2 2 1.03 "" ""',''),
            ('65','Foliox','Head Offset X','1 3 -0.6 -1 3 0.6 1 2 0 "" ""',''),
            ('65','Folioy','Head Offset Y','1 3 -0.6 -1 3 0.6 1 2 0 "" ""',''),
            ('65','Foliogap','MRI Layer Spacing','1 3 0 0 3 1 1 2 0.49 "" ""',''),
            ('65','Foliogust','Particle Spread','1 3 0.25 0.25 3 1.6 1.9 2 1.05 "" ""',''),
            ('67','Foliohints','Show Gesture Hints','1 1 0 0 1 1 1 2 1 "" ""',''),
            ('69','Foliodissolve','Dissolve Skull','1 1 0 0 1 1 1 2 0 "" ""',''),
            ('69','Folioreset','Reset Skull','1 1 0 0 1 1 1 2 0 "" ""','')]
    spec = ['?',f'pages 1 "{page}"']
    for slot,(kind,name,label,values,extras) in enumerate(rows):
        title = f'7728048{kind} {name} "{label}" {values} "{page}"'
        spec.append(' '.join(word for word in (title,extras,str(slot)) if word))
    return '\n'.join([*spec,'?',''])


def configure(expanded,toc,demo=False,probe=None):
    scene = expanded/'project1/seeing_brain'
    cparm = scene.parent/'seeing_brain.cparm'
    cparm.write_text(controls())
    outer = scene.parent/'seeing_brain.parm'
    setting = 'Foliosource 67108928 demo' if demo else 'Foliosource 67108928 camera'
    outer.write_text('?\nopviewer 0 /project1/seeing_brain/out_scan\n'+setting+'\n?\n')
    scene_node = scene.parent/'seeing_brain.n'
    scene_node.write_text(re.sub(r'^dict .*\n','',scene_node.read_text(),flags=re.M))

    def rename(name,target,tile):
        for suffix in ('.n','.parm','.text'):
            path = scene/(name+suffix)
            if path.exists():
                path.rename(scene/(target+suffix))
        node = scene/(target+'.n')
        node.write_text(re.sub(r'^tile .*$',f'tile {tile}',node.read_text(),flags=re.M))
    rename('hand_camera','camera','15 180 150 95')
    rename('slice_overlay','head_folio','230 180 150 95')
    rename('slice_overlay_callbacks','folio_callbacks','230 0 150 95')
    rename('eye_refresh','refresh','475 0 150 95')
    rename('slice_controls','folio_controls','15 0 150 95')
    scene_panel = scene/'head_folio.n'
    scene_panel.write_text(scene_panel.read_text().replace('0 \tdisclosure','0 \tcamera'))
    (scene/'head_folio.parm').write_text('?\ncallbacks 0 folio_callbacks\n?\n')
    core = '\n'.join((ROOT/'folio'/p).read_text() for p in ('interaction.py','render.py','demo.py','camera.py','runtime.py'))
    update_dat(scene/'folio_callbacks.text',core)

    refresh = """def onFrameStart(frame):
    root = parent()
    root.op('head_folio').cook(force=True)
    root.op('out_scan').cook(force=True)
"""
    update_dat(scene/'refresh.text',refresh+'\n'+probe.read_text() if probe else refresh)
    update_dat(scene/'folio_controls.text',"""def onPulse(par):
    owner = parent()
    if par.name == 'Foliodissolve':
        owner.store('folio_trigger',True)
    elif par.name == 'Folioreset':
        owner.store('folio_reset',True)
        owner.store('folio_trigger',False)
""")
    callbacks_parm = scene/'folio_controls.parm'
    callbacks_parm.write_text(re.sub(r'^pars .*$', 'pars 0 "Foliodissolve Folioreset"',
                                     callbacks_parm.read_text(),flags=re.M))
    out = scene/'out_scan.n'
    out.write_text(re.sub(r'^0 \t.*$', '0 \thead_folio',
                          out.read_text().replace('tile 975 -435','tile 475 180'),flags=re.M))
    project_out = scene.parent/'out1.n'
    project_out.write_text(project_out.read_text().replace('geo1/out1','seeing_brain/out_scan'))
    start = expanded/'.start'
    start.write_text(re.sub(r'^#expectednodes.*\n','',start.read_text(),flags=re.M))
    # Keep only the camera, compositor and controls in this presentation network.
    enabled = ('camera.','head_folio.','folio_callbacks.','refresh.','folio_controls.','out_scan.','record_scan.')
    prior = [s for s in toc.read_text().splitlines() if not s.startswith('project1/')]
    leaves = ['project1/out1.n','project1/seeing_brain.n','project1/seeing_brain.cparm','project1/seeing_brain.parm']
    leaves += [str(f.relative_to(expanded)) for f in sorted(scene.iterdir())
               if f.is_file() and f.name.startswith(enabled)]
    toc.write_text('\n'.join([*prior,*leaves,'']))


def build(output=OUT,source=BASE,tools=APP,demo=False,probe=None):
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        path = work/output.name
        shutil.copy2(source,path)
        subprocess.run([tools/'toeexpand',path.name],cwd=work)
        configure(work/(path.name+'.dir'),work/(path.name+'.toc'),demo,probe)
        path.unlink()
        subprocess.run([tools/'toecollapse',path.name],cwd=work,check=True)
        shutil.copy2(path,output)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source',type=Path,default=BASE)
    ap.add_argument('--output',type=Path,default=OUT)
    ap.add_argument('--tools',type=Path,default=APP)
    args = ap.parse_args()
    build(args.output.resolve(),args.source.resolve(),args.tools.resolve())
