"""Composite the live Mac camera and the independent Tiny head."""
import json
from math import exp, pi, sin, tau
from pathlib import Path
from time import monotonic, time

import cv2
import numpy as np

INK = (10, 14, 22)
PANEL = (16, 24, 33)
LINE = (55, 66, 78)
WHITE = (231, 243, 248)
DIM = (142, 163, 176)
CYAN = (102, 226, 221)
AMBER = (240, 184, 108)
W, H = 1280, 720
DISPLAY_SCALE = 2
CAMERA = (32, 181, 608, 342)
NEON_EYES = (32, 555, 298, 149)
PUPIL_FOOTER_HEIGHT = 24
GAZE_DATA = (344, 555, 296, 149)
CORTEX = (674, 207, 574, 318)
MODE_TABS = (674, 80, 574, 24)
ORBIT_TAB = (1122, 217, 116, 24)
PROBE_PLOT = (674, 533, 574, 165)
FLIGHT_SECONDS = .45
ENCODER_FORMULA = "W = [(x, y, v)]  [50 × 3]    →    H = Tiny(Adapter(W))  [4 × 192]"
PROBE_FORMULA = "RMS(g) = √(Σ H[j]² / |S(g)|),   j in S(g)"
VIEW_MODES = (
    ("tiny", "Tiny", "TINY  /  HEAD AND CORTICAL PROBES"),
    ("eeg", "EEG", "EEG VIEW  /  SCALP ELECTRODES"),
    ("meg", "MEG", "MEG VIEW  /  SENSORS AROUND HEAD"),
    ("fmri", "fMRI", "fMRI VIEW  /  BRAIN SLICES"),
    ("fnirs", "fNIRS", "fNIRS VIEW  /  SOURCE AND DETECTOR PAIRS"),
    ("ieeg", "iEEG", "iEEG VIEW  /  INTRACRANIAL EEG"),
)


def text(canvas, value, x, y, scale=.49, rgb=DIM, weight=1):
    value = str(value).encode("ascii", errors="replace").decode("ascii")
    cv2.putText(canvas, value[:104], (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, rgb, weight, cv2.LINE_AA)


def stroke(canvas, x, y, w, h):
    cv2.rectangle(canvas, (x, y), (x + w - 1, y + h - 1), LINE, 1)


def draw_gaze_links(canvas, active, age, interval):
    """Connect the shared gaze window to the head and its feature plot."""
    start = GAZE_DATA[0] + GAZE_DATA[2]
    recipient = CORTEX[0]
    junction = (start + recipient) // 2
    source_y = GAZE_DATA[1] + GAZE_DATA[3] // 2
    head_y = CORTEX[1] + CORTEX[3] // 2
    color = (71, 176, 183) if active else (52, 67, 80)
    cv2.line(canvas, (start, source_y), (junction, source_y), color, 1, cv2.LINE_AA)
    cv2.line(canvas, (junction, source_y), (junction, head_y), color, 1, cv2.LINE_AA)
    for y in (source_y, head_y):
        cv2.arrowedLine(canvas, (junction, y), (recipient - 2, y), color, 1, cv2.LINE_AA,
                        tipLength=.32)
    if active:
        travel = max(0., min(1., age / interval))
        cv2.circle(canvas, (junction, round(source_y + travel * (head_y - source_y))),
                   2, CYAN, -1, cv2.LINE_AA)
        cv2.circle(canvas, (round(start + travel * (recipient - start - 2)), source_y),
                   2, CYAN, -1, cv2.LINE_AA)


def draw_key_dot(canvas, point, color):
    units = DISPLAY_SCALE * 16
    center = tuple(round(value * units) for value in point)
    cv2.circle(canvas, center, round(KEY_DOT_RADIUS * units), color, -1, cv2.LINE_AA, shift=4)


def draw_pupil_footer(canvas, diameters):
    x, y, w, h = NEON_EYES
    scale = DISPLAY_SCALE
    top = y + h - PUPIL_FOOTER_HEIGHT
    left, right = (x + 1) * scale, (x + w - 1) * scale
    footer = canvas[top * scale:(y + h - 1) * scale, left:right]
    footer[:] = PANEL
    cv2.line(footer, (0, 0), (right - left - 1, 0), LINE, 1, cv2.LINE_AA)
    baseline = 16 * scale
    text(footer, "PUPIL DIAMETER / mm", 9 * scale, baseline, .38 * scale, DIM)
    for eye, offset, diameter, color in zip(("L", "R"), (150, 222), diameters, (CYAN, (190, 157, 253))):
        value = "--" if diameter is None else f"{diameter:.2f}"
        text(footer, f"{eye}  {value}", (offset - 1) * scale, baseline, .46 * scale,
             DIM if diameter is None else color)


def fit_video(frame, width, height):
    scale = min(width / frame.shape[1], height / frame.shape[0])
    w, h = max(1, round(frame.shape[1] * scale)), max(1, round(frame.shape[0] * scale))
    return cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)


