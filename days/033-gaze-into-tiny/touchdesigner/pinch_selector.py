"""Day 020 fingertip words and gesture tracking for the Mac camera panel."""

from math import cos, hypot, isfinite, sin
from time import monotonic


MODES = (
    ("tiny", "Tiny"), ("eeg", "EEG"), ("meg", "MEG"),
    ("fmri", "fMRI"), ("fnirs", "fNIRS"), ("ieeg", "iEEG"),
)
FINGERTIP_MODES = (
    ("thumbTip", "eeg"), ("indexTip", "meg"), ("middleTip", "fmri"),
    ("ringTip", "fnirs"), ("littleTip", "ieeg"),
)
PANEL = (16, 24, 33)
EDGE = (82, 103, 118)
WHITE = (231, 243, 248)
CYAN = (102, 226, 221)
YELLOW = (255, 231, 99)
WORD_SIZE = 18
HELD_SIZE = 20
KEY_DOT_RADIUS = 2.25
_KEY_DOT_GAP = 4.
_LEFT_TIP_GRACE_SECONDS = .22


def _measure(label, size):
    """Fallback bounds for callers without the camera's font renderer."""
    return len(label) * size * .65, size * .82


def _fit_word(x, y, label_w, label_h, width, height):
    half_w, half_h = label_w * .5, label_h * .5
    return (max(half_w + 5, min(width - half_w - 5, x)),
            max(half_h + 5, min(height - half_h - 5, y)))


def _word_bounds(x, y, size):
    half_w, half_h = size[0] * .5, size[1] * .5
    return x - half_w, y - half_h, x + half_w, y + half_h


def _overlap(first, second):
    l1, t1, r1, b1 = first
    l2, t2, r2, b2 = second
    return max(0., min(r1, r2) - max(l1, l2)) * max(0., min(b1, b2) - max(t1, t2))


def _distance(first, second):
    return hypot(first[0] - second[0], first[1] - second[1])


def _pixels(hand, width, height, confidence):
    points = {}
    for name, point in (hand or {}).get("points", {}).items():
        if len(point) < 2 or (len(point) > 2 and not confidence <= point[2] <= 1):
            continue
        x, y = point[:2]
        if 0 <= x <= 1 and 0 <= y <= 1:
            points[name] = x * (width - 1), y * (height - 1)
    return points


def _menu(points, height):
    """Reuse Day 020's three extended fingers and five tracked tips."""
    wrist, middle = points.get("wrist"), points.get("middleMCP")
    if wrist is None or middle is None:
        return {}, None
    palm = _distance(wrist, middle)
    dots = {mode: points.get(tip) for tip, mode in FINGERTIP_MODES}
    if dots["ieeg"] is None:
        dots["ieeg"] = points.get("pinkyTip")
    if palm <= height * .035 or any(point is None for point in dots.values()):
        return {}, None
    extended = sum(_distance(wrist, point) > 1.4 * palm for mode, point in dots.items() if mode != "eeg")
    return (dots, wrist) if extended >= 3 else ({}, None)


def _target(face, width, height):
    """Return a tracked drop area for the original, non-throw interaction."""
    if face is None:
        return None
    try:
        anchor_x, anchor_y, box_w, box_h = (float(face[key]) for key in ("x", "y", "width", "height"))
        eye_x = float(face.get("eyeX", anchor_x))
        eye_y = float(face.get("eyeY", anchor_y - .11 * box_h))
        yaw = float(face.get("yaw", 0.))
        roll = float(face.get("roll", 0.))
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if (not all(isfinite(value) for value in (eye_x, eye_y, box_w, box_h, yaw, roll))
            or not (0 <= eye_x <= 1 and 0 <= eye_y <= 1 and box_w > 0 and box_h > 0)):
        return None
    box_w, box_h = box_w * width, box_h * height
    shift = .37 * box_h
    center = (eye_x * width + sin(roll) * shift - sin(yaw) * box_w * .12,
              eye_y * height - cos(roll) * shift)
    radii = (max(25., min(.27 * width, .52 * box_w)), max(26., min(.34 * height, .39 * box_h)))
    return center, radii, roll


def _inside(point, target):
    if target is None or point is None:
        return False
    (cx, cy), (rx, ry), roll = target
    dx, dy = point[0] - cx, point[1] - cy
    cr, sr = cos(roll), sin(roll)
    return ((cr * dx + sr * dy) / rx) ** 2 + ((-sr * dx + cr * dy) / ry) ** 2 <= 1


