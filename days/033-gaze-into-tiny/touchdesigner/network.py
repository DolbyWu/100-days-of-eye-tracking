"""Install the Tiny gaze monitor in a clean TouchDesigner project's network."""


VIEW_MODES = ("tiny", "eeg", "meg", "fmri", "fnirs", "ieeg")
VIEW_LABELS = ("Tiny", "EEG diagram", "MEG diagram", "fMRI diagram", "fNIRS diagram", "iEEG diagram")

KEY_CALLBACK = """MODES = {"0": "tiny", "1": "eeg", "2": "meg", "3": "fmri", "4": "fnirs", "5": "ieeg"}


def onKey(dat, key, character, alt, lAlt, rAlt, ctrl, lCtrl, rCtrl, shift, lShift, rShift, state, time):
    if state and not (alt or ctrl or shift):
        mode = MODES.get(character) or MODES.get(key)
        if mode:
            dat.parent().par.Viewmode.val = mode
        elif character == "o" or key == "o":
            orbit = dat.parent().par.Orbitview
            orbit.val = not orbit.eval()


def onShortcut(dat, shortcutName, time):
    pass
"""

CLICK_CALLBACK = """def onOffToOn(panelValue):
    if not ui.performMode:
        return
    monitor = me.parent()
    module = monitor.op("monitor_callbacks").module
    selector = getattr(module, "mode_at_pixel", None)
    if selector is None:
        return
    panel = panelValue.owner.panel
    mode = selector(float(panel.u) * module.W, (1.0 - float(panel.v)) * module.H)
    if mode in monitor.par.Viewmode.menuNames:
        monitor.par.Viewmode.val = mode
    elif mode == "orbit":
        monitor.par.Orbitview.val = not monitor.par.Orbitview.eval()
"""


def install_view_controls(stage, monitor):
    """Wire both Perform-mode inputs to the same view parameter."""
    created = []
    try:
        mode = getattr(monitor.par, "Viewmode", None)
        if mode is None:
            page = next((page for page in monitor.customPages if page.name == "Neon and Tiny"), None)
            if page is None:
                page = monitor.appendCustomPage("Neon and Tiny")
                created.append(page)
            mode = page.appendMenu("Viewmode", label="Signal Diagram")[0]
            created.append(mode)
        selected = mode.eval()
        if selected == "mri":
            selected = "ieeg"
        mode.menuNames, mode.menuLabels = VIEW_MODES, VIEW_LABELS
        mode.default = VIEW_MODES[0]
        mode.val = selected if selected in VIEW_MODES else mode.default
        if getattr(monitor.par, "Orbitview", None) is None:
            page = next(page for page in monitor.customPages if page.name == "Neon and Tiny")
            orbit = page.appendToggle("Orbitview", label="360 degree orbit preview")[0]
            orbit.val = orbit.default = False
            created.append(orbit)

        keys = monitor.op("view_keys")
        if keys is None:
            keys = monitor.create(keyboardinDAT, "view_keys")
            keys.nodeX, keys.nodeY = -450, -50
            created.append(keys)
            callback = keys.par.callbacks.eval()
            if callback is not None:
                created.append(callback)
        callback = keys.par.callbacks.eval()
        if callback is None:
            callback = monitor.create(textDAT, "view_key_callbacks")
            created.append(callback)
            keys.par.callbacks = callback
        keys.par.perform = True
        keys.par.keys = "0 1 2 3 4 5 o"
        callback.text = KEY_CALLBACK

        click = monitor.op("view_click")
        if click is None:
            click = monitor.create(panelexecuteDAT, "view_click")
            click.nodeX, click.nodeY = -450, -150
            created.append(click)
        click.par.panels = stage
        click.par.panelvalue = "lselect"
        click.par.offtoon = True
        click.par.whileon = False
        click.par.ontooff = False
        click.par.whileoff = False
        click.par.valuechange = False
        click.text = CLICK_CALLBACK
    except Exception:
        for item in reversed(created):
            item.destroy()
        raise
    return created


def install_mac_camera(monitor, *, enabled=True):
    created = []
    try:
        if getattr(monitor.par, "Showmac", None) is None:
            page = next(page for page in monitor.customPages if page.name == "Neon and Tiny")
            show = page.appendToggle("Showmac", label="Show Mac camera and gestures")[0]
            show.default = True
            show.val = enabled
            created.append(show)
        camera = monitor.op("mac_camera")
        if camera is None:
            camera = monitor.create(videodeviceinTOP, "mac_camera")
            created.append(camera)
            camera.nodeX, camera.nodeY = -450, 240
            camera.par.active.expr = "parent().par.Showmac.eval()"
            camera.par.outputresolution = "custom"
            camera.par.resolutionw, camera.par.resolutionh = 640, 360
        device = camera.par.device
        if enabled and not device.menuNames:
            camera.cook(force=True)
        devices = tuple(zip(device.menuNames, device.menuLabels))
        internal = next((name for name, label in devices
                         if any(token in label.lower() for token in ("macbook", "facetime", "built-in"))), None)
        if internal is not None:
            device.val = internal
    except Exception:
        for item in reversed(created):
            item.destroy()
        raise
    return created


def monitor_source(folder):
    return "\n".join(path.read_text(encoding="utf-8") for path in (
        folder / "camera.py",
        folder / "solid_cloud.py", folder / "brain_cloud.py", folder / "probe_plot.py", folder / "mac_camera.py",
        folder / "pinch_selector.py", folder / "gesture_font.py", folder / "neon_panels.py",
        folder / "viscous_tether.py", folder / "gaze_panel.py", folder / "monitor.py",
    ))


