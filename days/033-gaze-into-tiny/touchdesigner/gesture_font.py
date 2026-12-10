"""Composite native-pixel text without a background or outline."""

import cv2
import numpy as np


class GestureFont:
    def __init__(self, path, scale):
        self.scale = scale
        with np.load(path, allow_pickle=False) as atlas:
            self.em = int(atlas["em"])
            self.masks = {name: atlas[name] for name in atlas.files if name != "em"}
        self.cache = {}

    def _glyph(self, word, size):
        pixels = max(1, round(size * self.scale))
        key = word, pixels
        if key not in self.cache:
            mask = self.masks[word]
            factor = pixels / self.em
            width = max(1, round(mask.shape[1] * factor))
            height = max(1, round(mask.shape[0] * factor))
            coverage = cv2.resize(mask, (width, height), interpolation=cv2.INTER_AREA)
            self.cache[key] = coverage[..., None].astype(np.float32) / 255
        return self.cache[key]

    def measure(self, word, size):
        height, width = self._glyph(word, size).shape[:2]
        return width / self.scale, height / self.scale

    def paint(self, image, words):
        height, width = image.shape[:2]
        for word, cx, cy, size, color in words:
            alpha = self._glyph(word, size)
            gh, gw = alpha.shape[:2]
            x, y = round(cx * self.scale - gw / 2), round(cy * self.scale - gh / 2)
            x0, y0 = max(0, x), max(0, y)
            x1, y1 = min(width, x + gw), min(height, y + gh)
            if x0 >= x1 or y0 >= y1:
                continue
            patch = image[y0:y1, x0:x1]
            weight = alpha[y0 - y:y1 - y, x0 - x:x1 - x]
            patch[:] = np.rint(patch * (1. - weight) + np.asarray(color, dtype=np.float32) * weight)