def mode_at_pixel(x, y):
    ox, oy, ow, oh = ORBIT_TAB
    if ox <= x < ox + ow and oy <= y < oy + oh:
        return "orbit"
    px, py, w, h = MODE_TABS
    x, y = x - px, y - py
    for mode, (left, top, width, height) in PinchSelector().tab_rects(w, h):
        if left <= x < left + width and top <= y < top + height:
            return mode
    return None


def osc_channel(node, name):
    for key in ("/" + name, name):
        channel = node[key]
        if channel is not None:
            return float(channel.eval())
    return None


class Monitor:
    def __init__(self):
        self.state = {}
        self.signature = None
        self.registers = None
        self.gaze_window = None
        self.last_osc = 0.
        self.last_packet = None
        self.last_gaze_packet = None
        self.last_gaze_at = -1.
        self.pupil_sizes = (None, None)
        self.next_health = 0.
        self.brain = None
        self.brain_error = None
        self.probe_plot = ProbePlot()
        self.probe_session = None
        self.cortex_frame = None
        self.cortex_tick = -1
        self.view_mode = "tiny"
        folder = Path(project.folder).resolve()
        self.mac = MacCamera(folder, track_face=False)
        self.neon = NeonVideoPanels()
        self.pinch = PinchSelector(modes=tuple((mode, title) for mode, title, _ in VIEW_MODES))
        self.tether = ViscousTether()
        self.font = GestureFont(folder / "assets" / "gesture_glyphs.npz", DISPLAY_SCALE)
        self.words = []
        self.camera_keys = []
        self.flying_key = None
        self.display_frame = np.empty((H * DISPLAY_SCALE, W * DISPLAY_SCALE, 3), dtype=np.uint8)
        self.mode_started = monotonic()
        self.mac_tick = -1
        self.mac_frame, self.hands = None, {}
        self.eyes_frame = None
        self.gaze_panel = None
        self.orbit_preview = False
        self.orbit_angle, self.orbit_velocity, self.orbit_at = -1.03, .19, monotonic()
        self.flight = None

    def update_state(self, root):
        setting = root.par.Statepath.eval().strip()
        location = Path(setting) if setting else Path(project.folder).parent / "results/touchdesigner_state.json"
        try:
            stat = location.stat()
            signature = location, stat.st_ino, stat.st_mtime_ns
            if signature == self.signature:
                return
            state = json.loads(location.read_text(encoding="utf-8"))
            if not isinstance(state, dict):
                return
            self.signature = signature
        except (OSError, ValueError):
            self.state, self.registers, self.gaze_window, self.signature = {}, None, None, None
            if root.op("features").numRows:
                root.op("features").clear()
            return
        self.state = state
        try:
            values = np.asarray(state.get("registers"), dtype=np.float32)
        except (ValueError, TypeError):
            values = np.zeros(0)
        self.registers = values if values.shape == (4, 192) and np.isfinite(values).all() else None
        try:
            gaze_window = np.asarray(state.get("gaze_window"), dtype=np.float32)
        except (ValueError, TypeError):
            gaze_window = np.zeros(0)
        self.gaze_window = (
            gaze_window if gaze_window.shape == (50, 3) and np.isfinite(gaze_window).all() else None
        )
        table = root.op("features")
        table.clear()
        if self.registers is not None:
            for row in self.registers:
                table.appendRow([float(value) for value in row])

    def gaze(self, root, now, coordinate_space="scene"):
        self.pupil_sizes = (None, None)
        osc = root.op("neon_osc")
        packet = tuple(osc_channel(osc, key) for key in ("session", "clock", "gaze_t"))
        if any(item is not None for item in packet) and packet != self.last_packet:
            # A timed-out bridge can leave the final channel values held.
            self.last_packet = packet
            self.last_osc = now
        if now - self.last_osc > .9:
            return None, False
        session, _, gaze_stamp = packet
        gaze_packet = (session, gaze_stamp)
        if (session is not None and gaze_stamp is not None and np.isfinite(gaze_stamp)
                and gaze_stamp >= 0 and gaze_packet != self.last_gaze_packet):
            self.last_gaze_packet, self.last_gaze_at = gaze_packet, now
        if now - self.last_gaze_at > .4:
            return None, True
        pupil = (osc_channel(osc, name) for name in ("pupil_l", "pupil_r"))
        self.pupil_sizes = tuple(
            size if size is not None and np.isfinite(size) and size > 0 else None for size in pupil
        )
        if coordinate_space == "surface":
            if osc_channel(osc, "surface_on") != 1.:
                return None, True
            x, y, worn = (osc_channel(osc, key) for key in ("gx", "gy", "valid"))
            y = 1. - y if y is not None else None
        else:
            x, y, worn = (osc_channel(osc, key) for key in ("raw_gx", "raw_gy", "worn"))
        if coordinate_space != "surface" and (x is None or y is None):
            x, y, worn = (osc_channel(osc, key) for key in ("gx", "gy", "valid"))
            if y is not None:
                y = 1. - y
        if None in (x, y, worn) or worn < .5 or not (0 <= x <= 1 and 0 <= y <= 1):
            return None, True
        return (x, y), True

    def health(self, now, status, has_osc, gaze, registers, window):
        if now < self.next_health:
            return
        self.next_health = now + 1.
        path = Path(project.folder).parent / "results/touchdesigner_monitor.json"
        if not path.parent.is_dir():
            return
        tmp = path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps({
                "timestamp": now,
                "model_status": status,
                "osc_connected": has_osc,
                "gaze_valid": gaze is not None,
                "register_shape": [4, 192] if registers else None,
                "gaze_panel_input": "tiny_window" if window is not None else ("osc" if gaze else "waiting"),
                "gaze_panel_samples": int(np.count_nonzero(window[:, 2])) if window is not None else 0,
                "neon_eyes_connected": self.eyes_frame is not None,
                "pupil_left_available": self.pupil_sizes[0] is not None,
                "pupil_right_available": self.pupil_sizes[1] is not None,
                "point_cloud_rendered": self.brain is not None,
                "point_cloud_live": self.brain is not None and self.view_mode != "ieeg"
                and bool(registers) and status == "live",
                "feature_window_seconds": self.state.get("start_seconds") if registers else None,
                "point_cloud_error": self.brain_error,
                "head_layer_points": self.brain.head_layer_count if self.brain is not None else 0,
                "cortex_layer_points": self.brain.cortex_layer_count if self.brain is not None else 0,
                "view_mode": self.view_mode,
                "mac_camera_connected": self.mac_frame is not None,
                "mac_camera_status": self.mac.status,
                "layout": "mac_left_independent_head_right",
                "face_overlay_rendered": False,
                "orbit_preview": self.orbit_preview,
                "word_in_flight": self.flight[1] if self.flight is not None else None,
                "word_held": self.pinch.grabbing,
                "tether_active": self.tether.active and self.mac_frame is not None,
                "hand_tracked": bool(self.hands),
                "left_hand_tracked": "left" in self.hands,
                "right_hand_tracked": "right" in self.hands,
                "chart_source": "gaze_tiny",
                "shift_forecast_ready": status == "live" and
                isinstance(self.state.get("analysis"), dict) and
                self.state["analysis"].get("shift_score") is not None,
                "probe_visible_windows": self.probe_plot.sample_count,
                "probe_latest_rms": self.probe_plot.latest_values,
            }) + "\n")
            tmp.replace(path)
        except OSError:
            pass

    def render_cortex(self, canvas, now, registers, tick):
        x, y, w, h = CORTEX
        frame = canvas[y:y + h, x:x + w]
        if self.brain is None and self.brain_error is None:
            try:
                self.brain = BrainCloud(Path(project.folder) / "brain_cloud.npz")
            except (OSError, KeyError, ValueError) as exc:
                self.brain_error = str(exc)
        if self.brain is None:
            frame[:] = PANEL
            text(canvas, "Cortical point cloud asset unavailable", x + 24, y + h // 2, .54, AMBER)
        else:
            # Bound the cost of the denser particle pass without throttling the
            # independent video crop, gaze cursor, or chart.
            if self.cortex_frame is None or tick != self.cortex_tick:
                self.cortex_frame = self.brain.render(
                    w, h, registers, now, draw_probes=True, view_mode=self.view_mode,
                    orbit_yaw=self.orbit_angle,
                )
                self.cortex_tick = tick
            frame[:] = self.cortex_frame
        ox, oy, ow, oh = ORBIT_TAB
        self.words.append(("O   SLOW VIEW" if self.orbit_preview else "O   360 VIEW",
                           ox + ow / 2, oy + oh / 2, 12, CYAN if self.orbit_preview else WHITE))
        stroke(canvas, x, y, w, h)

    def update_presentation(self, root, clock, selected):
        _, _, width, height = CAMERA
        mode_value = root.par.Viewmode
        self.orbit_preview = bool(root.par.Orbitview.eval())
        elapsed = min(.12, max(0., clock - self.orbit_at))
        velocity = tau / 12 if self.orbit_preview else .19
        if selected == "ieeg" and not self.orbit_preview:
            # Ease toward the electrode side and keep it visible in slow view.
            aim = 1.18 + .22 * sin((clock - self.mode_started) * .45)
            error = (aim - self.orbit_angle + pi) % tau - pi
            velocity = min(2.4, max(-2.4, 2.8 * error))
        self.orbit_velocity += (velocity - self.orbit_velocity) * (1 - exp(-elapsed / .45))
        self.orbit_angle = (self.orbit_angle + elapsed * self.orbit_velocity) % tau
        self.orbit_at = clock

        held_key = self.pinch.held_key
        pulled = self.pinch.update(self.hands, width, height, selected, now=clock,
                                   measure=self.font.measure)
        anchor, end = self.pinch.pull_segment() or (None, None)
        self.tether.update(clock, anchor, end)
        if self.flight is not None:
            started, destination, _, launch_mode = self.flight
            if selected != launch_mode:
                self.flight = None
            elif clock - started >= FLIGHT_SECONDS:
                mode_value.val = selected = destination
                self.flight = None
            if self.flight is None:
                self.next_health = 0.
        if pulled in mode_value.menuNames and self.flight is None:
            self.flight = (clock, pulled, held_key, selected)
            self.next_health = 0.
        return selected

    def render_flight(self, clock):
        if self.flight is None:
            return
        started, _, (word, (dot_x, dot_y)), _ = self.flight
        label, label_x, label_y, size, color = word
        sx, sy = CAMERA[0] + dot_x, CAMERA[1] + dot_y
        progress = float(np.clip((clock - started) / FLIGHT_SECONDS, 0., 1.))
        x, y, w, h = CORTEX
        dx, dy = x + .50 * w, y + .39 * h
        travel = 1. - (1. - progress) ** 1.5
        fx, fy = sx + (dx - sx) * travel, sy + (dy - sy) * travel - 69. * sin(pi * progress)
        self.flying_key = ((label, fx + (label_x - dot_x), fy + (label_y - dot_y), size, color), (fx, fy))

    def label_left(self, text_value, x, y, size, color):
        width, _ = self.font.measure(text_value, size)
        self.words.append((text_value, x + width / 2, y, size, color))

    def render_neon(self, canvas, gaze, window, status, coordinate_space):
        x, y, w, h = NEON_EYES
        self.label_left("NEON EYES", x, y - 13, 14, WHITE)
        image_height = h - PUPIL_FOOTER_HEIGHT
        region = canvas[y:y + image_height, x:x + w]
        region[:] = PANEL
        if self.eyes_frame is None:
            text(canvas, "Waiting for eye video", x + 14, y + image_height // 2, .42)
        else:
            image = fit_video(self.eyes_frame, w, image_height)
            ih, iw = image.shape[:2]
            left, top = (w - iw) // 2, (image_height - ih) // 2
            region[top:top + ih, left:left + iw] = image
        stroke(canvas, x, y, w, h)
        x, y, w, h = GAZE_DATA
        self.label_left("NEON GAZE DATA", x, y - 13, 14, WHITE)
        self.gaze_panel = render_gaze_panel(
            w * DISPLAY_SCALE, h * DISPLAY_SCALE, window, self.state.get("analysis"), status,
            latest=gaze if status != "replay" else None, coordinate_space=coordinate_space,
        )
        stroke(self.gaze_panel, 0, 0, w * DISPLAY_SCALE, h * DISPLAY_SCALE)

    def render_probe_plot(self, canvas, now, status, interval):
        sample_clock = self.state.get("clock")
        if status in ("live", "replay") and self.brain is not None:
            key = tuple(self.state.get(field) for field in (
                "source_session", "source_epoch_ns", "windows_encoded", "start_seconds",
            ))
            if key[:2] != self.probe_session:
                self.probe_plot.observe(now, None, None, ())
                self.probe_session = key[:2]
            self.probe_plot.observe(
                sample_clock, key, self.registers, self.brain.probe_feature_ids,
                source=status, analysis=self.state.get("analysis"), expected_interval_s=interval,
            )
        else:
            self.probe_plot.observe(now, None, None, ())
        x, y, w, h = PROBE_PLOT
        chart = self.probe_plot.render(w, h, now, status=status)
        canvas[y:y+h, x:x+w] = chart
        stroke(canvas, x, y, w, h)

    def render_probe_legend(self, canvas):
        if self.brain is None:
            return
        for i, (name, location, group, color) in enumerate(zip(
            "ABC", ("Front", "Upper side", "Back"),
            self.brain.probe_feature_ids, self.brain.PROBE_COLORS,
        )):
            text(canvas, f"{name} {location} / {len(group)} features",
                 678 + i * 193, 200, .40, color)

    def render(self, root, clock):
        self.words.clear()
        self.camera_keys.clear()
        self.flying_key = None
        self.update_state(root)
        now = time()
        current = self.state
        coordinate_space = "surface" if current.get("coordinate_space") == "surface" else "scene"
        gaze, has_osc = self.gaze(root, now, coordinate_space)
        status = current.get("status", "waiting")
        interval = current.get("window_interval_s", 1.)
        if not isinstance(interval, (int, float)) or not 0 < interval <= 1.:
            interval = 1.
        sample_clock = current.get("clock")
        if status in ("live", "replay"):
            if (self.registers is None or not isinstance(sample_clock, (int, float))
                    or not 0 <= clock - sample_clock <= max(.5, interval * 2.4)):
                status = "waiting"
        mode_value = getattr(root.par, "Viewmode", None)
        selected = mode_value.eval() if mode_value is not None else "tiny"
        tick = int(clock * 30.)
        _, _, width, height = CAMERA
        if tick != self.mac_tick:
            self.mac_frame, _, self.hands = self.mac.update(
                root.op("mac_camera"), clock, width, height, enabled=root.par.Showmac.eval()
            )
            if not root.fetch("verify_without_video", False):
                self.eyes_frame = self.neon.get_eyes(current.get("device_host"))
            self.mac_tick = tick
        selected = self.update_presentation(root, clock, selected)
        mode, title = next(((name, label) for name, _, label in VIEW_MODES if name == selected),
                           (VIEW_MODES[0][0], VIEW_MODES[0][2]))
        if mode != self.view_mode:
            self.view_mode = mode
            self.cortex_tick = -1
            self.next_health = 0.
            self.mode_started = clock
        canvas = np.full((H, W, 3), INK, dtype=np.uint8)
        text(canvas, "EYE TRACKING CHALLENGE", 32, 37, .56, CYAN)
        text(canvas, "Gaze into Tiny", 29, 92, 1.56, WHITE, 3)
        text(canvas, "NEON BRIDGE  >  GAZE ADAPTER  >  META TINY", 698, 67, .53, WHITE)
        tx, ty, tw, th = MODE_TABS
        labels = dict((key, title) for key, title, _ in VIEW_MODES)
        for index, (key, (left, top, width, height)) in enumerate(self.pinch.tab_rects(tw, th)):
            self.words.append((f"{index}  {labels[key]}", tx + left + width / 2, ty + top + height / 2,
                               16, (255, 231, 99) if key == mode else WHITE))
        cv2.line(canvas, (32, 119), (1247, 119), LINE, 1)

        text(canvas, "MAC CAMERA", 32, 162, .56, WHITE)
        text(canvas, title, 674, 151, .54, WHITE)
        self.label_left(ENCODER_FORMULA, 674, 167, 14, CYAN)
        self.label_left(PROBE_FORMULA, 674, 181, 14, WHITE)
        text(canvas, "v = valid (0 or 1)", 1072, 185, .37)
        text(canvas, "g = A / B / C", 930, 185, .37)
        x, y, w, h = CAMERA
        box = canvas[y:y + h, x:x + w]
        if self.mac_frame is not None:
            box[:] = self.mac_frame
            self.camera_keys = self.pinch.layout_keys(w, h, self.font.measure)
        else:
            box[:] = PANEL
            text(canvas, self.mac.status, x + 24, y + h // 2, .62, WHITE)
        stroke(canvas, x, y, w, h)

        show = self.registers is not None and status in ("live", "replay")
        caption = {"live": "GAZE LIVE", "replay": "GAZE REPLAY", "error": "TINY ERROR"}.get(status, "GAZE WAITING")
        text(canvas, caption, 1144, 162, .43, CYAN if show else AMBER)
        self.render_cortex(canvas, now, self.registers if show and mode != "ieeg" else None, tick)
        self.render_probe_legend(canvas)
        self.render_probe_plot(canvas, clock, status, interval)
        window = self.gaze_window if show else None
        self.render_neon(canvas, gaze, window, status, coordinate_space)
        linked = window is not None
        draw_gaze_links(canvas, linked, clock - sample_clock if linked else 0., interval)
        self.render_flight(clock)
        self.health(now, status, has_osc, gaze, show, window)
        return canvas

    def render_display(self, root):
        clock = monotonic()
        canvas = self.render(root, clock)
        cv2.resize(canvas, (W * DISPLAY_SCALE, H * DISPLAY_SCALE), dst=self.display_frame,
                   interpolation=cv2.INTER_LINEAR)
        draw_pupil_footer(self.display_frame, self.pupil_sizes)
        if self.gaze_panel is not None:
            x, y, w, h = (part * DISPLAY_SCALE for part in GAZE_DATA)
            self.display_frame[y:y + h, x:x + w] = self.gaze_panel
        if self.mac_frame is not None:
            x, y, w, h = (part * DISPLAY_SCALE for part in CAMERA)
            camera = self.display_frame[y:y + h, x:x + w]
            if self.tether.active:
                self.tether.paint(camera, clock, scale=DISPLAY_SCALE)
            for (label, cx, cy, size, color), dot in self.camera_keys:
                draw_key_dot(camera, dot, color)
                self.words.append((label, CAMERA[0] + cx, CAMERA[1] + cy, size, color))
        if self.flying_key is not None:
            word, dot = self.flying_key
            draw_key_dot(self.display_frame, dot, word[-1])
            self.words.append(word)
        self.font.paint(self.display_frame, self.words)
        return self.display_frame


def onCook(scriptOp):
    if not hasattr(onCook, "monitor"):
        onCook.monitor = Monitor()
    canvas = onCook.monitor.render_display(scriptOp.parent())
    scriptOp.copyNumpyArray(np.ascontiguousarray(canvas[::-1]))
