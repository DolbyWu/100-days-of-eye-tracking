"""Two-palm latch for Day17. Distances are normalized to palm length."""
import numpy as np

CONTACT_HOLD = .14
RELEASE_WITHOUT_PAIR = .35
ASPECT = np.array([16/9, 1.])
PALM_JOINTS = [0, 5, 9, 13]
FINGERS = [8, 12, 16]


class SkullExplodeGesture:
    def __init__(self):
        self.active = False
        self.opened = False
        self.contact_since = None
        self.contact_used = False
        self.contact_gap = .55
        self.latest_stamp = None
        self.target = 0.
        self.amount = 0.
        self.centers = None
        self.last_pair_at = -np.inf
        self.approaching = False

    @property
    def controls_paused(self):
        if self.approaching or self.contact_since is not None:
            return True
        if self.active:
            return not self.opened
        return self.contact_used or self.amount > 0.

    @staticmethod
    def palm(hand):
        hand = np.asarray(hand)
        if hand.shape != (21,3) or not np.isfinite(hand).all():
            return None
        if np.min(hand[[0,5,9,13,8,12,16],2]) < .22:
            return None
        xy = hand[:,:2]*ASPECT
        axis = xy[[5,9,13]].mean(axis=0)-xy[0]
        size = np.linalg.norm(axis)
        if size < .035:
            return None
        center = xy[PALM_JOINTS].mean(axis=0)
        tips = xy[FINGERS].mean(axis=0)
        extension = (tips-center) @ (axis/size) / size
        return center, tips, axis/size, size, extension

    def update(self, hands, stamp, now, dt):
        pair = [self.palm(hands[side]) if side in hands else None for side in ('left','right')]
        self.centers = None
        self.approaching = False
        if all(p is not None for p in pair):
            left, right = pair
            size = (left[3]+right[3])*.5
            gap = np.linalg.norm(left[0]-right[0])/size
            tips = np.linalg.norm(left[1]-right[1])/size
            aligned = left[2] @ right[2] > .84 and min(left[4], right[4]) > .60
            if self.active:
                self.approaching = gap < 1.15 and aligned and tips < 1.05
            else:
                self.approaching = aligned and gap < 2.60 and tips < 2.40
            contact = aligned and gap < .97 and tips < .72
            self.centers = [tuple((1-p[0][0]/ASPECT[0],p[0][1])) for p in pair]
            if stamp != self.latest_stamp:
                self.latest_stamp = stamp
                self.last_pair_at = now
                if contact:
                    if self.contact_since is None:
                        self.contact_since = now
                    if not self.contact_used and now-self.contact_since >= CONTACT_HOLD:
                        self.contact_used = True
                        if not self.active:
                            self.active = True
                            self.opened = False
                            self.contact_gap = gap
                        elif self.opened:
                            self.active = False
                            self.opened = False
                            self.target = 0.
                else:
                    self.contact_since = None
                    if gap > 1.20 or tips > 1.00:
                        self.contact_used = False
                if self.active:
                    distance = max(0.,gap-self.contact_gap-.15)
                    if distance > .42:
                        self.opened = True
                    self.target = float(np.clip(distance/3.9,0.,1.))
                    if contact:
                        self.target = 0.
        else:
            self.contact_since = None
            if not self.active and now-self.last_pair_at >= RELEASE_WITHOUT_PAIR:
                self.contact_used = False
        self.amount += (self.target-self.amount)*(-np.expm1(-dt/.12))
        if self.target == 0 and self.amount < .003:
            self.amount = 0.
        return self.amount
