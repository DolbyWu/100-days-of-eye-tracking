"""Palm-bound rotary anatomy, head registration, and continuous cellular reveal."""
import json
from math import atan, atan2, cos, degrees, exp, pi, sin
from pathlib import Path
from runpy import run_path
from time import monotonic
import cv2
import numpy as np

SIZE = np.float32((1280., 720.))
TITLES = ('Skull', 'Human Brain & Subcortical Structures', 'Ventricular System', 'Tractograms')
FINGER_CHAINS = ((0,1,2,3,4), (0,5,6,7,8), (0,9,10,11,12), (0,13,14,15,16), (0,17,18,19,20))
STEP_ANGLE = pi / 10.  # One deliberate 18-degree turn advances one anatomical detent.


def smooth(value):
    t = np.clip(value, 0., 1.)
    return t * t * (3. - 2. * t)


class AnatomyDial:
    def __init__(self, folder):
        previous = folder.parent / '024-mri-window'
        self.face_geometry = run_path(str(previous / 'window.py'))['face_geometry']
        gestures = run_path(str(folder.parent / '022-mri-folio/skull_cycle/gestures.py'))
        self.read_hand = gestures['skull_hand']
        self.helper = previous / 'track'
        self.tracker = None
        self.next_attempt = 0.
        self.last_submit = self.last_observation = -float('inf')
        self.last_face = self.last_right = self.last_left = self.last_frame = -float('inf')
        self.face = None
        self.hands = {}
        self.last_hands = -float('inf')
        self.twohand = False
        self.scan_mix = 0.
        self.scan_quad = None
        self.scan_axis = (1.,0.)
        self.scan_aperture = 0.
        scanner_metadata=json.loads((folder/'assets/scanner-mri.json').read_text())
        self.scan_slice_count=len(scanner_metadata['coronal_indices'])
        self.single_saved = None
        self.last_angle = None
        self.roll = 0.
        self.dial_remainder = 0.
        self.stage_target = self.stage = 0.
        self.detail_target = self.detail = 0.
        self.hud = np.zeros((720,1280,4), np.uint8)
        self.blank = np.full((720,1280,3),18,np.uint8)

    def observe(self, packet, now):
        face = self.face_geometry(packet.get('face'))
        if face is not None:
            if self.face is None or now-self.last_face > .5:
                self.face = face
            else:
                self.face += (face-self.face) * (1.-exp(-(now-self.last_face)/.065))
            self.last_face = now
        values = packet.get('hands', ())
        sides = packet.get('handSides', ())
        self.hands = {}
        for index, values in enumerate(values):
            points = np.asarray(values, np.float32)
            if points.shape != (21,3) or not np.isfinite(points).all():
                continue
            observed = sides[index] if index < len(sides) else None
            side = {'left':'right', 'right':'left'}.get(observed)
            if side is None:
                side = 'right' if points[0,0] < .5 else 'left'
            hand = self.read_hand(points, *SIZE, side)
            if hand is not None:
                self.hands[side] = (points, hand)
        self.last_hands=now
        both=len(self.hands)==2
        if both:
            if not self.twohand:
                self.single_saved=(self.stage_target,self.detail_target)
            self.twohand=True
            self.last_angle=None
            self.dial_remainder=0.
            fingers=np.vstack([points[[4,8],:2]*SIZE for points,_ in self.hands.values()])
            hull=cv2.convexHull(fingers.astype(np.float32)).reshape(-1,2)
            gaps=[np.linalg.norm((points[4,:2]-points[8,:2])*SIZE) for points,_ in self.hands.values()]
            self.scan_quad=hull if len(hull)==4 else None
            self.scan_aperture=float(smooth((min(gaps)-8.)/30.)) if len(hull)==4 else 0.
            anchors=fingers.reshape(2,2,2).mean(axis=1)
            left,right=anchors[np.argsort(anchors[:,0])]
            span=right-left
            span_length=float(np.linalg.norm(span))
            if span_length>1.:
                self.scan_axis=span/span_length
            return
        if self.twohand:
            self.twohand=False
            self.last_angle=None
            self.dial_remainder=0.
            if self.single_saved is not None:
                self.stage_target,self.detail_target=self.single_saved
            return
        right = self.hands.get('right')
        if right is not None:
            points, hand = right
            axis = (points[[5,9,13],:2].mean(axis=0) - points[0,:2]) * SIZE
            angle = atan2(float(axis[1]), float(axis[0]))
            if not hand.fist and points[[0,5,9,13],2].min() > .25:
                if self.last_angle is not None and now-self.last_right < .28:
                    delta = atan2(sin(angle-self.last_angle), cos(angle-self.last_angle))
                    if abs(delta) < .65:
                        self.dial_remainder += delta
                        if abs(self.dial_remainder) >= STEP_ANGLE:
                            direction = 1 if self.dial_remainder > 0. else -1
                            self.stage_target = float(np.clip(round(self.stage_target)+direction,0,3))
                            self.dial_remainder -= direction*STEP_ANGLE
                            # Reaching an end stop never stores extra rotation.
                            if self.stage_target in (0.,3.):
                                self.dial_remainder = 0.
                        self.roll += delta
                if self.last_angle is None:
                    self.dial_remainder = 0.
                self.last_angle = angle
                self.last_right = now
            else:
                self.last_angle = None
        else:
            self.last_angle = None
        left = self.hands.get('left')
        if left is not None:
            hand = left[1]
            if hand.openness is not None:
                self.detail_target = float(smooth((hand.openness-.09)/.85))
                self.last_left = now

    def track(self, image, now):
        if image is None:
            return
        if (self.tracker is None or not self.tracker.thread.is_alive()) and now >= self.next_attempt:
            self.next_attempt = now + 3.
            try:
                self.tracker = VisionTracker(self.helper)
            except OSError:
                self.tracker = None
        if self.tracker is None or not self.tracker.thread.is_alive():
            return
        if now-self.last_submit >= .03:
            small = cv2.resize(image, TRACK_SIZE, interpolation=cv2.INTER_AREA)
            self.tracker.send(cv2.cvtColor(small,cv2.COLOR_RGB2RGBA).tobytes(),now)
            self.last_submit = now
        stamp, packet = self.tracker.latest
        if stamp > self.last_observation and now-stamp < .24 and packet:
            self.last_observation = stamp
            self.observe(packet, stamp)

    def weights(self, now):
        if not self.twohand and now-self.last_left > .65:
            self.detail_target = 0.
        dt = float(np.clip(now-self.last_frame, .001, .10))
        self.last_frame = now
        scanning=1. if self.twohand and now-self.last_hands<.35 else 0.
        self.scan_mix+=(scanning-self.scan_mix)*(1.-exp(-dt/.13))
        detent = round(self.stage_target)
        target = detent if abs(self.stage_target-detent) < .075 else self.stage_target
        self.stage += (target-self.stage)*(1.-exp(-dt/.14))
        self.detail += (self.detail_target-self.detail)*(1.-exp(-dt/.16))
        macro = 1.-smooth(self.detail/.48)
        pyramidal = smooth(self.detail/.48) * (1.-smooth((self.detail-.59)/.38))
        neuron = smooth((self.detail-.59)/.38)
        stages = np.maximum(0., 1.-np.abs(np.arange(4)-self.stage)) * macro
        return stages, float(pyramidal), float(neuron)

    def update(self, root, now):
        stages, pyramidal, neuron = self.weights(now)
        visibility = float(np.clip((.70-(now-self.last_face))/.25,0.,1.))
        x,y,eyes,roll,yaw,pitch,width = self.face if self.face is not None else (640.,360.,96.,0.,0.,0.,220.)
        scale = float(max(eyes/.586, width*.93/1.34) * root.par.Headscale.eval())
        camera = root.op('head_camera')
        camera.par.fov = degrees(2.*atan(.095*1280./(2.*scale)))
        camera.par.winx = .5-float(x)/1280.
        camera.par.winy = float(y)/720.-.5
        bone, brain, vent, fibers = stages
        # Opening the cortical shell exposes the intact colored structures below.
        peel=float(smooth((abs(yaw)+abs(pitch)*.40)/.48))
        weights = dict(skull=.72*bone,
                       brain_L=.30*bone+.085*brain*(1.-peel),
                       brain_R=.38*bone+.085*brain*(1.-peel),
                       cerebellum=.74*brain, brainstem=.90*brain,
                       thalamus=brain, striatum=brain, hippocampus=brain, amygdala=brain,
                       ventricles=vent+.22*brain,
                       fibers_lr=fibers, fibers_ap=fibers, fibers_si=fibers,
                       pyramidal=pyramidal, neuron=neuron)
        for name, opacity in weights.items():
            mesh = root.op(name)
            alpha = float(np.clip(opacity*(1. if name=='neuron' else visibility)*(1.-self.scan_mix),0.,1.))
            if name in ('brain_L','brain_R'):
                side=-1. if name=='brain_L' else 1.
                distance=side*float(brain)*(.28+.32*peel)
                mesh.par.tx=distance*cos(yaw)
                mesh.par.tz=-.642-distance*sin(yaw)
                mesh.par.ty=.096
            mesh.render = alpha > .008
            root.op(name+'_material').par.alphafront = alpha
            if name=='neuron':
                mesh.par.rx=8.*sin(now*.12)
                mesh.par.ry=12.*sin(now*.09)
                mesh.par.rz=3.*sin(now*.07)
            elif mesh.render:
                mesh.par.rx = degrees(-pitch)
                mesh.par.ry = degrees(yaw)
                mesh.par.rz = degrees(-roll)
        root.op('head_render').par.geometry = ' '.join(root.op(name).path for name in sorted(weights,key=lambda key:key in ('brain_L','brain_R')) if name!='neuron' and root.op(name).render)
        return stages, pyramidal, neuron


