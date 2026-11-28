"""Run from the Day17 Saccade Study Textport to create the Emotion Study version."""
import json
from pathlib import Path

folder = Path(project.folder)
assert folder.name == "017-neural-silk", folder
root = op("/project1/seeing_brain")

feature = root.op("features").par.callbacks.eval()
overlay = root.op("hand_overlay").par.callbacks.eval()
assert "saccade_task = SaccadeTask()" in feature.text, "Open Day17-Saccade-Study.toe"
assert root.op("emotion_mapping") is None, "Open the original Day17-Saccade-Study.toe"
assert not (folder / "Day17-Emotion-Study.toe").exists(), "Emotion Study already exists"

if root.op("eye_video_source") is not None:
    root.op("eye_video_source").text = (folder / "emotion/touchdesigner/eye_video.py").read_text()

config_text = (folder / "config/emotion_activation.json").read_text()
config = json.loads(config_text)
page = root.appendCustomPage("Emotion Mode")
mode = page.appendMenu("Emotionmode", label="Emotion Mode")[0]
mode.menuNames = ["off", "manual", "replay", "live"]
mode.menuLabels = ["Off", "Manual", "Dataset Replay", "Live"]
mode.default = mode.val = "off"
selector = page.appendMenu("Manualemotion", label="Manual Emotion")[0]
selector.menuLabels = list(config["emotions"])
selector.menuNames = [name.lower() for name in selector.menuLabels]
selector.default = selector.val = "neutral"
page.appendFile("Replayfile", label="Replay CSV (blank uses demo)")
page.appendPulse("Replayrestart", label="Restart Replay")
mapping = root.create(textDAT, "emotion_mapping")
mapping.text = config_text
mapping.nodeX = feature.nodeX - 150
mapping.nodeY = feature.nodeY + 140

restart = root.create(parameterexecuteDAT, "emotion_replay_controls")
restart.par.op = root.path
restart.par.pars = "Replayrestart"
restart.par.onpulse = True
restart.text = """def onPulse(par):
    root = parent()
    root.store('emotion_replay_revision', root.fetch('emotion_replay_revision', 0) + 1)
"""
restart.nodeX, restart.nodeY = mapping.nodeX, mapping.nodeY - 110

original = feature.text.replace("def onCook(scriptOp):", "def _cook_seeing_brain(scriptOp):", 1)
task_mode = "    mode=root.par.Taskmode.eval().title()"
assert task_mode in original
original = original.replace(task_mode,
                            '    mode="Off" if root.par.Emotionmode.eval() != "off" else root.par.Taskmode.eval().title()',
                            1)
feature_code = "\n\n".join((original, (folder / "src/signals.py").read_text(),
                             "emotion_study = None", (folder / "emotion/touchdesigner/features.py").read_text()))
overlay_line = "    draw_task(img,parent)"
assert overlay_line in overlay.text
overlay_code = overlay.text.replace(overlay_line, """    if parent.par.Emotionmode.eval() == "off":
        draw_task(img,parent)
    else:
        draw_emotion(img,parent)""", 1)
overlay_code = overlay_code.replace(
    "    mode=r.par.Taskmode.eval()",
    '    mode="off" if r.par.Emotionmode.eval() != "off" else r.par.Taskmode.eval()', 1)
overlay_code += "\n\n" + (folder / "emotion/touchdesigner/dashboard.py").read_text()
compile(feature_code, feature.path, "exec")
compile(overlay_code, overlay.path, "exec")
feature.text = feature_code
overlay.text = overlay_code

activity = root.op("render_activity")
paths = [geo.path for geo in activity.par.geometry.eval()]
for index, key in enumerate(config["regions"]):
    geo = root.create(geometryCOMP, "emotion_region_" + key)
    for child in geo.children:
        child.destroy()
    mesh = geo.create(fileinSOP, "surface")
    mesh.display = mesh.render = True
    mesh.par.file.expr = f"project.folder+'/assets/emotion_regions/{key}.obj'"
    geo.par.parentxformsrc = "specify"
    geo.par.parentobject = root.op("anatomy_transform").path
    channel = f"op('features')['emotion_{key}'].eval()"
    geo.par.render.expr = f"{channel} > 0"
    mat = root.create(phongMAT, "emotion_mat_" + key)
    for axis, strength in zip("rgb", (1.08, .44, .095)):
        getattr(mat.par, "diff" + axis).val = 0
        getattr(mat.par, "spec" + axis).val = 0
        getattr(mat.par, "emit" + axis).expr = f"{channel} * {strength}"
    geo.par.material = mat.path
    geo.nodeX = mat.nodeX = mapping.nodeX + 150 * (1 + index)
    geo.nodeY, mat.nodeY = mapping.nodeY + 100, mapping.nodeY
    paths.append(geo.path)
activity.par.geometry = " ".join(paths)

disclosure = root.op("disclosure")
old = disclosure.par.text.eval()
current = "Research-informed emotion visualization. Estimated affect, not measured brain activity."
disclosure.par.text.expr = f"{old!r} if parent().par.Emotionmode.eval() == 'off' else {current!r}"

# Keep the inherited preview branches usable when inspected directly.
face_preview = root.op("dense_face_scan")
face_preview.inputConnectors[2].connect(root.op("with_dense_face").inputs[2])
root.op("silk_trail_source").text = (folder / "src/trails.py").read_text()
face_preview.cook(force=True)
root.op("silk_trails").cook(force=True)
root.op("out_scan").cook(force=True)
assert not face_preview.warnings(), face_preview.warnings()
assert not root.scriptErrors(recurse=True), root.scriptErrors(recurse=True)
assert not root.errors(recurse=True), root.errors(recurse=True)
project.save(str(folder / "Day17-Emotion-Study.toe"))
