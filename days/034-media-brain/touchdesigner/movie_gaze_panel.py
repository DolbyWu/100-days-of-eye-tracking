"""Draw actual movie, audio, and Neon alignment measurements in Day 34."""

from math import isfinite as _movie_isfinite

import cv2


_MOVIE_CARD = (630, 449, 282, 230)


def _movie_value(value, decimals=0):
    return "--" if value is None or not _movie_isfinite(value) else f"{value:.{decimals}f}"


def _movie_clock(value):
    return "--" if value is None or not _movie_isfinite(value) else clockstr(value)


def _movie_frame(value):
    return "--" if value is None else f"#{value}"


def _movie_right(canvas, label, x, y, size, color):
    width = day34_text_width(label, size, 1)
    day34_label(canvas, label, round(x - width), y, size, color, 1)


def _movie_cell(canvas, x, y, label, value, width):
    day34_label(canvas, label, x, y, .41, DIM, 1)
    size = .63
    while size > .39 and day34_text_width(value, size, 2) > width:
        size -= .02
    day34_label(canvas, value, x, y + 21, size, WHITE, 2)


def _movie_status(canvas, label, x, y, color):
    cv2.circle(canvas, (x + 3, y - 4), 3, color, -1, cv2.LINE_AA)
    day34_label(canvas, label, x + 13, y, .44, color, 2)


def draw_movie_gaze_panel(canvas, state, data, *, rect=_MOVIE_CARD, reading=None):
    """Paint a 282×230 card using the displayed media and measured samples."""
    x, y, width, height = rect
    left, right = x + 13, x + width - 13
    middle = (left + right) // 2
    cv2.rectangle(canvas, (x, y), (x + width - 1, y + height - 1), PANEL, -1)
    cv2.rectangle(canvas, (x, y), (x + width - 1, y + height - 1), GRID, 1)
    cv2.line(canvas, (left, y + 50), (right, y + 50), GRID, 1)
    cv2.line(canvas, (left, y + 134), (right, y + 134), GRID, 1)

    if state.get("mode") == "music":
        _draw_movie_audio(canvas, state, reading or {}, left, middle, right, y)
        return

    status = data.get("status")
    markers = data.get("marker_count") or 0
    label, color = {
        "video_waiting": ("WAITING FOR VIDEO", DIM),
        "screen_waiting": (
            ("CHECKING SCREEN" if markers >= 3 else "NEEDS TAGS")
            + f"  {markers}/4", WARM,
        ),
        "gaze_waiting": ("WAITING FOR NEON GAZE", WARM),
        "outside_video": ("GAZE OUTSIDE VIDEO", WARM),
        "tracking": (f"NEON MAPPED  {markers}/4 TAGS", CYAN),
    }.get(status, ("CHECKING VIDEO & GAZE", DIM))

    day34_label(canvas, "VIDEO & GAZE", left, y + 22, .54, WHITE, 2)
    _movie_right(canvas, _movie_clock(data.get("time")), right, y + 22, .53, WHITE)
    _movie_status(canvas, label, left, y + 40, color)

    live = data if status == "tracking" else {}
    point = live.get("gaze_px")
    xy = "--" if point is None else f"{_movie_value(point[0])} / {_movie_value(point[1])}"
    frame_label = _movie_frame(data.get("frame_index"))
    _movie_cell(canvas, left, y + 67, "Frame", frame_label, middle - left)
    eye_frame = live.get("gaze_frame_index")
    if eye_frame is not None:
        _movie_right(canvas, f"Eye #{eye_frame}", middle - 7, y + 67, .40, CYAN)
    right_column = middle + 4
    _movie_cell(canvas, right_column, y + 67, "Gaze x / y (px)", xy, right - right_column)
    _movie_cell(canvas, left, y + 106, "Speed (px/s)", _movie_value(live.get("speed_px_s")), middle - left)
    _movie_cell(canvas, right_column, y + 106, "Fixation est. (ms)", _movie_value(live.get("fixation_ms")), right - right_column)
    _draw_movie_cut(canvas, data.get("cut"), state.get("playing"), status, left, right, y)