def instance(root):
    module = root.op('dial_source').module
    if not hasattr(module,'show'):
        module.show = AnatomyDial(Path(project.folder))
    return module.show


def camera_cook(node):
    show = instance(node.parent())
    image = get_camera(node.inputs[0], True)
    show.track(image, monotonic())
    node.copyNumpyArray(np.ascontiguousarray((image if image is not None else show.blank)[::-1]))


def pxy(xy):
    return tuple(np.rint(xy).astype(int))


def color(alpha=1.):
    return tuple(float(c*alpha) for c in (238,246,242,255))


def circle_arc(image, center, radius, angle, start, end, alpha=1., width=1):
    cv2.ellipse(image, pxy(center), (int(radius), int(radius*.76)), angle,
                start, end, color(alpha), width, cv2.LINE_AA)



BRANCH_GLYPHS = None

def compass_labels(image,center,radius,angle):
    global BRANCH_GLYPHS
    if BRANCH_GLYPHS is None:
        folder=Path(project.folder) if 'project' in globals() else Path(__file__).parent
        atlas=cv2.imread(str(folder/'assets/compass-branches.png'),cv2.IMREAD_GRAYSCALE)
        if atlas is None:
            return
        BRANCH_GLYPHS=[atlas[:,i*96:(i+1)*96] for i in range(12)]
    size=int(np.clip(radius*.29,12,23))
    for i,glyph in enumerate(BRANCH_GLYPHS):
        theta=(-90.+i*30.)*pi/180.
        local=np.float32((cos(theta)*radius*.98,sin(theta)*radius*.98*.76))
        turn=angle*pi/180.
        location=center+np.float32((local[0]*cos(turn)-local[1]*sin(turn),local[0]*sin(turn)+local[1]*cos(turn)))
        x,y=np.rint(location-size/2).astype(int)
        if x<0 or y<0 or x+size>image.shape[1] or y+size>image.shape[0]:
            continue
        alpha=cv2.resize(glyph,(size,size),interpolation=cv2.INTER_AREA).astype(np.float32)/255.*.79
        patch=image[y:y+size,x:x+size]
        ink=alpha[...,None]*np.float32((238,246,242,255))
        patch[:]=np.uint8(np.clip(patch.astype(np.float32)*(1.-alpha[...,None])+ink,0,255))


