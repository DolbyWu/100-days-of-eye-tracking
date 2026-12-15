import ear_motion as m,time,json,tempfile
from pathlib import Path
from types import SimpleNamespace as NS
from proximity import hand_roll
with tempfile.TemporaryDirectory() as folder:
 m.path=Path(folder)/'packet'
 d={}
 p=lambda v:NS(eval=lambda:v)
 r=NS(par=NS(Earpreview=p('auto'),Wristfallback=p(True),Mirrorcam=p(True),Imusmooth=p(0),Flipimu=p(False)),fetch=d.get,store=d.__setitem__)
 def send(sensor,angles,wear,wrist=None):
    d['wrist_roll']=((None,wrist),time.monotonic())
    m.path.write_text(json.dumps(dict(time=time.time(),sensor=sensor,angles=angles,wear=wear)))
    m.last-=.08
    m.tick(r)
 for _ in range(12):send(2,[0,0,0],[1,1])
 assert d['pinna1'][0]==1
 for _ in range(5):send(2,[10,50,20],[1,0])
 assert d['pinna1']==(0,10,50,20,1) and d['detached1']=='IMU'
 send(1,[0,0,0],[1,0]);send(1,[40,50,60],[1,0])
 assert d['pinna1']==(0,10,50,20,1) and d['detached1']=='HOLD'
 send(1,[40,50,60],[1,0],10);send(1,[70,50,60],[1,0],40)
 assert d['pinna1']==(0,10,50,50,1) and d['detached1']=='HAND'
 for _ in range(12):send(2,[0,0,0],[1,1])
 assert d['pinna1'][0]==1 and d['pinna1'][4]==0
 print('PASS')
