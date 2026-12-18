import sys
from unittest.mock import Mock
sys.modules.setdefault('cv2',Mock())
import balance as b
from proximity import pinch_points
r=Mock();state={}
r.fetch=state.get
def frame(l=None,rh=None):
    now=b.last+.02
    hands={}
    for side,v in zip(('left','right'),(l,rh)):
        if v is None:continue
        cx=.76 if side=='left' else .23
        pts=[(cx,.45,.97)]*21
        pts[9]=(cx,.61,.97)
        pts[8]=(cx+(.12+1.18*v)*.16*9/16,.45,.97)
        hands[side]=pts
    state['pinch_points']=(pinch_points(hands,False),now)
    b.guide_input(r,now,.02)
    b.step(r,now)
for _ in range(30):frame(.8)
assert b.manual and b.pose[1]>70 and abs(b.pose[0])<.1
for _ in range(40):frame(None,.9)
assert b.pose[1]>70 and b.pose[0]==0 and b.action==0
for ear in ('left','right'):
 b.control(ear)
 for j in range(3):
    left,right,_=b.target_axes(j)
    for _ in range(40):frame(left)
    assert b.action==1 and b.axes[0]==left
    for _ in range(12):frame(None,right)
    for _ in range(30):frame()
    assert b.action==1 and b.hold==0 and b.axes[0]==left
    for _ in range(45):frame(None,right)
    assert b.action==2 and b.axes[1]==right
    for _ in range(26):frame(1-left,1-right)
    assert b.action==3 and tuple(b.axes[:2])==(left,right)
    for _ in range(32):frame()
    assert b.stage_id==j+1 and b.action==0
 b.reset()
 assert not b.manual and b.stage_id==b.action==0
 print(ear,'locks and reacquisition passed')
