"""Use the original Day 23 AprilTags to map Neon scene coordinates to Day 34."""
import atexit
from collections import deque
import json
import os
from pathlib import Path
import subprocess
from threading import Lock, Thread
from time import monotonic

import cv2
import numpy as np


SCREEN_WIDTH, SCREEN_HEIGHT = 1280, 720
PANEL_LEFT, PANEL_TOP, PANEL_WIDTH, PANEL_HEIGHT = 150, 84, 980, 552
HOMOGRAPHY_AGE = .22


class Day34ScreenSurface:
    def __init__(self, folder):
        folder = Path(folder).resolve()
        interpreter = day34_neon_python(folder)
        helper = folder / "neon_screen_worker.py"
        layout = folder / "assets" / "screen-apriltags.json"
        url = _neon_rtsp_url(os.environ.get("DAY34_NEON_HOST"), os.environ.get("DAY34_NEON_SCENE_URL"), "world")
        self.command = [str(interpreter), "-u", str(helper), url, str(layout)]
        self.enabled = (
            os.environ.get("DAY34_NEON_VIDEO", "on") != "off"
            and bool(url) and os.access(interpreter, os.X_OK)
            and all(item.is_file() for item in (interpreter, helper, folder / "surface_mapping.py", layout))
        )
        raster = cv2.imread(str(folder / "assets" / "screen-apriltags.png"), cv2.IMREAD_UNCHANGED)
        if raster is None or raster.shape != (SCREEN_HEIGHT, SCREEN_WIDTH, 4):
            raise ValueError("Day 34 needs the original Day 23 AprilTag layout")
        self.tag_pixels = raster[:, :, 3] != 0
        self.tag_rgb = raster[:, :, :3][self.tag_pixels, ::-1]
        self.records = deque(maxlen=40)
        self.lock = Lock()
        self.process = None
        self.started = self.retry_at = 0.
        atexit.register(self.close)

    def _receive(self, child):
        try:
            with child.stdout:
                for line in child.stdout:
                    try:
                        packet = json.loads(line)
                        at = float(packet["at"])
                        markers = int(packet["markers"])
                        width, height = int(packet["width"]), int(packet["height"])
                        matrix = np.asarray(packet["matrix"], dtype=float) if packet["matrix"] is not None else None
                        if matrix is not None and (matrix.shape != (3, 3) or not np.isfinite(matrix).all()):
                            continue
                        if not np.isfinite(at) or min(width, height) < 1:
                            continue
                    except (ValueError, KeyError, TypeError):
                        continue
                    with self.lock:
                        if child is not self.process:
                            return
                        self.records.append((at, markers, width, height, matrix))
        except OSError:
            pass
        finally:
            child.wait()

    def poll(self, now):
        if not self.enabled or now < self.retry_at:
            return
        with self.lock:
            last = self.records[-1][0] if self.records else None
        if self.process is not None and self.process.poll() is None:
            if now < (last + 4. if last is not None else self.started + 20.):
                return
            self.close()
        self.retry_at = now + 1.2
        try:
            child = subprocess.Popen(self.command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        except OSError:
            return
        with self.lock:
            self.records.clear()
            self.process, self.started = child, now
        Thread(target=self._receive, args=(child,), name="Day 23 screen calibration", daemon=True).start()

    def close(self):
        with self.lock:
            child, self.process = self.process, None
            self.records.clear()
        if child is not None and child.poll() is None:
            try:
                child.terminate()
            except OSError:
                pass

    def quality(self, now):
        with self.lock:
            last = self.records[-1] if self.records else None
        if last is None or abs(now - last[0]) > HOMOGRAPHY_AGE:
            return False, 0
        return last[4] is not None, last[1]

    def map(self, gaze, sample_time):
        with self.lock:
            record = min(self.records, key=lambda item: abs(sample_time - item[0]), default=None)
        if record is None or abs(sample_time - record[0]) > HOMOGRAPHY_AGE or record[4] is None:
            return None
        _, _, width, height, matrix = record
        xy = matrix @ (gaze[0] * width, gaze[1] * height, 1.)
        if abs(xy[2]) < 1e-8 or not np.isfinite(xy).all():
            return None
        return float(xy[0] / xy[2]), float(xy[1] / xy[2])

    @staticmethod
    def content_rect(rect):
        x, y, w, h = rect
        left = PANEL_LEFT + round(x * PANEL_WIDTH / SCREEN_WIDTH)
        right = PANEL_LEFT + round((x + w) * PANEL_WIDTH / SCREEN_WIDTH)
        top = PANEL_TOP + round(y * PANEL_HEIGHT / SCREEN_HEIGHT)
        bottom = PANEL_TOP + round((y + h) * PANEL_HEIGHT / SCREEN_HEIGHT)
        return left, top, right - left, bottom - top

    @staticmethod
    def panel_click(x, y):
        if not (PANEL_LEFT <= x < PANEL_LEFT + PANEL_WIDTH and PANEL_TOP <= y < PANEL_TOP + PANEL_HEIGHT):
            return None
        return (x - PANEL_LEFT) * SCREEN_WIDTH / PANEL_WIDTH, (y - PANEL_TOP) * SCREEN_HEIGHT / PANEL_HEIGHT

    def decorate(self, canvas):
        panel = cv2.resize(canvas, (PANEL_WIDTH, PANEL_HEIGHT), interpolation=cv2.INTER_AREA)
        canvas[:] = (14, 18, 27)
        canvas[PANEL_TOP:PANEL_TOP + PANEL_HEIGHT, PANEL_LEFT:PANEL_LEFT + PANEL_WIDTH] = panel
        canvas[self.tag_pixels] = self.tag_rgb
        return canvas
