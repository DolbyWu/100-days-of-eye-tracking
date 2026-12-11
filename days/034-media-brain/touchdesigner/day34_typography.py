"""Compose recording text onto the native 1440p canvas, after calibration scaling."""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np


RECORD_WIDTH, RECORD_HEIGHT = 2560, 1440
_recording_text_root = None
_recording_text_items = []
_recording_font = None


class Day34Fonts:
    def __init__(self, path):
        with np.load(path, allow_pickle=False) as atlas:
            self.em = int(atlas["em"].item())
            self.indices = {character: index for index, character in enumerate(atlas["glyphs"].item())}
            self.masks = atlas["masks"]
            self.geometry = atlas["geometry"]
            self.advance = atlas["advance"]

    def width(self, text, em, face):
        advances = self.advance[face]
        fallback = self.indices["?"]
        return em * sum(float(advances[self.indices.get(character, fallback)]) for character in text) / self.em

    @lru_cache(maxsize=1536)
    def mask(self, text, pixels, face):
        cursor = 0.
        glyphs = []
        fallback = self.indices["?"]
        for character in text:
            index = self.indices.get(character, fallback)
            left, top, w, h = map(int, self.geometry[face, index])
            if w and h:
                glyphs.append((round(cursor) + left, top, w, h, index))
            cursor += self.advance[face, index]
        if not glyphs:
            return None, 0, 0
        left = min(x for x, _, _, _, _ in glyphs)
        top = min(y for _, y, _, _, _ in glyphs)
        right = max(x + w for x, _, w, _, _ in glyphs)
        bottom = max(y + h for _, y, _, h, _ in glyphs)
        alpha = np.zeros((bottom - top, right - left), np.uint8)
        for x, y, w, h, index in glyphs:
            patch = alpha[y - top:y - top + h, x - left:x - left + w]
            np.maximum(patch, self.masks[face, index, :h, :w], out=patch)
        factor = pixels / self.em
        size = max(1, round(alpha.shape[1] * factor)), max(1, round(alpha.shape[0] * factor))
        resized = cv2.resize(alpha, size, interpolation=cv2.INTER_AREA if factor < 1. else cv2.INTER_LINEAR)
        return resized, round(left * factor), round(top * factor)


@lru_cache(maxsize=4)
def _open_recording_font(path):
    try:
        return Day34Fonts(path)
    except (OSError, KeyError, ValueError):
        return None


def _logical_em(size):
    return max(11.65, float(size) * 31.)


def begin_frame_text(canvas, assets):
    global _recording_text_root, _recording_font
    _recording_text_root = canvas
    _recording_font = _open_recording_font(Path(assets) / "recording_font.npz")
    _recording_text_items.clear()


def clear_frame_text():
    global _recording_text_root
    _recording_text_root = None
    _recording_text_items.clear()


def day34_text_width(label, size, bold=1):
    if _recording_font is None:
        return cv2.getTextSize(str(label), cv2.FONT_HERSHEY_SIMPLEX, size, bold)[0][0]
    return round(_recording_font.width(str(label), _logical_em(size), int(bold > 1)))


def day34_text_height(size):
    return round(_logical_em(size) * .72)


def _recording_origin(canvas):
    root = _recording_text_root
    if root is None:
        return None
    if canvas is root:
        return 0, 0
    if canvas.strides == root.strides and np.shares_memory(canvas, root):
        row, offset = divmod(canvas.ctypes.data - root.ctypes.data, root.strides[0])
        return offset // root.strides[1], row
    return None


def day34_label(canvas, label, x, y, size, color, bold=1):
    label = str(label)
    origin = _recording_origin(canvas)
    if origin is None:
        cv2.putText(canvas, label, (round(x), round(y)), cv2.FONT_HERSHEY_SIMPLEX,
                    size, color, bold, cv2.LINE_AA)
        return
    _recording_text_items.append(("label", label, origin[0] + x, origin[1] + y, size, color, bold))


def day34_text_cover(canvas, left, top, right, bottom, fill, border):
    """Keep the flying label above the text it passes over."""
    origin = _recording_origin(canvas)
    if origin is None:
        cv2.rectangle(canvas, (left, top), (right, bottom), fill, -1)
        cv2.rectangle(canvas, (left, top), (right, bottom), border, 1, cv2.LINE_AA)
    else:
        _recording_text_items.append(("cover", origin[0] + left, origin[1] + top,
                                      origin[0] + right, origin[1] + bottom, fill, border))


def _recording_blend(frame, alpha, x, y, color):
    h, w = alpha.shape
    left, top = max(0, x), max(0, y)
    right, bottom = min(frame.shape[1], x + w), min(frame.shape[0], y + h)
    if right <= left or bottom <= top:
        return
    coverage = alpha[top - y:bottom - y, left - x:right - x, None].astype(np.uint16)
    pixels = frame[top:bottom, left:right]
    pixels[:] = (pixels * (255 - coverage) + np.asarray(color, dtype=np.uint16) * coverage + 127) // 255


def finish_frame_text(canvas, video_mode, *, viewport=None):
    """Keep screen coordinates logical and resample the picture only once."""
    height, width = canvas.shape[:2]
    sx, sy = RECORD_WIDTH / width, RECORD_HEIGHT / height
    ox = oy = 0.
    if video_mode:
        left, top, vw, vh = viewport if viewport is not None else (PANEL_LEFT, PANEL_TOP, PANEL_WIDTH, PANEL_HEIGHT)
        ox, oy = left * sx, top * sy
        sx *= vw / width
        sy *= vh / height
    frame = cv2.resize(canvas, (RECORD_WIDTH, RECORD_HEIGHT), interpolation=cv2.INTER_LINEAR)
    if video_mode:
        # The corner-tag strips contain calibration pixels. Preserve their
        # binary edges even though continuous media uses linear scaling.
        right = left + vw
        left_px = round(left * RECORD_WIDTH / width)
        right_px = round(right * RECORD_WIDTH / width)
        if left_px:
            frame[:, :left_px] = cv2.resize(canvas[:, :left], (left_px, RECORD_HEIGHT),
                                            interpolation=cv2.INTER_NEAREST)
        if right_px < RECORD_WIDTH:
            frame[:, right_px:] = cv2.resize(canvas[:, right:], (RECORD_WIDTH - right_px, RECORD_HEIGHT),
                                            interpolation=cv2.INTER_NEAREST)
    for item in _recording_text_items:
        if item[0] == "cover":
            _, x1, y1, x2, y2, fill, border = item
            start = round(ox + x1 * sx), round(oy + y1 * sy)
            end = round(ox + x2 * sx), round(oy + y2 * sy)
            cv2.rectangle(frame, start, end, fill, -1)
            cv2.rectangle(frame, start, end, border, 2, cv2.LINE_AA)
            continue
        _, label, x, y, size, color, bold = item
        x, y = round(ox + x * sx), round(oy + y * sy)
        if _recording_font is None:
            cv2.putText(frame, label, (x, y), cv2.FONT_HERSHEY_SIMPLEX, size * sx,
                        color, max(1, round(bold * sx)), cv2.LINE_AA)
            continue
        alpha, dx, dy = _recording_font.mask(label, max(1, round(_logical_em(size) * sx)), int(bold > 1))
        if alpha is not None:
            _recording_blend(frame, alpha, x + dx, y + dy, color)
    clear_frame_text()
    return frame
