"""A strand becomes a study card before it can be inserted into the fixed brain."""
from math import hypot

import cv2
import numpy as np

STRAND_HOLD_SECONDS = .44
CARD_OPEN_SECONDS = .68
INSERT_ANIMATION = .47


class RealityGesture:
    def __init__(self):
        self.menu = ()
        self.presenter_open = False
        self.target = None
        self.target_pose = None
        self.target_points = None
        self.inserted = None
        self.finish_drag()

    def finish_drag(self):
        self.card = None
        self.point = None
        self.origin = None
        self.grip = None
        self.menu_anchor = None
        self.grab_offset = None
        self.pull_length = 0.
        self.tip_id = None
        self.last_seen = 0.
        self.grabbed_at = 0.
        self.complete_at = None
        self.opened_at = None
        self.progress = 0.
        self.release_at = None
        self.valid_drop = False

    def align_target(self, folder, pose, offset):
        if pose==self.target_pose:
            return
        if self.target_points is None:
            points = []
            directory = folder/'../020-visual-pathways/assets/atlas_meshes'
            for name in ('brain_L.obj','brain_R.obj'):
                with (directory/name).open() as mesh:
                    vertices = (line for line in mesh if line.startswith('v '))
                    points.extend(tuple(map(float,line.split()[1:4])) for index,line in enumerate(vertices)
                                  if index%70==0)
            self.target_points = np.float32(points)
        xy = project_pts(self.target_points,pose,rotate(pose),offset)[:,:2]
        self.target = cv2.convexHull(np.ascontiguousarray(xy))
        self.target_pose = pose

    def inside_brain(self,point):
        return self.target is not None and cv2.pointPolygonTest(
            self.target,(float(point[0]),float(point[1])),True)>=-8

    def follow_card(self,now,hands,w,h):
        palms = [(hand,marks) for hand,marks in hands
                 if hand.side=='left' and hand.openness is not None and hand.openness>=.76]
        presenter = min(palms,key=lambda pair:np.linalg.norm(pair[0].anchor-self.menu_anchor),default=None)
        if presenter is not None and np.linalg.norm(presenter[0].anchor-self.menu_anchor)<65:
            presenting_hand,marks = presenter
            self.menu_anchor = presenting_hand.anchor
            if marks[self.tip_id,2]>.22:
                self.origin = marks[self.tip_id,:2]*(w,h)
        candidates = [(np.linalg.norm(hand.anchor-self.grip),hand) for hand,_ in hands
                      if hand.side=='right' and hand.pinch is not None]
        nearest = min(candidates,key=lambda pair:pair[0],default=None)
        elapsed = now-self.last_seen
        tracking_radius = min(220.,145.+950.*elapsed)
        if nearest is None or nearest[0]>=tracking_radius:
            if elapsed>.26:
                self.finish_drag()
            return None,None
        hand = nearest[1]
        self.last_seen = now
        self.grip = hand.anchor
        if hand.pinch>=GRIP_OPEN:
            if self.release_at is None:
                self.release_at = now
            elif now-self.release_at>=.045:
                mode = self.card if self.valid_drop else None
                if mode is not None:
                    target = self.target[:,0].mean(0)
                    self.inserted = (mode,self.point,tuple(target),now)
                self.finish_drag()
                return hand,mode
            return hand,None
        self.release_at = None
        self.point = tuple(hand.point)
        if self.opened_at is None:
            # Calibrate the pull from the initial pinch using the presenting hand.
            distance = hypot(*(hand.point-self.origin-self.grab_offset))
            if distance<self.pull_length:
                self.complete_at = None
            elif self.complete_at is None:
                self.complete_at = now
            elif now-self.complete_at>=STRAND_HOLD_SECONDS:
                self.opened_at = now
        if self.opened_at is not None:
            fraction = min(1.,(now-self.opened_at)/CARD_OPEN_SECONDS)
            self.progress = fraction*fraction*(3.-2.*fraction)
        self.valid_drop = self.progress==1. and self.inside_brain(self.point)
        return hand,None

    def update(self,now,hands,parked,w,h,pull_scale):
        self.menu = ()
        self.presenter_open = False
        if not parked:
            self.finish_drag()
            return None,None
        candidates = [(hand,marks) for hand,marks in hands
                      if hand.side=='left' and hand.openness is not None and hand.openness>=.76
                      and (hand.pinch is None or hand.pinch>=GRIP_OPEN)]
        self.presenter_open = bool(candidates)
        if self.card is not None:
            return self.follow_card(now,hands,w,h)
        if not candidates:
            return None,None
        palm,marks = max(candidates,key=lambda pair:pair[0].openness)
        coords = marks[:,:2]*(w,h)
        tips = {key:(tip,coords[tip]) for tip,key in zip((4,8,12,16,20),STUDIES) if marks[tip,2]>.22}
        self.menu = tuple((key,STUDIES[key].label,tuple(point)) for key,(_,point) in tips.items())
        palm_length = np.linalg.norm(coords[0]-coords[9])
        radius = float(np.clip(palm_length*.47,21,34))
        for hand,_ in hands:
            if hand.side!='right' or hand.pinch is None or hand.pinch>GRIP_CLOSED or hand.fist:
                continue
            options = [(hypot(*(hand.point-point)),key) for key,(_,point) in tips.items()]
            distance,key = min(options,default=(float('inf'),None))
            if distance<=radius:
                self.card = key
                self.tip_id,self.origin = tips[key]
                self.point,self.grip,self.last_seen = tuple(hand.point),hand.anchor,now
                self.grab_offset = hand.point-self.origin
                palm_span = float(np.clip(palm_length,65.*w/1280,170.*w/1280))
                self.pull_length = palm_span*pull_scale
                self.grabbed_at = now
                self.menu_anchor = palm.anchor
                self.menu = ()
                return hand,None
        return None,None
