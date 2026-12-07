"""Install the Day 24 camera, tracking state and scan shader in TouchDesigner."""


def install(graph, source, output, probe=None):
    from runpy import run_path

    controls = run_path(str(source / 'window.py'))
    stage = graph.parent()
    camera = graph.op('camera')
    refresh = graph.op('refresh')
    old_nodes = [node.name for node in graph.children if node.name not in ('camera', 'refresh')]
    for name in old_nodes:
        node = graph.op(name)
        if node is not None:
            node.destroy()
    graph.destroyCustomPars()
    graph.name = 'mri_window'
    graph.par.opviewer = 'out_window'
    gaze = graph.appendCustomPage('Neon')
    mode = gaze.appendMenu('Gazesource', label='Gaze Source')[0]
    mode.menuNames = ['surface', 'mouse']
    mode.menuLabels = ['Neon AprilTags', 'Mouse Preview']
    mode.default = mode.val = 'surface'
    port = gaze.appendInt('Gazeport', label='AprilTag OSC Port')[0]
    port.default = port.val = 9023
    show_eyes = gaze.appendToggle('Showeyes', label='Show Eye Video')[0]
    show_eyes.default = show_eyes.val = True
    gaze.appendStr('Eyeurl', label='Neon Eye RTSP')
    camera.nodeX, camera.nodeY = -590, 140
    camera.par.active.mode = ParMode.CONSTANT
    camera.par.active = True

    def create(kind, name, xy, **params):
        node = graph.create(kind, name)
        node.nodeX, node.nodeY = xy
        for key, value in params.items():
            getattr(node.par, key).val = value
        return node

    def text(name, body, xy, language='python'):
        node = create(textDAT, name, xy, language=language)
        node.text = body
        return node

    def script(name, function, xy, size, **params):
        node = create(scriptTOP, name, xy, outputresolution='custom',
                      resolutionw=size[0], resolutionh=size[1], **params)
        default = node.par.callbacks.eval()
        callback = f"def onCook(scriptOp):\n    parent().op('window_source').module.{function}(scriptOp)\n"
        node.par.callbacks = text(name + '_cook', callback, (xy[0], xy[1] - 100))
        if default is not None:
            default.destroy()
        return node

    sources = (source.parent / '022-mri-folio/folio/camera.py',
               source.parent / '022-mri-folio/reality/feeds.py',
               source / 'window.py', source / 'archive.py')
    text('window_source', '\n'.join(path.read_text() for path in sources), (-640, -225))
    osc = create(oscinCHOP, 'neon', (-620, -420))
    osc.par.port.expr = 'parent().par.Gazeport.eval()'
    text('neon_status', 'Neon: waiting for gaze stream', (-620, -590))
    live = script('live_frame', 'camera_cook', (-340, 140), (1280, 720))
    live.inputConnectors[0].connect(camera)
    state = script('scan_state', 'state_cook', (-340, -35), (controls['STATE_WIDTH'], 1), format='rgba32float')
    atlas = create(moviefileinTOP, 'coronal_mri', (-340, -215), alwaysloadinitial=True,
                   playmode='specify', index=0)
    atlas.par.file.expr = "project.folder + '/assets/coronal.png'"
    matte = script('person_matte', 'matte_cook', (-340, -405), controls['MATTE_SIZE'])
    traces = script('oscilloscope', 'scope_cook', (-340, -580), (1280, 720))
    archive = script('mri_archive', 'archive_cook', (20, -215), (1280, 720))

    material = create(phongMAT, 'bone', (-320, -845), diffr=.79, diffg=.76, diffb=.69,
                      specr=.26, specg=.29, specb=.28, shininess=31.)
    eye_x, eye_y, eye_z = controls['SKULL_EYES']
    skull = create(geometryCOMP, 'skull_mesh', (-145, -685), material=material, rord='yxz',
                   px=eye_x, py=eye_y, pz=eye_z, tx=-eye_x, ty=-eye_y, tz=-eye_z)
    for child in list(skull.children):
        child.destroy()
    surface = skull.create(fileSOP, 'bone_surface')
    surface.par.file.expr = "project.folder + '/../020-visual-pathways/assets/meshes/skull.obj'"
    surface.display = surface.render = True
    skull.render = False
    lens = create(cameraCOMP, 'skull_camera', (-145, -845), tz=1. / .095, near=1., far=30.,
                  projection='perspective', viewanglemethod='horzfov')
    key = create(lightCOMP, 'skull_key', (55, -685), tx=-2., ty=4., tz=4.)
    fill = create(lightCOMP, 'skull_fill', (55, -845), tx=3., ty=.6, tz=3., dimmer=.28)
    skull_view = create(renderTOP, 'render_skull', (-125, -450), camera=lens, geometry=skull,
                        lights=f'{key.path} {fill.path}', resolutionw=1280, resolutionh=720, dither=False)

    shader = create(glslmultiTOP, 'window_clip', (0, 140), glslversion='glsl450')
    default = shader.par.pixeldat.eval()
    dimensions = ('ATLAS_COLUMNS', 'TILE', 'SLICE_SIZE', 'SOURCE_PLANE_SIZE')
    constants = ''.join(f'const int {key} = {controls[key]};\n' for key in dimensions)
    levels = controls['CORONAL_LEVELS']
    constants += (f"const int CORONAL_COUNT = {len(levels)};\n"
                  f"const float MRI_MIN_Y = {float(levels[0])};\n"
                  f"const float MRI_SPACING = {float(levels[1] - levels[0])};\n")
    shader.par.pixeldat = text('window_pixel', constants + (source / 'window.frag').read_text(), (0, 20), 'glsl')
    if default is not None:
        default.destroy()
    for index, image in enumerate((live, state, atlas, skull_view, matte, traces, archive)):
        shader.inputConnectors[index].connect(image)
    final = create(nullTOP, 'out_window', (215, 140))
    final.inputConnectors[0].connect(shader)
    output_top = stage.op('out1')
    output_top.par.top = final
    stage.par.top = output_top
    refresh.nodeX, refresh.nodeY = -590, 25
    refresh.text = """def onFrameStart(frame):
    graph = parent()
    graph.op('live_frame').cook(force=True)
    graph.op('scan_state').cook(force=True)
    graph.op('person_matte').cook(force=True)
    graph.op('oscilloscope').cook(force=True)
    graph.op('mri_archive').cook(force=True)
    graph.op('out_window').cook(force=True)
"""
    if probe is not None:
        verify = create(executeDAT, 'verification', (-850, 20), framestart=True)
        verify.text = probe.read_text()
    project.save(str(output))