def fingerprint(image,center,radius,angle):
    # Stylized fingerprint ridges, not measured biometric data.
    rotation=np.float32(((cos(angle),-sin(angle)),(sin(angle),cos(angle))))
    for ridge in range(7):
        r=radius*(.20+ridge*.115)
        theta=np.linspace(-pi*.80,pi*1.03,64)
        x=r*np.cos(theta)+radius*.09*np.sin(theta*2.)
        y=r*1.28*np.sin(theta)+radius*.06*np.cos(theta*3.)
        local=np.stack((x,y),axis=1).astype(np.float32)
        trace=np.rint(local@rotation.T+center).astype(np.int32)
        cv2.polylines(image,[trace],False,color(.67 if ridge%3 else .83),1,cv2.LINE_AA)

def hand_marks(image, points, dial, phase, now):
    xy = points[:,:2]*SIZE
    center = xy[[0,5,9,13,17]].mean(axis=0)
    size = np.linalg.norm(xy[9]-xy[0])
    radius = float(np.clip(size*.58,27.,100.))
    axis = xy[[5,9,13]].mean(axis=0)-xy[0]
    angle = degrees(atan2(float(axis[1]),float(axis[0])))+90.
    for finger_index,chain in enumerate(FINGER_CHAINS):
        for first,second in zip(chain[:-1],chain[1:]):
            if min(points[first,2],points[second,2])>.22:
                a,b=xy[first],xy[second]
                direction=b-a
                length=max(float(np.linalg.norm(direction)),1.)
                normal=np.float32((-direction[1],direction[0]))/length
                offset=normal*(1.7+.45*sin(first*2.1))
                # Short, faint construction strokes accompany a precise primary line.
                cv2.line(image,pxy(a+direction*.16+offset),pxy(a+direction*.79+offset),color(.20),1,cv2.LINE_AA)
                cv2.line(image,pxy(a),pxy(b),color(.48),1,cv2.LINE_AA)
        for joint in chain[1:]:
            if points[joint,2]>.22:
                if joint%4:
                    cv2.circle(image,pxy(xy[joint]),1,color(.60),-1,cv2.LINE_AA)
    # Each broken ring has a distinct tempo; the central dial still tracks the hand.
    for segment in range(6):
        circle_arc(image,center,radius,angle,segment*60+5,segment*60+45,.65)
    for segment in range(3):
        circle_arc(image,center,radius*.43,angle+phase*60,segment*120+8,segment*120+92,.72)
    circle_arc(image,center,radius*.25,angle,15,330,.86)
    for segment in range(4):
        circle_arc(image,center,radius*1.22,angle-now*6.,segment*90+8,segment*90+50,.40)
    turn = phase*60. if dial else phase*240.
    for tick in range(36):
        theta = (tick*10.+angle+turn)*pi/180.
        start = center + (radius*.85)*np.float32((cos(theta), .76*sin(theta)))
        end = center + (radius*(1.10 if tick%3==0 else .98))*np.float32((cos(theta),.76*sin(theta)))
        cv2.line(image,pxy(start),pxy(end),color(.94 if tick%3==0 else .50),1,cv2.LINE_AA)
    pointer = (angle+turn-90.)*pi/180.
    end = center + radius*.78*np.float32((cos(pointer),.76*sin(pointer)))
    cv2.line(image,pxy(center),pxy(end),color(.94),1,cv2.LINE_AA)
    for tip in (8,16):
        if points[tip,2]>.22:
            direction=xy[tip]-xy[tip-1]
            theta=atan2(float(direction[1]),float(direction[0]))+pi/2.
            fingerprint(image,xy[tip],float(np.clip(radius*.23,9.,20.)),theta)
    compass_labels(image,center,radius,angle)
    label='ANATOMY' if dial else 'CELL SCALE'
    origin=pxy(center+(-radius*.77,radius*1.60))
    cv2.putText(image,label,origin,cv2.FONT_HERSHEY_SIMPLEX,.34,color(.83),1,cv2.LINE_AA)


