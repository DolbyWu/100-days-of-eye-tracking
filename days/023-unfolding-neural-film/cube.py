"""Perspective placement and accumulation of the sagittal MRI plates."""

from math import tau


CUBE_HALF=112.
CUBE_EXTENT=np.float32((81.,83.,94.))
CUBE_PINCH_CLOSED=.10
CUBE_PINCH_OPEN=1.17


def right_hand_turn(hands,sides):
    # The mirrored camera makes Vision's left label the performer's right.
    if len(hands)!=1 or tuple(sides)!=('left',):
        return None
    hand=np.asarray(hands[0],dtype=np.float32)
    if hand.shape!=(21,3):
        return None
    points=hand[[0,9,4,8]]
    if not np.isfinite(points).all() or points[:,2].min()<.23:
        return None
    wrist,palm,thumb,index=points[:,:2]*SIZE
    palm_length=np.linalg.norm(palm-wrist)
    if palm_length<HEIGHT*.025:
        return None
    aperture=np.linalg.norm(index-thumb)/palm_length
    turn=(aperture-CUBE_PINCH_CLOSED)/(CUBE_PINCH_OPEN-CUBE_PINCH_CLOSED)
    return tau*float(np.clip(turn,0.,1.))


class CubeAssembly:
    def __init__(self):
        yaw,pitch=.73,-.22
        ry=np.float32(((cos(yaw),0.,sin(yaw)),(0.,1.,0.),(-sin(yaw),0.,cos(yaw))))
        rx=np.float32(((1.,0.,0.),(0.,cos(pitch),-sin(pitch)),(0.,sin(pitch),cos(pitch))))
        self.rest_axes=rx@ry
        self.center=unproject(np.float32(((1037.,374.),)),np.float32((59.,)))[0]
        signs=np.float32([(x,y,z) for x in (-1,1) for y in (-1,1) for z in (-1,1)])
        self.corner_offsets=signs*CUBE_HALF
        self.edges=tuple((a,b) for a in range(8) for b in range(a+1,8)
                         if (a^b) in (1,2,4))
        self.deposited=np.zeros(SLICES,np.float32)
        self.set_yaw(0.)

    def clear(self):
        self.deposited.fill(0.)
        self.set_yaw(0.)

    def set_yaw(self,angle):
        self.yaw=angle
        c,s=cos(angle),sin(angle)
        turn=np.float32(((c,0.,s),(0.,1.,0.),(-s,0.,c)))
        self.axes=turn@self.rest_axes
        self.corners=project_points(self.world(self.corner_offsets))

    def world(self,points):
        return self.center+np.asarray(points,dtype=np.float32)@self.axes.T

    def basis(self):
        return (self.axes*CUBE_EXTENT).T

    def plane(self,level):
        u=(2.*level/(SLICES-1)-1.)*CUBE_EXTENT[0]
        # Convert the square native-film frame to the atlas crop in the particle sampler.
        # Horizontal AP and vertical SI crops are 188 and 164 voxels in this template.
        w,v=CUBE_EXTENT[2]*256./188.,CUBE_EXTENT[1]*256./164.
        y_offset=CUBE_EXTENT[1]*(193.-164.)/164.
        x_offset=CUBE_EXTENT[2]*(229.-2.*22.-188.)/188.
        return self.world(((u,v+y_offset,-w+x_offset),(u,v+y_offset,w+x_offset),
                           (u,-v+y_offset,w+x_offset),(u,-v+y_offset,-w+x_offset)))
