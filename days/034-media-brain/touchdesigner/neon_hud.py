"""Receive timestamped bridge data and draw synchronized Neon samples in Day 34."""
import atexit
import json
import os
import socket
from pathlib import Path
from time import monotonic


NEON_RECT = (32, 522, 552, 157)
NEON_EYES_RECT = (46, 560, 159, 88)
PUPIL_LEFT = (84, 224, 212)
PUPIL_RIGHT = (245, 171, 114)
EYE_FRAME_SIZE = (384, 192)
EYE_HOST_RETRY = 25.


class _Day34SDKEyes(_NeonPanelFeed):
    startup_timeout = 20.0

    def __init__(self, interpreter, helper):
        super().__init__(str(interpreter), EYE_FRAME_SIZE, "eyes")
        self.helper = str(helper)

    def _source_command(self, url, transport):
        return [self.executable, "-u", self.helper, url, str(self.width), str(self.height)]


def _day34_eye_reader(folder):
    if os.environ.get("DAY34_NEON_VIDEO", "on") == "off":
        return None, "disabled"
    interpreter = day34_neon_python(folder)
    helper = folder / "neon_eye_stream.py"
    if helper.is_file() and interpreter.is_file() and os.access(interpreter, os.X_OK):
        return _Day34SDKEyes(interpreter, helper), "sdk"
    ffmpeg = _neon_rtsp_ffmpeg()
    if ffmpeg:
        return _NeonPanelFeed(ffmpeg, EYE_FRAME_SIZE, "eyes"), "ffmpeg"
    return None, "unavailable"


class Day34Neon:
    def __init__(self, folder):
        self.timeline = NeonTimeline(history_seconds=8.)
        self.port = int(os.environ.get("DAY34_NEON_PORT", "9034"))
        self.listener = None
        self.retry_at = 0.
        self.next_report = 0.
        results = folder / ".runtime"
        self.status_path = Path(os.environ.get("DAY34_NEON_STATUS",
            str(results / "day34_neon_monitor.json")))
        self.bind_error = False
        self.relay_path = Path(os.environ.get("DAY34_NEON_RELAY_STATE", str(results / "touchdesigner_state.json")))
        try:
            self.status_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        self.eye_url = os.environ.get("DAY34_NEON_EYES_URL", "").strip()
        self.eye_host = os.environ.get("DAY34_NEON_HOST", "").strip()
        self.eye_reader, self.eye_backend = _day34_eye_reader(folder)
        if self.eye_reader is not None:
            atexit.register(self.eye_reader.close)
        self.eye_frame = None
        self.eye_tick = -1
        self.next_host_read = 0.
        self.relay_host = ""
        self.auto_eye_host = ""
        self.eye_retry_at = 0.

    def _listen(self, now):
        if self.listener is not None or now < self.retry_at:
            return
        conn = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            conn.setblocking(False)
            conn.bind(("127.0.0.1", self.port))
        except OSError:
            conn.close()
            self.bind_error = True
            self.retry_at = now + 2.
            return
        self.listener, self.bind_error = conn, False

    def _update_eyes(self, monitor, now):
        tick = int(now * 30)
        if self.eye_reader is None or tick == self.eye_tick:
            return
        self.eye_tick = tick
        override = monitor.par.Eyeurl.eval().strip() or self.eye_url
        if not override and not self.eye_host and now >= self.next_host_read:
            self.next_host_read = now + 1.
            try:
                state = json.loads(self.relay_path.read_text(encoding="utf-8"))
                value = state.get("device_host") if isinstance(state, dict) else None
                self.relay_host = value.strip() if isinstance(value, str) else ""
            except (OSError, ValueError):
                self.relay_host = ""
        if override or self.eye_host:
            self.eye_retry_at, self.auto_eye_host = 0., ""
        elif not self.eye_retry_at or self.eye_frame is not None:
            self.eye_retry_at = now + EYE_HOST_RETRY
        elif now >= self.eye_retry_at:
            self.auto_eye_host = "" if self.auto_eye_host else self.relay_host
            self.eye_retry_at = now + EYE_HOST_RETRY
        url = _neon_rtsp_url(self.eye_host or self.auto_eye_host, override, "eyes")
        self.eye_frame = self.eye_reader.get(url)

    def update(self, monitor, state, playback_time):
        now = monotonic()
        self._listen(now)
        self._update_eyes(monitor, now)
        transport = monitor.op("av_media")
        key = (state["mode"], state["path"], transport.fetch("av_neon_seek", 0, search=False))
        self.timeline.observe_transport(key if state["ready"] else None, playback_time, state["playing"], now)
        if self.listener is not None:
            for _ in range(320):
                try:
                    data = self.listener.recv(65535)
                except BlockingIOError:
                    break
                except OSError:
                    self.listener.close()
                    self.listener = None
                    self.bind_error = True
                    self.retry_at = now + 2.
                    break
                try:
                    received, packet = untimestamp_neon_bundle(data)
                    self.timeline.observe_packet(packet, received, now=monotonic())
                except (ValueError, OverflowError):
                    continue
        return self.timeline.snapshot(monotonic())

    def report(self, state, reading, analysis, view):
        now = monotonic()
        if now >= self.next_report:
            self.next_report = now + 1.
            self._report(state, reading, analysis, view)

    def _report(self, state, reading, analysis, view):
        if not self.status_path.parent.is_dir():
            return
        left, right = reading["pupil_mm"]
        output = {
            "status_clock": monotonic(),
            "port": self.port,
            "port_in_use": self.bind_error,
            "bridge_connected": reading["connected"],
            "neon_eyes_connected": self.eye_frame is not None,
            "neon_eyes_backend": self.eye_backend,
            "gaze_available": reading["gaze"] is not None,
            "right_view": view,
            "video_analysis_status": analysis.get("status"),
            "surface_marker_count": analysis.get("marker_count"),
            "video_frame_index": analysis.get("frame_index"),
            "video_cut_count": analysis.get("cut_count"),
            "left_pupil_available": left is not None,
            "right_pupil_available": right is not None,
            "media_mode": state["mode"],
            "media_playing": state["playing"],
            "media_position_seconds": state["position"],
            "aligned_pupil_samples": sum(any(value is not None for value in row["pupil_mm"])
                                         for row in reading["samples"]),
            "transport_epoch": reading["transport_epoch"],
        }
        pending = self.status_path.with_name(f".{self.status_path.stem}-{os.getpid()}.tmp")
        try:
            pending.write_text(json.dumps(output, allow_nan=False) + "\n")
            pending.replace(self.status_path)
        except OSError:
            pass


