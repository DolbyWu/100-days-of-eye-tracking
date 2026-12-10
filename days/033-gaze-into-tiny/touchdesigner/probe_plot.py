"""Rolling features from the gaze adapter and frozen Tiny encoder."""

from collections.abc import Mapping
from collections import deque
from math import ceil, floor, isfinite, log10

import cv2
import numpy as np


class ProbePlot:
    """Retain one observation per model window, with explicit holes for missing data."""

    WINDOW_SECONDS = 30.0
    MAX_CONTINUOUS_GAP = 1.65
    SOURCES = ("live", "replay")
    COLORS = ((92, 226, 231), (244, 191, 112), (190, 157, 253))
    LABELS = ("A", "B", "C")

    def __init__(self):
        self._samples = deque(maxlen=256)
        self._last_key = None
        self._break = False
        self._source = None
        self._max_gap = self.MAX_CONTINUOUS_GAP

    @property
    def sample_count(self):
        return len(self._samples)

    @property
    def latest_values(self):
        return self._samples[-1][1] if self._samples else None

    @property
    def latest_timestamp(self):
        return self._samples[-1][0] if self._samples else None

    @property
    def latest_analysis(self):
        return dict(self._samples[-1][3]) if self._samples else {}

    def _prune(self, now):
        while self._samples and self._samples[0][0] < now - self.WINDOW_SECONDS:
            self._samples.popleft()

    @staticmethod
    def _analysis(analysis):
        if not isinstance(analysis, Mapping):
            return {}
        measures = {}
        for name, lo, hi in (("valid_fraction", 0, 1), ("mean_x", 0, 1),
                             ("mean_y", 0, 1), ("speed_norm_s", 0, 1000),
                             ("shift_score", -1000, 1000), ("horizon_ms", 20, 5000)):
            value = analysis.get(name)
            try:
                value = float(value)
            except (TypeError, ValueError, OverflowError):
                continue
            if isfinite(value) and lo <= value <= hi:
                measures[name] = value
        return measures

    def observe(self, now, key, registers, feature_ids, *, source="live", analysis=None,
                expected_interval_s=1.):
        """Record one measured gaze-derived Tiny output on the monotonic clock.

        Verified eye-recording replay requires source="replay". Each source has
        its own history, and absent windows explicitly break the plotted line.
        Optional gaze analysis contains measured input metrics and a behavior
        forecast, not any physiological measurement.
        """
        now = float(now)
        if not isfinite(now):
            self._break = True
            return False
        self._prune(now)
        if registers is None or key is None or source not in self.SOURCES:
            self._break = True
            return False
        same_source = source == self._source
        if same_source and key == self._last_key:
            return False
        values = np.asarray(registers)
        if values.shape != (4, 192) or not np.isfinite(values).all():
            self._break = True
            return False
        flat = values.reshape(-1).astype(np.float64, copy=False)
        groups = tuple(np.unique(np.asarray(group, dtype=np.intp)) for group in feature_ids)
        if len(groups) != 3 or any(group.size == 0 or group[0] < 0 or group[-1] >= flat.size for group in groups):
            raise ValueError("Expected three nonempty, in-bounds sets of Tiny feature indices.")
        stride = float(expected_interval_s)
        if not isfinite(stride) or stride <= 0:
            raise ValueError("The expected Tiny window interval must be positive and finite.")
        gap_limit = stride * self.MAX_CONTINUOUS_GAP
        rms = tuple(float(np.sqrt(np.mean(flat[group] ** 2))) for group in groups)
        if not same_source:
            self._samples.clear()
            self._last_key = None
            self._source = source
            self._break = True
        previous = self.latest_timestamp
        if previous is not None and now <= previous:
            self._break = True
            return False
        contiguous = previous is not None and not self._break and now - previous <= gap_limit
        self._samples.append((now, rms, contiguous, self._analysis(analysis)))
        self._last_key = key
        self._max_gap = gap_limit
        self._break = False
        return True

    def _ticks(self):
        if not self._samples:
            return np.linspace(0, 1, 5)
        values = np.array([row[1] for row in self._samples])
        lo, hi = float(values.min()), float(values.max())
        padding = max((hi - lo) * 0.10, 0.025)
        lo, hi = max(0, lo - padding), hi + padding
        rough = (hi - lo) / 4
        base = 10 ** floor(log10(rough))
        step = next(scale * base for scale in (1, 2, 2.5, 5, 10) if scale * base >= rough)
        first, last = floor(lo / step), ceil(hi / step)
        return np.arange(first, last + 1, dtype=np.float64) * step

    def render(self, width, height, now, *, status=None):
        """Draw experimental, unitless Tiny features on a contiguous RGB panel."""
        if width < 390 or height < 165:
            raise ValueError("The probe plot needs at least 390 x 165 pixels.")
        now = float(now)
        self._prune(now)
        panel = np.empty((height, width, 3), dtype=np.uint8)
        panel[:] = (12, 19, 29)
        title_color, secondary, grid_color = (231, 243, 248), (151, 172, 187), (41, 55, 68)
        font = cv2.FONT_HERSHEY_SIMPLEX

        def label(value, x, y, size=.40, color=secondary, align="left"):
            if align != "left":
                text_width = cv2.getTextSize(value, font, size, 1)[0][0]
                x -= text_width if align == "right" else text_width // 2
            cv2.putText(panel, value, (x, y), font, size, color, 1, cv2.LINE_AA)

        label("Tiny gaze features", 14, 20, .47, title_color)
        label("EXPERIMENTAL  /  RMS UNITLESS", 14, 34, .33)
        latest = self.latest_values
        fresh = (latest is not None and not self._break
                 and 0 <= now - self.latest_timestamp <= self._max_gap
                 and status in (None, self._source))
        if fresh:
            source_label, source_color = (
                ("LIVE GAZE", (116, 225, 201)) if self._source == "live"
                else ("RECORDED GAZE", (235, 187, 111))
            )
        elif status == "error":
            source_label, source_color = "INPUT UNAVAILABLE", (235, 187, 111)
        else:
            source_label = "WAITING FOR REPLAY" if status == "replay" else "WAITING FOR GAZE"
            source_color = secondary
        label(source_label, width - 15, 34, .35, source_color, align="right")
        legend_width = 58
        for i, (name, color) in enumerate(zip(self.LABELS, self.COLORS)):
            x = width - 13 - (3 - i) * legend_width
            cv2.line(panel, (x, 16), (x + 9, 16), color, 2, cv2.LINE_AA)
            value = f" {latest[i]:.2f}" if fresh else " --"
            label(name + value, x + 13, 20, .36, title_color)

        left, right, top, bottom = 49, width - 17, 45, height - 38
        ticks = self._ticks()
        low, high = ticks[0], ticks[-1]

        def position(timestamp, value):
            x = left + (right - left) * (1 - (now - timestamp) / self.WINDOW_SECONDS)
            y = bottom - (bottom - top) * (value - low) / (high - low)
            return round(x), round(y)

        for tick in ticks:
            y = position(now, tick)[1]
            cv2.line(panel, (left, y), (right, y), grid_color, 1, cv2.LINE_AA)
            label(f"{tick:.2f}", left - 9, y + 4, .37, align="right")
        for seconds in (-30, -20, -10, 0):
            x = position(now + seconds, low)[0]
            cv2.line(panel, (x, top), (x, bottom), grid_color, 1, cv2.LINE_AA)
            label("now" if seconds == 0 else f"{seconds}s", x, bottom + 15, .36, align="center")

        for probe, color in enumerate(self.COLORS):
            old = None
            for timestamp, values, connected, _ in self._samples:
                point = position(timestamp, values[probe])
                if point[0] <= right:
                    if connected and old is not None:
                        cv2.line(panel, old, point, color, 1, cv2.LINE_AA)
                    cv2.circle(panel, point, 1, color, -1, cv2.LINE_AA)
                old = point
            if old is not None and fresh:
                cv2.circle(panel, old, 3, color, -1, cv2.LINE_AA)
        if not self._samples:
            label("Waiting for Tiny gaze windows", (left + right) // 2, (top + bottom) // 2, .45, align="center")
        analysis = self.latest_analysis if fresh else {}
        quality = analysis.get("valid_fraction")
        speed = analysis.get("speed_norm_s")
        gaze = []
        if quality is not None:
            gaze.append(f"{quality:.0%} valid")
        if speed is not None:
            gaze.append(f"{speed:.2f} spans/s")
        if "mean_x" in analysis and "mean_y" in analysis and width >= 515:
            gaze.append(f"x {analysis['mean_x']:.2f}  y {analysis['mean_y']:.2f}")
        if gaze:
            label("Gaze  " + "  /  ".join(gaze), width - 14, height - 8, .33, align="right")
        else:
            label(f"{self.sample_count} windows", width - 14, height - 8, .34, align="right")
        score = analysis.get("shift_score")
        horizon = analysis.get("horizon_ms")
        if (fresh and self._source == "live" and quality is not None and quality >= .8
                and score is not None and horizon is not None
                and now - self.latest_timestamp <= horizon / 1000):
            label(f"Exp. gaze shift score  /  {horizon:.0f} ms  {score:+.2f}",
                  14, height - 8, .35, (204, 179, 251))
        elif fresh and self._source == "replay":
            label("Forecast paused during replay", 14, height - 8, .34)
        else:
            label("Gaze forecast waiting", 14, height - 8, .34)
        return panel
