"""Match received Neon samples to observed video frames and measure cut responses."""
from collections import deque
from math import hypot
from statistics import median

import cv2
import numpy as np


PRE_CUT = (-.50, -.05)
POST_GAZE = (.15, .65)
POST_PUPIL = (.45, 1.50)


def _eye_centroid(rows):
    if len(rows) < 3:
        return None
    return tuple(median(row["gaze_px"][axis] for row in rows) for axis in (0, 1))


def _eye_median(rows, channel):
    values = [row[channel] for row in rows if row[channel] is not None]
    return median(values) if len(values) >= 3 else None


def _pupil_median(rows):
    output = []
    for eye in (0, 1):
        values = [row["pupil_mm"][eye] for row in rows if row["pupil_mm"][eye] is not None]
        output.append(median(values) if len(values) >= 3 else None)
    return tuple(output)


class MovieGazeAnalysis:
    def __init__(self):
        self.frames = deque(maxlen=180)
        self.samples = deque(maxlen=600)
        self.fixation = deque(maxlen=40)
        self.key = None
        self.playing = False
        self.last_sample_time = -1.
        self.thumbnail = self.histogram = None
        self.latest = None
        self.cut_count = 0
        self.current_cut = self.last_complete = None

    def _reset(self, key):
        self.frames.clear()
        self.samples.clear()
        self.fixation.clear()
        self.key = key
        self.latest = self.thumbnail = self.histogram = None
        self.cut_count = 0
        self.current_cut = self.last_complete = None

    def _cut_result(self, time, *, interrupted=False):
        if self.current_cut is None:
            return None
        cut = self.current_cut
        if self.last_complete is not None and cut["index"] == self.last_complete["index"]:
            return self.last_complete
        origin = cut["time"]

        def select(window):
            return [row for row in self.samples if origin + window[0] <= row["time"] < origin + window[1]]

        before = select(PRE_CUT)
        after = select(POST_GAZE)
        pupil_after = select(POST_PUPIL)
        gaze_a, gaze_b = _eye_centroid(before), _eye_centroid(after)
        shift = hypot(gaze_b[0] - gaze_a[0], gaze_b[1] - gaze_a[1]) if gaze_a and gaze_b else None
        state = "collecting"
        if interrupted:
            state = "interrupted"
        elif time - origin >= POST_PUPIL[1]:
            state = "ready" if shift is not None else "insufficient"
        return {
            **cut, "state": state, "gaze_shift_px": shift,
            "speed_before": _eye_median(before, "speed_px_s"),
            "speed_after": _eye_median(after, "speed_px_s"),
            "pupil_before": _pupil_median(before), "pupil_after": _pupil_median(pupil_after),
            "eye_samples": (len(before), len(after), len(pupil_after)),
        }

    def _observe_frame(self, frame, now, playing):
        previous = self.frames[-1] if self.frames else None
        if previous is not None and previous["index"] == frame["index"] and previous["playing"] == playing:
            return
        image = cv2.resize(frame["rgb"], (72, 40), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        histogram = np.bincount((gray // 16).ravel(), minlength=16) / gray.size
        anchor = {key: frame[key] for key in ("index", "time", "rect", "source_size")}
        anchor.update(at=now, playing=playing, luma=float(gray.mean() / 255))
        if (
            playing and previous is not None and previous["playing"] and self.thumbnail is not None
            and 1 <= frame["index"] - previous["index"] <= 2
            and 0. < frame["time"] - previous["time"] <= .16
        ):
            shift = float(cv2.absdiff(self.thumbnail, image).mean() / 255.)
            hist_change = float(np.abs(self.histogram - histogram).sum() / 2.)
            cut = shift >= .28 or (shift >= .15 and hist_change >= .17)
            last_cut_at = self.current_cut["time"] if self.current_cut else -100.
            if cut and frame["time"] - last_cut_at >= .24:
                if self.current_cut is not None:
                    self.last_complete = self._cut_result(
                        previous["time"], interrupted=previous["time"] - last_cut_at < POST_PUPIL[1]
                    )
                self.current_cut = {
                    "index": frame["index"], "time": frame["time"], "score": shift,
                    "luma_before": previous["luma"], "luma_after": anchor["luma"],
                }
                self.cut_count += 1
        self.thumbnail, self.histogram = image, histogram
        self.frames.append(anchor)

    def _observe_sample(self, sample, surface):
        at = sample.get("received_at")
        if at is None or at <= self.last_sample_time:
            return
        self.last_sample_time = at
        previous, self.latest = self.latest, None
        anchor = next((frame for frame in reversed(self.frames) if frame["at"] <= at), None)
        if anchor is None or (anchor["playing"] and at - anchor["at"] > .22):
            self.fixation.clear()
            return
        gaze = sample["gaze"] if sample["valid"] and sample.get("coordinate_space") == "scene" else None
        screen = surface.map(gaze, at) if gaze is not None else None
        if screen is None:
            self.fixation.clear()
            return
        x, y, width, height = anchor["rect"]
        u, v = (screen[0] - x) / width, (screen[1] - y) / height
        if not 0 <= u < 1 or not 0 <= v < 1:
            self.fixation.clear()
            self.latest = {"at": at, "gaze_px": None}
            return
        sw, sh = anchor["source_size"]
        point = u * sw, v * sh
        speed = None
        tick, source = sample.get("source_tick"), sample.get("source_key")
        if previous and previous["gaze_px"] is not None and source == previous.get("source"):
            old_tick = previous.get("tick")
            dt = tick - old_tick if tick is not None and old_tick is not None else at - previous["at"]
            if .002 <= dt <= .15:
                old = previous["gaze_px"]
                speed = hypot(point[0] - old[0], point[1] - old[1]) / dt
        if speed is None:
            self.fixation.clear()
        self.fixation.append((at, u, v))
        while len(self.fixation) > 1:
            xs, ys = zip(*(row[1:] for row in self.fixation))
            if hypot(max(xs) - min(xs), max(ys) - min(ys)) <= .036:
                break
            self.fixation.popleft()
        dwell = at - self.fixation[0][0]
        fixation = (
            median(row[1] for row in self.fixation) * sw,
            median(row[2] for row in self.fixation) * sh,
        ) if dwell >= .10 else None
        self.latest = {
            "at": at, "tick": tick, "source": source, "time": anchor["time"], "frame_index": anchor["index"],
            "gaze_px": point, "speed_px_s": speed, "fixation_px": fixation,
            "fixation_ms": dwell * 1000 if fixation is not None else None,
            "pupil_mm": sample["pupil_mm"],
        }
        if anchor["playing"]:
            self.samples.append(self.latest)

    def update(self, media_frame, reading, surface, now, *, playing):
        if media_frame is not None:
            surface.poll(now)
        calibrated, markers = surface.quality(now)
        if media_frame is None or min(media_frame["rect"][2:]) <= 0:
            if self.key is not None:
                self._reset(None)
            return {"status": "video_waiting", "marker_count": markers, "cut_count": 0}
        if self.key != media_frame["key"]:
            self._reset(media_frame["key"])
        elif self.playing != playing:
            if self.current_cut is not None:
                self.last_complete = self._cut_result(media_frame["time"], interrupted=True)
            self.current_cut = self.thumbnail = self.histogram = None
            self.samples.clear()
        self.playing = playing
        self._observe_frame(media_frame, now, playing)
        for sample in reading.get("samples", ()):
            self._observe_sample(sample, surface)
        self._observe_sample(reading, surface)
        media_time = media_frame["time"]
        while self.samples and self.samples[0]["time"] < media_time - 4.:
            self.samples.popleft()
        cut = self._cut_result(media_time)
        if cut is not None and cut["state"] != "collecting":
            self.last_complete = cut
        if not calibrated:
            status = "screen_waiting"
        elif not reading["valid"] or self.latest is None or now - self.latest["at"] > .30:
            status = "gaze_waiting"
        elif self.latest["gaze_px"] is None:
            status = "outside_video"
        else:
            status = "tracking"
        live = self.latest if status == "tracking" else {}
        return {
            "status": status, "frame_index": media_frame["index"], "time": media_time,
            "gaze_frame_index": live.get("frame_index"), "gaze_time": live.get("time"),
            "gaze_px": live.get("gaze_px"), "fixation_px": live.get("fixation_px"), "fixation_ms": live.get("fixation_ms"),
            "speed_px_s": live.get("speed_px_s"), "pupil_mm": reading["pupil_mm"],
            "luma": self.frames[-1]["luma"], "marker_count": markers,
            "cut_count": self.cut_count, "cut": cut or self.last_complete,
        }
