"""Perspective geometry shared by the slice shader and its spatial handles."""
from math import cos, sin

import numpy as np

WIDTH, HEIGHT, LENS = 1280, 720, 880.
SIZE = np.float32((WIDTH, HEIGHT))
TIP_JOINTS = (4,8,12,16,20)
TIP_SLOTS = np.float32(((-.93,.62),(.24,-.97),(.96,-.34),(.77,.59),(.13,.97)))
TIP_DELTA = TIP_SLOTS[:,None]-TIP_SLOTS
TIP_INVERSE = np.linalg.inv(np.exp(-2.25*np.sum(TIP_DELTA**2,axis=-1)))
SLICES = 151
ATLAS_GRID, ATLAS_TILE = 13,96
PARTICLE_GRID = 46
SEED_TEXTURE_WIDTH = 512
# The 145 contiguous, tissue-bearing planes in the bundled MRI crop.
TAG_LEVELS = np.arange(3,SLICES-3,dtype=np.int32)
# Within-slice anchors distributed over the tissue in those planes.
TAG_OFFSETS = np.float32((
    (-0.26,-0.13), (0.03,-0.19), (0.03,0.24), (-0.09,-0.35), (-0.26,-0.03), (-0.26,0.40),
    (-0.37,-0.13), (0.21,0.16), (0.20,-0.35), (-0.26,-0.03), (-0.09,0.03), (-0.48,0.08),
    (-0.06,-0.44), (0.03,0.51), (-0.48,0.40), (0.54,-0.08), (0.20,0.08), (-0.47,-0.56),
    (0.03,-0.03), (0.14,0.56), (0.43,0.24), (-0.03,0.35), (-0.23,-0.09), (-0.14,0.08),
    (0.71,-0.24), (0.09,0.56), (0.66,0.08), (0.36,0.55), (-0.71,-0.46), (0.37,-0.40),
    (0.54,-0.30), (-0.43,0.30), (0.82,-0.19), (0.48,-0.03), (0.66,0.13), (0.20,0.40),
    (0.26,-0.35), (-0.77,-0.46), (0.31,-0.13), (-0.15,0.04), (0.88,-0.19), (-0.66,-0.13),
    (-0.88,-0.03), (-0.06,0.86), (-0.20,-0.40), (0.71,0.08), (-0.43,-0.46), (-0.78,-0.49),
    (0.88,-0.13), (-0.31,0.03), (-0.48,-0.78), (-0.20,0.19), (0.88,-0.03), (0.49,-0.12),
    (0.54,0.40), (-0.20,0.89), (-0.77,-0.13), (0.87,0.21), (-0.54,-0.78), (0.14,-0.03),
    (-0.50,-0.44), (0.71,0.40), (0.54,0.40), (-0.44,0.64), (0.03,-0.35), (-0.83,0.13),
    (-0.09,-0.51), (0.14,0.03), (-0.01,0.66), (0.71,-0.40), (0.20,0.40), (-0.34,-0.29),
    (-0.48,-0.51), (0.43,-0.40), (-0.03,-0.40), (0.34,-0.64), (0.37,0.62), (0.83,0.19),
    (0.94,-0.13), (0.31,-0.35), (-0.78,-0.59), (-0.43,-0.40), (0.83,0.35), (0.54,0.30),
    (-0.54,-0.62), (-0.30,0.73), (-0.09,-0.40), (-0.20,0.03), (-0.83,-0.51), (-0.20,-0.56),
    (-0.67,-0.44), (0.60,-0.30), (0.60,0.30), (-0.31,0.03), (0.87,0.26), (-0.43,-0.62),
    (0.20,-0.67), (-0.83,-0.40), (-0.09,0.83), (0.45,-0.72), (0.14,-0.13), (0.31,0.56),
    (-0.54,-0.19), (-0.83,-0.29), (0.60,0.19), (-0.09,-0.35), (0.37,-0.62), (0.32,-0.24),
    (-0.37,-0.73), (-0.54,-0.78), (0.14,0.56), (-0.40,-0.14), (-0.71,-0.40), (0.83,-0.03),
    (0.43,-0.30), (-0.54,-0.40), (-0.78,-0.19), (-0.14,-0.13), (0.14,-0.67), (0.48,0.46),
    (0.71,0.06), (0.26,-0.56), (-0.43,-0.24), (-0.54,-0.46), (-0.26,-0.30), (0.25,0.40),
    (0.14,0.13), (-0.60,0.30), (-0.56,-0.24), (-0.09,-0.35), (-0.37,-0.24), (0.03,-0.13),
    (-0.25,0.04), (-0.09,-0.19), (-0.31,-0.30), (0.14,-0.03), (0.26,0.24), (-0.45,-0.14),
    (-0.31,-0.08), (-0.03,-0.30), (-0.20,0.19), (0.05,-0.09), (-0.26,-0.19), (-0.14,0.08),
    (-0.03,-0.24),
))
TAG_LOCALS = np.column_stack((2*TAG_LEVELS/(SLICES-1)-1,TAG_OFFSETS)).astype(np.float32)
GUIDE_TAGS = np.searchsorted(TAG_LEVELS,(20,30,42,56,66,78,88,102,114,128,135))


