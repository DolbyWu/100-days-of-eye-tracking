"""Compact overlay for observable eye features and label provenance."""


def draw_emotion(img, root):
    if root.par.Emotionmode.eval() == "off":
        return
    data = root.op("features").par.callbacks.eval().module.emotion_study
    if data is None:
        return
    height, width = img.shape[:2]
    unit = width / 1280
    left = width - round(420 * unit)
    top = round(18 * unit)
    x = left + round(13 * unit)
    pad = round(12 * unit)
    font = cv2.FONT_HERSHEY_SIMPLEX
    white = (242, 247, 251, 255)
    cyan = (148, 237, 241, 255)
    tint = data.config["palette"].get(data.label)
    label_color = (*[round(100 + 155 * channel) for channel in tint], 255) if tint else white
    cv2.rectangle(img, (left, top), (width - pad, top + round(263 * unit)), (13, 20, 28, 224), -1)
    cv2.line(img, (left, top), (width - pad, top), cyan, max(1, round(unit)), cv2.LINE_AA)

    def text(content, y, color=white, scale=.48, col=0):
        cv2.putText(img, content, (x + round(col * unit), top + round(y * unit)),
                    font, scale * unit, color, max(1, round(unit)), cv2.LINE_AA)

    def metric(name, digits=2):
        value = data.measures[name]
        return "--" if value is None else f"{value:.{digits}f}"

    def text_fit(content, y, color=white, scale=.43):
        allowed = width - x - 2 * pad
        display = content
        while len(display) > 3 and cv2.getTextSize(display, font, scale * unit, max(1, round(unit)))[0][0] > allowed:
            display = display[:-4].rstrip() + "..."
        text(display, y, color, scale)

    text("EMOTION", 23, cyan, .47)
    text(data.source, 23, white, .43, 102)
    text(data.label, 51, label_color, .70)
    text("Model scores  --", 50, white, .43, 224)
    status = data.status
    if data.mode == "replay":
        status = f"{data.replay_time:.1f}s | {status}"
    text_fit(status, 72)
    cv2.line(img, (x, top + round(83 * unit)), (width - 2 * pad, top + round(83 * unit)),
             (111, 143, 155, 160), 1, cv2.LINE_AA)
    rows = (
        (f"Pupil {metric('pupil_mm')} mm", f"SD {metric('pupil_sd_mm')} mm"),
        (f"Baseline delta {metric('pupil_delta_mm')} mm", f"Dilation {metric('dilation_mm_s')} mm/s"),
        (f"Fixation {metric('fixation_ms', 0)} ms", f"Fixations {metric('fixations_min', 0)}/min"),
        (f"Saccade {metric('saccade_uv', 3)} UV", f"Speed {metric('saccade_uv_s')} UV/s"),
        (f"Saccades {metric('saccades_min', 0)}/min", f"Blinks {metric('blinks_min', 0)}/min"),
        (f"Dispersion {metric('dispersion_uv', 3)} UV", f"Valid {metric('coverage')} | {metric('window_s', 1)}s"),
    )
    for index, (a, b) in enumerate(rows):
        text(a, 103 + index * 20, scale=.43)
        text(b, 103 + index * 20, scale=.43, col=194)
    entries = data.config["emotions"].get(data.label, ())
    labels = [data.config["regions"][entry["region"]]["label"] for entry in entries]
    text_fit("Regions  " + (", ".join(labels) if labels else "--"), 239, label_color, .46)
