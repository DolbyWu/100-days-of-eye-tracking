"""Build and exercise a separate Day 34 media-player project on this Mac."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep

HERE = Path(__file__).resolve().parent
DEFAULT_APP = Path("/Applications/TouchDesigner 2025.33230.app")
DEFAULT_SEED = HERE.parents[1] / "033-gaze-into-tiny" / "touchdesigner" / "Day33-Gaze-Into-Tiny.toe"


def bootstrap(done, output, preview, music_preview, study_preview, scale):
    return f'''
from pathlib import Path
from traceback import format_exc
import json

DONE = Path({str(done)!r})
OUTPUT = {str(output)!r}
PREVIEW = {str(preview)!r}
MUSIC_PREVIEW = {str(music_preview)!r}
STUDY_PREVIEW = {str(study_preview) if study_preview is not None else None!r}
running_case = False


def onFrameStart(frame):
    global running_case
    if running_case or DONE.exists():
        return
    running_case = True
    try:
        verify(frame)
    except Exception:
        DONE.write_text(format_exc())
    finally:
        running_case = False


def verify_combined_pixels(module, render, mode):
    image = render.numpyArray(delayed=False)
    assert image is not None and image.shape[:2] == (module.RECORD_HEIGHT, module.RECORD_WIDTH)
    assert image.shape[:2] == ({scale} * module.AV_HEIGHT, {scale} * module.AV_WIDTH)
    sx, sy = module.RECORD_WIDTH // module.AV_WIDTH, module.RECORD_HEIGHT // module.AV_HEIGHT
    for rect in (module.AV_MEDIA, module.NEON_RECT, module.AV_BRAIN, module.LIVE_RECT, module.EVIDENCE_RECT):
        if mode == "video":
            rect = module.onCook.calibration.content_rect(rect)
        x, y, w, h = rect
        top, bottom = module.RECORD_HEIGHT - (y + h) * sy, module.RECORD_HEIGHT - y * sy
        assert float(image[top:bottom, x * sx:(x + w) * sx, :3].std()) > .025, rect
    assert bool(image[module.RECORD_HEIGHT - 1 - 9 * sy, 8 * sx, :3].max() > .9) == (mode == "video")
    if mode == "video":
        surface = module.onCook.calibration
        tag_y, tag_x = module.np.nonzero(surface.tag_pixels)
        for dy in range(sy):
            for dx in range(sx):
                actual = image[module.RECORD_HEIGHT - 1 - (tag_y * sy + dy), tag_x * sx + dx, :3]
                assert module.np.allclose(actual, surface.tag_rgb / 255., atol=1 / 255.), "AprilTag edges changed"


def verify_analysis_panel(module, state, movie, video_out):
    live = module.onCook.analysis_result
    assert live["status"] == "screen_waiting" and live["marker_count"] == 0, live
    assert abs(live["time"] - 12.) < .3 and live["frame_index"] == int(movie.lastIndexUploaded), live
    assert 0. <= live["luma"] <= 1. and live["gaze_px"] is None, live
    assert not hasattr(module, "draw_live_neon_cortex")
    assert not hasattr(module, "LiveNeonGaze")

    layout = module.onCook.calibration
    x, y, w, h = module.AV_MEDIA
    source_width, source_height = video_out.width, video_out.height
    factor = min((w - 2) / source_width, (h - 28) / source_height)
    width, height = round(source_width * factor), round(source_height * factor)
    rect = layout.content_rect((x + 1 + (w - 2 - width) // 2, y + 27 + (h - 28 - height) // 2, width, height))
    anchor = module.onCook.analysis.frames[-1]
    assert anchor["rect"] == rect and anchor["source_size"] == (source_width, source_height), anchor
    sx, sy, sw, sh = rect
    assert sw > 200 and sh > 120 and layout.panel_click(sx + sw / 2, sy + sh / 2) is not None
    assert layout.panel_click(5, 5) is None
    # In-memory display cases exercise absent, outside, and present measurements without saving a fixture.
    panels = []
    for status in ("screen_waiting", "gaze_waiting", "outside_video", "tracking"):
        frame = module.np.zeros((720, 1280, 3), module.np.uint8)
        payload = dict(live, status=status)
        if status == "tracking":
            payload.update(gaze_px=(331, 155), gaze_frame_index=358, fixation_ms=134,
                           speed_px_s=202., pupil_mm=(3.13, 3.53), marker_count=4,
                           cut_count=1, cut=dict(index=356, time=11.87, state="ready",
                           gaze_shift_px=17.2, speed_before=124., speed_after=229.,
                           pupil_before=(3.10, 3.30), pupil_after=(3.21, 3.52), eye_samples=(14, 18, 31)))
        module.begin_frame_text(frame, module.onCook.cortical.folder)
        try:
            module.draw_movie_gaze_panel(frame, state, payload, rect=module.LIVE_RECT, reading=None)
            panels.append(module.finish_frame_text(frame, False))
        finally:
            module.clear_frame_text()
    assert all(not module.np.array_equal(a, b) for a, b in zip(panels, panels[1:]))


def verify(frame):
    stage = parent().parent()
    step = me.fetch("testing_step", 0)
    progress = DONE.with_suffix(".progress")
    if not progress.exists() or progress.read_text() != str(step):
        progress.write_text(str(step))
    if step == 0:
        install_av(stage, {callback_source(scale)!r})
        me.store("testing_step", 1)
        me.store("wait_until", absTime.frame + 12)
        return
    if absTime.frame < me.fetch("wait_until", 0):
        return
    monitor = stage.op("day34_av")
    module = monitor.op("av_callbacks").module
    player = monitor.op("av_media")
    render = monitor.op("render_av")
    render.cook(force=True)
    if render.errors():
        raise RuntimeError(render.errors())
    data = module.onCook.cortical
    state = module.media_state(monitor)
    if step == 1:
        assert module._recording_font is not None, "The recording font asset did not load."
        assert state["ready"] and state["mode"] == "video", state
        assert Path(state["path"]).name == "natview-monkey1.mp4", state
        assert set(monitor.op("av_keys").par.keys.eval().split()) == set("space a v u left right".split())
        assert abs(state["duration"] - 24) < .1, state
        assert data.current is not None and data.current[0] == "tribe_v2_inference", data.reason
        assert data.frame(0) == 0 and data.frame(23) > 0, data.reason
        assert (data.current[2][0] != data.current[2][-1]).any()
        me.store("video_prediction_frames", len(data.current[1]))
        assert any(data.atlas["lh_labels"] >= 0) and any(data.atlas["rh_labels"] >= 0)
        for x, y in [(750, 264), (811, 251), (876, 295)]:
            a, b, w, h = module.onCook.calibration.content_rect((x, y, 1, 1))
            module.av_click(monitor, a + w / 2, b + h / 2)
            if data.selected_region is not None:
                break
        assert data.selected_region is not None and module.onCook.flow.selection == "model"
        module.media_seek(monitor, 4.0)
    elif step == 2:
        assert abs(state["position"] - 4) < .3, state
        first_video = player.op("video_out").numpyArray(delayed=False)
        assert first_video is not None and min(first_video.shape[:2]) > 1
        me.store("video_reference", float(first_video.std()))
        module.media_toggle(monitor)
    elif step == 3:
        assert state["playing"] and state["position"] > 4.04, state
        module.media_toggle(monitor)
        module.media_seek(monitor, 12)
    elif step == 4:
        assert abs(state["position"] - 12) < .3, state
        image = render.numpyArray(delayed=False)
        assert image is not None and image.shape[:2] == (module.RECORD_HEIGHT, module.RECORD_WIDTH)
        assert float(image.std()) > .10
        assert abs(player.op("video").lastIndexUploaded / player.op("video").rate - 12) < .3
        verify_analysis_panel(module, state, player.op("video"), player.op("video_out"))
        verify_combined_pixels(module, render, "video")
        render.save(PREVIEW)
        me.store("report_video", state["position"])
        x, y, w, h = module.onCook.calibration.content_rect(module.MUSIC)
        module.av_click(monitor, x + w / 2, y + h / 2)
    elif step == 5:
        assert state["ready"] and state["mode"] == "music", state
        assert abs(state["duration"] - 12) < .1, state
        assert data.wave is not None
        assert data.current is not None and data.current[0] == "tribe_v2_inference", data.reason
        assert data.frame(0) == 0 and data.frame(11) == 11
        assert (data.current[2][0] != data.current[2][11]).any()
        analysis = module.onCook.analysis_result
        assert analysis["status"] == "video_waiting" and analysis.get("frame_index") is None, analysis
        module.media_seek(monitor, 3.5)
    elif step == 6:
        assert abs(state["position"] - 3.5) < .2, state
        module.media_toggle(monitor)
    elif step == 7:
        assert state["playing"] and state["position"] > 3.52, state
        assert data.spectrum.levels.max() > 0, "The live music spectrum stayed at zero."
        verify_combined_pixels(module, render, "music")
        render.save(MUSIC_PREVIEW)
        module.media_toggle(monitor)
        me.store("report_music", state["position"])
        module.av_key(monitor, "v")
        module.media_seek(monitor, 0)
    elif step == 8:
        assert state["ready"] and state["mode"] == "video" and state["position"] < .2
        x, y, w, h = module.EVIDENCE_RECT
        x, y, w, h = module.onCook.calibration.content_rect((x, y + 43, w, 78))
        module.av_click(monitor, x + w / 2, y + h / 2)
    elif step == 9:
        assert state["ready"] and state["mode"] == "video" and state["position"] < .2
        evidence = module.onCook.evidence
        assert evidence.data["studyforrest"]["supported"] and not evidence.data["natview"]["supported"]
        assert module.onCook.flow.selection == "studyforrest"
        x, y, w, h = module.EVIDENCE_RECT
        x, y, w, h = module.onCook.calibration.content_rect((x, y + 121, w, 78))
        module.av_click(monitor, x + w / 2, y + h / 2)
        assert module.onCook.flow.selection == "natview"
        assert player.par.Source.eval() == "video"
        assert module.onCook.neon.eye_reader is None and module.onCook.neon.eye_frame is None
        check = module.np.zeros((720, 1280, 3), module.np.uint8)
        eyes = module.np.zeros((192, 384, 3), module.np.uint8)
        eyes[:, :192] = (48, 186, 213)
        eyes[:, 192:] = (208, 99, 156)
        module.draw_neon_eyes(check, eyes)
        ex, ey, ew, eh = module.NEON_EYES_RECT
        assert list(check[ey + eh // 2, ex + 3]) == [48, 186, 213]
        assert list(check[ey + eh // 2, ex + ew - 4]) == [208, 99, 156]
        assert not check[ey + 1, ex + ew // 2].any(), "Binocular frame lost its aspect ratio"
        if STUDY_PREVIEW is not None:
            render.save(STUDY_PREVIEW)
    elif step == 10:
        assert state["ready"] and state["mode"] == "video" and state["position"] < .2
        module.media_seek(monitor, state["duration"])
    elif step == 11:
        assert state["at_end"] and not state["playing"], state
        module.media_toggle(monitor)
    elif step == 12:
        assert state["playing"] and 0. <= state["position"] < .75, state
        module.media_toggle(monitor)
        module.media_seek(monitor, 0.)
    elif step == 13:
        assert state["ready"] and state["mode"] == "video" and state["position"] < .2
        assert stage.par.top.eval() == render
        player.par.Mute = False
        report = dict(video_seconds=me.fetch("report_video"), music_seconds=me.fetch("report_music"),
                      video_prediction_frames=me.fetch("video_prediction_frames"), music_prediction_frames=12,
                      studyforrest=True, natview=True, combined_video_music_verified=True, replay_verified=True,
                      recording_resolution=[module.RECORD_WIDTH, module.RECORD_HEIGHT], recording_font=True)
        player.unstore("selected_path")
        player.unstore("completed")
        progress.write_text("saving verified project")
        me.par.active = False
        stage.op("tiny_gaze").destroy()
        if not project.save(OUTPUT):
            raise RuntimeError("TouchDesigner could not save the media-player project.")
        DONE.write_text(json.dumps(report))
        return
    me.store("testing_step", step + 1)
    me.store("wait_until", absTime.frame + 8)
'''


def callback_source(scale):
    sources = [HERE / name for name in (
        "neon_osc.py", "neon_panels.py", "neon_runtime.py", "day34_typography.py", "av_media.py",
        "neon_timing.py", "movie_gaze_analysis.py", "day34_screen.py", "neon_hud.py",
        "movie_gaze_panel.py", "recording_evidence_panel.py", "recording_flow.py", "av_render.py",
    )]
    dimensions = f"RECORD_WIDTH, RECORD_HEIGHT = AV_WIDTH * {scale}, AV_HEIGHT * {scale}"
    return "\n\n".join([*(path.read_text() for path in sources), dimensions])


def suppress_seed_input(expanded):
    """Open the disposable seed without its original display, camera or OSC input."""
    for filename, parameter, value in (
        ("project1.parm", "top", '0 ""'),
        ("project1/tiny_gaze.parm", "Showmac", "67108928 off"),
        ("project1/tiny_gaze/neon_osc.parm", "active", "0 off"),
    ):
        path = expanded / filename
        lines = path.read_text().splitlines()
        lines = [line for line in lines if not line.startswith(f"{parameter} ")]
        lines.insert(len(lines) - 1, f"{parameter} {value}")
        path.write_text("\n".join(lines) + "\n")


def build(seed_path, output, preview, music_preview, study_preview=None, *, scale=2, app=DEFAULT_APP):
    tools = app / "Contents" / "MacOS"
    if not all((tools / executable).is_file() for executable in ("toeexpand", "toecollapse", "TouchDesigner")):
        raise FileNotFoundError(f"TouchDesigner command-line tools were not found in {app}")
    with TemporaryDirectory(prefix="day34-av-") as root:
        work = Path(root)
        seed, done, log = (work / name for name in ("bootstrap.toe", "status.txt", "native.log"))
        (work / "assets").symlink_to(HERE / "assets", target_is_directory=True)
        shutil.copy2(seed_path, seed)
        subprocess.run([tools / "toeexpand", seed.name], cwd=work)
        expanded = work / "bootstrap.toe.dir"
        if not expanded.is_dir():
            raise RuntimeError(f"TouchDesigner could not expand the seed: {seed_path}")
        suppress_seed_input(expanded)
        callback = expanded / "project1/tiny_gaze/refresh.text"
        raw = callback.read_bytes()
        if int.from_bytes(raw[23:27], "big") != len(raw) - 27:
            raise ValueError(f"Unexpected DAT header in {callback.name}")
        installer = (HERE / "av_install.py").read_text()
        staged = work / "verified.toe"
        source = installer + "\n" + bootstrap(done, staged, preview, music_preview, study_preview, scale)
        compile(source, "day34_av_bootstrap", "exec")
        payload = source.encode()
        callback.write_bytes(raw[:23] + len(payload).to_bytes(4, "big") + payload)
        seed.unlink()
        subprocess.run([tools / "toecollapse", seed.name], cwd=work, check=True)
        with log.open("wb") as sink:
            task = subprocess.Popen([tools / "TouchDesigner", seed], cwd=work, stdout=sink, stderr=subprocess.STDOUT,
                                    env={**os.environ, "DAY34_NEON_PORT": "19034", "DAY34_NEON_VIDEO": "off",
                                         "DAY34_NEON_STATUS": str(work / "neon-status.json")})
            try:
                deadline = monotonic() + 85
                while not done.exists() and task.poll() is None and monotonic() < deadline:
                    sleep(.25)
                if not done.is_file():
                    latest = done.with_suffix(".progress")
                    stage = latest.read_text() if latest.is_file() else "before bootstrap"
                    raise RuntimeError(f"TouchDesigner build timed out at stage {stage}.\n"
                                       + log.read_text(errors="replace"))
                status = done.read_text()
                if not status.startswith("{") or not staged.is_file():
                    raise RuntimeError(status)
                destination = output.with_suffix(".staged.toe")
                shutil.copy2(staged, destination)
                destination.replace(output)
                print(status)
            finally:
                if task.poll() is None:
                    task.terminate()
                    try:
                        task.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        task.kill()
                        task.wait()


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--input", type=Path, default=DEFAULT_SEED)
    args.add_argument("--output", type=Path)
    args.add_argument("--preview", type=Path, help="Location for the safe Video-mode screenshot.")
    args.add_argument("--music-preview", type=Path, help="Location for the safe Music-mode screenshot.")
    args.add_argument("--study-preview", type=Path)
    args.add_argument("--scale", type=int, choices=(1, 2), default=2, help="1 for 1280x720, 2 for 2560x1440.")
    args.add_argument("--touchdesigner-app", type=Path, default=DEFAULT_APP, help="Path to the macOS .app.")
    options = args.parse_args()
    suffix = "-720p" if options.scale == 1 else ""
    output = options.output or HERE / f"Day34-Media-Brain{suffix}.toe"
    preview = options.preview or HERE / f"preview{suffix}.png"
    music_preview = options.music_preview or preview.parent / f"music-preview{suffix}.png"
    build(options.input.resolve(), output.resolve(), preview.resolve(), music_preview.resolve(),
          options.study_preview.resolve() if options.study_preview else None,
          scale=options.scale, app=options.touchdesigner_app.expanduser().resolve())
