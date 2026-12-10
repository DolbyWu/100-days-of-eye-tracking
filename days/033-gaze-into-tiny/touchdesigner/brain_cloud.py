"""Render a rotating head outline surrounding a Tiny-driven cortical point cloud."""
from math import cos, exp, sin, tau
from pathlib import Path

import cv2
import numpy as np

if "solid_camera_cloud" not in globals():
    from solid_cloud import solid_camera_cloud


class BrainCloud:
    """Draw true 3D geometry with a deterministic artistic feature assignment."""

    FEATURE_SHAPE = (4, 192)
    FEATURE_COUNT = 768
    PROBE_COLORS = ((92, 226, 231), (244, 191, 112), (190, 157, 253))
    # "mri" remains internally readable for earlier saved TouchDesigner builds.
    VIEW_MODES = ("tiny", "eeg", "meg", "fmri", "fnirs", "ieeg", "mri")
    # Day 20 atlas iris centers transformed into the cortical cloud's RAS units.
    TEMPLATE_EYES = np.float32(((-.390, 1.039, -.680), (.390, 1.039, -.680)))
    # Cheeks, brow, chin and nose define the face-box fit when the far eye is hidden.
    FACE_BOUNDS = np.float32(((-.72, .41, -.54), (.72, .41, -.54), (0., .72, .20),
                              (0., .68, -1.42), (0., 1.23, -.96)))
    FACE_ENVELOPE = np.float32(((-.26, -.58), (.26, -.58), (.47, -.47), (.55, -.20),
                               (.55, .24), (.43, .46), (.26, .56), (-.26, .56),
                               (-.43, .46), (-.55, .24), (-.55, -.20), (-.47, -.47)))

    def __init__(self, asset_path):
        with np.load(asset_path, allow_pickle=False) as asset:
            points = np.array(asset["points"], dtype=np.float32)
            normals = np.array(asset["normals"], dtype=np.float32)
        if (points.ndim != 2 or points.shape[1] != 3 or points.shape != normals.shape
                or len(points) < self.FEATURE_COUNT
                or not np.isfinite(points).all() or not np.isfinite(normals).all()):
            raise ValueError("Expected finite cortical points and normals shaped (N, 3).")
        self.points = points
        lengths = np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-5)
        self.normals = normals / lengths
        self.feature_ids = self._assign_features(points)
        self._probe_points, self.probe_feature_ids = self._choose_probes()
        asset_path = Path(asset_path).resolve()
        self._load_display_layers(asset_path.with_name("head_layers.npz"))
        self._mri_dir = (asset_path.parent.parent.parent /
                         "024-mri-window/assets")
        self._mri = None
        self.point_gain = np.random.default_rng(64).uniform(0.74, 1.16, self.cortex_layer_count).astype(np.float32)
        self._target = np.zeros(self.FEATURE_COUNT, dtype=np.float32)
        self._signal = self._target.copy()
        self._pulse = self._target.copy()
        self._pulse_sign = self._target.copy()
        self._value = self._target.copy()
        self._had_signal = False
        self._started = None
        self._previous_time = None
        self._size = None
        self._background = None
        self._raster = None
        self._view_geometry = {}
        self.face_anchored = False
        self._face_fit = None
        self._eye_weight = 0.
        self._shown_yaw = None
        self._orbit_offset = 0.

    @property
    def head_layer_count(self):
        return len(self._head_points)

    @property
    def cortex_layer_count(self):
        return len(self._cortex_points)

    def _load_display_layers(self, path):
        self._cortex_points = self.points
        self._cortex_normals = self.normals
        self._cortex_feature_ids = self.feature_ids
        self._head_points = np.empty((0, 3), dtype=np.float32)
        self._head_normals = self._head_points
        self._head_gain = np.empty(0, dtype=np.float32)
        self._look_center = np.zeros(3, dtype=np.float32)
        self._canvas_bounds = None
        if not path.is_file():
            return
        with np.load(path, allow_pickle=False) as layers:
            brain = np.asarray(layers["brain_points"], dtype=np.float32)
            brain_normals = np.asarray(layers["brain_normals"], dtype=np.float32)
            head = np.asarray(layers["head_points"], dtype=np.float32)
            head_normals = np.asarray(layers["head_normals"], dtype=np.float32)
            parent = np.asarray(layers["brain_parent"], dtype=np.intp)
        if any(xyz.ndim != 2 or xyz.shape[1] != 3 or not len(xyz)
               or xyz.shape != normals.shape or not np.isfinite(xyz).all() or not np.isfinite(normals).all()
               for xyz, normals in ((brain, brain_normals), (head, head_normals))):
            raise ValueError("Expected finite head and supplemental cortex points with matching normals.")
        if parent.shape != (len(brain),) or parent.min() < 0 or parent.max() >= len(self.feature_ids):
            raise ValueError("Expected one valid original cortex parent per supplemental point.")

        def unit(vectors):
            return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-5)

        self._cortex_points = np.vstack((self.points, brain))
        self._cortex_normals = np.vstack((self.normals, unit(brain_normals)))
        self._cortex_feature_ids = np.concatenate((self.feature_ids, self.feature_ids[parent]))
        self._head_points, self._head_normals = head, unit(head_normals)
        self._head_gain = np.random.default_rng(125).uniform(.68, 1.28, len(head)).astype(np.float32)
        self._look_center = (head.min(axis=0) + head.max(axis=0)) * .5

        # Frame the entire head over the entire camera orbit with one scale.
        # Using a common perspective keeps the inner cortex registered.
        points = np.vstack((head, self._cortex_points)) - self._look_center
        spread = np.zeros(2)
        for azimuth in np.linspace(-1.75, -1.15, 11):
            for elevation in (.12, .24):
                camera, right, up = self._axes(azimuth, elevation)
                perspective = 1. / (1 - np.einsum("ij,j->i", points, camera) * .14)
                spread = np.maximum(spread, [
                    np.max(np.abs(np.einsum("ij,j->i", points, right) * perspective)),
                    np.max(np.abs(np.einsum("ij,j->i", points, up) * perspective)),
                ])
        self._canvas_bounds = np.maximum(spread, .01)

    @classmethod
    def _assign_features(cls, points):
        # Morton ordering keeps nearby dots on a shared feature. A fixed permutation
        # interleaves all four registers without assigning them anatomical meaning.
        normalized = (points - points.min(axis=0)) / np.maximum(np.ptp(points, axis=0), 1e-5)
        voxels = (1023 * normalized).astype(np.uint32)
        morton = np.zeros(len(points), dtype=np.uint32)
        for bit in range(10):
            for axis in range(3):
                morton |= ((voxels[:, axis] >> bit) & 1) << (3 * bit + axis)
        ordered = np.argsort(morton, kind="stable")
        slots = np.arange(len(points)) * cls.FEATURE_COUNT // len(points)
        ids = np.empty(len(points), dtype=np.intp)
        permutation = np.random.default_rng(820).permutation(cls.FEATURE_COUNT)
        ids[ordered] = permutation[slots]
        return ids

    def _choose_probes(self):
        # Surface locations in display coordinates, independent of incoming features.
        # Prefer points whose normals face every extreme of the camera's orbit.
        targets = ((-.63, .535, .17), (-.55, -.06, .57), (-.63, -.59, .06))
        views = np.array([
            (sin(azimuth) * cos(elevation), cos(azimuth) * cos(elevation), sin(elevation))
            for azimuth in (-1.67, -1.30, -.93)
            for elevation in (.14, .30)
        ], dtype=np.float32)
        left = self.points[:, 0] < 0
        visible = left & (np.einsum("ij,kj->ik", self.normals, views).min(axis=1) > .53)
        candidates = np.flatnonzero(visible if visible.any() else left)
        if not len(candidates):
            candidates = np.arange(len(self.points))
        centers, features = [], []
        for target in targets:
            distance = np.sum((self.points[candidates] - target) ** 2, axis=1)
            anchor = candidates[np.argmin(distance)]
            local_distance = np.sum((self.points - self.points[anchor]) ** 2, axis=1)
            neighborhood = (local_distance < .205 ** 2) & (left == left[anchor])
            centers.append(anchor)
            features.append(np.unique(self.feature_ids[neighborhood]))
        return tuple(centers), tuple(features)

    def _draw_probes(self, image, x, y, visible=None):
        height, width = image.shape[:2]
        offsets = ((-42, -24), (13, -36), (43, 17))
        ink = (8, 13, 21)
        for label, anchor, color, (dx, dy) in zip("ABC", self._probe_points, self.PROBE_COLORS, offsets):
            if visible is not None and not visible[anchor]:
                continue
            point = int(round(float(x[anchor]))), int(round(float(y[anchor])))
            cx = min(width - 13, max(12, point[0] + dx))
            cy = min(height - 13, max(12, point[1] + dy))
            side = 1 if cx > point[0] else -1
            elbow = (cx - side * 17, cy)
            edge = (cx - side * 9, cy)
            leader = np.array([point, elbow, edge], dtype=np.int32)
            cv2.polylines(image, [leader], False, ink, 3, cv2.LINE_AA)
            cv2.polylines(image, [leader], False, color, 1, cv2.LINE_AA)
            cv2.circle(image, point, 7, ink, 3, cv2.LINE_AA)
            cv2.circle(image, point, 7, color, 1, cv2.LINE_AA)
            cv2.circle(image, point, 2, color, -1, cv2.LINE_AA)
            cv2.rectangle(image, (cx - 9, cy - 9), (cx + 9, cy + 9), ink, -1)
            cv2.rectangle(image, (cx - 9, cy - 9), (cx + 9, cy + 9), color, 1, cv2.LINE_AA)
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, .42, 1)
            cv2.putText(image, label, (cx - tw // 2, cy + th // 2),
                        cv2.FONT_HERSHEY_SIMPLEX, .42, color, 1, cv2.LINE_AA)

    def _resize(self, width, height):
        if self._size == (width, height):
            return
        self._size = (width, height)
        y, x = np.ogrid[-1:1:complex(height), -1:1:complex(width)]
        glow = np.exp(-2.1 * (x * x + (y + 0.11) ** 2)).astype(np.float32)
        self._background = (np.array([5, 9, 16]) + glow[..., None] * [5, 10, 17]).astype(np.uint8)
        self._raster = np.zeros((height, width, 3), dtype=np.float32)
        self._shell_raster = np.zeros((height, width), dtype=np.float32)
        self._face_pose = None

    def _features(self, registers, elapsed):
        values = np.asarray(registers, dtype=np.float32)
        live = values.shape == self.FEATURE_SHAPE and np.isfinite(values).all()
        if live:
            values = values.ravel()
            if not self._had_signal or not np.array_equal(self._value, values):
                if self._had_signal:
                    change = values - self._value
                    # Highlight the features changing most since the preceding
                    # window. The floor keeps small jitter from lighting up.
                    scale = max(.085, float(np.quantile(np.abs(change), .86)))
                    transient = np.clip((np.abs(change) / scale - .40) / .88, 0, 1) ** 1.35
                    updated = transient > self._pulse
                    self._pulse[updated] = transient[updated]
                    self._pulse_sign[updated] = np.sign(change[updated])
                self._target = np.tanh(values * 0.86)
                self._value = values.copy()
        else:
            # No stale display features while gaze is absent.
            self._target.fill(0.0)
            self._value.fill(0.0)
        self._had_signal = live
        blend = 1.0 - exp(-elapsed * 13.)
        self._signal += blend * (self._target - self._signal)
        self._pulse *= exp(-elapsed * (4.0 if live else 12.0))
        return live

    @staticmethod
    def _axes(azimuth, elevation):
        camera = np.array(
            [sin(azimuth) * cos(elevation), cos(azimuth) * cos(elevation), sin(elevation)],
            dtype=np.float32,
        )
        right = np.array([-cos(azimuth), sin(azimuth), 0], dtype=np.float32)
        return camera, right, np.cross(camera, right)

    def _project(self, points, width, height, axes, scale, placement=None):
        camera, right, up = axes
        center = self._look_center if placement is None else np.zeros(3, dtype=np.float32)
        points = points - center
        depth = np.einsum("ij,j->i", points, camera)
        perspective = np.float32(scale) / (1 - depth * .14)
        u = perspective * np.einsum("ij,j->i", points, right)
        v = -perspective * np.einsum("ij,j->i", points, up)
        if placement is None:
            x, y = width * .50 + u, height * .50 + v
        else:
            cx, cy, roll = placement
            cr, sr = cos(roll), sin(roll)
            x, y = cx + cr * u - sr * v, cy + sr * u + cr * v
        return x, y, depth

    def _face_placement(self, width, height, face, elapsed=1 / 30, orbit_yaw=None):
        """Fit the projected eyes to the eyes in the mirrored camera frame."""
        if face is None:
            self._face_fit = None
            return None
        try:
            x, y, w, h = (float(face[name]) for name in ("x", "y", "width", "height"))
            yaw, roll, pitch = (float(face.get(key) or 0) for key in ("yaw", "roll", "pitch"))
        except (TypeError, ValueError, KeyError, OverflowError):
            return None
        if (not np.isfinite((x, y, w, h, yaw, roll, pitch)).all()
                or not (-.2 <= x <= 1.2 and -.2 <= y <= 1.2)
                or not (.025 <= w <= 1.3 and .025 <= h <= 2.1)):
            return None
        w *= width
        h *= height
        yaw, roll, pitch = np.clip((yaw, roll, pitch), (-1.60, -1.2, -.68), (1.60, 1.2, .68))
        axes = self._axes(yaw, -pitch + .055)
        px, py, _ = self._project(self.FACE_BOUNDS, width, height, axes, 1., (0., 0., roll))
        box_scale = .35 * w / max(float(np.ptp(px)), .65) + .65 * h / max(float(np.ptp(py)), 1.)
        box_fit = np.array((x * width - box_scale * (px.min() + px.max()) * .5,
                            y * height - box_scale * (py.min() + py.max()) * .5, box_scale))
        eye_fit = box_fit
        eye_weight = 0.
        try:
            ex, ey, span = (float(face[name]) for name in ("eyeX", "eyeY", "eyeSpan"))
        except (TypeError, ValueError, KeyError, OverflowError):
            ex, ey, span = 0., 0., 0.
        if (np.isfinite((ex, ey, span)).all() and 0 <= ex <= 1 and 0 <= ey <= 1
                and .09 <= span * width / w <= .88):
            u, v, _ = self._project(self.TEMPLATE_EYES, width, height, axes, 1., (0., 0., roll))
            unit_span = np.hypot(u[1] - u[0], v[1] - v[0])
            eye_scale = float(np.clip(span * width / max(unit_span, .20), .79 * box_scale, 1.35 * box_scale))
            eye_fit = np.array((ex * width - eye_scale * u.mean(), ey * height - eye_scale * v.mean(), eye_scale))
            transition = float(np.clip((abs(yaw) - .62) / .68, 0., 1.))
            eye_weight = 1. - transition ** 2 * (3. - 2. * transition)
        if self._face_fit is None:
            self._eye_weight = eye_weight
            self._face_fit = box_fit + self._eye_weight * (eye_fit - box_fit)
        else:
            self._eye_weight += (eye_weight - self._eye_weight) * (1. - exp(-elapsed / .12))
            target = box_fit + self._eye_weight * (eye_fit - box_fit)
            self._face_fit[:2] += (target[:2] - self._face_fit[:2]) * (1. - exp(-elapsed / .028))
            self._face_fit[2] += (target[2] - self._face_fit[2]) * (1. - exp(-elapsed / .073))
        cx, cy, scale = self._face_fit
        # The live geometry uses the same measured angles as the anchor fit.
        # Ease only the optional preview's angular offset as it returns to the head.
        aim = 0. if orbit_yaw is None else orbit_yaw - yaw
        delta = (aim - self._orbit_offset + tau / 2) % tau - tau / 2
        self._orbit_offset += delta * (1. - exp(-elapsed / .065))
        self._shown_yaw = yaw + self._orbit_offset
        return self._axes(self._shown_yaw, -pitch + .055), float(scale), (cx, cy, roll)

    def _face_outline(self, face, width, height):
        """Cover the measured face, including jaw landmarks beyond the template."""
        center = np.float32((face["x"], face["y"]))
        size = np.float32((face["width"], face["height"]))
        envelope = center + self.FACE_ENVELOPE * size
        jaw = np.asarray(face.get("jaw"), dtype=np.float32)
        if jaw.ndim == 2 and jaw.shape[1] == 2 and len(jaw) >= 3 and np.isfinite(jaw).all():
            envelope = np.vstack((envelope, jaw))
        return cv2.convexHull(envelope * np.float32((width, height)))[:, 0, :]

    def _head_raster(self, width, height, axes, scale, placement=None):
        x, y, _ = self._project(self._head_points, width, height, axes, scale, placement)
        camera, right, up = axes
        facing = np.einsum("ij,j->i", self._head_normals, camera)
        rim = (1. - np.abs(facing)) ** 3
        light = camera * .40 + up * .68 - right * .37
        diffuse = np.clip(np.einsum("ij,j->i", self._head_normals, light), 0., 1.)
        # A thin quiet shell lets the signal read through the face and cranium.
        facing_gain = np.where(facing > -.04, np.float32(1.), np.float32(.41))
        strength = (12. + 28. * diffuse + 98. * rim) * facing_gain * self._head_gain
        self._splat(x, y, strength, self._shell_raster)
        return np.uint8(np.clip(self._shell_raster[:, :, None] * [.83, .93, 1.05], 0, 255))

    def _scalp_rings(self, bands):
        """Place diagram markers on the registered scalp, above the brow."""
        origin = np.array([0., -.09, .09], dtype=np.float32)
        eligible = np.flatnonzero(self._head_points[:, 2] > .02)
        offsets = self._head_points[eligible] - origin
        directions = offsets / np.maximum(np.linalg.norm(offsets, axis=1, keepdims=True), 1e-5)
        rings = []
        for row, (height, count) in enumerate(bands):
            phi = (np.arange(count) + (row % 2) * .5) * tau / count
            ring_radius = np.sqrt(1. - height ** 2)
            targets = np.column_stack((np.cos(phi) * ring_radius, np.sin(phi) * ring_radius,
                                       np.full(count, height)))
            order = np.einsum("ij,kj->ik", directions, targets).argmax(axis=0)
            rings.append(eligible[order])
        return rings

    def _optode_pairs(self):
        """Short bridges between paired markers on the near frontal scalp."""
        eligible = np.flatnonzero((self._head_points[:, 0] < -.14)
                                  & (self._head_points[:, 1] > .22)
                                  & (self._head_points[:, 2] > .01))
        points = self._head_points[eligible]
        targets = ((-.62, .48, .20), (-.51, .69, .27), (-.67, .40, .45),
                   (-.53, .64, .51), (-.49, .42, .68), (-.36, .65, .59))
        pairs = []
        available = np.ones(len(eligible), dtype=bool)
        for target in targets:
            a = np.argmin(np.where(available, np.sum((points - target) ** 2, axis=1), np.inf))
            available[a] = False
            distance = np.linalg.norm(points - points[a], axis=1)
            goal = points[a] + np.array([-.03, .20, -.03])
            candidates = available & (distance > .13) & (distance < .32)
            if not candidates.any():
                continue
            b = np.argmin(np.where(candidates, np.sum((points - goal) ** 2, axis=1), np.inf))
            available[b] = False
            pairs.append((eligible[a], eligible[b]))
        return np.asarray(pairs, dtype=np.intp).reshape(-1, 2)

    def _intracranial_contacts(self):
        """Fit a schematic 4×4 grid of contacts to the right atlas hemisphere."""
        lateral = np.float32((.76, .62, .18))
        facing = np.einsum("ij,j->i", self._cortex_normals, lateral)
        eligible = np.flatnonzero((self._cortex_points[:, 0] > .265) & (facing > .43))
        if len(eligible) < 16:
            return np.empty(0, dtype=np.intp)
        surface = self._cortex_points[eligible]
        selected = []
        # Pick outward-facing sites at fixed atlas coordinates. Position is
        # anatomical; neither the layout nor the contact color is recorded
        # subject data or an output of the gaze model.
        for z in (.23, .325, .42, .515):
            for y in (.30, .41, .52, .63):
                target = np.float32((.69 - .58 * (y - .45),
                                     y + .18 * (z - .36), z + .15 * (y - .45)))
                distance = np.sum(((surface - target) * np.float32((.55, 1., 1.))) ** 2, axis=1)
                if selected:
                    separated = np.min(np.linalg.norm(
                        surface[:, None] - surface[selected], axis=2), axis=1) > .062
                    distance = np.where(separated, distance, np.inf)
                if not np.isfinite(distance).any():
                    return np.empty(0, dtype=np.intp)
                selected.append(int(np.argmin(distance)))
        return eligible[selected]

    def _slice_cells(self, axis):
        """Place tiles within simplified section outlines derived from the template."""
        plane_axes = [index for index in range(3) if index != axis]

        def lift(flat, offset):
            xyz = np.zeros((*flat.shape[:-1], 3), dtype=np.float32)
            xyz[..., plane_axes] = flat
            xyz[..., axis] = offset
            return xyz

        slices = []
        for offset in (.24, -.12, -.48) if axis == 0 else (-.44, -.12, .22):
            outline = self._cortex_points[np.abs(self._cortex_points[:, axis] - offset) < .10][:, plane_axes]
            if len(outline) < 3:
                continue
            hull = cv2.convexHull(np.ascontiguousarray(outline, dtype=np.float32))
            lo, hi = outline.min(axis=0), outline.max(axis=0)
            step = .115
            center = np.array([(a, b) for a in np.arange(lo[0] + .04, hi[0], step)
                               for b in np.arange(lo[1] + .04, hi[1], step)
                               if cv2.pointPolygonTest(hull, (float(a), float(b)), True) > .041],
                              dtype=np.float32).reshape(-1, 2)
            corners = np.array([[-.041, -.041], [.041, -.041],
                                [.041, .041], [-.041, .041]], dtype=np.float32)
            border = lift(hull[:, 0, :], offset)
            slices.append((lift(center[:, None, :] + corners, offset), border))
        return slices

    def _view_levels(self, count, salt):
        """Map existing Tiny features to diagram marks, independent of camera motion."""
        ids = (np.arange(count) * 191 + salt) % self.FEATURE_COUNT
        return np.clip(.56 * np.abs(self._signal[ids]) + .72 * self._pulse[ids], 0, 1)

    def _diagram_overlay(self, image, axes, scale, view_mode, placement):
        key = view_mode, placement is not None
        if key not in self._view_geometry:
            if view_mode == "fmri":
                geometry = self._slice_cells(0 if placement is None else 1)
            elif view_mode == "ieeg":
                geometry = self._intracranial_contacts()
            elif not self.head_layer_count:
                return
            elif view_mode == "fnirs":
                geometry = self._optode_pairs()
            elif view_mode == "eeg":
                geometry = np.unique(np.concatenate(self._scalp_rings(
                    ((.12, 15), (.40, 14), (.66, 11), (.88, 7), (1., 1)))))
            else:
                geometry = self._scalp_rings(((.10, 15), (.38, 14), (.64, 12), (.85, 9), (1., 1)))
            self._view_geometry[key] = geometry

        height, width = image.shape[:2]
        geometry = self._view_geometry[key]

        def coords(points):
            x, y, _ = self._project(points, width, height, axes, scale, placement)
            return np.rint(np.column_stack((x, y))).astype(np.int32)

        def tone(base, level, idle=.35):
            return tuple(int(value * (idle + (1 - idle) * level)) for value in base)

        if view_mode == "eeg":
            markers = self._head_points[geometry] + .015 * self._head_normals[geometry]
            front = np.einsum("ij,j->i", self._head_normals[geometry], axes[0])
            for point, facing, level in zip(coords(markers), front, self._view_levels(len(geometry), 29)):
                if facing < -.13:
                    continue
                point = tuple(point)
                cv2.circle(image, point, 4, (13, 22, 27), -1, cv2.LINE_AA)
                cv2.circle(image, point, 3, tone((111, 234, 204), level, .55), 1, cv2.LINE_AA)
                cv2.circle(image, point, 1 + int(level > .68), tone((142, 255, 219), level), -1, cv2.LINE_AA)
        elif view_mode == "meg":
            offset = 0
            for ring in geometry:
                markers = self._head_points[ring] + .17 * self._head_normals[ring]
                markers[:, 2] += .04
                projected = coords(markers)
                facing = np.einsum("ij,j->i", self._head_normals[ring], axes[0])
                levels = self._view_levels(offset + len(ring), 53)[offset:]
                offset += len(ring)
                if len(ring) > 2:
                    cv2.polylines(image, [projected], True, (41, 75, 110), 1, cv2.LINE_AA)
                for (x, y), front, level in zip(projected, facing, levels):
                    lo, hi = (x - 3, y - 3), (x + 3, y + 3)
                    cv2.rectangle(image, lo, hi, (12, 22, 35), -1)
                    cv2.rectangle(image, lo, hi, tone((119, 198, 255), level, .52 if front > 0 else .24),
                                  1, cv2.LINE_AA)
                    if front > 0:
                        cv2.circle(image, (x, y), 1, tone((174, 225, 254), level), -1, cv2.LINE_AA)
        elif view_mode == "fnirs":
            markers = self._head_points[geometry] + .023 * self._head_normals[geometry]
            points = coords(markers.reshape(-1, 3)).reshape(-1, 2, 2)
            for (source, detector), level in zip(points, self._view_levels(len(points), 101)):
                a, b = tuple(source), tuple(detector)
                cv2.line(image, a, b, tone((250, 178, 91), level, .54), 1, cv2.LINE_AA)
                cv2.circle(image, a, 3, tone((255, 127, 87), level, .58), -1, cv2.LINE_AA)
                cv2.circle(image, b, 3, (31, 25, 26), -1, cv2.LINE_AA)
                cv2.circle(image, b, 3, tone((254, 212, 146), level, .60), 1, cv2.LINE_AA)
        elif view_mode == "ieeg":
            if not len(geometry):
                return
            normals = self._cortex_normals[geometry]
            markers = self._cortex_points[geometry] + .016 * normals
            x, y, depth = self._project(markers, width, height, axes, scale, placement)
            projected = np.rint(np.column_stack((x, y))).astype(np.int32)
            facing = np.einsum("ij,j->i", normals, axes[0])
            visible = facing > -.095
            radius = int(np.clip(round(scale * .029), 2, 4))
            for i in range(len(projected)):
                for j in (i + 1 if i % 4 < 3 else -1, i + 4 if i < 12 else -1):
                    if j >= 0 and visible[i] and visible[j]:
                        cv2.line(image, tuple(projected[i]), tuple(projected[j]),
                                 (89, 58, 129), 1, cv2.LINE_AA)
            for i in np.argsort(depth):
                if not visible[i]:
                    continue
                point = tuple(projected[i])
                light = float(np.clip((facing[i] + .095) / .55, 0, 1))
                cv2.circle(image, point, radius + 1, tone((112, 59, 176), light, .49), 1, cv2.LINE_AA)
                cv2.circle(image, point, radius, tone((174, 113, 246), light, .58), -1, cv2.LINE_AA)
                cv2.circle(image, point, max(1, radius - 1), tone((229, 197, 255), light, .64), -1, cv2.LINE_AA)
        else:
            for layer, (tiles, boundary) in enumerate(geometry):
                levels = self._view_levels(len(tiles), 173 + layer * 53)
                # Leave the posterior slices darker to cue their depth.
                opacity = .40 + .30 * layer
                for tile, level in zip(coords(tiles.reshape(-1, 3)).reshape(-1, 4, 2), levels):
                    cv2.fillConvexPoly(image, tile, tone((221, 151, 249), level * opacity, .17), cv2.LINE_AA)
                cv2.polylines(image, [coords(boundary)], True, (151, 116, 192), 1, cv2.LINE_AA)

    def _mri_slice(self, image, axes, scale, placement, aperture=None):
        """Project a masked structural slice from the existing MNI MRI atlas."""
        if self._mri is None:
            files = [self._mri_dir / filename for filename in ("coronal.png", "coronal-mask.png")]
            if not all(path.is_file() for path in files):
                self._mri = False
                return image
            scans = [cv2.imread(str(path), cv2.IMREAD_GRAYSCALE) for path in files]
            if any(scan is None or scan.shape != (1280, 1280) for scan in scans):
                self._mri = False
                return image
            # The coronal MNI y=+9 mm tile is #35 in Day 24's 8x8 atlas.
            x0, y0 = (35 % 8) * 160 + 1, (35 // 8) * 160 + 1
            gray, mask = (scan[y0:y0+158, x0:x0+158] for scan in scans)
            nz = cv2.findNonZero(mask)
            if nz is None:
                self._mri = False
                return image
            x0, y0, w, h = cv2.boundingRect(nz)
            gray = gray[y0:y0+h, x0:x0+w].astype(np.float32) / 255
            mask = mask[y0:y0+h, x0:x0+w].astype(np.float32) / 255
            alpha = mask * (.33 + .49 * gray)
            color = (29 + 245 * gray[..., None]) * np.array([.88, .96, 1.], np.float32)
            rgb = np.minimum(color, 255) * alpha[..., None]
            self._mri = (np.dstack((rgb, alpha * 255)).astype(np.uint8),
                         np.float32([[0, 0], [w-1, 0], [w-1, h-1], [0, h-1]]))
        if self._mri is False:
            return image
        texture, uv = self._mri
        # RAS left is screen right in this viewer-facing coronal plane.
        corners = np.array([[-.73, .04, .73], [.73, .04, .73],
                            [.73, .04, -.66], [-.73, .04, -.66]], dtype=np.float32)
        height, width = image.shape[:2]
        x, y, _ = self._project(corners, width, height, axes, scale, placement)
        plane = np.float32(np.column_stack((x, y)))
        transform = cv2.getPerspectiveTransform(uv, plane)
        mask = cv2.warpPerspective(texture, transform, (width, height), flags=cv2.INTER_LINEAR)
        if aperture is not None:
            mask = mask.astype(np.float32) * (aperture[..., None] * np.float32(1 / 255))
        blended = image.astype(np.float32) * (1 - mask[..., 3:4] * np.float32(1 / 255)) + mask[..., :3]
        return np.uint8(np.clip(blended, 0, 255))

    @staticmethod
    def _splat(x, y, values, raster):
        height, width = raster.shape[:2]
        xi = np.floor(x).astype(np.intp)
        yi = np.floor(y).astype(np.intp)
        inside = (xi >= 0) & (yi >= 0) & (xi < width - 1) & (yi < height - 1)
        u = x[inside] - xi[inside].astype(np.float32)
        v = y[inside] - yi[inside].astype(np.float32)
        index = xi[inside] + width * yi[inside]
        values = values[inside]
        raster.fill(0)
        flat = raster.reshape((-1,) + raster.shape[2:])
        for offset, weight in ((0, (1-u)*(1-v)), (1, u*(1-v)), (width, (1-u)*v), (width+1, u*v)):
            if values.ndim == 2:
                weight = weight[:, None]
            np.maximum.at(flat, index + offset, values * weight)

    def render(self, width, height, registers, now, *, draw_probes=False, view_mode="tiny",
               background=None, face=None, orbit_yaw=None):
        """Return a contiguous RGB image, optionally locked to the live head."""
        if width < 2 or height < 2:
            raise ValueError("The point cloud panel must be at least 2 x 2 pixels.")
        if view_mode not in self.VIEW_MODES:
            raise ValueError(f"Unknown point cloud view: {view_mode!r}.")
        self._resize(width, height)
        now = float(now)
        if self._started is None:
            self._started = now
        elapsed = 1.0 / 60 if self._previous_time is None else np.clip(now - self._previous_time, 0, 0.2)
        self._previous_time = now
        live = self._features(registers, elapsed)
        orbit = now - self._started
        placement = None
        self.face_anchored = False
        if background is not None:
            if background.shape != (height, width, 3) or background.dtype != np.uint8:
                raise ValueError("Camera background must be an RGB uint8 image matching the panel.")
            detected = self._face_placement(width, height, face, elapsed, orbit_yaw)
            if detected is None and orbit_yaw is None:
                return np.ascontiguousarray(background)
            if detected is not None:
                axes, scale, placement = detected
                self.face_anchored = orbit_yaw is None
        if orbit_yaw is not None and placement is None:
            axes = self._axes(orbit_yaw, .18)
            scale = min(width * .23, height * .40 / self._canvas_bounds[1]) if self._canvas_bounds is not None else height * .43
        elif placement is None and self._canvas_bounds is None:
            angle = 1.30 if view_mode == "ieeg" else -1.30
            axes = self._axes(angle + .37 * sin(tau * orbit / 20.), .22 + .08 * sin(tau * orbit / 27.))
            scale = min(width * .423, height * .54)
        elif placement is None:
            angle = -1.45 + .29 * sin(tau * orbit / 20.)
            elevation = .18 + .055 * sin(tau * orbit / 27.)
            if view_mode == "fmri":
                angle, elevation = -.99 + .11 * sin(tau * orbit / 20.), .29
            elif view_mode == "ieeg":
                angle, elevation = 1.19 + .19 * sin(tau * orbit / 20.), .22
            elif view_mode == "mri":
                angle, elevation = -.53 + .10 * sin(tau * orbit / 24.), .19
            axes = self._axes(angle, elevation)
            headroom = .402 if view_mode == "meg" else .474
            scale = min(width * .445 / self._canvas_bounds[0], height * headroom / self._canvas_bounds[1])
        x, y, depth = self._project(self._cortex_points, width, height, axes, scale, placement)
        camera, right, up = axes

        # Approximate surface occlusion in three-pixel bins. Let dim rear points
        # show through so the depth and silhouette remain perceptible.
        bins_w, bins_h = (width + 2) // 3, (height + 2) // 3
        bx = np.clip(x.astype(np.intp) // 3, 0, bins_w - 1)
        by = np.clip(y.astype(np.intp) // 3, 0, bins_h - 1)
        key = bx + by * bins_w
        closest = np.full(bins_w * bins_h, -np.inf, dtype=np.float32)
        np.maximum.at(closest, key, depth)
        visibility = 0.14 + 0.86 * np.exp(-7.8 * (closest[key] - depth))

        light = camera * 0.64 + up * 0.66 - right * 0.40
        facing = np.clip(np.einsum("ij,j->i", self._cortex_normals, camera), 0, 1)
        diffuse = np.clip(np.einsum("ij,j->i", self._cortex_normals, light), 0, 1)
        surface = (0.32 + 0.51 * diffuse + 0.17 * (1 - facing) ** 2) * visibility * self.point_gain
        strengths = self._signal[self._cortex_feature_ids]
        pulses = self._pulse[self._cortex_feature_ids]
        direction = self._pulse_sign[self._cortex_feature_ids]
        magnitude = np.abs(strengths)
        mix = 0.5 + 0.5 * strengths
        positive = np.array([68, 221, 255], dtype=np.float32)
        negative = np.array([192, 126, 255], dtype=np.float32)
        palette = negative + mix[:, None] * (positive - negative)
        flash_palette = np.where(direction[:, None] >= 0,
                                 np.array([82, 252, 255], dtype=np.float32),
                                 np.array([211, 113, 255], dtype=np.float32))
        idle_floor = .36 if self.face_anchored else .25
        strengths = (.45 if live else idle_floor) + .53 * magnitude
        colors = np.minimum((palette * strengths[:, None] + flash_palette * (2.20 * pulses[:, None]))
                            * surface[:, None], 255).astype(np.float32)
        if view_mode == "mri":
            colors = (np.array([97, 133, 159], np.float32) * surface[:, None] * np.float32(.56))
        elif view_mode == "ieeg":
            colors = np.array([111, 85, 156], np.float32) * surface[:, None] * np.float32(.39)
        elif view_mode != "tiny":
            colors *= np.float32(.64 if self.face_anchored else .18)

        schematic = view_mode not in ("tiny", "mri")
        solid = background is not None or orbit_yaw is not None
        aperture = np.zeros((height, width), dtype=np.uint8) if solid and view_mode in ("fmri", "ieeg", "mri") else None
        if solid:
            outline = self._face_outline(face, width, height) if background is not None and placement is not None else None
            hx, hy, hz = self._project(self._head_points, width, height, axes, scale, placement)
            image = solid_camera_cloud(self._background if background is None else background,
                                       np.column_stack((hx, hy)), hz, self._head_normals,
                                       np.column_stack((x, y)), depth, self._cortex_normals,
                                       axes, colors, mode=view_mode, opacity_out=aperture, face_outline=outline)
        else:
            self._splat(x, y, colors, self._raster)
            sharp = np.clip(self._raster, 0, 255).astype(np.uint8)
            luminous = cv2.GaussianBlur(sharp, (7, 7), 1.25)
            result = cv2.addWeighted(sharp, 1.38, luminous, 1.06, 0)
            image = cv2.add(self._background, result)
            if self.head_layer_count:
                image = cv2.add(image, self._head_raster(width, height, axes, scale))
        if schematic:
            if aperture is not None:
                diagram = image.copy()
                self._diagram_overlay(diagram, axes, scale, view_mode, placement)
                mask = aperture[..., None].astype(np.float32) / 255
                image = np.rint(image * (1 - mask) + diagram * mask).astype(np.uint8)
            else:
                self._diagram_overlay(image, axes, scale, view_mode, placement)
        if view_mode == "mri":
            image = self._mri_slice(image, axes, scale, placement, aperture)
        if draw_probes and view_mode != "mri":
            visible = (facing > .36) & (self._cortex_points[:, 2] > -.44) if solid else None
            self._draw_probes(image, x, y, visible)
        return np.ascontiguousarray(image)