def update_monitor(folder, *, save=True):
    """Replace only the existing monitor callback and save the open Tiny project."""
    stage = op("/project1/tiny_gaze")
    if stage is None or stage.op("monitor_callbacks") is None:
        raise RuntimeError("Open Tiny-Gaze-Live.toe before updating its monitor.")
    callback = stage.op("monitor_callbacks")
    script = stage.op("render_monitor")
    new_source = monitor_source(folder)
    compile(new_source, "monitor_callbacks", "exec")
    old_source = callback.text
    old_resolution = script.par.resolutionw.eval(), script.par.resolutionh.eval()
    old_monitor = getattr(callback.module.onCook, "monitor", None)
    scene = getattr(old_monitor, "scene", None)
    controls = []
    try:
        if old_monitor is not None and hasattr(old_monitor, "mac"):
            old_monitor.mac.close()
        if old_monitor is not None and hasattr(old_monitor, "neon"):
            old_monitor.neon.close()
        if scene is not None:
            scene.get(())
        callback.text = new_source
        module = callback.module
        script.par.resolutionw = module.W * module.DISPLAY_SCALE
        script.par.resolutionh = module.H * module.DISPLAY_SCALE
        controls = install_view_controls(stage.parent(), stage)
        controls += install_mac_camera(stage)
        script.cook(force=True)
        if script.errors():
            raise RuntimeError(script.errors())
        new_monitor = module.onCook.monitor
        if new_monitor.brain is None:
            raise RuntimeError(new_monitor.brain_error or "The brain point cloud did not load.")
        if len(new_monitor.brain.probe_feature_ids) != 3:
            raise RuntimeError("Expected three brain surface probes.")
        if not new_monitor.brain.head_layer_count or new_monitor.brain.cortex_layer_count <= 18000:
            raise RuntimeError("The outer head or expanded cortex layer did not load.")
        if save and not project.save(str(folder / "Day33-Gaze-Into-Tiny.toe")):
            raise RuntimeError("TouchDesigner could not save Tiny-Gaze-Live.toe.")
    except Exception:
        failed_monitor = getattr(callback.module.onCook, "monitor", None)
        if failed_monitor is not old_monitor and hasattr(failed_monitor, "mac"):
            failed_monitor.mac.close()
        if failed_monitor is not old_monitor and hasattr(failed_monitor, "neon"):
            failed_monitor.neon.close()
        for item in reversed(controls):
            item.destroy()
        callback.text = old_source
        script.par.resolutionw, script.par.resolutionh = old_resolution
        if old_monitor is not None:
            callback.module.onCook.monitor = old_monitor
        script.cook(force=True)
        raise


def install(stage, folder, output, probe=None):
    # The seed is only a temporary bootstrap, isolated from all saved challenge projects.
    seed = stage.op("seeing_brain")
    for node in list(stage.children):
        if node != seed:
            node.destroy()
    seed.name = "bootstrap"
    monitor = stage.create(baseCOMP, "tiny_gaze")
    monitor.nodeX = 0
    monitor.nodeY = 150
    page = monitor.appendCustomPage("Neon and Tiny")
    port = page.appendInt("Mirrorport", label="Original OSC mirror UDP")[0]
    port.val = port.default = 9033
    page.appendStr("Statepath", label="Tiny state JSON path override")
    osc = monitor.create(oscinCHOP, "neon_osc")
    osc.par.port.expr = "parent().par.Mirrorport.eval()"
    osc.nodeX, osc.nodeY = -450, 80
    features = monitor.create(tableDAT, "features")
    features.nodeX, features.nodeY = -150, -150
    callback = monitor.create(textDAT, "monitor_callbacks")
    callback.text = monitor_source(folder)
    callback.nodeX, callback.nodeY = -150, -50
    script = monitor.create(scriptTOP, "render_monitor")
    original = script.par.callbacks.eval()
    script.par.callbacks = callback
    script.par.outputresolution = "custom"
    script.par.resolutionw = 2560
    script.par.resolutionh = 1440
    script.nodeX, script.nodeY = -150, 80
    if original is not None and original != callback:
        original.destroy()
    output_top = monitor.create(nullTOP, "out_monitor")
    output_top.inputConnectors[0].connect(script)
    output_top.nodeX, output_top.nodeY = 150, 80
    monitor.par.opviewer = output_top
    refresh = monitor.create(executeDAT, "refresh")
    refresh.par.framestart = True
    refresh.nodeX, refresh.nodeY = 150, -50
    refresh.text = """def onFrameStart(frame):
    parent().op("render_monitor").cook(force=True)
"""
    install_view_controls(stage, monitor)
    install_mac_camera(monitor, enabled=False)
    stage.par.top = output_top
    stage.par.w = 1280
    stage.par.h = 720
    perform = op("/perform")
    if perform is not None:
        perform.par.winop = stage
        project.performWindowPath = perform
        project.performOnStart = True
    seed.destroy()
    if probe is not None:
        monitor.par.Mirrorport = 19033
        monitor.par.Statepath = str(probe.parent / "test_state.json")
        qa = monitor.create(executeDAT, "probe")
        qa.par.framestart = True
        qa.text = probe.read_text()
    # The build subprocess verifies the raster without connecting to a real camera.
    monitor.store("verify_without_video", True)
    script.cook(force=True)
    monitor.unstore("verify_without_video")
    if script.errors():
        raise RuntimeError(script.errors())
    monitor.par.Showmac = True
    project.save(str(output))
