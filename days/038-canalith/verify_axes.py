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
        assert 'draw_dashboard(img,parent,now)' not in r.op('hand_overlay_callbacks').text
        assert r.op('live_eyes').par.callbacks.eval()==r.op('eye_video_source')
        assert 'eye_video_source' in r.op('balance').text
        r.op('hand_input').lock=True
        r.op('headphones').par.active=False
        r.par.Mock=True
        r.op('with_slice_archive').inputConnectors[0].connect(r.op('mirror_anatomy'))
        r.par.Slicemode=False
        r.par.Gazering=False
        r.par.Earpreview='both'
        r.op('ear_motion').module.growth[:]=[1.,1.]
        r.op('ear_motion').module.tick(r)
        assert abs(r.op('anatomy_transform').par.scale.eval()-.85)<.001
    b=r.op("balance").module
    j=min(4,i//100)
    start=(.5,0.,.5) if not j else b.target_axes(j-1)
    target=b.target_axes(j)
    f=i%100
    part=min(2,f//26)
    v=min(1.,(f-part*26)/11.)
    pos=tuple(a+(z-a)*v for a,z in zip(start,target))
    import math
    slope=.32*16/9*math.tan(math.radians((pos[2]-.5)*50))
    r.store('pinch_points' ,(tuple((.72-.44*n,.49+(2*n-1)*slope*.6875,.12+1.18*q) for n,q in enumerate(pos[:2])),monotonic()))
    tips,_=r.fetch('pinch_points')
    r.store('pinch_points',(tuple((x,y,g,(x-g*.042,y+.025*g),(x+g*.042,y-.025*g),.16) for x,y,g in tips),monotonic()))
    tips,_=r.fetch('pinch_points')
    shown=(tips[0],None) if part==0 else (None,tips[1]) if part==1 else tips
    if i>=500 or f>=78:shown=(None,None)
    r.store('pinch_points',(shown,monotonic()))
    b.last=monotonic()-1./20
    if i in (137,337):
        # Reproduce the residual translation after a long return to center.
        b.offset[:]=(1e-315,-1e-315)
    b.update_head(r)
    if i in (137,337):
        assert not b.offset.any()
        for node in ('solid_skull','anatomy_transform'):
            assert r.op(node).par.tx.eval()==r.op(node).par.ty.eval()==0
    if i%100 in (37,38):
        for name in ('solid_view','solid_composite','with_clear_eyes','mirror_anatomy'):
            view=r.op(name)
            view.cook(force=True)
            assert not view.errors(),view.errors()
            assert .003<view.numpyArray()[:,:,:3].mean()<.18,(i,name)
    if i%100==99:
        assert b.stage_id==j+1,(i,b.stage_id,b.axes)
    if i==499:
        assert b.progress==1
    r.op('stereo_stimulus').cook(force=True)
    r.op('slice_overlay').cook(force=True)
    assert not r.op('slice_overlay').errors(),r.op('slice_overlay').errors()
    if i<500 and f in (5,30,56):
        assert b.action==part and b.route and b.route[0]==j,(i,j,b.action,b.stage_id)
    if i<500 and f in (25,51):
        assert b.action==part+1,(i,b.action)
    if b.progress<1:assert not r.fetch('landed',False) and b.crystal<=.8
    if i==542:assert r.fetch('landed',False) and b.crystal==1
    if i in (5,575):r.op('transport').module.action(r,'record')
    if i==10:assert m.par.record.eval()
    m.cook(force=True)
    if m.errors():raise RuntimeError(m.errors())
    if i==590:done.write_text('OK')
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
        shutil.copyfile(mv, ROOT/'exports'/'follow.mov')
