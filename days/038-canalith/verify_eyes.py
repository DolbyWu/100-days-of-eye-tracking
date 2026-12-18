from build import *
(ROOT/"exports").mkdir(exist_ok=True)
with TemporaryDirectory(dir=ROOT.parent) as d:
 d=Path(d)
 for name in ('ear','assets','music','scripts','pinna'):(d/name).symlink_to(ROOT/name)
 (d/'find_eyes.py').symlink_to(ROOT/'find_eyes.py')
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
    r.op("live_eyes").cook(force=True)
    r.op("ear_motion").module.tick(r)
    r.op("balance").module.update_head(r)
    r.op("slice_overlay").cook(force=True)
    b=r.op("balance").module
    if i in (20,50,90,125):
        with (Path(project.folder)/'stats').open('a') as f:print(i,b.source,r.op("hand_input").errors(),r.op("slice_overlay").errors(),file=f)
    frame=r.op("eye_video_source").module.latest
    if b.source in ("CAMERA","AIRPODS L","AIRPODS R") and frame and monotonic()-frame[0]<.45 and frame[1].std()>1:
        img=r.op("slice_overlay").numpyArray()
        if img[:int(len(img)*.19),int(img.shape[1]*.04):int(img.shape[1]*.22),0].std()>.01:
            assert not r.op("slice_overlay").errors()
            done.write_text("LIVE: eye video decoded and composited")
    if i==520:done.write_text("timeout "+r.op('live_eyes').errors())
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
