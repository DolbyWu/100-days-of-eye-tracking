"""Reversible face mask and single-hand pickup."""
from math import exp, tau
from typing import NamedTuple, Optional

import numpy as np


GRIP_CLOSED = .40
GRIP_OPEN = .59
ROTATION_GAP_MIN = .10
ROTATION_GAP_MAX = 1.17
PALM_CONTACT_SECONDS = .22
PALM_RELEASE_SECONDS = .25


class SkullHand(NamedTuple):
    point: np.ndarray
    pinch: Optional[float]
    fist: bool = False
    palm: bool = False
    palm_center: Optional[np.ndarray] = None
    openness: Optional[float] = None
    side: str = 'unknown'

    @property
    def anchor(self):
        return self.point if self.palm_center is None else self.palm_center


def skull_hand(values, width, height, side='unknown'):
    points = np.asarray(values,dtype=float)
    if points.shape != (21,3) or not np.isfinite(points).all():
        return None
    coords = points[:,:2]*(width,height)
    confidence = points[:,2]
    palm_length = np.linalg.norm(coords[0]-coords[9])
    if min(confidence[0],confidence[9])<.23 or palm_length<height*.025:
        return None
    tips = np.array([8,12,16,20])
    mcp,pip = tips-3,tips-2
    valid = np.minimum.reduce((confidence[tips],confidence[mcp],confidence[pip]))>.22
    reach = np.linalg.norm(coords[tips]-coords[0],axis=1)/palm_length
    curled = (reach<1.16) | (np.linalg.norm(coords[tips]-coords[mcp],axis=1)
                            < np.linalg.norm(coords[pip]-coords[mcp],axis=1)*.93)
    pinch = (float(np.linalg.norm(coords[4]-coords[8])/palm_length)
             if min(confidence[4],confidence[8])>.22 else None)
    index_tucked = np.linalg.norm(coords[8]-coords[9])<.56*palm_length
    fist = (np.count_nonzero(curled&valid)>=3 and bool(valid[0] and curled[0])
            and (pinch is None or pinch>GRIP_CLOSED or index_tucked))
    palm = (np.count_nonzero((reach>1.42)&valid)>=3
            and (pinch is None or pinch>GRIP_OPEN) and not fist)
    openness = None
    if np.count_nonzero(valid)>=3:
        chains = coords[(tips[valid,None]+(-3,-2,-1,0))]
        length = np.linalg.norm(np.diff(chains,axis=1),axis=2).sum(axis=1)
        straightness = np.linalg.norm(chains[:,3]-chains[:,0],axis=1)/np.maximum(1.,length)
        reach_score = np.clip((reach[valid]-1.22)/.49,0.,1.)
        bend_score = np.clip((straightness-.58)/.34,0.,1.)*np.clip((reach[valid]-1.14)/.52,0.,1.)
        bend_score *= confidence[tips[valid]-1]>.22
        openness = 0. if fist else float(np.clip(np.maximum(reach_score,bend_score).mean()/.86,0.,1.))
    return SkullHand((coords[4]+coords[8])*.5,pinch,fist,palm,(coords[0]+coords[9])*.5,openness,side)


