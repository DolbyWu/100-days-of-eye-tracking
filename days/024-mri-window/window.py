"""Live fingertip masks, head registration and Day 23 oscilloscope traces."""
from base64 import b64decode
from math import atan, cos, degrees, exp, sin
from pathlib import Path
from runpy import run_path
from time import monotonic

import cv2
import numpy as np

SIZE = np.float32((1280, 720))
CORONAL_LEVELS = np.arange(-96, 96, 3)
ATLAS_COLUMNS = 8
TILE = 160
SLICE_SIZE = 158
SOURCE_PLANE_SIZE = 193
FINGER_PAIRS = ((4, 8), (8, 16), (12, 20))
STATE_WIDTH = 21
MATTE_SIZE = (320, 180)
SKULL_EYES = (0., -.096, .642)


def hand_geometry(hands):
    if len(hands) != 2:
        return None
    points = np.asarray(hands, dtype=np.float32)
    if points.shape != (2, 21, 3) or not np.isfinite(points).all():
        return None
    xy = points[..., :2] * SIZE
    palm = np.linalg.norm(xy[:, 9] - xy[:, 0], axis=1)
    confidence = points[..., 2]
    valid_palm = (confidence[:, (0, 9)].min(axis=1) >= .22) & (palm > 9.)
    mean_palm = float(palm[valid_palm].mean()) if valid_palm.any() else None
    thumb_length = np.linalg.norm(np.diff(xy[:, 1:5], axis=1), axis=-1).sum(axis=1)
    thumb_reach = np.linalg.norm(xy[:, 4] - xy[:, 1], axis=1) / np.maximum(thumb_length, 1.)
    thumb_spread = np.linalg.norm(xy[:, 4] - xy[:, 5], axis=1)
    extended = {4: (thumb_reach >= .69) & (thumb_spread >= .50 * palm) &
                   (confidence[:, 1:5].min(axis=1) >= .17) & valid_palm}
    for tip in (8, 12, 16, 20):
        chain = xy[:, tip - 3:tip + 1]
        length = np.linalg.norm(np.diff(chain, axis=1), axis=-1).sum(axis=1)
        straight = np.linalg.norm(chain[:, -1] - chain[:, 0], axis=1) / np.maximum(length, 1.)
        reach = np.linalg.norm(xy[:, tip] - xy[:, 0], axis=1) / np.maximum(palm, 1.)
        extended[tip] = ((straight >= .73) & (reach >= 1.34) & (length > 6.) &
                         (confidence[:, tip - 3:tip + 1].min(axis=1) >= .17) & valid_palm)

    corners, strengths = [], []
    for first, second in FINGER_PAIRS:
        valid = confidence[:, (first, second)].min() >= .22
        if not valid:
            corners.append(None)
            strengths.append(0.)
            continue
        pair = xy[:, (first, second)].copy()
        gap = np.linalg.norm(pair[:, 1] - pair[:, 0], axis=1)
        paired = np.column_stack((extended[first], extended[second]))
        opened = paired.all(axis=1) & (gap >= 6.)
        # Collapse the closed side to its extended fingertip, or to the midpoint of a pinch.
        for side in np.flatnonzero(~opened):
            straight_tips = pair[side, paired[side]]
            pair[side] = (straight_tips if len(straight_tips) else pair[side]).mean(axis=0)
        corners.append(pair)
        strengths.append(float(opened.any()))
    return corners, strengths, mean_palm


def face_geometry(face):
    fields = ('eyeX', 'eyeY', 'eyeSpan', 'roll', 'yaw', 'pitch', 'boxWidth')
    if not face or any(key not in face for key in fields):
        return None
    x, y, span, roll, yaw, pitch, width = (float(face[key]) for key in fields)
    if not np.isfinite((x, y, span, roll, yaw, pitch, width)).all() or not .018 <= span <= .45:
        return None
    return np.float32((x * SIZE[0], y * SIZE[1], span * SIZE[0], roll,
                       np.clip(yaw, -1.12, 1.12), np.clip(pitch, -.70, .70), width * SIZE[0]))


