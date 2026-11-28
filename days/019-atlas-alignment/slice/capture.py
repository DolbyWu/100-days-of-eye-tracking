"""Causal, session-aware blink capture. No TouchDesigner dependency."""
from copy import deepcopy
from math import isfinite


def finite(value):
    return isinstance(value, (int, float)) and isfinite(value)


class CaptureGate:
    def __init__(self, stale_s=.4, double_s=.65):
        self.stale_s = stale_s
        self.double_s = double_s
        self.first_blink = None
        self.first_state = None
        self.identity = None
        self.counter = None
        self.stamp = None
        self.cache = None
        self.last_arrival = None
        self.fresh = False
        self.suppress_until = -float('inf')
        self.reason = 'Waiting for valid gaze'

    def observe(self, packet, now, identity, enabled=True):
        """Call BEFORE computing this frame's blink pulse or regional emission."""
        self.fresh = False
        count, stamp = packet.get('blink'), packet.get('gaze_t')
        valid_count = finite(count) and count >= 0 and count == int(count)
        if not valid_count or not finite(stamp):
            self.cache = None
            self.counter = self.stamp = self.last_arrival = None
            self.reason = 'Missing blink counter or timestamp'
            return None
        key = (identity, packet.get('session'), bool(enabled))
        # Reconnect after a transport gap is a new baseline, not a new blink.
        gap = self.last_arrival is not None and now - self.last_arrival > self.stale_s
        advanced = self.stamp is None or stamp > self.stamp
        if gap and not advanced:
            self.cache = self.first_blink = self.first_state = None
            self.reason = 'Waiting for fresh source timestamp'
            return None
        changed = self.identity != key
        reset = self.counter is not None and (count < self.counter or stamp < self.stamp)
        if changed or reset or gap or self.counter is None:
            self.identity, self.counter, self.stamp = key, count, stamp
            self.last_arrival, self.fresh, self.cache = now, False, None
            self.first_blink = self.first_state = None
            self.reason = 'Baselined connection / counter'
            return None
        delta = count - self.counter
        increment = delta > 0
        if stamp > self.stamp or increment:
            self.last_arrival = now
            self.fresh = stamp > self.stamp
        self.counter, self.stamp = count, stamp
        if not enabled:
            self.cache = self.first_blink = self.first_state = None
            self.reason = 'Slice Mode off'
            return None
        if increment:
            saved = self.cache
            self.cache = None
            self.suppress_until = now + .20
            # A jump is not proof of two rapid blinks: do not infer missing timing.
            if delta != 1:
                self.first_blink = self.first_state = None
                self.reason = 'Skipped missed blink events'
                return None
            if self.first_blink is not None and 0 < now-self.first_blink <= self.double_s:
                snapshot = self.first_state
                self.first_blink = self.first_state = None
                self.reason = 'Double blink captured' if snapshot else 'Pair skipped: no pre-blink state'
                return deepcopy(snapshot)
            self.first_blink, self.first_state = now, None
            if saved is None or now - saved['observed_at'] > self.stale_s:
                self.reason = 'First blink: no fresh pre-blink state'
                return None
            if stamp - saved['source_timestamp_s'] > self.stale_s:
                self.reason = 'First blink: source time gap'
                return None
            self.first_state = deepcopy(saved)
            self.reason = 'First blink · waiting for second'
        return None

    def remember(self, packet, now, state, enabled=True, pulse=False):
        """Call AFTER updating normal emission, only for a fresh valid sample."""
        good = packet.get('valid') == 1 and all(finite(packet.get(k)) and 0 <= packet[k] <= 1 for k in ('gx', 'gy'))
        if not good:
            self.reason = 'Waiting for valid gaze'
            return  # retain the last pre-blink sample until its freshness expires
        if not enabled or not self.fresh or pulse or now < self.suppress_until:
            return
        self.cache = deepcopy(state)
        self.cache.update(observed_at=now, source_timestamp_s=packet['gaze_t'])
        self.reason = 'Armed · fresh pre-blink state'
