"""Native TouchDesigner media transport for the Day 34 AV project.

Place under a monitor Base COMP with install_media(monitor). Call
media_state(monitor) from the compositor for the native playhead in seconds.
The parent project remains responsible for screen controls and compositing.
"""

from math import isfinite
from pathlib import Path, PurePath


AV_MEDIA_NAME = "av_media"
AV_MEDIA_MODES = ("music", "video")


def _media(monitor):
    node = monitor.op(AV_MEDIA_NAME)
    if node is None:
        raise RuntimeError("Install the Day 34 AV player before using its transport.")
    return node


def _seconds_unit(parameter):
    """The cue's setting is in file seconds, independent of the TD timeline."""
    for name, label in zip(parameter.menuNames, parameter.menuLabels):
        if name.lower().startswith("sec") or label.lower().startswith("sec") or label == "S":
            parameter.val = name
            return
    raise RuntimeError("This TouchDesigner build has no seconds cue unit.")


def _asset_path(folder, filename):
    path = PurePath(folder) / filename
    if path.is_absolute():
        raise ValueError("Use a project-relative folder and file for the default media assets.")
    return path.as_posix()


def install_media(monitor, folder="assets", *, music_file="sample.wav", video_file="sample.mp4"):
    """Install a reusable native media COMP, with paths relative to the .toe."""
    existing = monitor.op(AV_MEDIA_NAME)
    if existing is not None:
        return existing

    music_path = _asset_path(folder, music_file)
    video_path = _asset_path(folder, video_file)
    media = monitor.create(baseCOMP, AV_MEDIA_NAME)
    try:
        page = media.appendCustomPage("Media")
        source = page.appendMenu("Source", label="Source")[0]
        source.menuNames = list(AV_MEDIA_MODES)
        source.menuLabels = ["Music", "Video"]
        source.val = source.default = "music"
        playing = page.appendToggle("Playing", label="Playing")[0]
        playing.val = playing.default = False
        mute = page.appendToggle("Mute", label="Mute Audio")[0]
        mute.val = mute.default = True
        volume = page.appendFloat("Volume", label="Volume")[0]
        volume.val = volume.default = .70
        volume.min, volume.max = 0., 1.
        volume.clampMin = volume.clampMax = True
        wav = page.appendFile("Musicfile", label="Music File")[0]
        wav.val = wav.default = music_path
        mp4 = page.appendFile("Videofile", label="Video File")[0]
        mp4.val = mp4.default = video_path

        music = media.create(audiofileinCHOP, "music")
        music.nodeX, music.nodeY = -360, 130
        music.par.file.expr = "tdu.expandPath(parent().par.Musicfile.eval())"
        music.par.playmode = "sequential"
        music.par.repeat = "off"
        music.par.play.expr = "parent().par.Playing.eval() and parent().par.Source.eval() != 'video'"
        _seconds_unit(music.par.cuepointunit)
        music_info = media.create(infoCHOP, "music_info")
        music_info.nodeX, music_info.nodeY = -160, 235
        music_info.par.op = music

        movie = media.create(moviefileinTOP, "video")
        movie.nodeX, movie.nodeY = -560, -75
        movie.par.file.expr = "tdu.expandPath(parent().par.Videofile.eval())"
        movie.par.playmode = "sequential"
        movie.par.play.expr = "parent().par.Playing.eval() and parent().par.Source.eval() == 'video'"
        movie.par.textendright = "hold"
        _seconds_unit(movie.par.cuepointunit)
        movie_out = media.create(nullTOP, "video_out")
        movie_out.nodeX, movie_out.nodeY = -350, -155
        movie.outputConnectors[0].connect(movie_out)
        media.par.opviewer = movie_out

        movie_audio = media.create(audiomovieCHOP, "video_audio")
        movie_audio.nodeX, movie_audio.nodeY = -360, 0
        movie_audio.par.moviefileintop = movie
        silence = media.create(audiooscillatorCHOP, "silence")
        silence.nodeX, silence.nodeY = -360, -285
        silence.par.amp = 0
        silence.par.timeslice = True

        source_switch = media.create(switchCHOP, "audio_source")
        source_switch.nodeX, source_switch.nodeY = -85, 0
        for node in (music, movie_audio, silence):
            node.outputConnectors[0].connect(source_switch)
        source_switch.par.index.expr = (
            "0 if parent().par.Source.eval() != 'video' "
            "else (1 if op('video').hasAudio else 2)"
        )
        audio_out = media.create(nullCHOP, "audio_out")
        audio_out.nodeX, audio_out.nodeY = 110, 0
        source_switch.outputConnectors[0].connect(audio_out)
        speakers = media.create(audiodeviceoutCHOP, "speakers")
        speakers.nodeX, speakers.nodeY = 310, 0
        audio_out.outputConnectors[0].connect(speakers)
        speakers.par.active = True
        speakers.par.volume.expr = "0 if parent().par.Mute.eval() else parent().par.Volume.eval()"
    except Exception:
        media.destroy()
        raise
    return media


