"""Install Day 34 in a disposable copy of the Day 33 bootstrap project."""


KEYS = """def onKey(dat, key, character, alt, lAlt, rAlt, ctrl, lCtrl, rCtrl, shift, lShift, rShift, state, time):
    if state and not (alt or ctrl or shift):
        root = dat.parent()
        name = {" ": "space", "leftarrow": "left", "rightarrow": "right"}
        key = (character or key).lower()
        root.op("av_callbacks").module.av_key(root, name.get(key, key))
"""

CLICK = """def onOffToOn(panelValue):
    if ui.performMode:
        monitor = parent()
        module = monitor.op("av_callbacks").module
        panel = panelValue.owner.panel
        module.av_click(monitor, float(panel.u) * module.AV_WIDTH,
                        (1. - float(panel.v)) * module.AV_HEIGHT)
"""

REFRESH = """def onFrameStart(frame):
    parent().op("render_av").cook(force=True)
"""


def install_av(stage, callback_source):
    monitor = stage.create(baseCOMP, "day34_av")
    monitor.nodeX, monitor.nodeY = 280, 150
    page = monitor.appendCustomPage("Media Player")
    medial = page.appendToggle("Medial", label="Show inner cortical surfaces")[0]
    medial.val = medial.default = False
    page.appendStr("Eyeurl", label="Neon Eyes RTSP URL override")

    callbacks = monitor.create(textDAT, "av_callbacks")
    callbacks.text = callback_source
    callbacks.nodeX, callbacks.nodeY = -350, 45
    module = callbacks.module
    media = module.install_media(monitor, music_file="music-study.wav", video_file="natview-monkey1.mp4")
    media.nodeX, media.nodeY = -350, 180
    module.media_switch(monitor, "video")

    renderer = monitor.create(scriptTOP, "render_av")
    renderer.nodeX, renderer.nodeY = -40, 45
    default = renderer.par.callbacks.eval()
    renderer.par.callbacks = callbacks
    renderer.par.outputresolution = "custom"
    renderer.par.resolutionw = module.RECORD_WIDTH
    renderer.par.resolutionh = module.RECORD_HEIGHT
    if default is not None and default != callbacks:
        default.destroy()
    monitor.par.opviewer = renderer

    tick = monitor.create(executeDAT, "av_tick")
    tick.nodeX, tick.nodeY = -40, 150
    tick.par.framestart = True
    tick.text = REFRESH

    keys = monitor.create(keyboardinDAT, "av_keys")
    keys.nodeX, keys.nodeY = -350, -65
    keys.par.perform = True
    keys.par.keys = "space a v u left right"
    key_callbacks = monitor.create(textDAT, "av_key_callbacks")
    keys.par.callbacks = key_callbacks
    key_callbacks.text = KEYS

    click = monitor.create(panelexecuteDAT, "av_click")
    click.nodeX, click.nodeY = -350, -175
    click.par.panels = stage
    click.par.panelvalue = "lselect"
    click.par.offtoon = True
    click.par.whileon = click.par.ontooff = click.par.whileoff = click.par.valuechange = False
    click.text = CLICK

    stage.par.top = renderer
    perform = op("/perform")
    if perform is not None:
        project.performWindowPath = perform
        project.performOnStart = True
    renderer.cook(force=True)
    return monitor
