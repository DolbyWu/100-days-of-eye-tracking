"""Add the two-hand glass MRI scanner without changing the single-hand controls."""
import json


def install_scanner(root,folder):
    state=root.op('scanner_state')
    if state is None:
        state=root.create(scriptTOP,'scanner_state')
        state.par.outputresolution='custom'
        state.par.resolutionw=8
        state.par.resolutionh=1
        state.par.format='rgba32float'
        default=state.par.callbacks.eval()
        callback=root.create(textDAT,'scanner_state_cook')
        callback.text="def onCook(node):\n    parent().op('dial_source').module.scanner_state_cook(node)\n"
        state.par.callbacks=callback
        if default is not None: default.destroy()
    state.nodeX,state.nodeY=-450,470
    metadata=json.loads((folder/'assets/scanner-mri.json').read_text())
    packing=metadata['atlas']
    atlases=[]
    samplers=[]
    for index,filename in enumerate(packing['pages']):
        name=f'scanner_atlas_{index}'
        atlas=root.op(name)
        if atlas is None:
            atlas=root.create(moviefileinTOP,name)
        atlas.par.file.expr=f"project.folder + {('/assets/' + filename)!r}"
        atlas.par.playmode='specify'
        atlas.par.alwaysloadinitial=True
        atlas.par.index=0
        atlas.nodeX,atlas.nodeY=-260,620+index*125
        atlases.append(atlas)
        # Literal sampler bindings work on GLSL backends that restrict dynamic sampler indexing.
        samplers.append(f'    if(page=={index}) return texture(sTD2DInputs[{index+2}],uv).r;')
    scan=root.op('scanner_glass')
    if scan is None: scan=root.create(glslmultiTOP,'scanner_glass')
    scan.par.glslversion='glsl450'
    old=scan.par.pixeldat.eval()
    pixel=root.op('scanner_pixel')
    if pixel is None: pixel=root.create(textDAT,'scanner_pixel')
    columns,rows,tile,border=(packing[key] for key in ('columns','rows','tile_size','border'))
    width,height=metadata['texture_plane_shape']
    source_width,source_height=metadata['source_plane_shape']
    definitions=(
        f'const int ATLAS_COLUMNS={columns};\n'
        f'const int SLICES_PER_PAGE={columns*rows};\n'
        f'const float ATLAS_TILE={float(tile)};\n'
        f'const float ATLAS_BORDER={float(border)};\n'
        f'const vec2 ATLAS_SIZE=vec2({float(columns*tile)},{float(rows*tile)});\n'
        f'const vec2 TEXTURE_PLANE=vec2({float(width)},{float(height)});\n'
        f'const vec2 SOURCE_PLANE=vec2({float(source_width)},{float(source_height)});\n'
        f'const float SLICE_SPACING={float(metadata["voxel_spacing_mm"][1])};\n'
    )
    sample_page='float sampleAtlasPage(int page,vec2 uv){\n'+'\n'.join(samplers)+'\n    return 0.;\n}\n'
    pixel.text=definitions+sample_page+(folder/'scanner.frag').read_text()
    pixel.par.language='glsl'
    scan.par.pixeldat=pixel
    if old is not None and old!=pixel: old.destroy()
    scan.nodeX,scan.nodeY=210,470
    for i,node in enumerate((root.op('live_frame'),state,*atlases)):
        scan.inputConnectors[i].connect(node)
    compose=root.op('compose')
    compose.inputConnectors[6].connect(scan)
    shader=compose.par.pixeldat.eval()
    if 'scannerLayer' not in shader.text:
        shader.text=shader.text.replace('    scene=scene*(1.-hud.a)+hud.rgb;',
            '    vec4 scannerLayer=texture(sTD2DInputs[6],vUV.st);\n    scene=mix(scene,scannerLayer.rgb,scannerLayer.a);\n    scene=scene*(1.-hud.a)+hud.rgb;')
    refresh=root.op('refresh')
    if "root.op('scanner_state').cook" not in refresh.text:
        refresh.text=refresh.text.replace("    root.op('out_dial').cook(force=True)",
            "    root.op('scanner_state').cook(force=True)\n    root.op('out_dial').cook(force=True)")
    return scan
