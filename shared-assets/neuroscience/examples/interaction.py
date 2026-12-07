"""Small session adapter for surface-mapped gaze, blink counters and hand controls."""
from collections import deque
from math import hypot, isfinite


class Interaction:
    def __init__(self, slice_count=17, fixation_seconds=.27, radius=.045):
        if slice_count < 1 or fixation_seconds <= 0 or radius <= 0:
            raise ValueError('Invalid interaction settings')
        self.slice_count = slice_count
        self.fixation_seconds = fixation_seconds
        self.radius = radius
        self.samples = deque(maxlen=60)
        self.anchor = None
        self.anchor_time = None
        self.timestamp = None
        self.last_contact = None
        self.last_blink = None
        self.slice_index = 0
        self.pulse_time = None

    def update(self, seconds, gaze=None, *, surface_valid=True, blink_count=None, hand=None):
        if not isfinite(seconds) or self.timestamp is not None and seconds < self.timestamp:
            raise ValueError('Use finite monotonic time in seconds')
        self.timestamp = seconds
        point = None
        if surface_valid and gaze is not None and len(gaze) == 2:
            if all(isfinite(value) and 0 <= value <= 1 for value in gaze):
                point = tuple(gaze)
        if point is not None:
            if (self.anchor is None or seconds - self.last_contact[0] > .15 or
                    hypot(point[0] - self.anchor[0], point[1] - self.anchor[1]) > self.radius):
                self.anchor = point
                self.anchor_time = seconds
            self.samples.append((seconds, point))
            self.last_contact = seconds, point
        else:
            self.anchor = None
        while self.samples and seconds - self.samples[0][0] > .8:
            self.samples.popleft()
        blink = blink_count is not None and self.last_blink is not None and blink_count > self.last_blink
        if blink_count is not None:
            self.last_blink = blink_count
        contact = point
        if contact is None and surface_valid and self.last_contact is not None and seconds - self.last_contact[0] < .36:
            contact = self.last_contact[1]
        if blink and contact is not None:
            self.slice_index = min(self.slice_count - 1, int(contact[0] * self.slice_count))
            self.pulse_time = seconds
        fixed = self.anchor is not None and seconds - self.anchor_time >= self.fixation_seconds
        aoi = ('left' if point[0] < .5 else 'right') if fixed else None
        safe_hand = hand is not None and all(isfinite(hand[key]) for key in ('yaw','spread'))
        return {'gaze': point, 'fixation': fixed, 'aoi': aoi, 'blink': blink,
                'trajectory': [p for _, p in self.samples], 'slice_index': self.slice_index,
                'pulse_age': (seconds - self.pulse_time) if self.pulse_time is not None else None,
                'yaw_degrees': float(hand['yaw']) if safe_hand else 0.,
                'explode': min(1., max(0., float(hand['spread']))) if safe_hand else 0.}