def project_points(points):
    depth = LENS+points[...,2:3]
    return points[...,:2]*(LENS/depth)*(1.,-1.)+SIZE/2


def unproject(screen,depth):
    depth = np.asarray(depth)
    xy = ((screen-SIZE/2)*(1.,-1.))*(1+depth[...,None]/LENS)
    return np.column_stack((xy,depth)).astype('float32')


def end_section(tips,up,through):
    center = np.mean(tips-TIP_SLOTS[:,0:1]*up-TIP_SLOTS[:,1:2]*through,axis=0)
    residual = tips-center-TIP_SLOTS[:,0:1]*up-TIP_SLOTS[:,1:2]*through
    return np.float32(np.vstack((center,up,through,TIP_INVERSE@residual)))


def cage_anchor(cage,uvw):
    """Interpolate the two hand sections before adding the film's interior sway."""
    u,v,w = np.moveaxis(uvw,-1,0)
    delta = uvw[...,None,1:]-TIP_SLOTS
    weights = np.exp(-2.25*np.sum(delta**2,axis=-1))
    basis = np.concatenate((np.ones_like(v)[...,None],v[...,None],w[...,None],weights),axis=-1)
    ends = np.einsum('...k,skd->s...d',basis,cage)
    return ends[0]*(.5-.5*u[...,None])+ends[1]*(.5+.5*u[...,None])


def deform(cage,uvw):
    uvw = np.asarray(uvw,dtype='float32')
    u,v,w = np.moveaxis(uvw,-1,0)
    opened = film_opening(cage)
    span = unit(cage[1,0]-cage[0,0])
    lift = unit(cage[:,1].mean(0))
    compression = np.clip(np.linalg.norm(cage[1,0]-cage[0,0])/270.,.25,1.)
    along = compression*(w*(28.+64.*opened)*(1.+.20*u)+v*(9.+10.*opened))
    across = 14.*w*u+8.*np.sin(v*3.+u*2.5)*(1.-w*w)
    up_support,depth_support=film_support(cage)
    sway = along[...,None]*span+across[...,None]*lift+v[...,None]*up_support+w[...,None]*depth_support
    return cage_anchor(cage,uvw)+(1.-u[...,None]**2)*sway


def film_opening(cage):
    gap = np.linalg.norm(cage[1,0]-cage[0,0])
    t = np.clip((gap-135.)/365.,0.,1.)
    return t*t*(3.-2.*t)


def particle_stock(cage):
    spacing = np.linalg.norm(np.diff(project_points(cage[:,0]),axis=0)[0])
    return float(np.clip((spacing-185.)/625.,0.,1.))