def _read(info, channel):
    value = info[channel]
    if value is None:
        return 0.
    number = float(value.eval())
    return number if isfinite(number) else 0.


def _snapshot(media, mode):
    """Return current decoder position, duration, playhead unit, and readiness."""
    if mode == "video":
        player = media.op("video")
        player.cook()
        path = _selected_path(media, mode)
        if path and Path(path).is_file() and path != getattr(_snapshot, "video_path", None):
            # The saved TOP can retain its default still texture on a paused
            # startup. Reopen after TouchDesigner resolves the media path.
            _snapshot.video_path = path
            player.par.reloadpulse.pulse()
            return 0., 0., 0., False, False
        rate = float(player.rate)
        ready = bool(player.isOpen and rate > 0.)
        if not ready:
            return 0., 0., 0., False, False
        return (float(player.trueIndex) / rate, float(player.numSeconds), 1. / rate,
                True, bool(player.hasAudio))

    player = media.op("music")
    info = media.op("music_info")
    info.cook()
    rate = float(player.rate)
    ready = bool(_read(info, "open") and rate > 0.)
    if not ready:
        return 0., 0., 0., False, False
    sample = _read(info, "true_sample")
    duration = _read(info, "true_file_length") / rate
    if duration <= 0.:
        duration = _read(info, "file_length") / rate
    return sample / rate, duration, 1. / rate, True, True


def _selected_path(media, mode):
    par = media.par.Videofile if mode == "video" else media.par.Musicfile
    raw = par.eval()
    cache_key = project.folder, mode, raw
    cached = media.fetch("selected_path", None, search=False)
    if cached is not None and cached[0] == cache_key:
        return cached[1]
    path = ""
    if raw:
        expanded = Path(tdu.expandPath(raw)).expanduser()
        path = str((Path(project.folder) / expanded).resolve())
    media.store("selected_path", (cache_key, path))
    return path


def media_state(monitor):
    """Get the selected native decoder position and duration, in seconds."""
    media = _media(monitor)
    mode = media.par.Source.eval()
    position, duration, unit, ready, has_audio = _snapshot(media, mode)
    playing = bool(media.par.Playing.eval())
    at_end = ready and duration > 0. and position > 0. and position + unit >= duration - 1e-6
    if at_end and playing:
        media.par.Playing = False
        media.store("completed", True)
        playing = False
    return {
        "mode": mode,
        "position": max(0., min(position, duration)) if duration > 0. else 0.,
        "duration": max(0., duration),
        "playing": playing,
        "at_end": at_end,
        "muted": bool(media.par.Mute.eval()),
        "volume": float(media.par.Volume.eval()),
        "ready": ready,
        "has_audio": has_audio,
        "path": _selected_path(media, mode),
    }


def media_seek(monitor, seconds):
    """Cue to a track-relative time, without changing play or mute."""
    seconds = float(seconds)
    if not isfinite(seconds):
        raise ValueError("Seek time must be finite.")
    media = _media(monitor)
    mode = media.par.Source.eval()
    _, duration, unit, _, _ = _snapshot(media, mode)
    target = max(0., seconds)
    if duration > 0.:
        target = min(target, max(0., duration - unit))
    player = media.op("video" if mode == "video" else "music")
    player.par.cuepoint = target
    player.par.cuepulse.pulse()
    media.store("completed", False)
    sequence = media.fetch("av_neon_seek", 0, search=False)
    media.store("av_neon_seek", sequence + 1)
    return target


def media_toggle(monitor):
    """Toggle the chosen decoder. Restart at zero when playing a completed clip."""
    media = _media(monitor)
    new_playing = not media.par.Playing.eval()
    if new_playing and (media.fetch("completed", False, search=False) or media_state(monitor)["at_end"]):
        media_seek(monitor, 0.)
    media.par.Playing = new_playing
    return new_playing


def media_switch(monitor, mode=None):
    """Select the other or specified source, reset it, and preserve play state."""
    media = _media(monitor)
    current = media.par.Source.eval()
    if mode is None:
        mode = "video" if current == "music" else "music"
    if mode not in AV_MEDIA_MODES:
        raise ValueError("Source must be music or video.")
    if mode != current:
        playing = bool(media.par.Playing.eval())
        media.par.Playing = False
        media.par.Source = mode
        media_seek(monitor, 0.)
        media.par.Playing = playing
    return mode
