"""Time-based preview that uses the same gesture state machine."""
import numpy as np


def demo_pose(width,height,t):
    return Pose(width*.455+np.sin(t*.95)*width*.018,height*.53,
                min(height*.258,width*.20),.20+.12*np.sin(t*.96),-.02,.035)


def advance_demo(state,model,pose,gap,width,height,t):
    _,homes = model.projected_pages(pose,gap)
    if t<1.14:
        hands = [Hand(np.array((width*.74,height*.48)),1.1,t>.82)]
    else:
        start = homes[11][2]
        distance = float(ease(3.20,4.43,t))
        goal = np.array((width*.776,height*.49))
        hands = [Hand(start+(goal-start)*distance,.14 if 3.06<t<4.65 else .91,False)]
    state.track(t,hands,pose,homes)