def particle_seeds(atlas):
    centers = (np.arange(PARTICLE_GRID)+.5)/PARTICLE_GRID
    pixels = np.int32(1.5+centers*(ATLAS_TILE-3))
    section = np.ix_(pixels,pixels)
    valid = []
    for i in range(SLICES):
        x = (i%ATLAS_GRID)*ATLAS_TILE
        y = (ATLAS_GRID-1-i//ATLAS_GRID)*ATLAS_TILE
        tile = atlas[y:y+ATLAS_TILE,x:x+ATLAS_TILE][::-1]
        valid.append(tile[section]>6)
    tissue = np.asarray(valid)
    first = np.argmax(tissue,axis=0)
    last = SLICES-1-np.argmax(tissue[::-1],axis=0)
    slice_id,row,col = np.nonzero(tissue)
    bounds = first[row,col]+last[row,col]*256
    seeds = np.float32(np.column_stack((slice_id,col,row,bounds)))
    return seeds[np.random.default_rng(23).permutation(len(seeds))]


def unit(vec):
    return vec/max(1e-5,np.linalg.norm(vec))


def film_support(cage):
    span=unit(cage[1,0]-cage[0,0])
    up,depth=cage[:,1:3].mean(0)
    if np.linalg.norm(up)<24.:
        vertical=np.float32((0.,1.,0.))
        up_axis=unit(vertical-span*np.dot(vertical,span))
    else:
        up_axis=unit(up)
    depth_axis=unit(depth) if np.linalg.norm(depth)>24. else unit(np.cross(span,up_axis))
    return (up_axis*max(0.,101.-np.linalg.norm(up)),
            depth_axis*max(0.,83.-np.linalg.norm(depth)))


class PalmReset:
    """Debounce palm contact; arm again after both open hands separate."""

    def __init__(self):
        self.closed_at=None
        self.last_contact=None
        self.opened_at=None
        self.paused=False

    def close(self):
        self.paused=True
        self.closed_at=self.last_contact=None
        return True

    @staticmethod
    def measure(hand):
        hand=np.asarray(hand,dtype=np.float32)
        if hand.shape!=(21,3) or hand[[0,5,9,13,8,12,16],2].min()<.17:
            return None
        points=hand[:,:2]*SIZE
        axis=points[[5,9,13]].mean(0)-points[0]
        size=np.linalg.norm(axis)
        if size<HEIGHT*.022:
            return None
        direction=axis/size
        center=points[[0,5,9,13]].mean(0)
        tips=points[[8,12,16]].mean(0)
        extension=float((tips-center)@direction/size)
        return center,tips,direction,size,extension

    def update(self,hands,stamp):
        pair=[self.measure(hand) for hand in hands]
        if len(pair)!=2 or any(palm is None for palm in pair):
            if self.closed_at is not None:
                # The hand detector can merge both palms at the end of verified contact.
                recent=stamp-self.last_contact
                if len(pair)==1 and recent<=.17 and self.last_contact-self.closed_at>=.10:
                    if stamp-self.closed_at>=.23:
                        return self.close()
                elif recent>.17:
                    self.closed_at=self.last_contact=None
            self.opened_at=None
            return False
        left,right=pair
        size=(left[3]+right[3])*.5
        gap=np.linalg.norm(left[0]-right[0])/size
        tips=np.linalg.norm(left[1]-right[1])/size
        extended=min(left[4],right[4])>.59
        touching=extended and left[2]@right[2]>.79 and gap<1.01 and tips<.85
        if self.paused:
            if extended and gap>2.05:
                self.opened_at=stamp if self.opened_at is None else self.opened_at
                if stamp-self.opened_at>=.14:
                    self.paused=False
                    self.opened_at=None
            else:
                self.opened_at=None
            return False
        if not touching:
            self.closed_at=self.last_contact=None
        else:
            self.closed_at=stamp if self.closed_at is None else self.closed_at
            self.last_contact=stamp
            if stamp-self.closed_at>=.23:
                return self.close()
        return False


def hand_section(hand,depth):
    pts=hand[:,:2]*SIZE
    ac=pts[17]-pts[5]
    span=np.linalg.norm(ac)
    up_screen=unit(pts[12]-pts[4])
    lateral=np.float32((-up_screen[1],up_screen[0]))
    wrist=np.linalg.norm(pts[9]-pts[0])
    tilt=np.clip(np.dot(unit(ac),lateral),-.92,.92)
    length=np.clip(np.linalg.norm(pts[12]-pts[4])*.57,28,180)
    thickness=np.clip(wrist*.84+span*.18,32,110)
    spread=np.sqrt(1-tilt*tilt)
    screen_depth=lateral*thickness*tilt*.85
    tilt_y=np.clip(np.dot(unit(ac),up_screen),-.65,.65)*thickness*.62
    through=np.float32((screen_depth[0],-screen_depth[1],spread*thickness))
    up=np.float32((up_screen[0]*length,-up_screen[1]*length,tilt_y))
    depth_at_tips=depth + .86*(TIP_SLOTS[:,0]*tilt_y+TIP_SLOTS[:,1]*through[2])
    tips=unproject(pts[list(TIP_JOINTS)],depth_at_tips)
    return end_section(tips,up,through)


def hand_pair(hands,last=None):
    valid = [np.asarray(h,dtype='float32') for h in hands
             if len(h)==21 and min(h[i][2] for i in (0,5,9,17,*TIP_JOINTS))>.17]
    if len(valid)!=2:
        return None
    if last is None:
        valid.sort(key=lambda h: h[9,0])
    else:
        centers=np.asarray([h[9,:2] for h in valid])
        if np.sum((centers[::-1]-last)**2)<np.sum((centers-last)**2):
            valid.reverse()
    centers=np.asarray([h[9,:2] for h in valid])
    spans=[np.linalg.norm((hand[9,:2]-hand[0,:2])*SIZE) for hand in valid]
    mean_depth=np.clip(70-np.mean(spans)*.65,-40,100)
    differential=np.clip((spans[0]-spans[1])*4.,-195.,195.)
    cage=np.asarray([hand_section(hand,mean_depth+differential*side)
                     for side,hand in zip((-1,1),valid)])
    return cage,centers


def inspection_cage():
    """A fixed, centered film pose before the first two-hand gesture."""
    cage = np.zeros((2,8,3),np.float32)
    cage[:,0] = ((-262.,12.,32.),(262.,12.,88.))
    cage[:,1] = (0.,143.,-20.)
    cage[:,2] = (24.,16.,125.)
    return cage


def demo_cage(now):
    yaw=.98*sin(now*.48)-.21
    pitch=.39*sin(now*.53)+.13
    right=np.asarray((cos(yaw),0.,sin(yaw)))
    forward=np.asarray((-sin(yaw)*cos(pitch),sin(pitch),cos(yaw)*cos(pitch)))
    up=np.cross(forward,right)
    roll=.55*sin(now*1.02)
    turn=np.asarray(((cos(roll),-sin(roll),0.),(sin(roll),cos(roll),0.),(0.,0.,1.)))
    right,up,forward=(turn@axis for axis in (right,up,forward))
    stretch=218+45*sin(now*.78)
    center=np.asarray((0.,6.,55.))
    sections=[]
    for side in (-1,1):
        phase=now*1.43+side*.95
        tilt=.27*sin(phase)+side*.10
        height=(125+13*cos(phase))*(up*cos(tilt)+forward*sin(tilt))
        depth=(126+12*sin(phase))*(forward*cos(tilt)-up*sin(tilt))
        end=center+side*stretch*right+up*(side*15*cos(now*.73))
        tips=end+TIP_SLOTS[:,:1]*height+TIP_SLOTS[:,1:]*depth
        tips+=7*np.sin(phase+np.arange(5))[:,None]*right+6*np.cos(phase+np.arange(5))[:,None]*up
        sections.append(end_section(tips,height,depth))
    return np.asarray(sections)
