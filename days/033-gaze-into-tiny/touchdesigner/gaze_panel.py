"""Draw the actual gaze window delivered to Tiny in normalized coordinates."""

from collections.abc import Mapping
from math import isfinite

import cv2
import numpy as np


_GAZE_PANEL_WIDTH = 296.
_GAZE_PANEL_HEIGHT = 149.
_GAZE_SAMPLES = 50
_GAZE_WINDOW_STATES = ("live", "replay")


def _gaze_panel_number(value, low, high):
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if isfinite(value) and low <= value <= high else None


def _gaze_panel_point(value):
    if value is None:
        return None
    try:
        xy = tuple(value)
    except TypeError:
        return None
    if len(xy) != 2:
        return None
    x, y = (_gaze_panel_number(coord, 0., 1.) for coord in xy)
    return (x, y) if x is not None and y is not None else None


def render_gaze_panel(width, height, window, analysis, status, latest=None, coordinate_space="scene"):
    """Return a contiguous RGB plot of the last accepted 1s/50-sample window.

    Each input row contains normalized x/y and the adapter's valid mask. While
    collecting, an optional immediate point is shown without a history,
    provided it uses the same coordinate space. Gaps are never interpolated.
    """
    if width < 2 or height < 2:
        raise ValueError("The gaze panel must be at least 2 × 2 pixels.")
    width, height = int(width), int(height)
    sx, sy = width / _GAZE_PANEL_WIDTH, height / _GAZE_PANEL_HEIGHT
    scale = min(sx, sy)
    panel = np.empty((height, width, 3), dtype=np.uint8)
    panel[:] = (12, 19, 29)
    background, trace = (9, 15, 24), (105, 232, 223)
    grid, border = (28, 46, 59), (49, 72, 86)
    text_primary, text_dim = (231, 243, 248), (151, 172, 187)
    font = cv2.FONT_HERSHEY_SIMPLEX
    weight = max(1, int(round(scale)))

    def pixel(x, y):
        return int(round(x * sx)), int(round(y * sy))

    def label(value, x, y, size=.39, color=text_dim, align="left"):
        pos = pixel(x, y)
        if align != "left":
            text_width = cv2.getTextSize(value, font, size * scale, weight)[0][0]
            pos = pos[0] - (text_width if align == "right" else text_width // 2), pos[1]
        cv2.putText(panel, value, pos, font, size * scale, color, weight, cv2.LINE_AA)

    label("2D TRACE  /  50 HZ", 12, 18, .40, text_primary)
    if coordinate_space == "surface":
        x0, y0, x1, y1 = 30., 30., 134., 134.
        space = "SURFACE X/Y"
    else:
        x0, y0, x1, y1 = 12., 30., 152., 135.
        space = "SCENE X/Y"
    cv2.rectangle(panel, pixel(x0, y0), pixel(x1, y1), background, -1)
    for tick in (.25, .5, .75):
        x, y = x0 + (x1 - x0) * tick, y0 + (y1 - y0) * tick
        color = grid if tick != .5 else (37, 57, 69)
        cv2.line(panel, pixel(x, y0), pixel(x, y1), color, weight, cv2.LINE_AA)
        cv2.line(panel, pixel(x0, y), pixel(x1, y), color, weight, cv2.LINE_AA)
    cv2.rectangle(panel, pixel(x0, y0), pixel(x1, y1), border, weight, cv2.LINE_AA)
    label("0,0", x0 + 3., y0 + 10., .27, text_dim)

    samples = None
    if status in _GAZE_WINDOW_STATES and window is not None:
        try:
            candidate = np.asarray(window, dtype=np.float32)
        except (TypeError, ValueError, OverflowError):
            candidate = None
        if candidate is not None and candidate.shape == (_GAZE_SAMPLES, 3):
            samples = candidate
    count = 0
    speed = None
    anchor = None

    def position(xy):
        return pixel(x0 + (x1 - x0) * xy[0], y0 + (y1 - y0) * xy[1])

    if samples is not None:
        xy = samples[:, :2]
        valid = (np.isfinite(samples).all(axis=1) & (samples[:, 2] >= .5)
                 & ((xy >= 0) & (xy <= 1)).all(axis=1))
        count = int(np.count_nonzero(valid))
        if count == 0:
            samples = None
        else:
            combined = valid[:-1] & valid[1:]
            if isinstance(analysis, Mapping):
                speed = _gaze_panel_number(analysis.get("speed_norm_s"), 0., 1000.)
            if speed is None and np.any(combined):
                deltas = xy[1:][combined] - xy[:-1][combined]
                speed = float(_GAZE_SAMPLES * np.linalg.norm(deltas, axis=1).mean())
            for i in np.flatnonzero(valid):
                age = i / (_GAZE_SAMPLES - 1)
                shade = .20 + .75 * age ** .85
                color = tuple(round(a * (1 - shade) + b * shade) for a, b in zip(background, trace))
                point = position(xy[i])
                if i > 0 and valid[i - 1]:
                    cv2.line(panel, position(xy[i - 1]), point, color, weight, cv2.LINE_AA)
                cv2.circle(panel, point, max(1, round(1.2 * scale)), color, -1, cv2.LINE_AA)
            if valid[-1]:
                anchor = tuple(xy[-1])
    if samples is None and status not in ("replay", "error"):
        anchor = _gaze_panel_point(latest)
    if anchor is not None:
        center = position(anchor)
        cv2.circle(panel, center, max(2, round(4.0 * scale)), (14, 36, 42), -1, cv2.LINE_AA)
        cv2.circle(panel, center, max(2, round(3.0 * scale)), trace, weight, cv2.LINE_AA)
        cv2.circle(panel, center, max(1, round(1.3 * scale)), (214, 250, 245), -1, cv2.LINE_AA)

    if samples is not None and status == "live":
        label("LIVE  /  1 S WINDOW", 284, 17, .32, trace, align="right")
    elif samples is not None and status == "replay":
        label("RECORDED  /  1 S WINDOW", 284, 17, .32, (235, 187, 111), align="right")
    elif status == "error":
        label("INPUT UNAVAILABLE", 284, 17, .32, (235, 187, 111), align="right")
    else:
        label("COLLECTING" if anchor is not None else "WAITING", 284, 17, .32, align="right")
        if anchor is None:
            label("Waiting for gaze", (x0 + x1) / 2, 87., .42, align="center")

    label(space, 169, 44, .32)
    if anchor is not None:
        label(f"X {anchor[0]:.2f}", 169, 63, .40, text_primary)
        label(f"Y {anchor[1]:.2f}", 231, 63, .40, text_primary)
    else:
        label("X --", 169, 63, .40, text_primary)
        label("Y --", 231, 63, .40, text_primary)
    cv2.line(panel, pixel(169, 72), pixel(284, 72), grid, weight, cv2.LINE_AA)
    label("SPEED  /  SPANS/S", 169, 87, .31)
    label("--" if speed is None else f"{speed:.2f}", 169, 107, .48, text_primary)
    label("VALID", 169, 132, .32)
    label(f"{count} / {_GAZE_SAMPLES}" if samples is not None else f"-- / {_GAZE_SAMPLES}",
          284, 132, .35, text_primary, align="right")
    return panel