def hud_cook(node):
    root=node.parent()
    show=instance(root)
    now=monotonic()
    stages,pyramidal,neuron=show.update(root,now)
    image=show.hud
    image.fill(0)
    if show.twohand:
        scanner_marks(image,show,now)
    else:
        for side,(points,hand) in show.hands.items():
            hand_marks(image,points,side=='right',show.stage if side=='right' else show.detail,now)
    title='Neuronal activity (simulated)' if neuron>.52 else 'Pyramidal Neuron' if pyramidal>.35 else TITLES[int(np.argmax(stages))]
    if show.face is not None and now-show.last_face<.65 and not show.twohand:
        x,y,eyes=show.face[:3]
        text_x=int(np.clip(x+max(eyes*1.2,135.),12,1010))
        text_y=int(np.clip(y-max(eyes*.5,48),30,655))
        cv2.putText(image,title,(text_x,text_y),cv2.FONT_HERSHEY_SIMPLEX,.42,color(.93),1,cv2.LINE_AA)
        if show.detail<.30:
            # Anatomical landmarks are display anchors in the registered model frame.
            labels=(('Frontal bone',(-.34,-.68)),('Orbit',(-.38,.04)),('Zygomatic bone',(-.56,.31)),('Mandible',(-.30,.88)))
            if stages[1]>.35:
                labels=(('Cerebral cortex',(-.38,-.70)),('Thalamus',(-.26,-.23)),('Hippocampus',(-.40,.04)),('Cerebellum',(-.58,.45)))
            elif stages[2]>.35:
                labels=(('Lateral ventricles',(-.26,-.43)),('Third ventricle',(-.10,-.19)),('Fourth ventricle',(-.18,.32)))
            elif stages[3]>.35:
                labels=(('White matter tracts',(-.36,-.48)),)
            r=show.face[3]
            for label,(u,v) in labels:
                anchor=np.float32((x,y))+eyes*np.float32((u*cos(r)-v*sin(r),u*sin(r)+v*cos(r)))
                endpoint=np.float32((np.clip(x-eyes*2.35,14,1040),anchor[1]))
                cv2.line(image,pxy(anchor),pxy(endpoint),color(.32),1,cv2.LINE_AA)
                cv2.circle(image,pxy(anchor),2,color(.72),-1,cv2.LINE_AA)
                cv2.putText(image,label,pxy(endpoint+(0,-5)),cv2.FONT_HERSHEY_SIMPLEX,.30,color(.80),1,cv2.LINE_AA)

    if neuron>.02 and not show.twohand:
        cv2.putText(image,'Animation: Neuro3DModels | Data: MICrONS | CC BY-NC-SA 4.0',
                    (20,699),cv2.FONT_HERSHEY_SIMPLEX,.35,color(.78*neuron),1,cv2.LINE_AA)
    node.copyNumpyArray(np.ascontiguousarray(image[::-1]))


