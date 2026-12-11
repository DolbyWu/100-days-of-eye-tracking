"""In-memory readers for the authorized local Neon scene and eye RTSP feeds."""

from pathlib import Path
import shutil
import subprocess
from threading import Event, Lock, Thread
from time import monotonic
from urllib.parse import urlsplit

import numpy as np


def _neon_rtsp_url(host, override, camera):
    host = str(host or "neon.local").strip()
    if override and str(override).strip():
        url = str(override).strip()
    else:
        authority = f"[{host}]" if ":" in host and not host.startswith("[") else host
        url = f"rtsp://{authority}:8086/?camera={camera}"
        if camera == "world":
            url += "&audioenable=off"
    try:
        parsed = urlsplit(url)
        if parsed.scheme != "rtsp" or not parsed.hostname:
            return ""
        return url
    except ValueError:
        return ""


def _neon_rtsp_ffmpeg():
    return shutil.which("ffmpeg") or next(
        (str(path) for path in (Path("/opt/homebrew/bin/ffmpeg"), Path("/usr/local/bin/ffmpeg"))
         if path.is_file()), None,
    )


class _NeonPanelFeed:
    startup_timeout = 5.0

    def __init__(self, executable, size, name):
        self.executable = executable
        self.width, self.height = size
        self.name = name
        self.lock = Lock()
        self.url = ""
        self.stop = Event()
        self.process = None
        self.process_started = 0.
        self.latest = None

    @staticmethod
    def _terminate(process):
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass

    def close(self):
        self._set_source("")

    def _set_source(self, url):
        with self.lock:
            if url == self.url:
                return
            self.stop.set()
            previous = self.process
            self.process = self.latest = None
            self.url, self.stop = url, Event()
            stop = self.stop
        self._terminate(previous)
        if url and self.executable:
            Thread(target=self._receive, args=(url, stop), daemon=True,
                   name=f"Neon {self.name} video").start()

    def _source_command(self, url, transport):
        filters = (f"fps=30,scale={self.width}:{self.height}:"
                   "force_original_aspect_ratio=decrease:flags=fast_bilinear,"
                   f"pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2,setsar=1")
        return [self.executable, "-nostdin", "-hide_banner", "-loglevel", "error",
                "-rtsp_transport", transport, "-timeout", "3500000",
                "-analyzeduration", "400000", "-probesize", "65536",
                "-threads", "1", "-i", url, "-map", "0:v:0", "-an",
                "-filter_threads", "1", "-vf", filters, "-pix_fmt", "rgb24",
                "-threads", "1", "-f", "rawvideo", "pipe:1"]

    def _receive(self, url, stop):
        size = self.width * self.height * 3
        transport = "udp"
        while not stop.is_set():
            try:
                process = subprocess.Popen(
                    self._source_command(url, transport),
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                )
            except OSError:
                if stop.wait(1.2):
                    return
                continue
            produced = False
            try:
                with self.lock:
                    if stop.is_set():
                        return
                    self.process, self.process_started = process, monotonic()
                while not stop.is_set():
                    payload = process.stdout.read(size)
                    if len(payload) != size:
                        break
                    frame = np.frombuffer(payload, np.uint8).reshape(self.height, self.width, 3)
                    with self.lock:
                        if stop.is_set():
                            break
                        self.latest = process, monotonic(), frame
                    produced = True
            except OSError:
                pass
            finally:
                self._terminate(process)
                process.stdout.close()
                try:
                    process.wait(timeout=.8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                with self.lock:
                    if self.process is process:
                        self.process, self.latest = None, None
            # Prefer UDP on a working Neon. If a transport cannot decode a
            # frame, try the other transport before returning to it.
            transport = "udp" if produced or transport == "tcp" else "tcp"
            stop.wait(.45 if produced else .8)

    def get(self, url):
        self._set_source(url)
        with self.lock:
            now = monotonic()
            process = self.process
            latest = self.latest
            if latest is not None and latest[0] is process and now - latest[1] < .8:
                return latest[2]
            deadline = latest[1] + 3.0 if latest is not None else self.process_started + self.startup_timeout
        if process is not None and now > deadline:
            self._terminate(process)
        return None


class NeonVideoPanels:
    """Read the paired eye camera (2:1) and forward-facing scene (4:3)."""

    def __init__(self):
        executable = _neon_rtsp_ffmpeg()
        self.eyes = _NeonPanelFeed(executable, (384, 192), "eyes")
        self.scene = _NeonPanelFeed(executable, (320, 240), "scene")

    def get(self, host, *, eye_url="", scene_url=""):
        return (
            self.get_eyes(host, eye_url=eye_url),
            self.scene.get(_neon_rtsp_url(host, scene_url, "world")),
        )

    def get_eyes(self, host, *, eye_url=""):
        return self.eyes.get(_neon_rtsp_url(host, eye_url, "eyes"))

    def close(self):
        self.eyes.close()
        self.scene.close()
