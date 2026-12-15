from rotation import FullTurn
t=FullTurn(0.)
def motion(now,ratio):return round(t.update(ratio,1.45,now),5)
assert motion(0,.1)==0
assert motion(.1,.805)==180
for i in range(10):motion(.2+i*.04,.805)
motion(.60,.6);motion(.64,.34);motion(.68,.12)
assert motion(.8,.5)==180 and t.locked
t.hold()
assert motion(2.,1.4)==180 and t.locked
motion(2.1,.1)
assert motion(2.24,.5)==180 and not t.locked
assert motion(2.32,.9)>180
for i in range(25):start=motion(3+i*.04,.1)
assert motion(4,.805)-start==180 and not t.locked
assert motion(4.2,1.45)-start==360
print('PASS hold, re-entry, release, full turn')
