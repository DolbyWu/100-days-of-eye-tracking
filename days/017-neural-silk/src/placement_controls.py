"""Independent quick-pinch switches for scale and rotation."""
from collections import deque
from math import exp

PINCH_CLOSED = .08
PINCH_OPEN = .17
MAX_PINCH_SECONDS = .36


class PlacementControl:
    def __init__(self, value, lower, upper):
        self.value = value
        self.lower = lower
        self.upper = upper
        self.anchor = None
        self.locked = False
        self.pinch_started = None
        self.armed = False
        self.recent_values = deque()

    def hold(self):
        self.anchor = None
        self.pinch_started = None
        self.armed = False
        self.recent_values.clear()

    def update(self, gap, now, dt):
        if self.pinch_started is not None:
            if gap < PINCH_OPEN:
                return self.value
            duration = now-self.pinch_started
            self.pinch_started = None
            if duration <= MAX_PINCH_SECONDS:
                if not self.locked and self.recent_values:
                    # Keep the pose from just before the fingers began to close.
                    self.value = self.recent_values[0][1]
                self.locked = not self.locked
            self.anchor = None
            self.recent_values.clear()
        elif self.armed and gap <= PINCH_CLOSED:
            self.pinch_started = now
            return self.value

        if gap >= PINCH_OPEN:
            self.armed = True
        if self.locked:
            return self.value

        if self.anchor is None:
            self.anchor = (gap, self.value)
        initial_gap, initial_value = self.anchor
        target = initial_value + (gap-initial_gap)*(self.upper-self.lower)
        target = max(self.lower,min(target,self.upper))
        self.value += (target-self.value)*(1-exp(-dt/.10))
        self.recent_values.append((now,self.value))
        while self.recent_values[0][0] < now-.085:
            self.recent_values.popleft()
        return self.value
