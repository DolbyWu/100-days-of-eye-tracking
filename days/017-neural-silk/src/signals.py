"""Causal eye measurements shared by OSC and labeled replay."""
from collections import deque
from dataclasses import dataclass
import csv
import math
from pathlib import Path
from statistics import mean, pstdev
from typing import Optional

EMOTIONS = ("Happiness", "Sadness", "Fear", "Anger", "Disgust", "Surprise", "Neutral")
MEASURES = (
    "pupil_mm", "pupil_sd_mm", "pupil_delta_mm", "dilation_mm_s",
    "fixation_ms", "fixations_min", "saccade_uv", "saccade_uv_s",
    "saccades_min", "blinks_min", "dispersion_uv", "coverage", "window_s",
)


def number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class EyeSample:
    time: float
    gaze: Optional[tuple]
    diameter: Optional[float]
    blinks: Optional[int]

    @classmethod
    def from_packet(cls, packet):
        stamp = number(packet.get("gaze_t"))
        if stamp is None or stamp < 0:
            return None
        xy = tuple(number(packet.get(axis)) for axis in ("gx", "gy"))
        valid = number(packet.get("valid")) == 1
        gaze = xy if valid and all(v is not None and 0 <= v <= 1 for v in xy) else None
        pupils = [number(packet.get(name)) for name in ("pupil_l", "pupil_r")]
        pupils = [v for v in pupils if valid and v is not None and 0 < v < 12]
        blink = number(packet.get("blink"))
        count = int(blink) if blink is not None and blink >= 0 and blink.is_integer() else None
        return cls(stamp, gaze, mean(pupils) if pupils else None, count)


class TemporalEye:
    def __init__(self, thresholds, window=5.0, baseline=25.0):
        self.window = window
        self.baseline = baseline
        self.still = thresholds["still_uv_s"]
        self.saccade_on = thresholds["saccade_on_uv_s"]
        self.saccade_off = thresholds["saccade_off_uv_s"]
        self.fixation_min = thresholds["fixation_s"]
        self.gap = min(.25, thresholds["stale_s"])
        self.clear()

    def clear(self):
        self.rows = deque()
        self.history = deque()

    def add(self, sample):
        if sample is None:
            return False
        if self.rows and sample.time <= self.rows[-1].time:
            return False
        if self.rows and sample.time - self.rows[-1].time > self.gap:
            self.clear()
        if self.rows and self.blinked(self.rows[-1], sample):
            sample = EyeSample(sample.time, None, None, sample.blinks)
        self.rows.append(sample)
        if sample.diameter is not None:
            self.history.append(sample)
        while self.rows[0].time < sample.time - self.window:
            self.rows.popleft()
        while self.history and self.history[0].time < sample.time - self.baseline:
            self.history.popleft()
        return True

    @staticmethod
    def blinked(a, b):
        return a.blinks is not None and b.blinks is not None and b.blinks > a.blinks

    def summary(self):
        values = dict.fromkeys(MEASURES)
        if not self.rows:
            return values
        last = self.rows[-1]
        span = last.time - self.rows[0].time
        values["window_s"] = span
        diameters = [r.diameter for r in self.rows if r.diameter is not None]
        if diameters:
            values["pupil_mm"] = mean(diameters)
            values["pupil_sd_mm"] = pstdev(diameters) if len(diameters) > 1 else None
        reference = [r for r in self.history if r.time < last.time - self.window]
        if diameters and len(reference) > 1 and reference[-1].time - reference[0].time >= 2:
            values["pupil_delta_mm"] = values["pupil_mm"] - mean(r.diameter for r in reference)
        gazes = [r.gaze for r in self.rows if r.gaze is not None]
        values["coverage"] = len(gazes) / len(self.rows)
        if len(gazes) > 1:
            xs, ys = zip(*gazes)
            values["dispersion_uv"] = math.hypot(pstdev(xs), pstdev(ys))
        if span <= 0:
            return values
        fixations, amplitudes, saccade_times, saccade_distances = [], [], [], []
        gaze_time = diameter_time = diameter_change = blink_time = blink_count = 0.
        event = ""
        saccade_distance = 0.
        start = end = self.rows[0]

        def finish():
            duration = end.time - start.time
            if event == "fixation" and duration >= self.fixation_min:
                fixations.append(duration)
            if event == "saccade" and duration > 0:
                amplitudes.append(math.dist(start.gaze, end.gaze))
                saccade_times.append(duration)
                saccade_distances.append(saccade_distance)

        prev = self.rows[0]
        for current in list(self.rows)[1:]:
            dt = current.time - prev.time
            if current.blinks is not None and prev.blinks is not None and current.blinks >= prev.blinks:
                blink_time += dt
                blink_count += current.blinks - prev.blinks
            if current.diameter is not None and prev.diameter is not None:
                diameter_time += dt
                diameter_change += current.diameter - prev.diameter
            next_event = ""
            segment_distance = 0.
            if current.gaze is not None and prev.gaze is not None:
                gaze_time += dt
                segment_distance = math.dist(prev.gaze, current.gaze)
                speed = segment_distance / dt
                saccade_threshold = self.saccade_off if event == "saccade" else self.saccade_on
                if speed >= saccade_threshold:
                    next_event = "saccade"
                elif speed < self.still:
                    next_event = "fixation"
            if event != next_event:
                finish()
                start = prev
                event = next_event
                saccade_distance = 0.
            if event == "saccade":
                saccade_distance += segment_distance
            end = prev = current
        finish()
        if diameter_time:
            values["dilation_mm_s"] = diameter_change / diameter_time
        if blink_time >= 1:
            values["blinks_min"] = 60 * blink_count / blink_time
        if gaze_time >= 1:
            values["fixations_min"] = 60 * len(fixations) / gaze_time
            values["saccades_min"] = 60 * len(amplitudes) / gaze_time
        if fixations:
            values["fixation_ms"] = 1000 * mean(fixations)
        if amplitudes:
            values["saccade_uv"] = mean(amplitudes)
            values["saccade_uv_s"] = sum(saccade_distances) / sum(saccade_times)
        return values


def read_replay(path):
    """Stream one file of time-aligned eye samples and their provided labels."""
    required = {"timestamp_s", "emotion", "valid", "gx", "gy", "pupil_l", "pupil_r", "blink"}
    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file)
        if not required.issubset(rows.fieldnames or ()):
            raise ValueError("CSV is missing required columns")
        previous = None
        for line, row in enumerate(rows, 2):
            label = str(row.get("emotion", "")).strip().title()
            label = "Neutral" if label == "Neutrality" else label
            sample = EyeSample.from_packet(dict(row, gaze_t=row.get("timestamp_s")))
            if label not in EMOTIONS or not sample:
                raise ValueError(f"Invalid label or time at row {line}")
            if previous is not None and sample.time <= previous:
                raise ValueError(f"Non-increasing timestamp at row {line}")
            previous = sample.time
            yield sample, label
        if previous is None:
            raise ValueError("Replay CSV contains no samples")
