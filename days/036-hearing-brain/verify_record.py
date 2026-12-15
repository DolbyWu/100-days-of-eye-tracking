from build import *
(ROOT/"exports").mkdir(exist_ok=True)
with TemporaryDirectory() as d:
 d=Path(d)
 for name in ('ear','assets','music','scripts'):(d/name).symlink_to(ROOT/name)
 seed=d/'probe.toe'
 shutil.copy2(ROOT/'Day36-The-Hearing-Brain.toe',seed)
 subprocess.run([TOOLS/'toeexpand',seed.name],cwd=d)
 cb=d/'probe.toe.dir/project1/seeing_brain/eye_refresh.text'
 raw=cb.read_bytes()
 body=b"""
from pathlib import Path
from traceback import format_exc
i=0
def onFrameStart(frame):
 global i
 r=parent()
 done=Path(project.folder)/'result'
 try:
    from time import monotonic
    m=r.op('record_scan')
    if i==0:
        r.op('hand_input').lock=True
        r.op('headphones').par.active=False
        r.par.Mock=True
        r.op('with_slice_archive').inputConnectors[0].connect(r.op('mirror_anatomy'))
        r.par.Slicemode=False
        r.par.Gazering=False
        r.par.Earpreview='both'
        r.op('ear_motion').module.growth[:]=[1.,1.]
        r.op('ear_motion').module.tick(r)
        r.op('anatomy_transform').par.scale=.85
        r.par.Playtones=True
        assert m.par.audiochop.eval()==r.op('stereo_stimulus')
    r.store('hand_pair',(((float(i<62),0.),(float(i>=62),0.)),monotonic()))
    r.op('stereo_stimulus').cook(force=True)
    r.op('slice_overlay').cook(force=True)
    assert not r.op('slice_overlay').errors(),r.op('slice_overlay').errors()
    if i==5:r.par.Record=True
    if i==125:r.par.Record=False
    m.cook(force=True)
    if m.errors():raise RuntimeError(m.errors())
    if i==155:done.write_text('OK')
    i+=1
 except Exception:done.write_text(format_exc())
"""
 cb.write_bytes(raw[:23]+len(body).to_bytes(4,'big')+body)
 seed.unlink()
 subprocess.run([TOOLS/'toecollapse',seed.name],cwd=d,check=True)
 p=subprocess.Popen([TOOLS/'TouchDesigner',seed],cwd=d,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
    for i in range(260):
        if (d/'result').exists():break
        sleep(.25)
    if (d/'stats').exists():print((d/'stats').read_text())
    print((d/'result').read_text())
 finally:
    p.terminate()
    p.wait(timeout=10)
    for mv in d.glob('*.mov'):
        print(mv.name,mv.stat().st_size)
        shutil.copyfile(mv, ROOT/'exports'/'audio-test.mov')