class PalmReset:
    def __init__(self):
        self.contact_since = None
        self.release_since = None
        self.latched = False
        self.approaching = False

    @property
    def paused(self):
        return self.approaching or self.latched

    @staticmethod
    def palm(points,w,h):
        if points is None or points[[0,5,9,13,8,12,16],2].min()<.22:
            return None
        xy = points[:,:2]*(w,h)
        axis = xy[[5,9,13]].mean(axis=0)-xy[0]
        size = np.linalg.norm(axis)
        if size<h*.024:
            return None
        center = xy[[0,5,9,13]].mean(axis=0)
        tips = xy[[8,12,16]].mean(axis=0)
        direction = axis/size
        extension = (tips-center)@direction/size
        return center,tips,direction,size,extension

    def update(self,now,stamp,actions,w,h):
        self.approaching = False
        contact = False
        points = {hand.side:marks for hand,marks in actions}
        left,right = (self.palm(points.get(side),w,h) for side in ('left','right'))
        if left is not None and right is not None:
            size = (left[3]+right[3])*.5
            gap = np.linalg.norm(left[0]-right[0])/size
            tip_gap = np.linalg.norm(left[1]-right[1])/size
            aligned = left[2]@right[2]>.84 and min(left[4],right[4])>.60
            contact = aligned and gap<.97 and tip_gap<.76
            self.approaching = aligned and gap<1.65 and tip_gap<1.45

        if self.latched:
            open_hand = any(hand.palm or (hand.openness is not None and hand.openness>=.70)
                            for hand,_ in actions)
            if self.approaching or open_hand:
                self.release_since = None
            elif self.release_since is None:
                self.release_since = now
            elif now-self.release_since>=PALM_RELEASE_SECONDS:
                self.latched = False
                self.release_since = None
            return False

        if not contact or stamp is None:
            self.contact_since = None
        elif self.contact_since is None:
            self.contact_since = stamp
        elif stamp-self.contact_since>=PALM_CONTACT_SECONDS:
            self.latched = True
            self.contact_since = None
            return True
        return False


