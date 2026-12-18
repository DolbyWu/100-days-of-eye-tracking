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
    r.op("hand_input").cook(force=True)
    r.op("ear_motion").module.tick(r)
    r.op("balance").module.update_head(r)
    r.op("slice_overlay").cook(force=True)
    b=r.op("balance").module
    if i%20==0:
        camera=r.op('hand_camera')
        mix=r.op('gesture_composite')
        mix.cook(force=True)
        r.op('out_scan').cook(force=True)
        assert not mix.errors(),mix.errors()
        assert r.op('with_slice_archive').inputs[0]==mix
        import numpy as np
        raw=camera.numpyArray()
        a=mix.numpyArray()
        if raw is not None and a is not None:
            import cv2
            raw=cv2.resize(raw[:,::-1,:3],(a.shape[1],a.shape[0]))
            x=raw[200:450,20:225,:].flatten()
            y=a[200:450,20:225,:3].flatten()
            if x.std()>.005 and np.corrcoef(x,y)[0,1]>.82:
                done.write_text('PASS: mirrored camera in composite; head source '+str(b.source))
    if i==360:done.write_text('NO CAMERA MATCH '+str(camera.errors()))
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
        shutil.copyfile(mv, ROOT/'exports'/'stereo-rec-test.mov')