def lens_cook(node):
    show=instance(node.parent())
    yy,xx=np.mgrid[:720,:1280].astype(np.float32)
    if show.face is not None:
        x,y,eyes,roll=show.face[:4]
        local=(xx-x)*cos(roll)+(yy-y)*sin(roll)
        half=1.-smooth((local+eyes*.10)/(max(eyes*.24,12.)))
    else:
        half=np.zeros_like(xx)
    mask=np.zeros((720,1280,4),np.float32)
    # Half-face window is exclusive to the skull detent.
    whole=float(smooth(show.stage))
    mask[...,0]=half*(1.-whole)+whole
    mask[...,1]=smooth(show.detail/.48)*(1.-show.scan_mix)
    mask[...,2]=smooth((show.detail-.59)/.38)*(1.-show.scan_mix)
    # Alpha carries anatomy-stage color strength to the compositor.
    mask[...,3]=float(smooth(show.stage))
    node.copyNumpyArray(np.ascontiguousarray(mask[::-1]))


def scanner_marks(image,show,now):
    if show.scan_quad is None or show.scan_aperture<.01:
        return
    quad=show.scan_quad
    alpha=show.scan_mix*show.scan_aperture
    cv2.polylines(image,[np.rint(quad).astype(np.int32)],True,color(.68*alpha),1,cv2.LINE_AA)
    for corner in quad:
        cv2.circle(image,pxy(corner),3,color(.83*alpha),1,cv2.LINE_AA)
    top=quad[np.argmin(quad[:,1])]
    label='MRI / SCAN WINDOW'
    if show.face is not None and now-show.last_face<.70:
        _,_,_,index=scanner_registration(show)
        label=f'MRI / {round(index)+1:03d} OF {show.scan_slice_count:03d}'
    cv2.putText(image,label,pxy(top+(8,-12)),cv2.FONT_HERSHEY_SIMPLEX,.36,color(.80*alpha),1,cv2.LINE_AA)
    cv2.putText(image,'MNI152 T1w / TemplateFlow',pxy(top+(8,5)),cv2.FONT_HERSHEY_SIMPLEX,.28,color(.52*alpha),1,cv2.LINE_AA)


def scanner_registration(show):
    x,y,eyes,roll,_,_,width=show.face
    scale=max(eyes,width*.40)/76.
    scale_down=scale*.80
    down=np.float32((-sin(roll),cos(roll)))
    head_center=np.float32((x,y))-down*(51.*scale_down)
    offset=float(np.dot(show.scan_quad.mean(axis=0)-head_center,down))/scale_down
    # A sweep spanning the head reaches both ends of the original MRI stack.
    fraction=float(np.clip((offset+110.)/220.,0.,1.))
    return scale,scale_down,head_center,fraction*(show.scan_slice_count-1)


def scanner_state_cook(node):
    show=instance(node.parent())
    now=monotonic()
    data=np.zeros((1,8,4),np.float32)
    quad=show.scan_quad
    if quad is not None:
        data[0,:4,:2]=quad
    if show.face is not None and quad is not None:
        x,y,_,roll,yaw,pitch,_=show.face
        scale,scale_down,head_center,index=scanner_registration(show)
        head_overlap=cv2.pointPolygonTest(quad,tuple(map(float,head_center)),True)
        proximity=float(smooth(1.+head_overlap/(95.*scale_down)))
        confidence=float(np.clip((.70-(now-show.last_face))/.25,0.,1.))
        data[0,4]=(x,y,cos(roll),sin(roll))
        data[0,5]=(scale,scale_down,index,confidence*proximity)
        data[0,7,:2]=(yaw,pitch)
    data[0,7,2:]=show.scan_axis
    data[0,6]=(show.scan_mix,show.scan_aperture,show.scan_slice_count,float(quad is not None))
    node.copyNumpyArray(data)