class SkullCycle:
    def __init__(self,rotation_factory,rotation_closed_gap,rotation_open_gap):
        self.phase = 'bare'
        self.changed = 0.
        self.origin = None
        self.object = None
        self.pending = None
        self.pending_at = 0.
        self.grip_offset = None
        self.grip_palm = None
        self.grip_target = None
        self.grip_updated = 0.
        self.opened_at = None
        self.cue = None
        self.quiet_until = 0.
        self.parked_openness = None
        self.parked_target = 0.
        self.parked_updated = 0.
        self.rotation_factory = rotation_factory
        self.rotation_closed_gap = rotation_closed_gap
        self.rotation_open_gap = rotation_open_gap
        self.rotation_span = tau/(1.-rotation_open_gap)
        self.rotation = None
        self.rotation_sample = None
        self.placement_yaw = None

    def set(self, phase, now):
        self.phase,self.changed,self.pending = phase,now,None

    def age(self,now):
        return max(0.,now-self.changed)

    def tick(self,now):
        if self.phase=='forming' and self.age(now)>.65:
            self.set('attached',now)
        if self.phase=='dissolving' and self.age(now)>1.66:
            self.set('bare',now)

    def force_form(self,now,head):
        if head is not None and self.phase not in ('carried','parked'):
            self.object = None
            self.parked_openness = None
            self.set('forming',now)

    def force_dissolve(self,now,head):
        if head is not None and self.phase in ('forming','attached'):
            self.origin = head
            self.set('dissolving',now)

    def pick_pose(self,head):
        return head if self.phase=='attached' else None

    def park(self,now):
        self.object = self.grip_target
        self.cue = None
        self.set('parked',now)
        self.parked_openness = self.parked_target = 0.
        self.parked_updated = now
        initial_yaw = self.placement_yaw = self.object.yaw
        self.rotation = self.rotation_factory(initial_yaw,initial_yaw,initial_yaw+self.rotation_span)
        self.rotation_sample = None
        # Show the opaque drop before a sustained open palm reveals the anatomy.
        self.quiet_until = now+.18

    def update_parked_opacity(self,now,hands):
        openness = max((hand.openness for hand in hands if hand.openness is not None
                        and (hand.fist or hand.pinch is None or hand.pinch>GRIP_CLOSED)),default=None)
        elapsed = now-max(self.parked_updated,self.quiet_until)
        self.parked_updated = now
        if openness is not None:
            self.parked_target = openness
        delta = self.parked_target-self.parked_openness
        self.parked_openness += delta*(1-exp(-16*elapsed))
        if abs(self.parked_target-self.parked_openness)<.008:
            self.parked_openness = self.parked_target

    def update_parked_yaw(self,now,stamp,hand,paused):
        if self.phase!='parked':
            return
        control = self.rotation
        if (now<self.quiet_until or paused
                or hand is None or hand.side!='right' or hand.pinch is None):
            control.hold()
            self.rotation_sample = None
            return
        previous = self.rotation_sample
        if stamp==previous:
            return
        gap = float(np.clip((hand.pinch-ROTATION_GAP_MIN)/(ROTATION_GAP_MAX-ROTATION_GAP_MIN),0.,1.))
        if previous is None and gap<self.rotation_open_gap:
            return
        if (control.pinch_started is None
                and self.rotation_closed_gap<gap<self.rotation_open_gap):
            gap = self.rotation_open_gap
        if control.anchor is not None:
            origin_gap,origin_yaw = control.anchor
            # Keep the one-revolution range relative to the latest grip, across 180°.
            control.lower = origin_yaw-origin_gap*self.rotation_span
            control.upper = control.lower+self.rotation_span
        self.rotation_sample = stamp
        dt = 0. if previous is None else min(.25,max(0.,stamp-previous))
        self.object = self.object._replace(yaw=control.update(gap,stamp,dt))

    def carry(self,now,hands):
        hand = min(hands,key=lambda candidate:np.linalg.norm(candidate.anchor-self.grip_palm),
                   default=None)
        if hand is not None and np.linalg.norm(hand.anchor-self.grip_palm)>max(100.,self.object.scale*.75):
            hand = None
        if hand is None or hand.pinch is None:
            if now-self.grip_updated>.26:
                self.park(now)
            return

        self.grip_palm = hand.anchor.copy()
        if hand.pinch>=GRIP_OPEN:
            if self.opened_at is None:
                self.opened_at = now
            elif now-self.opened_at>.045:
                self.park(now)
            return

        self.opened_at = None
        x,y = hand.point+self.grip_offset
        self.grip_target = self.object._replace(x=x,y=y)
        alpha = 1-exp(-32*max(.008,min(.08,now-self.grip_updated)))
        self.object = self.object._replace(x=self.object.x+(x-self.object.x)*alpha,
                                           y=self.object.y+(y-self.object.y)*alpha)
        self.grip_updated = now
        self.cue = hand.point

    def update(self,now,hands,head,hit=None):
        self.tick(now)
        if self.phase=='carried':
            self.carry(now,hands)
            return

        self.cue = None
        if now<self.quiet_until:
            self.pending=None
            return
        resting = self.pick_pose(head)
        grip = None
        if resting is not None and hit is not None:
            on_skull = [hand for hand in hands if hand.pinch is not None
                        and not hand.fist and hit(hand.point)]
            hand = min(on_skull,key=lambda candidate:candidate.pinch,default=None)
            if hand is not None:
                if hand.pinch<GRIP_OPEN:
                    self.cue = hand.point
                if hand.pinch<=GRIP_CLOSED:
                    grip=hand
        fists = any(h.fist for h in hands)
        palms = any(h.palm for h in hands)
        if grip is not None:
            wanted = 'carry'
        elif self.phase=='parked':
            self.update_parked_opacity(now,hands)
            self.pending = None
            return
        elif head is not None and self.phase in ('bare','dissolving') and fists and not palms:
            wanted = 'form'
        elif head is not None and self.phase in ('attached','forming') and palms and not fists:
            wanted = 'dissolve'
        else:
            self.pending=None
            return
        if self.pending!=wanted:
            self.pending,self.pending_at=wanted,now
            return
        if now-self.pending_at<(.06 if wanted=='carry' else .105):
            return
        if wanted=='carry':
            self.grip_offset=np.array(resting[:2])-grip.point
            self.grip_palm=grip.anchor.copy()
            self.grip_target=self.object=resting
            self.grip_updated=now
            self.opened_at=None
            self.set('carried',now)
        elif wanted=='form':
            self.force_form(now,head)
        else:
            self.force_dissolve(now,head)
