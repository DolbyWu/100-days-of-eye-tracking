"""Use the same local Mac camera frame for the image, face pose, and gestures."""

from collections import deque
from math import exp, isfinite


HAND_JOINTS = (
    "wrist", "thumbCMC", "thumbMP", "thumbIP", "thumbTip",
    "indexMCP", "indexPIP", "indexDIP", "indexTip",
    "middleMCP", "middlePIP", "middleDIP", "middleTip",
    "ringMCP", "ringPIP", "ringDIP", "ringTip",
    "littleMCP", "littlePIP", "littleDIP", "littleTip",
)


class MacCamera:
    def __init__(self, folder, *, track_face=True):
        self.helper = folder / "face_hand_track"
        self.track_face = track_face
        self.tracker = None
        self.camera_configured = False
        self.retry = 0.
        self.submitted = -1.
        self.observed = -1.
        self.frames = deque(maxlen=8)
        self.aligned_frame = None
        self.face = None
        self.face_at = -1.
        self.hands = {}
        self.status = "Waiting for Mac camera"

    def close(self):
        if self.tracker is not None:
            self.tracker.close()
            self.tracker.thread.join(timeout=.55)
            self.tracker = None
            self.retry = 0.
        self.face = None
        self.hands = {}
        self.frames.clear()
        self.aligned_frame = None

    def observe(self, packet, stamp):
        raw = packet.get("face")
        if self.track_face and raw:
            self.observe_face(raw, stamp)

        hands = {}
        sides = packet.get("handSides", ())
        for index, coordinates in enumerate(packet.get("hands", ())):
            points = np.asarray(coordinates, dtype=np.float32)
            if points.shape != (len(HAND_JOINTS), 3) or not np.isfinite(points).all():
                continue
            reported = sides[index] if index < len(sides) else None
            # Vision sees the mirrored RGB frame, so convert its anatomical side back to the user's side.
            side = {"left": "right", "right": "left"}.get(reported)
            if side is None:
                continue
            confidence = float(points[:, 2].mean())
            if side not in hands or confidence > hands[side][0]:
                hands[side] = confidence, {"points": dict(zip(HAND_JOINTS, points))}
        self.hands = {side: data for side, (_, data) in hands.items()}

    def observe_face(self, raw, stamp):
        fields = ("boxX", "boxY", "boxWidth", "boxHeight")
        if not all(key in raw and isfinite(raw[key]) for key in fields):
            return
        x, y, width, height = (raw[key] for key in fields)
        if not (.035 <= width <= 1.0 and .075 <= height <= 1.2):
            return
        ex, ey, span = (raw.get(key) for key in ("eyeX", "eyeY", "eyeSpan"))
        have_eyes = all(value is not None and isfinite(value) for value in (ex, ey, span))
        updated = dict(x=x, y=y, width=width, height=height,
                       eyeX=ex if have_eyes else x, eyeY=ey if have_eyes else y - .12 * height,
                       eyeSpan=span if have_eyes else 0., jaw=raw.get("jaw"))
        gap = stamp - self.face_at
        previous = self.face if self.face is not None and 0 < gap < .35 else {}
        for key in ("yaw", "roll", "pitch"):
            measured = raw.get(key)
            last = previous.get(key)
            if measured is None or not isfinite(measured):
                updated[key] = last if last is not None else 0.
            elif last is None:
                updated[key] = measured
            else:
                # Reject single-frame angle spikes without quantizing the rotation.
                delta = np.clip(measured - last, -9. * gap, 9. * gap)
                updated[key] = float(last + delta * (1. - exp(-gap / .041)))
        self.face, self.face_at = updated, stamp

    def update(self, top, now, width, height, enabled=True):
        if not enabled or top is None:
            self.close()
            self.status = "Mac camera off" if not enabled else "Mac camera input unavailable"
            return None, None, {}
        if not self.camera_configured:
            device = top.par.device
            cameras = tuple(zip(device.menuNames, device.menuLabels))
            internal = next((name for name, label in cameras
                             if any(hint in label.lower() for hint in ("macbook", "facetime", "built-in"))), None)
            if internal is not None:
                if str(device.eval()) not in {name for name, _ in cameras}:
                    device.val = internal
                self.camera_configured = True
        frame = get_camera(top, True)
        if frame is None:
            self.status = "Waiting for Mac camera"
            return None, None, {}
        if (self.tracker is None or not self.tracker.thread.is_alive()) and now >= self.retry:
            self.retry = now + 3.
            try:
                self.tracker = VisionTracker(self.helper)
            except OSError:
                self.tracker = None
        tracking = self.tracker is not None and self.tracker.thread.is_alive()
        preview = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)
        if tracking:
            if now - self.submitted >= .028:
                sample = cv2.resize(frame, TRACK_SIZE, interpolation=cv2.INTER_AREA)
                self.frames.append((now, preview))
                self.tracker.send(cv2.cvtColor(sample, cv2.COLOR_RGB2RGBA).tobytes(), now)
                self.submitted = now
            stamp, packet = self.tracker.latest
            if stamp > self.observed and now - stamp < .30 and packet:
                self.observed = stamp
                self.observe(packet, stamp)
                self.aligned_frame = next((image for sent, image in reversed(self.frames) if sent == stamp), None)
        face = self.face if tracking and now - self.face_at < .25 else None
        hands = self.hands if tracking and now - self.observed < .20 else {}
        self.status = ("Hand tracking ready" if tracking and not self.track_face else
                       "Face tracked" if face is not None else
                       "Face not in frame" if tracking else "Vision tracking unavailable")
        if (face is not None or hands) and self.aligned_frame is not None and now - self.observed < .20:
            preview = self.aligned_frame
        return preview, face, hands