class MRIWindow:
    def __init__(self):
        self.clear_hands()
        self.face = None
        self.person = np.zeros(MATTE_SIZE[::-1], dtype=np.uint8)
        self.last_face = self.last_person = -float('inf')
        self.state = np.zeros((1, STATE_WIDTH, 4), dtype=np.float32)

    def clear_hands(self):
        self.tips = [None] * 3
        self.strengths = np.zeros(3, dtype=np.float32)
        self.palm_span = 0.
        self.last_hands = -float('inf')

    def observe(self, packet, now):
        hands = hand_geometry(packet.get('hands', ()))
        if hands is not None:
            by_mode, strengths, palm_span = hands
            gap = now - self.last_hands
            weight = 1. if gap > .24 else 1. - exp(-gap / .038)
            for mode, tips in enumerate(by_mode):
                old = self.tips[mode]
                if tips is None:
                    continue
                if old is None or weight == 1.:
                    self.tips[mode] = tips
                else:
                    if np.sum((tips[::-1] - old)**2) < np.sum((tips - old)**2):
                        tips = tips[::-1]
                    old += (tips - old) * weight
            self.strengths += (np.asarray(strengths) - self.strengths) * weight
            if palm_span is not None:
                self.palm_span += (palm_span - self.palm_span) * weight
            self.last_hands = now

        face = face_geometry(packet.get('face'))
        if face is not None:
            gap = now - self.last_face
            if self.face is None or gap > .48:
                self.face = face
            else:
                self.face += (face - self.face) * (1. - exp(-gap / .070))
            self.last_face = now

        mask = packet.get('person')
        if mask is not None:
            width, height = mask['width'], mask['height']
            pixels = np.frombuffer(b64decode(mask['pixels']), dtype=np.uint8)
            if width > 0 and height > 0 and len(pixels) == width * height:
                self.person = cv2.resize(pixels.reshape(height, width), MATTE_SIZE, interpolation=cv2.INTER_LINEAR)
                self.last_person = now

    def render_state(self, now):
        data = self.state[0]
        data.fill(0.)
        data[18, :2] = now % 60., np.clip((.36 - (now - self.last_person)) / .16, 0., 1.)
        hand_age = now - self.last_hands
        visibility = np.clip((.22 - hand_age) / .085, 0., 1.)
        if visibility > 0.:
            for mode, (tips, strength) in enumerate(zip(self.tips, self.strengths)):
                if tips is None or strength < .02:
                    continue
                flat = tips.reshape(4, 2).copy()
                for side in (0, 2):
                    if np.linalg.norm(flat[side] - flat[side + 1]) < 6.:
                        flat[side:side + 2] = flat[side:side + 2].mean(axis=0)
                polygon = cv2.convexHull(flat).reshape(-1, 2)
                area = cv2.contourArea(polygon)
                if len(polygon) < 3 or area < 10.:
                    continue
                offset = 5 * mode
                data[offset:offset + len(polygon), :2] = polygon
                alpha = visibility * strength * np.clip((area - 10.) / 140., 0., 1.)
                data[offset + 4, :2] = len(polygon), alpha
                if mode == 0:
                    centers = tips.mean(axis=1)
                    left, right = centers[np.argsort(centers[:, 0])]
                    span = np.linalg.norm(right - left)
                    if span > 1.:
                        data[19, :2] = centers.mean(axis=0)
                        data[19, 2:] = (right - left) / span
                        data[20, 0] = np.clip(span / 7.5, 54., 104.)

        if self.face is not None:
            x, y, eyes, roll, yaw, pitch, box_width = self.face
            relative = self.palm_span / eyes if self.palm_span > 0. else .90
            depth = np.clip(42. + 48. * (relative - .90), 10., 75.)
            confidence = np.clip((.61 - (now - self.last_face)) / .26, 0., 1.)
            scale = max(eyes, box_width * .40) / 76.
            data[15] = x, y, cos(roll), sin(roll)
            data[16] = scale, scale * .80, depth, confidence
            data[17] = yaw, pitch, roll, max(eyes / .586, box_width * .93 / 1.34)
        return self.state


