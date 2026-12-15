from build import *
(ROOT/"exports").mkdir(exist_ok=True)
with TemporaryDirectory() as d:
 d=Path(d)
 for name in ('ear','assets','music','scripts','pinna'):(d/name).symlink_to(ROOT/name)
 seed=d/'probe.toe'
 shutil.copy2(ROOT/'Day37-Spatial-Hearing.toe',seed)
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
        assert r.par.Slicemode.eval() and not r.par.Gazering.eval() and not r.op('with_slice_archive').par.vec0valuew.eval()
        r.par.Gazering=False
        r.par.Earpreview='both'
        r.op('ear_motion').module.growth[:]=[1.,1.]
        r.op('ear_motion').module.tick(r)
        r.op('anatomy_transform').par.scale=.85
        r.par.Playtones=True
        assert m.par.audiochop.eval()==r.op('stereo_stimulus')
    r.par.Earpreview='left' if i>=100 else 'both'
    r.op('ear_motion').module.tick(r)
    active=(30<=i<75,i<30 or 55<=i<75 or i>=100)
    r.store('hand_pair',(tuple((float(v),0.) for v in active),monotonic()))
    hand=[(.5,.5,1.)]*21
    hand[8]=(.17,.67,1.)
    tips=r.op('hand_callbacks').module.fingertips({'right':hand},False)
    assert tips==(None,(.17,.67)),tips
    r.store('fingertips',(((.85,.67),tips[1]),monotonic()))
    n=r.op('stereo_stimulus')
    n.cook(force=True)
    assert not n.errors(),n.errors()
    if i==25:
        import cv2,numpy as np
        f=r.op('features_source').module
        tiles=[]
        for j,pair in enumerate(((1.,0.),(0.,1.),(1.,1.))):
            n.store('levels',pair*7)
            state=dict(emission={},hearing=f.hearing_snapshot(r))
            packet=dict(blink=0,gaze_t=100.+j*10,valid=1,gx=.5,gy=.5)
            t=monotonic()+j*2
            for k,b in enumerate((0,0,1,2)):
                packet.update(blink=b,gaze_t=100.+j*10+k*.05)
                f.slice_before(r,packet,t+k*.05,'simulation'+str(j))
                if k==1:f.gate.remember(packet,t+.05,state)
                if k==2:n.store('levels',(0.,)*14)
            assert f.gate.reason=='Double blink captured',f.gate.reason
            tile,meta=f.archive[-1][1:]
            assert meta['hearing']['levels'][:2]==list(pair),meta['hearing']
            tiles.append(tile)
        cv2.imwrite(str(Path(project.folder)/'hearing-slices.png'),cv2.cvtColor(np.hstack(tiles),cv2.COLOR_RGBA2BGRA))
        done.write_text('OK')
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
    if (d/'hearing-slices.png').exists():shutil.copyfile(d/'hearing-slices.png',ROOT/'exports/hearing-slices.png')
    for mv in d.glob('*.mov'):
        print(mv.name,mv.stat().st_size)
        shutil.copyfile(mv, ROOT/'exports'/'tip-demo.mov')