class PinchSelector:
    """Offer fingertip words to the left hand and track right-hand throws invisibly."""

    def __init__(self, modes=MODES):
        self.modes = tuple(modes)
        self._labels = dict(self.modes)
        self._mode = self.modes[0][0]
        self._closed = False
        self._needs_open = True
        self._grab = None
        self._cursor = None
        self._pickup = None
        self._pickup_palm_length = None
        self._pull_anchor = None
        self._last_stretch = None
        self._dots = {}
        self._wrist = None
        self.held_key = None

    @property
    def grabbing(self):
        return self._grab

    def tab_rects(self, width, height):
        gap = 6
        slot = (width + gap) / len(self.modes)
        return tuple(
            (mode, (round(i * slot), 0, round(slot - gap), height))
            for i, (mode, _) in enumerate(self.modes)
        )

    def _pinched(self, hand, points, height):
        """Day 020 closes below .36 and opens above .62 palm lengths."""
        explicit = hand.get("pinch")
        if isinstance(explicit, bool):
            return explicit
        ratio = hand.get("pinchDistance")
        if ratio is None:
            wrist, middle = points.get("wrist"), points.get("middleMCP")
            if wrist is None or middle is None:
                return None
            palm = _distance(wrist, middle)
            if palm <= .035 * height:
                return None
            ratio = _distance(points["thumbTip"], points["indexTip"]) / palm
        if not isfinite(ratio) or ratio < 0:
            return None
        return ratio <= .62 if self._closed else ratio < .36

    def _clear_grab(self):
        self._grab = self._pickup = self._pull_anchor = self.held_key = None
        self._pickup_palm_length = self._last_stretch = None

    def _cancel(self):
        self._clear_grab()
        self._closed = False
        self._needs_open = True

    def update(self, hands, width, height, current_mode, face=None, *, target=None, now=None, measure=None):
        """Launch after a one-palm stretch, or release inside an explicit drop area.

        The picked-up hand's wrist-to-middle-knuckle span is a palm-length proxy
        measured in camera pixels. Stretch is the increase in fingertip-to-pinch
        distance since pickup, measured in the last valid held frame.
        """
        hands = hands or {}
        now = monotonic() if now is None else now
        measure = measure or _measure
        self._mode = current_mode if current_mode in self._labels else self.modes[0][0]
        palm_pull = face is None and target is None
        if target is None and not palm_pull:
            target = _target(face, width, height)
        left_points = _pixels(hands.get("left"), width, height, confidence=.23)
        dots, self._wrist = _menu(left_points, height)
        self._dots = {mode: point for mode, point in dots.items() if mode in self._labels}
        right = hands.get("right") or {}
        points = _pixels(right, width, height, confidence=.28)
        self._cursor = None

        thumb, index = points.get("thumbTip"), points.get("indexTip")
        if thumb is None or index is None:
            self._cancel()
            return None
        pinched = self._pinched(right, points, height)
        if pinched is None:
            self._cancel()
            return None
        self._cursor = ((thumb[0] + index[0]) / 2, (thumb[1] + index[1]) / 2)
        if not palm_pull and target is None:
            self._cancel()
            return None
        if pinched:
            if not self._needs_open and not self._closed:
                self._grab = self._hit_word(width, height, measure)
                if self._grab is not None:
                    self._pickup = self._cursor, self._dots[self._grab]
                    self._pickup_palm_length = _distance(left_points["wrist"], left_points["middleMCP"])
            if self._grab is not None:
                tip = next(name for name, mode in FINGERTIP_MODES if mode == self._grab)
                self._pull_anchor = left_points.get(tip)
                if self._pull_anchor is None and tip == "littleTip":
                    self._pull_anchor = left_points.get("pinkyTip")
                if self._pull_anchor is not None:
                    # Subtract the original gap, which can be nonzero when the
                    # word is picked up beside the fingertip rather than on it.
                    stretch = _distance(self._cursor, self._pull_anchor) - _distance(*self._pickup)
                    self._last_stretch = stretch, now
                self.held_key = self._place_held_key(width, height, measure)
            self._closed = True
            return None

        selected = None
        if self._grab is not None:
            if palm_pull:
                # Opening the pinch shifts the midpoint. Do not add that
                # movement to the visible stretch or treat tracking loss as release.
                if self._last_stretch is not None:
                    stretch, measured_at = self._last_stretch
                    if stretch + 1e-6 >= self._pickup_palm_length and now - measured_at <= _LEFT_TIP_GRACE_SECONDS:
                        selected = self._grab
            elif _inside(self._cursor, target):
                selected = self._mode = self._grab
        self._closed = self._needs_open = False
        self._clear_grab()
        return selected

    def _word_layout(self, width, height, measure):
        occupied = [_word_bounds(x, y, (16, 16)) for x, y in self._dots.values()]
        words = []
        for mode, (x, y) in self._dots.items():
            label = self._labels[mode]
            label_w, label_h = measure(label, WORD_SIZE)
            offset_x, offset_y = label_w * .5 + 12, label_h * .5 + 9
            options = ((0, -offset_y), (0, offset_y), (offset_x, 0), (-offset_x, 0),
                       (offset_x, -offset_y), (-offset_x, -offset_y),
                       (offset_x, offset_y), (-offset_x, offset_y),
                       (0, -offset_y - label_h - 6), (0, offset_y + label_h + 6))
            candidates = [_fit_word(x + dx, y + dy, label_w, label_h, width, height) for dx, dy in options]
            size = label_w + 8, label_h + 8
            wrist_x, wrist_y = self._wrist
            outward_x, outward_y = x - wrist_x, y - wrist_y
            arm_length = max(1., hypot(outward_x, outward_y))

            def cost(center):
                bounds = _word_bounds(*center, size)
                distance = _distance(center, (x, y))
                dx, dy = center[0] - x, center[1] - y
                outward = (dx * outward_x + dy * outward_y) / (max(1., distance) * arm_length)
                return sum(_overlap(bounds, previous) for previous in occupied) * 6 + distance - 22 * outward

            center = min(candidates, key=cost)
            occupied.append(_word_bounds(*center, size))
            words.append((mode, center, (label_w, label_h)))
        return words

    def _hit_word(self, width, height, measure):
        if not self._dots:
            return None
        px, py = self._cursor
        nearest = min(self._dots, key=lambda mode: _distance(self._cursor, self._dots[mode]))
        distance = _distance(self._cursor, self._dots[nearest])
        if distance <= KEY_DOT_RADIUS + 5:
            return nearest
        hits, nearby = [], []
        for mode, center, size in self._word_layout(width, height, measure):
            left, top, right, bottom = _word_bounds(*center, size)
            if left - 3 <= px <= right + 6 and top - 5 <= py <= bottom + 5:
                hit = (_distance(self._cursor, center), mode)
                if left <= px <= right and top <= py <= bottom:
                    hits.append(hit)
                else:
                    nearby.append(hit)
        if hits:
            return min(hits)[1]
        if nearby:
            return min(nearby)[1]
        if distance <= max(23., width * .026):
            return nearest
        return None

    def _place_held_key(self, width, height, measure):
        label = self._labels[self._grab]
        label_w, label_h = measure(label, HELD_SIZE)
        x, y = self._cursor
        offset = KEY_DOT_RADIUS + _KEY_DOT_GAP + label_w * .5
        side = 1 if x + offset + label_w * .5 <= width - 5 else -1
        center = _fit_word(x + side * offset, y, label_w, label_h, width, height)
        return (label, *center, HELD_SIZE, YELLOW), self._cursor

    def pull_segment(self):
        """Give the tracked fingertip and key dot once the pinch has pulled away."""
        if self._pull_anchor is None:
            return None
        (x0, y0), (ax0, ay0) = self._pickup
        x, y = self._cursor
        ax, ay = self._pull_anchor
        if hypot((x - x0) - (ax - ax0), (y - y0) - (ay - ay0)) < 8.:
            return None
        return self._pull_anchor, self.held_key[1]

    def layout_keys(self, width, height, measure):
        """Describe each glyph and its separate fingertip dot in camera pixels."""
        keys = [((self._labels[mode], *center, WORD_SIZE, YELLOW), self._dots[mode])
                for mode, center, _ in self._word_layout(width, height, measure) if mode != self._grab]
        if self.held_key is not None:
            keys.append(self.held_key)
        return keys

    def draw_tabs(self, image, text):
        """Draw keyboard and mouse mode choices outside the camera view."""
        import cv2

        height, width = image.shape[:2]
        for index, (mode, (x, y, w, h)) in enumerate(self.tab_rects(width, height)):
            active = mode == self._mode
            fill = (25, 58, 66) if active else PANEL
            border = CYAN if active else EDGE
            cv2.rectangle(image, (x, y), (x + w - 1, y + h - 1), fill, -1)
            cv2.rectangle(image, (x, y), (x + w - 1, y + h - 1), border, 1)
            label = f"{index}  {self._labels[mode]}"
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, .46, 1)
            text(image, label, x + (w - tw) // 2, y + (h + th) // 2, .46, WHITE, 1)