class Oscilloscope:
    """Use Day 23's geometry, exact paths, stroke seeds and pulse renderer."""
    def __init__(self, folder):
        prior = folder.parent / '023-unfolding-neural-film'
        self.geom = run_path(str(prior / 'geometry.py'))
        self.ink = run_path(str(prior / 'marks.py'), init_globals=self.geom)
        self.paths = self.ink['film_paths']()
        self.clear()
        self.image = np.zeros((720, 1280, 4), dtype=np.uint8)
        v = self.geom['TIP_SLOTS']
        self.fingers = np.column_stack((np.repeat((-1., 1.), len(v)), np.tile(v, (2, 1))))

    def clear(self):
        self.cage = self.target = self.identity = None
        self.last_seen = self.last_frame = -float('inf')
        self.visibility = 0.

    def observe(self, hands, stamp):
        pose = self.geom['hand_pair'](hands, self.identity if stamp - self.last_seen < .65 else None)
        if pose is None:
            return
        self.target, self.identity = pose
        self.last_seen = stamp

    def draw(self, now):
        im = self.image
        im.fill(0)
        dt = np.clip(now - self.last_frame, .001, .13)
        self.last_frame = now
        if self.target is None or now - self.last_seen >= .27:
            self.visibility *= exp(-dt / .15)
            return im
        if self.cage is None or self.visibility < .035:
            self.cage = self.target.copy()
        else:
            speed = np.linalg.norm(self.target[:, 0] - self.cage[:, 0], axis=1).mean()
            weight = 1. - exp(-dt / max(.016, .105 / (1. + speed * .03)))
            self.cage += (self.target - self.cage) * weight
        self.visibility += (1. - self.visibility) * (1. - exp(-dt / .08))
        ink = self.ink
        project = self.geom['project_points']
        anchors = self.geom['cage_anchor']
        for path, opacity, amount, stroke in self.paths:
            stroke.draw(im, project(anchors(self.cage, path)), now, ink['WIRE'],
                        opacity * self.visibility, amount, ink['PULSE'], True)
        for p in project(anchors(self.cage, self.fingers)):
            cv2.circle(im, ink['point'](p), 3, ink['rgba'](ink['WIRE'], .58 * self.visibility), 1, cv2.LINE_AA)
            cv2.circle(im, ink['point'](p), 1, ink['rgba'](ink['PULSE'], .76 * self.visibility), -1, cv2.LINE_AA)
        return im


class LiveWindow:
    def __init__(self, folder):
        self.helper = folder / 'track'
        self.tracker = None
        self.next_attempt = 0.
        self.last_submit = self.last_observation = -float('inf')
        self.model = MRIWindow()
        self.lines = Oscilloscope(folder)
        self.archive = MRIArchive(folder, self.lines)
        self.blank = np.full((720, 1280, 3), 18, np.uint8)

    def observe(self, packet, stamp):
        hands = packet.get('hands', ())
        if self.archive.observe_hands(hands, stamp):
            self.model.clear_hands()
            self.lines.clear()
        if self.archive.palm_reset.paused:
            return
        self.model.observe(packet, stamp)
        self.lines.observe(hands, stamp)

    def track(self, frame, now):
        if frame is None:
            return
        if (self.tracker is None or not self.tracker.thread.is_alive()) and now >= self.next_attempt:
            self.next_attempt = now + 3.
            try:
                self.tracker = VisionTracker(self.helper)
            except OSError:
                self.tracker = None
        if self.tracker is None or not self.tracker.thread.is_alive():
            return
        if now - self.last_submit >= .03:
            small = cv2.resize(frame, TRACK_SIZE, interpolation=cv2.INTER_AREA)
            self.tracker.send(cv2.cvtColor(small, cv2.COLOR_RGB2RGBA).tobytes(), now)
            self.last_submit = now
        stamp, packet = self.tracker.latest
        if stamp > self.last_observation and now - stamp < .24 and packet:
            self.last_observation = stamp
            self.observe(packet, stamp)


def window_instance(owner):
    module = owner.op('window_source').module
    if not hasattr(module, 'show'):
        module.show = LiveWindow(Path(project.folder))
    return module.show


def camera_cook(node):
    show = window_instance(node.parent())
    frame = get_camera(node.inputs[0], True)
    show.track(frame, monotonic())
    node.copyNumpyArray(np.ascontiguousarray((frame if frame is not None else show.blank)[::-1]))


def state_cook(node):
    root = node.parent()
    show = window_instance(root)
    state = show.model.render_state(monotonic())
    data = state[0]
    skull = root.op('skull_mesh')
    skull.render = bool(data[9, 0] >= 3 and data[16, 3] > .01)
    if skull.render:
        x, y = data[15, :2]
        yaw, pitch, roll, scale = data[17]
        camera = root.op('skull_camera')
        camera.par.fov = degrees(2. * atan(.095 * 1280. / (2. * scale)))
        camera.par.winx = .5 - float(x) / 1280.
        camera.par.winy = float(y) / 720. - .5
        skull.par.rx = degrees(-pitch)
        skull.par.ry = degrees(yaw)
        skull.par.rz = degrees(-roll)
    node.copyNumpyArray(state)


def matte_cook(node):
    person = window_instance(node.parent()).model.person
    node.copyNumpyArray(np.ascontiguousarray(person[::-1, :, None]))


def scope_cook(node):
    image = window_instance(node.parent()).lines.draw(monotonic())
    node.copyNumpyArray(np.ascontiguousarray(image[::-1]))