def _draw_movie_cut(canvas, cut, playing, status, left, right, y):
    day34_label(canvas, "LATEST CUT", left, y + 154, .46, WHITE, 2)
    if cut is None:
        conditions = {
            "video_waiting": "Load a video to detect cuts.",
            "screen_waiting": "Show 3 screen tags to match gaze.",
            "gaze_waiting": "Waiting for valid Neon gaze.",
            "outside_video": "Look at the video to sample gaze.",
        }
        active = "Waiting for a cut." if playing else "Play to measure cut response."
        day34_label(canvas, active if status != "video_waiting" else "Waiting for video.", left, y + 179, .47, DIM, 1)
        detail = conditions.get(status, "Cuts estimated from frame changes.")
        day34_label(canvas, detail, left, y + 206, .42, DIM, 1)
        return

    timestamp = f"{_movie_clock(cut.get('time'))}  {_movie_frame(cut.get('index'))}"
    _movie_right(canvas, timestamp, right, y + 154, .47, WHITE)
    cut_state = cut.get("state")
    cut_status = {
        "collecting": ("CHECKING AFTER CUT", DIM),
        "ready": ("BEFORE / AFTER", CYAN),
        "insufficient": ("TOO FEW GAZE SAMPLES", WARM),
        "interrupted": ("PLAYBACK INTERRUPTED", WARM),
    }
    label, color = cut_status.get(cut_state, ("CHECKING CUT", DIM))
    day34_label(canvas, label, left, y + 172, .40, color, 2)
    counts = cut.get("eye_samples")
    if counts is not None and len(counts) >= 2:
        _movie_right(canvas, f"n {counts[0]} / {counts[1]}", right, y + 172, .41, DIM)

    if cut_state == "ready":
        before, after = (_movie_value(cut.get(key)) for key in ("speed_before", "speed_after"))
        day34_label(canvas, "Median speed", left, y + 189, .43, DIM, 1)
        _movie_right(canvas, f"{before} → {after} px/s", right, y + 189, .46, WHITE)
        pupil_before = cut.get("pupil_before") or (None, None)
        pupil_after = cut.get("pupil_after") or (None, None)
        eye_pairs = [f"{eye} {_movie_value(a, 2)} → {_movie_value(b, 2)}"
                     for eye, a, b in zip("LR", pupil_before, pupil_after)]
        day34_label(canvas, "Pupil (mm)", left, y + 205, .43, DIM, 1)
        _movie_right(canvas, "   ".join(eye_pairs), right, y + 205, .42, WHITE)
        shift = _movie_value(cut.get("gaze_shift_px"))
        day34_label(canvas, f"Gaze shift  {shift} px", left, y + 221, .43, WHITE, 1)
    else:
        detail = {
            "collecting": "Collecting aligned eye samples.",
            "insufficient": "Gaze shift needs both windows.",
            "interrupted": "After-cut window was cut short.",
        }.get(cut_state, "Waiting for matched eye samples.")
        day34_label(canvas, detail, left, y + 199, .44, DIM, 1)
    luma_a, luma_b = (cut.get(key) for key in ("luma_before", "luma_after"))
    if luma_a is not None and luma_b is not None:
        _movie_right(canvas, f"Luma  {luma_a:.0%} → {luma_b:.0%}", right, y + 221, .41, DIM)


def _draw_movie_audio(canvas, state, reading, left, middle, right, y):
    ready, playing = state.get("ready"), state.get("playing")
    audio_time = state.get("position") if ready else None
    eye_time = reading.get("sample_time_seconds") if reading.get("connected") and reading.get("valid") else None
    aligned = ready and playing and eye_time is not None and _movie_isfinite(eye_time)
    if not ready:
        status, color = "WAITING FOR AUDIO", DIM
    elif state.get("at_end"):
        status, color = "AUDIO ENDED", DIM
    elif not playing:
        status, color = "AUDIO PAUSED", DIM
    elif state.get("muted"):
        status, color = "PLAYING  /  MUTED", CYAN
    else:
        status, color = "AUDIO PLAYING", CYAN

    day34_label(canvas, "AUDIO & EYES", left, y + 22, .54, WHITE, 2)
    _movie_status(canvas, status, left, y + 40, color)
    right_column = middle + 4
    _movie_cell(canvas, left, y + 67, "Audio playhead", _movie_clock(audio_time), middle - left)
    _movie_cell(canvas, right_column, y + 67, "Matched eye time", _movie_clock(eye_time if aligned else None), right - right_column)

    day34_label(canvas, "EYE ALIGNMENT", left, y + 154, .46, WHITE, 2)
    if aligned:
        label, detail, color = "NEON SAMPLE MATCHED", "Eye time uses arrival on this Mac.", CYAN
    elif not ready or not playing:
        label, detail, color = "WAITING FOR PLAYBACK", "Play audio to match incoming Neon.", DIM
    elif not reading.get("connected"):
        label, detail, color = "WAITING FOR NEON", "Listening for the Neon bridge.", WARM
    else:
        label, detail, color = "WAITING FOR ALIGNED SAMPLE", "A fresh valid eye sample is needed.", WARM
    _movie_status(canvas, label, left, y + 177, color)
    day34_label(canvas, detail, left, y + 204, .43, DIM, 1)
