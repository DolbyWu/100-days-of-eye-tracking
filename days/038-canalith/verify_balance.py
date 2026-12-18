from build import *
(ROOT/"exports").mkdir(exist_ok=True)
with TemporaryDirectory() as d:
 d=Path(d)
 for name in ('ear','assets','music','scripts','pinna'):(d/name).symlink_to(ROOT/name)
 seed=d/'probe.toe'
 shutil.copy2(ROOT/'Day38-Follow.toe',seed)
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
        r.op("transport").module.action(r,"move")
        assert m.par.audiochop.eval()==r.op('stereo_stimulus')
    b=r.op("balance").module
    if i<584:assert b.demo
    b.start=monotonic()-i/60.
    b.last=monotonic()-1./60
    b.update_head(r)
    if i==135:
        node=r.op('anatomy_transform')
        assert abs(node.par.ry.eval())>25 and abs(node.par.rx.eval())>35
        for name in ('eye_L','iris_R','ear_L_pinna','ear_R_Cochlea'):
            assert r.op(name).par.parentobject.eval()==node,name
    if i==552:
        assert b.progress==1 and not b.running
    if i==583:
        b.control('left')
        assert b.ear==0 and b.progress==0.
        b.seek(.4);assert not b.running and b.progress==.4
        b.toggle();assert not b.demo
    if i==180:
        assert abs(b.flow).max()>0
    r.op('stereo_stimulus').cook(force=True)
    r.op('slice_overlay').cook(force=True)
    assert not r.op('slice_overlay').errors(),r.op('slice_overlay').errors()
    if i in (5,580):r.op('transport').module.action(r,'record')
    if i==10:assert m.par.record.eval()
    m.cook(force=True)
    if m.errors():raise RuntimeError(m.errors())
    if i==600:done.write_text('OK')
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
        shutil.copyfile(mv, ROOT/'exports'/'epley.mov')
