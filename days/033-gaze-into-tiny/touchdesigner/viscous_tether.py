"""Camera-space elastic ribbons for the held TouchDesigner words."""

from math import exp, pi, sin

import cv2
import numpy as np


class ViscousTether:
    """Draw an attached, branching strand and a short recoil on release.

    All inputs are in logical pixels relative to the camera crop. The supplied
    RGB image is edited in place; `scale` is its pixel-to-logical-pixel ratio.
    """

    MIN_LENGTH = 10.
    RECOIL_SECONDS = .22
    _T = np.linspace(0, 1, 37, dtype=np.float32)

    def __init__(self):
        self.active = False
        self._held = False
        self._anchor = None
        self._end = None
        self._lag_end = None
        self._recoil = None
        self._time = None
        self._grabbed_at = 0.

    @staticmethod
    def _point(value):
        if value is None:
            return None
        try:
            point = np.asarray(value, np.float32)
        except (TypeError, ValueError):
            return None
        if point.shape != (2,) or not np.isfinite(point).all():
            return None
        return point.copy()

    def update(self, now, anchor, end):
        """Set the current pinch; absent endpoints release the tether once."""
        now = float(now)
        root, tip = self._point(anchor), self._point(end)
        dt = 1. / 60. if self._time is None else np.clip(now - self._time, 0., .12)
        self._time = now
        if root is not None and tip is not None:
            if not self._held:
                self._lag_end = tip.copy()
                self._grabbed_at = now
            else:
                self._lag_end += (1 - exp(-float(dt) * 15.)) * (tip - self._lag_end)
            self._held = True
            self._anchor, self._end = root, tip
            self._recoil = None
        elif self._held:
            self._held = False
            self._recoil = now
        self.active = self._pose(now) is not None

    def _pose(self, now):
        if self._anchor is None or self._end is None:
            return None
        tip = self._end
        lag = self._lag_end - self._end
        opacity = 1.
        if not self._held:
            if self._recoil is None:
                return None
            age = max(0., now - self._recoil)
            if age >= self.RECOIL_SECONDS:
                return None
            progress = age / self.RECOIL_SECONDS
            length = float(np.linalg.norm(self._end - self._anchor))
            snap = min(.20, 4.5 / max(length, 1.))
            remain = (1 - snap) * (1 - progress ** 1.35)
            # The end pulls directly back to the pinned root; the body curls
            # briefly as its tension and bending lag dissipate.
            tip = self._anchor + (self._end - self._anchor) * remain
            lag = lag * remain + (self._end - self._anchor)[::-1] * np.float32(
                .065 * sin(pi * progress) * remain
            ) * np.float32([-1, 1])
            opacity = 1 - .48 * progress ** 1.8
        distance = float(np.linalg.norm(tip - self._anchor))
        if distance < self.MIN_LENGTH:
            return None
        return self._anchor, tip, lag, distance, opacity

    @staticmethod
    def _outline(points, radius):
        tangents = np.gradient(points, axis=0)
        normals = np.column_stack((-tangents[:, 1], tangents[:, 0]))
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), .001)
        offset = normals * radius[:, None]
        return np.concatenate((points + offset, (points - offset)[::-1]))

    def _geometry(self, root, tip, lag, length, age):
        t = self._T
        direction = (tip - root) / length
        normal = np.float32([-direction[1], direction[0]])
        bow = np.maximum(np.sin(pi * t), 0)
        drag = float(np.clip(lag @ normal, -min(20., .29 * length), min(20., .29 * length)))
        sag = float(normal[1]) * min(6.2, length * .065)
        # Both oscillators are zero at contact; neither moves the two endpoints.
        curl = (bow * (sag + drag * .82 + min(2.4, length * .022) * sin(age * 3.1))
                + np.sin(2 * pi * t) * (.28 * drag + min(2.2, length * .027)))
        center = root + (tip - root) * t[:, None] + normal * curl[:, None]
        center[0], center[-1] = root, tip

        stretch = max(.54, min(1.22, (38. / length) ** .36))
        root_swelling = (3.1 + .54 * np.sin(t * 31.)) * np.exp(-t * 7.8)
        tip_swelling = 1.26 * np.exp(-(1 - t) * 8.)
        ridges = .18 * np.sin(t * 23. + .2) + .10 * np.sin(t * 47.)
        radius = stretch * (1.52 + root_swelling + tip_swelling + ridges)
        # A fork runs beside the main spine. Its two branches have different
        # thickness and different separation peaks, as a stretched resin does.
        strand_a = center + normal * (
            min(10.4, length * .113) * bow ** 1.57 *
            (.86 + .24 * np.sin(pi * (t + .11)))
        )[:, None]
        strand_b = center - normal * (
            min(7.1, length * .058) * (bow ** 2.05) *
            (.81 + .30 * np.sin(2.6 * pi * t - .61))
        )[:, None]
        strand_a[0], strand_a[-1] = root, tip
        strand_b[0], strand_b[-1] = root, tip
        a_radius = stretch * (.29 + .61 * (1 - t) + .31 * np.sin(pi * t) ** 2)
        b_radius = stretch * (.20 + .33 * t + .13 * np.sin(pi * t) ** 2)
        return center, radius, strand_a, a_radius, strand_b, b_radius

    @staticmethod
    def _blend(region, mask, color, opacity):
        rows, cols = mask.nonzero()
        if not len(rows):
            return
        alpha = np.float32(opacity / 255.) * mask[rows, cols, None].astype(np.float32)
        light = np.asarray(color, np.float32)
        region[rows, cols] = np.rint(
            region[rows, cols] * (1. - alpha) + light * alpha
        ).astype(np.uint8)

    def paint(self, canvas, now, scale=1):
        """Composite the current tether on an RGB camera crop in place."""
        if not self.active:
            return canvas
        pose = self._pose(float(now))
        if pose is None or not np.isfinite(scale) or scale <= 0:
            return canvas
        root, tip, lag, length, opacity = pose
        core, radius, a, a_radius, b, b_radius = self._geometry(
            root, tip, lag, length, max(0., float(now) - self._grabbed_at)
        )
        strands = [(core, radius)]
        if length >= 24:
            strands.append((a, a_radius))
        if length >= 38:
            strands.append((b, b_radius))
        curves = np.concatenate([curve for curve, _ in strands]) * scale
        pad = int(np.ceil(8 * scale)) + 2
        x0, y0 = np.maximum(np.floor(curves.min(axis=0)).astype(int) - pad, 0)
        x1, y1 = np.minimum(np.ceil(curves.max(axis=0)).astype(int) + pad + 1,
                            (canvas.shape[1], canvas.shape[0]))
        if x1 <= x0 or y1 <= y0:
            return canvas
        region = canvas[y0:y1, x0:x1]
        mask = np.zeros(region.shape[:2], np.uint8)
        offset = np.float32([x0, y0])

        def fill(points, amount):
            polygon = np.rint((points * scale - offset) * 16).astype(np.int32)
            cv2.fillPoly(mask, [polygon], int(amount), cv2.LINE_AA, shift=4)

        def ribbon(curve, thickness, amount):
            fill(self._outline(curve, thickness), amount)

        def film(branch, section, amount):
            # The narrow wet web joins the strands near contact and tapers
            # back into the heavier strand as the fibres separate.
            spine, outer = core[section], branch[section]
            spread = np.sin(np.linspace(0., pi, len(spine)))[:, None]
            film_edge = spine + (outer - spine) * spread
            fill(np.concatenate((spine, film_edge[::-1])), amount)

        def caps(thickness, amount):
            # These rounded ends are part of the material, not input markers.
            for point, size in ((root, thickness[0]), (tip, thickness[-1])):
                pos = tuple(np.rint((point * scale - offset) * 16).astype(int))
                cv2.circle(mask, pos, int(round(size * scale * 16)), amount, -1, cv2.LINE_AA, shift=4)

        if len(strands) >= 2:
            film(a, slice(1, 15), 151)
        if len(strands) == 3:
            film(b, slice(25, 36), 120)
        for curve, thickness in reversed(strands):
            ribbon(curve, thickness + .37, 225)
        caps(radius + .37, 225)
        self._blend(region, mask, (15, 12, 15), opacity * .79)

        mask.fill(0)
        for curve, thickness in reversed(strands):
            ribbon(curve, thickness * .77, 202 if curve is core else 140)
        caps(radius * .77, 202)
        self._blend(region, mask, (102, 60, 23), opacity * .67)

        across = np.float32([.39, -.92])
        gloss = core + across * (radius[:, None] * .36)
        mask.fill(0)
        ribbon(gloss[1:15], radius[1:15] * .27, 216)
        ribbon(gloss[17:29], radius[17:29] * .19, 176)
        ribbon(gloss[31:36], radius[31:36] * .22, 202)
        if len(strands) >= 2:
            ribbon(a[6:30], a_radius[6:30] * .43, 152)
        if len(strands) == 3:
            ribbon(b[11:29], b_radius[11:29] * .53, 107)
        self._blend(region, mask, (241, 185, 81), opacity * .88)

        mask.fill(0)
        ribbon(gloss[3:9], radius[3:9] * .12, 204)
        ribbon(gloss[20:24], radius[20:24] * .10, 176)
        self._blend(region, mask, (255, 222, 143), opacity * .9)
        return canvas
