def measure(hands,face,swap=False):
    from math import hypot
    pair=[(0.,0.),(0.,0.)]
    for side,point in enumerate(source_points(hands,face,swap)):
        if point is None:continue
        x,y=point
        # Projected distance from index tip to the corresponding ear in face widths.
        distance=hypot(x-(side-.5),y)
        gain=.16+.84/(1.+(distance/.56)**2.5)
        pair[side]=(float(gain),float(max(-40.,min(70.,y*65))))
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

def palm_points(hands,swap):
    points=[None,None]
    for name,hand in hands.items():
        if len(hand)!=21:continue
        palm=[hand[k] for k in (0,5,9,13,17) if hand[k][2]>.25]
        if len(palm)>=3:
            points[int(name=='right')^int(swap)]=tuple(float(sum(p[j] for p in palm)/len(palm)) for j in (0,1))
    return tuple(points)

def grips(hands,swap):
    result=[None,None]
    for name,hand in hands.items():
        if len(hand)!=21 or min(hand[4][2],hand[8][2])<.23:continue
        result[int(name=='right')^int(swap)]=tuple(float((hand[4][a]+hand[8][a])*.5) for a in (0,1))
    return tuple(result)

def source_points(hands,face,swap):
    # x positive towards the listener's right. Both axes are measured in face widths.
    pair=fingertips(hands,swap)
    cx,cy,w,h=face[0] if face and face[0][2]>.025 else (.5,.5,.18,.32)
    return tuple(((cx-pt[0])/w,(pt[1]-cy)*9/(16*w)) if pt else None for pt in pair)

def fingertips(hands,swap):
    points=[None,None]
    for name,hand in hands.items():
        if len(hand)==21 and hand[8][2]>.23:
            points[int(name=='right')^int(swap)]=tuple(map(float,hand[8][:2]))
    return tuple(points)
