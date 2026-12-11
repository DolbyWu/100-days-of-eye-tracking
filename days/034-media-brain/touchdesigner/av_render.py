"""Render the TouchDesigner media player and aligned TRIBE cortical response."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np


AV_WIDTH, AV_HEIGHT = 1280, 720
AV_MEDIA = (32, 124, 552, 306)
AV_BRAIN = (630, 124, 618, 306)
LIVE_RECT = (630, 449, 282, 230)
EVIDENCE_RECT = (927, 449, 321, 230)
PLAY = (32, 474, 108, 34)
MUTE = (151, 474, 108, 34)
MUSIC = (1045, 28, 93, 34)
VIDEO = (1148, 28, 100, 34)
SCRUB = (32, 443, 552, 11)
SURFACE_RECTS = ((646, 174, 282, 205), (950, 174, 282, 205))
INK = (14, 18, 27)
PANEL = (20, 27, 38)
GRID = (39, 51, 65)
WHITE = (235, 241, 248)
DIM = (149, 163, 181)
CYAN = (101, 228, 215)
WARM = (244, 187, 113)


def stamp(canvas, label, x, y, size=.49, color=DIM, bold=1):
    day34_label(canvas, label, x, y, size, color, bold)


def av_button(canvas, rect, label, *, active=False):
    x, y, w, h = rect
    cv2.rectangle(canvas, (x, y), (x + w, y + h), (29, 51, 56) if active else PANEL, -1)
    cv2.rectangle(canvas, (x, y), (x + w, y + h), CYAN if active else GRID, 1)
    size = .46
    text_width = day34_text_width(label, size, 1)
    stamp(canvas, label, x + (w - text_width) / 2, y + (h + day34_text_height(size)) / 2,
          size, CYAN if active else WHITE)


def in_rect(rect, x, y):
    left, top, width, height = rect
    return left <= x <= left + width and top <= y <= top + height


def av_click(monitor, x, y):
    if monitor.op("av_media").par.Source.eval() == "video" and hasattr(onCook, "calibration"):
        point = onCook.calibration.panel_click(x, y)
        if point is None:
            return
        x, y = point
    if in_rect(MUSIC, x, y):
        media_switch(monitor, "music")
    elif in_rect(VIDEO, x, y):
        media_switch(monitor, "video")
    elif in_rect(PLAY, x, y):
        media_toggle(monitor)
    elif in_rect(MUTE, x, y):
        mute = monitor.op("av_media").par.Mute
        mute.val = not mute.eval()
    elif in_rect((SCRUB[0], SCRUB[1] - 7, SCRUB[2], 29), x, y):
        duration = media_state(monitor)["duration"]
        if duration > 0:
            media_seek(monitor, (x - SCRUB[0]) / SCRUB[2] * duration)
    elif hasattr(onCook, "flow"):
        area = None
        if in_rect(AV_MEDIA, x, y):
            area = "media"
        elif in_rect(NEON_RECT, x, y):
            area = "eyes"
        elif in_rect(AV_BRAIN, x, y):
            area = "model"
            onCook.cortical.pick(x, y, bool(monitor.par.Medial.eval()))
        elif in_rect(LIVE_RECT, x, y):
            area = "cut"
        elif in_rect(EVIDENCE_RECT, x, y):
            area = onCook.evidence.hit_test(EVIDENCE_RECT, x, y)
        if area is not None:
            onCook.flow.click(area, monotonic())


def av_key(monitor, key):
    player = monitor.op("av_media")
    if key in ("space", " "):
        media_toggle(monitor)
    elif key in ("a", "v"):
        media_switch(monitor, "music" if key == "a" else "video")
    elif key == "u":
        player.par.Mute.val = not player.par.Mute.eval()
    elif key in ("left", "right"):
        position = media_state(monitor)["position"]
        media_seek(monitor, position + (-2 if key == "left" else 2))

@lru_cache(maxsize=8)
def media_digest(path, size, mtime):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


class SurfaceProjection:
    """Rasterize the ordered Meta demo triangle IDs once per view."""

    def __init__(self, points, faces, width, height, hemisphere, medial):
        direction = (1 if hemisphere == "rh" else -1) * (-1 if medial else 1)
        uv = points[:, [1, 2]] * (-direction, -1)
        low, high = uv.min(axis=0), uv.max(axis=0)
        scale = min((width - 10) / (high[0] - low[0]), (height - 10) / (high[1] - low[1]))
        xy = np.rint((uv - (low + high) / 2) * scale + (width / 2, height / 2)).astype(np.int32)
        depth = points[:, 0] * direction
        vertices = points[faces]
        edge_a = vertices[:, 1] - vertices[:, 0]
        edge_b = vertices[:, 2] - vertices[:, 0]
        normal = np.cross(edge_a, edge_b)
        normalized = normal / np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-5)
        light = .65 * np.abs(normalized[:, 0]) + .35 * np.maximum(normalized[:, 2], 0)
        base = np.asarray((67, 83, 103)) + light[:, None] * (57, 62, 65)
        face_ids = np.zeros((height, width), dtype=np.float32)
        for index in np.argsort(depth[faces].mean(axis=1), kind="stable"):
            cv2.fillConvexPoly(face_ids, xy[faces[index]], float(index + 1), cv2.LINE_8)
        self.face_ids = face_ids.astype(np.int32)
        self.base = base.astype(np.uint8)

    def render(self, colors=None):
        rgb = self.base if colors is None else colors
        lut = np.concatenate(([PANEL], rgb), axis=0).astype(np.uint8)
        return lut[self.face_ids]


ATLAS_NAMES = {
    "caudalanteriorcingulate": "Caudal anterior cingulate",
    "caudalmiddlefrontal": "Caudal middle frontal",
    "entorhinal": "Entorhinal cortex",
    "frontalpole": "Frontal pole",
    "inferiorparietal": "Inferior parietal",
    "inferiortemporal": "Inferior temporal gyrus",
    "isthmuscingulate": "Isthmus cingulate",
    "lateraloccipital": "Lateral occipital cortex",
    "lateralorbitofrontal": "Lateral orbitofrontal cortex",
    "medialorbitofrontal": "Medial orbitofrontal cortex",
    "middletemporal": "Middle temporal gyrus",
    "paracentral": "Paracentral lobule",
    "parahippocampal": "Parahippocampal gyrus",
    "parsopercularis": "Pars opercularis",
    "parsorbitalis": "Pars orbitalis",
    "parstriangularis": "Pars triangularis",
    "pericalcarine": "Pericalcarine cortex",
    "posteriorcingulate": "Posterior cingulate",
    "rostralanteriorcingulate": "Rostral anterior cingulate",
    "rostralmiddlefrontal": "Rostral middle frontal",
    "superiorfrontal": "Superior frontal gyrus",
    "superiorparietal": "Superior parietal",
    "superiortemporal": "Superior temporal gyrus",
    "temporalpole": "Temporal pole",
    "transversetemporal": "Transverse temporal (Heschl's gyrus)",
}


class CortexPlayer:
    def __init__(self, folder):
        self.folder = folder
        self.projections = {}
        self.mesh = None
        self.mesh_error = None
        self.atlas = None
        self.selected_region = None
        try:
            with np.load(folder / "tribe-aparc.npz", allow_pickle=False) as atlas:
                self.atlas = {key: atlas[key] for key in ("lh_names", "rh_names", "lh_labels", "rh_labels")}
        except (KeyError, OSError, ValueError):
            pass
        self.current = None
        self.signature = None
        self.reason = "No TRIBE v2 track for this file"
        self.wave = None
        self.frame_cache = {}
        self.spectrum = MusicSpectrum()
        geometry = folder / "tribe-geometry.npz"
        try:
            with np.load(geometry, allow_pickle=False) as data:
                self.mesh = {key: data[key] for key in ("lh_vertices", "lh_faces", "rh_vertices", "rh_faces")}
            for side in ("lh", "rh"):
                points, faces = self.mesh[side + "_vertices"], self.mesh[side + "_faces"]
                if (points.shape != (10242, 3) or faces.shape != (20480, 3)
                        or not np.isfinite(points).all() or faces.min() < 0 or faces.max() >= len(points)):
                    raise ValueError("Invalid fsaverage5 geometry")
        except (OSError, ValueError, KeyError):
            self.mesh = None
            self.mesh_error = "fsaverage5 surface file unavailable"

    def sync(self, path):
        media = Path(path) if path else None
        if media is None or not media.is_file():
            self.current, self.wave, self.signature = None, None, None
            self.reason = "Choose a local media file"
            return
        track = media.with_suffix(".tribe.npz")
        waveform = media.with_suffix(".wave.json")
        media_info = media.stat()
        track_details = track.stat() if track.is_file() else None
        signature = (media, media_info.st_size, media_info.st_mtime_ns,
                     track_details.st_mtime_ns if track_details else None)
        if signature == self.signature:
            return
        self.signature = signature
        self.current, self.wave = None, None
        self.frame_cache.clear()
        if waveform.is_file():
            try:
                waveform_data = json.loads(waveform.read_text())
                wave = np.asarray(waveform_data["wave"], dtype=np.float32)
                if wave.ndim == 2 and wave.shape[1] == 2 and len(wave) and np.isfinite(wave).all():
                    self.wave = np.clip(wave, -127, 127)
            except (OSError, ValueError, KeyError, TypeError):
                pass
        self.reason = "No TRIBE v2 track for this file"
        if track_details is None:
            return
        try:
            with np.load(track, allow_pickle=False) as archive:
                if str(archive["media_sha256"].item()) != media_digest(*signature[:3]):
                    self.reason = "Media and TRIBE track do not match"
                    return
                kind = str(archive["kind"].item())
                if kind not in ("meta_demo_rgb", "tribe_v2_inference"):
                    raise ValueError("Unsupported prediction source")
                times, lh, rh = (archive[key] for key in ("time_seconds", "color_lh", "color_rh"))
                if (times.ndim != 1 or not len(times) or not np.isfinite(times).all()
                        or times[0] < 0 or np.any(np.diff(times) <= 0)
                        or any(colors.shape != (len(times), 20480, 3) or colors.dtype != np.uint8 for colors in (lh, rh))):
                    raise ValueError("Invalid TRIBE color timeline")
        except (OSError, ValueError, TypeError, KeyError):
            self.reason = "TRIBE v2 track could not be loaded"
            return
        self.current = (kind, times, lh, rh)

    def frame(self, time_seconds):
        if self.current is None:
            return None
        _, times, _, _ = self.current
        after = min(int(np.searchsorted(times, time_seconds)), len(times) - 1)
        before = max(after - 1, 0)
        if abs(time_seconds - times[after]) <= abs(time_seconds - times[before]):
            return after
        return before

    def pick(self, x, y, medial):
        self.selected_region = None
        if self.atlas is None:
            return
        for rect, hemi in zip(SURFACE_RECTS, ("lh", "rh")):
            projection = self.projections.get((hemi, medial))
            if projection is None or not in_rect(rect, x, y):
                continue
            left, top, width, height = rect
            row, col = int(y - top), int(x - left)
            if not (0 <= row < height and 0 <= col < width):
                continue
            face = projection.face_ids[row, col] - 1
            if face < 0:
                continue
            label = int(self.atlas[hemi + "_labels"][face])
            names = self.atlas[hemi + "_names"]
            if 0 <= label < len(names) and names[label] not in ("unknown", "corpuscallosum"):
                name = ATLAS_NAMES.get(names[label], names[label])
                self.selected_region = ("Left" if hemi == "lh" else "Right") + " / " + name
                return

    def surfaces(self, selected, medial):
        key = selected, medial
        if key in self.frame_cache:
            return self.frame_cache[key]
        result = []
        for idx, (hemisphere, (_, _, width, height)) in enumerate(zip(("lh", "rh"), SURFACE_RECTS)):
            projection = self.projections.get((hemisphere, medial))
            if projection is None:
                projection = SurfaceProjection(self.mesh[hemisphere + "_vertices"], self.mesh[hemisphere + "_faces"],
                                               width, height, hemisphere, medial)
                self.projections[(hemisphere, medial)] = projection
            colors = self.current[2 + idx][selected] if selected is not None else None
            result.append(projection.render(colors))
        if len(self.frame_cache) >= 12:
            self.frame_cache.clear()
        self.frame_cache[key] = result
        return result


class MusicSpectrum:
    def __init__(self):
        self.window = np.hanning(2048)
        self.signal = None
        self.last_frame = None
        self.last_position = None
        self.last_source = None
        self.levels = np.zeros(23, np.float32)

    def update(self, monitor, state):
        identity = state["path"]
        delta = state["position"] - self.last_position if self.last_position is not None else 0
        if identity != self.last_source or delta < -.01 or delta > .22:
            self.signal = None
            self.levels.fill(0)
            self.last_frame = None
        self.last_source = identity
        self.last_position = state["position"]
        if not state["playing"]:
            return self.levels
        node = monitor.op("av_media/audio_out")
        node.cook()
        if node.cookAbsFrame == self.last_frame or not node.numChans or not node.numSamples:
            return self.levels
        self.last_frame = node.cookAbsFrame
        values = node.numpyArray()
        rate = float(node.rate)
        if values is None or rate <= 0:
            return self.levels
        if self.signal is None or self.signal.shape[0] != values.shape[0]:
            self.signal = np.zeros((values.shape[0], len(self.window)), np.float32)
        self.signal = np.concatenate((self.signal, values), axis=1)[:, -len(self.window):]
        frequency = np.fft.rfftfreq(len(self.window), 1 / rate)
        spectrum = np.fft.rfft(self.signal * self.window) / (self.window.sum() / 2)
        power = (np.abs(spectrum) ** 2).mean(axis=0)
        edges = np.geomspace(55, min(12000, rate / 2), len(self.levels) + 1)
        buckets = np.searchsorted(frequency, edges)
        peak = [float(power[lo:max(lo + 1, hi)].max(initial=0)) for lo, hi in zip(buckets, buckets[1:])]
        db = 10 * np.log10(np.maximum(1e-8, peak))
        self.levels = np.maximum(self.levels * .80, np.clip((db + 65) / 55, 0, 1))
        return self.levels


def draw_music(canvas, rect, cortical, state, levels):
    sx, sy, width, height = rect
    frame = canvas[sy:sy + height, sx:sx + width]
    playhead = state["position"] / state["duration"] if state["duration"] else 0
    center = round(height * .32)
    for k in range(1, 12):
        x = round(width * k / 12)
        cv2.line(frame, (x, 42), (x, round(height * .55)), GRID, 1)
    cv2.line(frame, (0, center), (width - 1, center), GRID, 1)
    if cortical.wave is not None:
        for n, (low, high) in enumerate(cortical.wave):
            x = round(n / len(cortical.wave) * (width - 1))
            top, bottom = (center - round(value * (height * .20) / 127) for value in (high, low))
            hue = CYAN if x <= playhead * width else (70, 132, 138)
            cv2.line(frame, (x, top), (x, bottom), hue, 1, cv2.LINE_AA)
    else:
        stamp(canvas, "Audio playback", sx + 24, sy + 112, .55, WHITE)
    if state["ready"]:
        x = min(round(playhead * width), width - 1)
        cv2.line(frame, (x, 41), (x, round(height * .55)), WHITE, 1, cv2.LINE_AA)
    stamp(canvas, "WAVEFORM", sx + 24, sy + 31, .44)
    stamp(canvas, "LIVE SPECTRUM  /  55 Hz - 12 kHz", sx + 24, sy + round(height * .63), .44)
    spacing = (width - 48) / len(levels)
    bar_width = max(1, round(spacing * .50))
    for i, level in enumerate(levels):
        left = 24 + round(spacing * i)
        bottom = round(height * .92)
        band_top = round(height * .70)
        top = bottom - round(level * (bottom-band_top))
        color = WARM if i < 6 else CYAN
        cv2.rectangle(frame, (left, band_top), (left + bar_width, bottom), GRID, -1)
        if top < bottom:
            cv2.rectangle(frame, (left, top), (left + bar_width, bottom), color, -1)


def place_top(frame, source):
    pixels = source.numpyArray(delayed=False)
    if pixels is None or pixels.ndim != 3 or min(pixels.shape[:2]) <= 1:
        return None
    rgb = np.flipud(np.clip(pixels[:, :, :3] * 255, 0, 255).astype(np.uint8))
    h, w = frame.shape[:2]
    factor = min(w / rgb.shape[1], h / rgb.shape[0])
    size = max(1, round(rgb.shape[1] * factor)), max(1, round(rgb.shape[0] * factor))
    scaled = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA if factor < 1 else cv2.INTER_LINEAR)
    left, top = (w - size[0]) // 2, (h - size[1]) // 2
    frame[top:top + size[1], left:left + size[0]] = scaled
    return scaled, (left, top, *size), (rgb.shape[1], rgb.shape[0])


def clockstr(seconds):
    return f"{int(seconds)//60:02d}:{seconds % 60:05.2f}"


def render_av(monitor, cortical, neon, evidence, analysis, calibration, flow):
    state = media_state(monitor)
    path = state.get("path")
    cortical.sync(path)
    canvas = np.full((AV_HEIGHT, AV_WIDTH, 3), INK, dtype=np.uint8)
    begin_frame_text(canvas, cortical.folder)
    stamp(canvas, "DAY 034", 32, 24, .46, CYAN)
    stamp(canvas, "Does gaze improve brain predictions?", 32, 62, 1.02, WHITE, 2)
    stamp(canvas, "Neon measures eyes live. TRIBE predicts a response to the media. The studies below test against fMRI.",
          32, 87, .53)
    cv2.line(canvas, (32, 97), (1248, 97), GRID, 1)
    av_button(canvas, MUSIC, "A  Music", active=state["mode"] == "music")
    av_button(canvas, VIDEO, "V  Video", active=state["mode"] == "video")

    x, y, w, h = AV_MEDIA
    canvas[y:y + h, x:x + w] = PANEL
    media_name = Path(path).name[:52] if path else "Select a file"
    stamp(canvas, media_name, x + 14, y + 20, .50, WHITE)
    content_top = y + 27
    inner = canvas[content_top:y + h - 1, x + 1:x + w - 1]
    display_time = state["position"]
    media_frame = None
    if state["mode"] != "video":
        draw_music(canvas, (x + 1, content_top, inner.shape[1], inner.shape[0]),
                   cortical, state, cortical.spectrum.update(monitor, state))
    else:
        attached = place_top(inner, monitor.op("av_media/video_out")) if state["ready"] else None
        if attached is None:
            stamp(canvas, "Waiting for video", x + 22, y + h // 2, .55, DIM)
        else:
            movie = monitor.op("av_media/video")
            index, rate = int(movie.lastIndexUploaded), float(movie.rate)
            if index >= 0 and rate > 0:
                display_time = index / rate
                rgb, (left, top, width, height), source_size = attached
                seek = monitor.op("av_media").fetch("av_neon_seek", 0, search=False)
                media_frame = dict(key=(path, seek), index=index, time=display_time, rate=rate,
                                   rect=(x + 1 + left, content_top + top, width, height),
                                   source_size=source_size, rgb=rgb)
    cv2.rectangle(canvas, (x, y), (x + w - 1, y + h - 1), GRID, 1)

    reading = neon.update(monitor, state, display_time)
    video_mode = state["mode"] == "video"
    if media_frame is not None:
        rect = calibration.content_rect(media_frame["rect"])
        media_frame["rect"] = rect
        if (rect[2], rect[3]) != (media_frame["rgb"].shape[1], media_frame["rgb"].shape[0]):
            media_frame["rgb"] = cv2.resize(media_frame["rgb"], (rect[2], rect[3]), interpolation=cv2.INTER_AREA)
    if not video_mode and analysis.key is not None:
        calibration.close()
    now = monotonic()
    data = analysis.update(media_frame, reading, calibration, now, playing=bool(media_frame is not None and state["playing"]))
    onCook.analysis_result = data
    neon.report(state, reading, data, "unified")
    selected = cortical.frame(display_time)
    model_sample = None
    if selected is not None:
        kind, times, _, _ = cortical.current
        model_sample = dict(kind=kind, index=selected, time=times[selected], count=len(times))
    flow.observe(state, data, reading, model_sample, now)
    draw_tribe_panel(canvas, monitor, cortical, model_sample, state)
    draw_movie_gaze_panel(canvas, state, data, rect=LIVE_RECT, reading=reading)
    evidence.draw(canvas, EVIDENCE_RECT, selected=flow.selection)

    duration = state["duration"]
    x, y, w, h = SCRUB
    cv2.rectangle(canvas, (x, y), (x + w, y + h), GRID, -1)
    if duration:
        end = x + round(w * min(state["position"] / duration, 1))
        cv2.rectangle(canvas, (x, y), (end, y + h), CYAN, -1)
        cv2.circle(canvas, (end, y + h // 2), 5, WHITE, -1, cv2.LINE_AA)
    stamp(canvas, f"{clockstr(state['position'])}  /  {clockstr(duration)}", 400, 496, .50, WHITE)
    play_label = "Pause" if state["playing"] else ("Replay" if state["at_end"] else "Play")
    av_button(canvas, PLAY, "SPACE  " + play_label)
    av_button(canvas, MUTE, "U  " + ("Unmute" if state["muted"] else "Mute"), active=not state["muted"])
    draw_neon_panel(canvas, neon, reading, display_time, state["playing"])
    flow.draw(canvas, now)
    viewport = None
    if video_mode:
        canvas = calibration.decorate(canvas)
        viewport = calibration.content_rect((0, 0, AV_WIDTH, AV_HEIGHT))
    return finish_frame_text(canvas, video_mode, viewport=viewport)


def draw_tribe_panel(canvas, monitor, cortical, model_sample, state):
    bx, by, bw, bh = AV_BRAIN
    canvas[by:by + bh, bx:bx + bw] = PANEL
    selected = None if model_sample is None else model_sample["index"]
    medial = bool(monitor.par.Medial.eval())
    stamp(canvas, "TRIBE v2  /  Group fMRI prediction", bx + 18, by + 25, .54, WHITE)
    stamp(canvas, "Left hemisphere", bx + 18, by + 47, .45, DIM)
    stamp(canvas, "Right hemisphere", bx + 321, by + 47, .45, DIM)
    if cortical.mesh is not None:
        for (left, top, width, height), pic in zip(SURFACE_RECTS, cortical.surfaces(selected, medial)):
            canvas[top:top + height, left:left + width] = pic
    else:
        stamp(canvas, cortical.mesh_error, bx + 18, by + 170, .59, WARM)

    if selected is None:
        stamp(canvas, cortical.reason, bx + 18, by + bh - 29, .49, WARM)
    else:
        kind = model_sample["kind"]
        playback = "PLAYING" if state["playing"] else ("CLIP ENDED" if state["at_end"] else "PAUSED")
        stamp(canvas, playback, bx + 502, by + 25, .43)
        if kind == "meta_demo_rgb":
            source_name = "Meta public demo / audiovisual prediction"
        else:
            source = "video" if state["mode"] == "video" else "audio"
            source_name = f"TRIBE v2 {source} prediction / matching media"
        stamp(canvas, source_name, bx + 18, by + bh - 31, .46, CYAN)
        stamp(canvas, f"Sample {selected + 1:02d}/{model_sample['count']:02d}  @  {model_sample['time']:05.2f} s",
              bx + 402, by + bh - 31, .46, WHITE)
    cv2.rectangle(canvas, (bx, by), (bx + bw - 1, by + bh - 1), GRID, 1)
    region = cortical.selected_region or "Click a cortical area to identify its atlas region."
    stamp(canvas, region, bx + 18, by + bh - 12, .44)


def onCook(scriptOp):
    if not hasattr(onCook, "cortical"):
        project_dir = Path(project.folder)
        onCook.cortical = CortexPlayer(project_dir / "assets")
        onCook.neon = Day34Neon(project_dir)
        assets = project_dir / "assets"
        onCook.evidence = RecordingEvidencePanel(assets, assets / "recording_natview.json")
        onCook.analysis = MovieGazeAnalysis()
        onCook.calibration = Day34ScreenSurface(project_dir)
        onCook.flow = RecordingFlow()
    try:
        canvas = render_av(scriptOp.parent(), onCook.cortical, onCook.neon, onCook.evidence,
                           onCook.analysis, onCook.calibration, onCook.flow)
        rgba = cv2.cvtColor(canvas, cv2.COLOR_RGB2RGBA)
        scriptOp.copyNumpyArray(np.ascontiguousarray(np.flipud(rgba)))
    finally:
        clear_frame_text()