def _short_clock(seconds):
    return f"{int(seconds)//60:02d}:{seconds % 60:04.1f}"


def _pupil_value(value):
    return "--" if value is None else f"{value:.2f}"


def draw_neon_eyes(canvas, frame):
    x, y, w, h = NEON_EYES_RECT
    if frame is None:
        stamp(canvas, "Waiting for eye video", x + 9, y + h // 2 + 4, .38)
    else:
        inner_w, inner_h = w - 2, h - 2
        scale = min(inner_w / frame.shape[1], inner_h / frame.shape[0])
        iw = max(1, round(frame.shape[1] * scale))
        ih = max(1, round(frame.shape[0] * scale))
        image = cv2.resize(frame, (iw, ih), interpolation=cv2.INTER_AREA)
        left, top = x + (w - iw) // 2, y + (h - ih) // 2
        canvas[top:top + ih, left:left + iw] = image
    cv2.rectangle(canvas, (x, y), (x + w - 1, y + h - 1), GRID, 1)


def draw_neon_panel(canvas, receiver, reading, playback_time, playing):
    x, y, w, h = NEON_RECT
    cv2.rectangle(canvas, (x, y), (x+w-1, y+h-1), PANEL, -1)
    cv2.rectangle(canvas, (x, y), (x+w-1, y+h-1), GRID, 1)
    left, right = reading["pupil_mm"]
    if receiver.bind_error:
        state, tone = "OSC PORT BUSY", WARM
    elif not reading["connected"]:
        state, tone = "OSC WAITING", DIM
    elif reading["gaze"] is None and left is None and right is None:
        state, tone = "OSC / NO EYE DATA", WARM
    else:
        state, tone = "OSC LIVE", CYAN
    stamp(canvas, "NEON EYES", x+14, y+23, .43, CYAN if receiver.eye_frame is not None else WHITE)
    draw_neon_eyes(canvas, receiver.eye_frame)
    stamp(canvas, state, x+14, y+146, .37, tone)

    stamp(canvas, "PUPIL  /  mm", x+177, y+23, .40)
    stamp(canvas, "L "+_pupil_value(left), x+276, y+23, .45, PUPIL_LEFT)
    stamp(canvas, "R "+_pupil_value(right), x+363, y+23, .45, PUPIL_RIGHT)
    stamp(canvas, _short_clock(playback_time), x+480, y+23, .40, WHITE)
    plot = (x+213, y+38, w-229, 93)
    draw_pupil_timeline(canvas, plot, reading["samples"], playback_time)
    if not playing:
        stamp(canvas, "PAUSED", plot[0]+12, plot[1]+18, .40, DIM)


def draw_pupil_timeline(canvas, plot, samples, position):
    x, y, w, h = plot
    start = max(0., position - 8.)
    end = start + 8.
    data = [row for row in samples if start <= row["time_seconds"] <= end]
    diameters = [value for row in data for value in row["pupil_mm"] if value is not None]
    if diameters:
        center = (min(diameters) + max(diameters)) / 2
        half = max(.35, (max(diameters) - min(diameters)) / 2 + .08)
        lower, upper = max(0., center - half), center + half
    else:
        lower, upper = 2., 6.
    for portion in (0., .5, 1.):
        level_y = y + round(h * portion)
        cv2.line(canvas, (x, level_y), (x+w, level_y), GRID, 1)
    stamp(canvas, f"{upper:.1f}", x-32, y+7, .36)
    stamp(canvas, f"{lower:.1f}", x-32, y+h, .36)
    stamp(canvas, _short_clock(start), x, y+h+15, .37)
    stamp(canvas, _short_clock(end), x+w-42, y+h+15, .37)

    def x_at(value):
        return x + round(w * (value-start) / (end-start))

    cursor = x_at(position)
    cv2.line(canvas, (cursor, y), (cursor, y+h), (108, 129, 145), 1)
    if not diameters:
        stamp(canvas, "Eye samples appear here during playback", x+12, y+h//2+2, .41)
        return
    for side, color in enumerate((PUPIL_LEFT, PUPIL_RIGHT)):
        previous = None
        for row in data:
            value = row["pupil_mm"][side]
            if value is None or row["break_before"]:
                previous = None
            if value is None:
                continue
            at = row["time_seconds"]
            point = x_at(at), y + round(h * (upper-value)/(upper-lower))
            if previous is None:
                cv2.circle(canvas, point, 1, color, -1)
            elif at - previous[0] <= .3:
                cv2.line(canvas, previous[1], point, color, 1, cv2.LINE_AA)
            previous = at, point
