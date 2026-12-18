import sys
from unittest.mock import Mock
sys.modules.setdefault('cv2',Mock())
import balance as b
from math import tan,radians
r=Mock();state={}
r.fetch=state.get
def frame(l,rh,z):
    now=b.last+.02
    d=.22*16/9*tan(radians((z-.5)*50))
    state['pinch_points']=(((.72,.5-d,.12+1.18*l),(.28,.5+d,.12+1.18*rh)),now)
    b.guide_input(r,now,.02)
    b.step(r,now)
for ear in ('left','right'):
 b.control(ear)
 for j in range(5):
    target=b.target_axes(j)
    if j==3:
        for _ in range(75):frame(*target[:2],.5)
        assert b.stage_id==3
    deadline=b.last+4
    while b.stage_id==j and b.last<deadline:frame(*target)
    assert b.stage_id==j+1,(ear,j,b.axes)
 print(ear,b.progress)
for ear in ('left','right'):
 b.control(ear)
 for width in (170,440,900):
  for z in (0,.5,1):
   b.reset();b.manual=b.demo=True;b.action=2
   g=b.hand_goal([(125,220),(125+width,413)],z)
   for _ in range(22):
    t=b.last+.02
    state['pinch_points']=(tuple((1-x/1280,1-y/720,.8) for x,y in g),t)
    b.guide_input(r,t,.02)
    b.step(r,t)
   assert abs(b.axes[2]-z)<.003,(z,b.axes)
print('guide endpoints match roll targets')
