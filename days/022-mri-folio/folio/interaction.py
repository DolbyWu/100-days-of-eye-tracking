"""Open-palm trigger with edge-triggered pinch and an attached page slot."""
from math import exp
from typing import NamedTuple

import numpy as np


class Pose(NamedTuple):
    x: float
    y: float
    scale: float
    yaw: float = 0.
    pitch: float = 0.
    roll: float = 0.


class Hand(NamedTuple):
    point: np.ndarray
    gap: float
    palm_open: bool


def recognize_hand(points, width, height):
    pts = np.asarray(points)
    if pts.shape != (21,3) or pts[[0,4,8,9],2].min()<.25:
        return None
    xy = pts[:,:2]*(width,height)
    palm = np.linalg.norm(xy[0]-xy[9])
    if palm<height*.034:
        return None
    reach = np.linalg.norm(xy[[8,12,16,20]]-xy[0],axis=1)/palm
    fingers = pts[[8,12,16,20],2]>.27
    spread = np.linalg.norm(xy[8]-xy[20])/palm
    gap = np.linalg.norm(xy[4]-xy[8])/palm
    opened = np.count_nonzero((reach>1.48)&fingers)>=3 and spread>.70 and gap>.54
    return Hand((xy[4]+xy[8])*.5,float(gap),bool(opened))


def blend_pose(previous, observation, width, height, fit, offset, dt):
    eye_scale = observation['eyeSpan']/.586
    box_scale = observation['boxWidth']/1.34
    scale = width*max(eye_scale,box_scale*.93)*fit
    target = np.array((observation['eyeX']*width+offset[0]*scale,
                       observation['eyeY']*height+offset[1]*scale,scale,
                       np.clip(observation['yaw'],-1.03,1.03),
                       np.clip(-observation['pitch'],-.54,.54), -observation['roll']))
    if previous is not None:
        target = previous+(target-previous)*(1-exp(-max(.01,dt)*21))
    return Pose(*target)


class Folio:
    def __init__(self):
        self.started = None
        self.launch = None
        self.palm_since = None
        self.pinched = False
        self.slot = None
        self.pointer = None
        self.destination = None
        self.pulled_at = None
        self.hover = None
        self.last_hand = None
        self.holding = False

    def trigger(self,now,pose):
        if self.started is None:
            self.started,self.launch = now,pose

    def age(self,now):
        return None if self.started is None else max(0.,now-self.started)

    def track(self,now,hands,pose,homes):
        if self.started is None:
            if pose is not None and any(hand.palm_open for hand in hands):
                if self.palm_since is None:
                    self.palm_since = now
                elif now-self.palm_since >= .095:
                    self.trigger(now,pose)
            else:
                self.palm_since = None
            return
        if self.age(now)<2.05:
            return
        if not hands:
            if self.last_hand is not None and now-self.last_hand>.27:
                self.release(homes)
                self.pinched,self.pointer,self.hover = False,None,None
            return
        if self.pointer is None:
            hand = min(hands,key=lambda candidate:candidate.gap)
        else:
            hand = min(hands,key=lambda candidate:np.linalg.norm(candidate.point-self.pointer))
        self.pointer,self.last_hand = hand.point,now
        if self.slot is not None:
            near = self.slot if np.linalg.norm(hand.point-self.destination)<78 else None
        elif pose is not None and homes:
            index = min(homes,key=lambda i:np.min(np.linalg.norm(homes[i]-hand.point,axis=1)))
            distance = np.min(np.linalg.norm(homes[index]-hand.point,axis=1))
            near = index if distance<max(25,pose.scale*.31) else None
        else:
            near = None
        self.hover = near
        if self.holding:
            self.destination = hand.point.copy()
        if hand.gap<.29 and not self.pinched:
            self.pinched = True
            if near is not None:
                self.slot,self.holding,self.destination = near,True,hand.point.copy()
                self.pulled_at = now
        elif hand.gap>.54 and self.pinched:
            self.pinched = False
            self.release(homes)

    def release(self, homes):
        if not self.holding:
            return
        self.holding = False
        if self.slot in homes and np.min(np.linalg.norm(homes[self.slot]-self.destination,axis=1))<29:
            self.slot,self.destination,self.pulled_at = None,None,None
