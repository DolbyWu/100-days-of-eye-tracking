from time import monotonic,time_ns
from pathlib import Path
import math,csv
stamp=None
changed=-10
file=None
def update(root,p,mock):
    global stamp,changed,file
    now=monotonic()
    key=(mock,p.get('session'),p.get('gaze_t'))
    if key!=stamp:
        stamp=key;changed=now
    x,y=p.get('gx'),p.get('gy')
    ok=p.get('valid')==1 and now-changed<.20 and all(isinstance(v,(float,int)) and math.isfinite(v) for v in (x,y,key[-1])) and 0<=x<=1 and 0<=y<=1
    root.store('eargaze',(x,y,1 if mock else 2,now) if ok else (.5,.5,0,now))
    if not root.par.Loggaze.eval():
        file=None
        return
    if file is None:
        folder=Path(project.folder)/'exports';folder.mkdir(exist_ok=True)
        file=folder/('gaze-audio-'+str(time_ns())+'.csv')
        with file.open('x') as f:csv.writer(f).writerow('td_monotonic_s source session gaze_t valid gx gy pupil_l pupil_r blink playing mode hz audio_block_s audio_time_s rms_l rms_r'.split())
    sound=root.op('stereo_stimulus').fetch('blockstats',(None,None,0,0)) if root.par.Playtones.eval() else (None,None,0,0)
    with file.open('a') as f:
        csv.writer(f).writerow([now,'mock' if mock else 'osc',key[1],key[2],int(ok),x if ok else '',y if ok else '',p.get('pupil_l'),p.get('pupil_r'),p.get('blink'),int(root.par.Playtones.eval()),root.par.Soundmode.eval(),root.par.Pitchhz.eval(),*sound])
