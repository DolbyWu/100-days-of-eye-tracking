"""Guide the recording with measured data flow and in-place click annotations."""
from collections import deque
from math import hypot

import cv2
import numpy as np

if "day34_label" not in globals():
    from day34_typography import day34_label, day34_text_cover, day34_text_width


FLOW_BLUE = (126, 172, 255)
FLOW_TEAL = (105, 231, 204)
FLOW_AMBER = (251, 193, 114)
FLOW_INK = (14, 18, 27)
FLOW_LINE = (52, 67, 83)
FLOW_TEXT = (212, 224, 236)
FLOW_DIM = (165, 182, 198)
FLOW_TO_MODEL = ((584, 243), (610, 243), (610, 228), (630, 228))
FLOW_TO_GAZE = ((584, 575), (610, 575), (610, 566), (630, 566))
FLOW_TO_CUT = ((584, 398), (599, 398), (599, 479), (630, 479))

FLOW_DETAILS = {
    "media": ("PLAYED MEDIA", "The displayed frame or audio playhead supplies the time reference.",
              (572, 150), FLOW_BLUE),
    "eyes": ("MEASURED EYES", "Neon measures gaze and both pupils. The corner tags locate gaze inside the video.",
             (574, 545), FLOW_TEAL),
    "model": ("TRIBE PREDICTION", "Color shows the model's prediction for this media file. Select a region to see its name.",
              (636, 151), FLOW_BLUE),
    "cut": ("CUT RESPONSE", "The analysis pairs observed gaze and pupils with frames before and after a detected cut.",
            (638, 472), FLOW_AMBER),
    "studyforrest": ("STUDYFORREST", "In one visual parcel, a ridge model predicted held-out fMRI better with aligned gaze.",
                    (937, 507), FLOW_TEAL),
    "natview": ("NATVIEW", "Adding aligned gaze gave no detectable gain over calibrated TRIBE v2 in this pilot.",
                (937, 582), FLOW_BLUE),
}


def _flow_position(route, fraction):
    lengths = [hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(route, route[1:])]
    position = fraction * sum(lengths)
    for (a, b), length in zip(zip(route, route[1:]), lengths):
        if position <= length and length:
            mix = position / length
            return round(a[0] + (b[0] - a[0]) * mix), round(a[1] + (b[1] - a[1]) * mix)
        position -= length
    return route[-1]


def _flow_label(canvas, text, x, y, scale, color):
    day34_label(canvas, text, x, y, scale, color)


class RecordingFlow:
    def __init__(self):
        self.packets = deque(maxlen=8)
        self.selection = None
        self.focus_at = -100.
        self.media_key = None
        self.model_index = None
        self.last_eye_received = None
        self.last_eye_pulse = -100.
        self.cut_count = 0
        self.eye_link = False
        self.model_link = False
        self.video = True

    def observe(self, state, analysis_data, reading, model_sample, now):
        mode = state.get("mode")
        key = mode, state.get("path"), reading.get("transport_epoch")
        self.video = mode == "video"
        index = model_sample["index"] if model_sample is not None else None
        cuts = analysis_data.get("cut_count", 0) or 0
        self.model_link = index is not None
        observed = (
            analysis_data.get("gaze_frame_index") is not None and analysis_data.get("status") == "tracking"
            if self.video else
            reading.get("sample_time_seconds") is not None and any(
                value is not None for value in reading.get("pupil_mm", ())
            )
        )
        self.eye_link = bool(observed)
        if self.media_key != key:
            self.packets.clear()
            self.model_index, self.cut_count = index, cuts
            self.last_eye_received = None
            self.media_key = key
        if state.get("playing"):
            if index is not None and index != self.model_index:
                self.packets.append((now, .70, FLOW_TO_MODEL, FLOW_BLUE, ""))
            received = reading.get("received_at")
            if observed and received is not None and received != self.last_eye_received and now - self.last_eye_pulse > .68:
                self.packets.append((now, .50, FLOW_TO_GAZE, FLOW_TEAL, ""))
                self.last_eye_pulse = now
            if self.video and cuts > self.cut_count:
                self.packets.append((now, .90, FLOW_TO_CUT, FLOW_AMBER, ""))
        self.model_index, self.cut_count = index, cuts
        self.last_eye_received = reading.get("received_at")

    def click(self, area, now):
        if area not in FLOW_DETAILS:
            return False
        title, _, start, color = FLOW_DETAILS[area]
        if area == "cut" and not self.video:
            title, color = "AUDIO + EYES", FLOW_TEAL
        lane = 607 if area not in ("studyforrest", "natview") else 919
        path = (start, (lane, start[1]), (lane, 689), (480, 703))
        self.packets.append((now, .92, path, color, title))
        self.selection, self.focus_at = area, now
        return True

    def draw(self, canvas, now):
        for route, active in ((FLOW_TO_MODEL, self.model_link), (FLOW_TO_GAZE, self.eye_link)):
            if active:
                cv2.polylines(canvas, [np.asarray(route, dtype=np.int32)], False, FLOW_LINE, 1, cv2.LINE_AA)
        cv2.line(canvas, (32, 690), (1248, 690), FLOW_LINE, 1, cv2.LINE_AA)
        focus = self.selection if now - self.focus_at < 10. else None
        if focus is not None:
            title, message, _, color = FLOW_DETAILS[focus]
            if not self.video and focus == "cut":
                title, message = "AUDIO + EYES", "Neon pupil samples share the audio playhead for this track."
            if not self.video and focus == "eyes":
                message = "Neon measures both pupils and aligns fresh samples to audio playback."
            _flow_label(canvas, title, 32, 710, .46, color)
            width = day34_text_width(title, .46)
            _flow_label(canvas, message, 50 + width, 710, .46, FLOW_TEXT)
        else:
            _flow_label(canvas, "Click a panel to see what its numbers mean.", 32, 710, .46, FLOW_DIM)
            _flow_label(canvas, "Media and eyes share a playhead. Evidence cards show held-out experiments.",
                        560, 710, .43, FLOW_DIM)
        for start, duration, route, color, label in self.packets:
            elapsed = (now - start) / duration
            if not 0. <= elapsed < 1.:
                continue
            fraction = elapsed * elapsed * (3. - 2. * elapsed)
            at = _flow_position(route, fraction)
            before = _flow_position(route, max(0., fraction - .18))
            cv2.line(canvas, before, at, color, 1, cv2.LINE_AA)
            if not label:
                cv2.circle(canvas, at, 3, color, -1, cv2.LINE_AA)
                continue
            width = day34_text_width(label, .40)
            x = max(34, min(1220 - width, at[0] - width // 2))
            y = min(687, at[1] - 8)
            day34_text_cover(canvas, x - 7, y - 15, x + width + 7, y + 6, FLOW_INK, color)
            _flow_label(canvas, label, x, y, .40, color)
