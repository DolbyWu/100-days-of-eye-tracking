"""Script DAT callback for surface-mapped Neon gaze and optional hand controls."""
import json
from time import monotonic

from interaction import Interaction

session = Interaction()
last_sample = None
last_point = None
last_received = None


def onCook(dat):
    global last_sample, last_point, last_received
    gaze = dat.parent().op('neon')
    hand = dat.parent().op('hand_controls')

    def read(operator, name):
        if operator is None:
            return None
        channel = operator[name]
        if channel is None:
            channel = operator['/' + name]
        return float(channel[0]) if channel is not None else None

    now = monotonic()
    stamp = read(gaze, 'gaze_t')
    if stamp is not None and abs(stamp) >= 2**20:
        stamp = read(gaze, 'clock')
    x, y = read(gaze, 'gx'), read(gaze, 'gy')
    mapped = read(gaze, 'surface_visible') == 1 and read(gaze, 'surface_on') == 1
    if stamp is not None and stamp != last_sample:
        last_sample = stamp
        last_received = now
        last_point = (x, 1. - y) if x is not None and y is not None else None
    point = last_point if (mapped and read(gaze, 'valid') == 1 and last_received is not None
                           and now-last_received < .20) else None
    yaw, spread = read(hand, 'yaw'), read(hand, 'spread')
    controls = {'yaw': yaw, 'spread': spread} if yaw is not None and spread is not None else None
    output = session.update(now, point, surface_valid=read(gaze, 'surface_visible') == 1,
                            blink_count=read(gaze, 'blink'), hand=controls)
    dat.text = json.dumps(output)
