def measure(hands,face,swap=False):
    pair=[(0.,0.),(0.,0.)]
    for label,pts in hands.items():
        if len(pts)!=21:continue
        palm=[pts[i] for i in (0,5,9,13,17) if pts[i][2]>.25]
        if len(palm)<3:continue
        x,y=[sum(p[i] for p in palm)/len(palm) for i in (0,1)]
        side=int(label=='right')^int(swap)
        if face and face[0][2]>.025:
            cx,cy,w,h=face[0]
            distance=max(0.,abs(x-cx)/w-.5)
            u=min(1.,distance/1.55)
            gain=1.-.95*u*u*(3-2*u)
            angle=max(-40.,min(70.,(y-cy)/max(.05,h)*65))
        else:gain,angle=.45,0.
        pair[side]=(float(gain),float(angle))
    return tuple(pair)

def hand_roll(hands,swap):
    from math import atan2,degrees,hypot
    pair=[None,None]
    for name,points in hands.items():
        if len(points)!=21 or min(points[0][2],points[9][2])<.3:continue
        dx=(points[9][0]-points[0][0])*16/9
        dy=points[9][1]-points[0][1]
        if hypot(dx,dy)>.035:
            pair[int(name=='right')^int(swap)]=degrees(atan2(dx,dy))
    return tuple(pair)
