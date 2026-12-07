"""Install head-mounted anatomical geometry and the palm dial."""
def install(graph, source, output, probe=None):
    stage = graph.parent()
    camera = graph.op('camera')
    refresh = graph.op('refresh')
    names = [child.name for child in graph.children if child.name not in ('camera','refresh')]
    for name in names:
        child = graph.op(name)
        if child is not None:
            child.destroy()
    graph.destroyCustomPars()
    graph.name='neural_dial'
    graph.par.opviewer='out_dial'
    control=graph.appendCustomPage('Anatomy')
    scale=control.appendFloat('Headscale',label='Head Scale')[0]
    scale.val=scale.default=1.10
    scale.normMin=.6
    scale.normMax=1.7

    def create(kind,name,xy,**params):
        node=graph.create(kind,name)
        node.nodeX,node.nodeY=xy
        for key,value in params.items():
            getattr(node.par,key).val=value
        return node

    def text(name,body,xy,language='python'):
        node=create(textDAT,name,xy,language=language)
        node.text=body
        return node

    def script(name,function,xy):
        node=create(scriptTOP,name,xy,outputresolution='custom',resolutionw=1280,resolutionh=720)
        default=node.par.callbacks.eval()
        node.par.callbacks=text(name+'_cook',
            f"def onCook(scriptOp):\n    parent().op('dial_source').module.{function}(scriptOp)\n",
            (xy[0],xy[1]-110))
        if default is not None:
            default.destroy()
        return node

    camera.nodeX,camera.nodeY=-640,160
    camera.par.active.mode=ParMode.CONSTANT
    camera.par.active=True
    files=(source.parent/'022-mri-folio/folio/camera.py',source/'runtime.py')
    text('dial_source','\n'.join(path.read_text() for path in files),(-640,-180))
    live=script('live_frame','camera_cook',(-420,160))
    live.inputConnectors[0].connect(camera)
    hud=script('palm_hud','hud_cook',(155,-160))
    mask=script('xray_window','lens_cook',(155,-320))
    lens=create(cameraCOMP,'head_camera',(-395,-395),tz=1./.095,near=1.,far=30.,
                projection='perspective',viewanglemethod='horzfov')
    key=create(lightCOMP,'key',(-400,-560),tx=-2.5,ty=4.,tz=5.,dimmer=.93)
    fill=create(lightCOMP,'fill',(-200,-560),tx=3.,ty=.8,tz=4.,dimmer=.55)
    rim=create(lightCOMP,'rim',(0,-560),tx=0.,ty=2.,tz=-3.,dimmer=.75)
    colors={
        'skull':(.82,.80,.72),'brain_L':(.74,.58,.51),'brain_R':(.89,.68,.59),
        'cerebellum':(.77,.64,.55),'brainstem':(.95,.75,.49),
        'thalamus':(.94,.57,.27),'striatum':(.49,.78,.71),'hippocampus':(.81,.44,.60),
        'amygdala':(.83,.29,.34),'ventricles':(.39,.74,.96),
        'fibers_lr':(.92,.26,.28),'fibers_ap':(.27,.90,.48),'fibers_si':(.32,.53,.99),
        'pyramidal':(.97,.78,.57),'neuron':(.75,.90,.95),
    }
    meshes=[]
    for index,(name,rgb) in enumerate(colors.items()):
        mat=create(phongMAT,name+'_material',(-680+170*(index%5),-850-240*(index//5)),
                   diffr=rgb[0],diffg=rgb[1],diffb=rgb[2],
                   specr=.25,specg=.27,specb=.28,shininess=35.,alphafront=1.,blending=True)
        if name in ('brain_L','brain_R') and hasattr(mat.par,'depthwriting'):
            mat.par.depthwriting=False
        mesh=create(geometryCOMP,name,(-680+170*(index%5),-735-240*(index//5)),
                    material=mat,rord='yxz',py=-.096,pz=.642,ty=.096,tz=-.642)
        for child in list(mesh.children):
            child.destroy()
        surface=mesh.create(fileSOP,'surface')
        surface.par.file.expr=f"project.folder + '/assets/{name}.obj'"
        surface.render=surface.display=True
        mesh.render=False
        meshes.append(mesh)
    render=create(renderTOP,'head_render',(-110,160),camera=lens,
                  geometry=' '.join(mesh.path for mesh in meshes),
                  lights=f'{key.path} {fill.path} {rim.path}',resolutionw=1280,resolutionh=720,dither=False)
    full_camera=create(cameraCOMP,'cell_camera',(40,-395),tz=1./.095,near=1.,far=30.,
                       projection='perspective',viewanglemethod='horzfov',fov=16.)
    cell_render=create(renderTOP,'cell_render',(45,310),camera=full_camera,
                       geometry=graph.op('neuron').path,lights=f'{key.path} {fill.path} {rim.path}',
                       resolutionw=1280,resolutionh=720,dither=False)
    shader=create(glslmultiTOP,'compose',(210,160),glslversion='glsl450')
    old=shader.par.pixeldat.eval()
    shader.par.pixeldat=text('compose_pixel',"""out vec4 fragColor;
void main() {
    vec4 base=texture(sTD2DInputs[0],vUV.st);
    vec4 anatomy=texture(sTD2DInputs[1],vUV.st);
    vec4 hud=texture(sTD2DInputs[2],vUV.st);
    vec4 window=texture(sTD2DInputs[3],vUV.st);
    vec2 texel=1./vec2(textureSize(sTD2DInputs[1],0));
    vec3 dx=texture(sTD2DInputs[1],vUV.st+vec2(texel.x*1.5,0)).rgb-texture(sTD2DInputs[1],vUV.st-vec2(texel.x*1.5,0)).rgb;
    vec3 dy=texture(sTD2DInputs[1],vUV.st+vec2(0,texel.y*1.5)).rgb-texture(sTD2DInputs[1],vUV.st-vec2(0,texel.y*1.5)).rgb;
    float edge=clamp(length(dx)+length(dy),0.,1.);
    float density=dot(anatomy.rgb,vec3(.299,.587,.114));
    vec3 xray=anatomy.rgb*.33+vec3(.63,.80,1.)*(density*.35+edge*1.8);
    float coverage=window.r*anatomy.a;
    vec3 scene=base.rgb*(1.-coverage*.27)+xray*window.r*.83;
    // Cells retain their fine reconstructed arbors across the whole head.
    // Only skull uses the white X-ray palette; subsequent anatomy retains source display colors.
    vec3 colored=base.rgb*(1.-anatomy.a*.66)+anatomy.rgb;
    scene=mix(scene,colored,window.a);
    scene=mix(scene,base.rgb*(1.-anatomy.a*.45)+anatomy.rgb,window.g);
    // Reconstructed cellular material spans camera and background in screen space.
    vec2 uv=vUV.st;
    vec4 cell=texture(sTD2DInputs[4],uv);
    vec4 left=texture(sTD2DInputs[4],vec2(fract(uv.x+.37),uv.y));
    vec4 right=texture(sTD2DInputs[4],vec2(fract(uv.x-.33),1.-uv.y));
    vec3 arbors=cell.rgb+left.rgb*.48+right.rgb*.35;
    vec3 film=base.rgb*.62+arbors*1.12;
    scene=mix(scene,film,window.b);
    scene=scene*(1.-hud.a)+hud.rgb;
    fragColor=TDOutputSwizzle(vec4(clamp(scene,0.,1.),1.));
}
""",(210,25),'glsl')
    if old is not None:
        old.destroy()
    for index,layer in enumerate((live,render,hud,mask,cell_render)):
        shader.inputConnectors[index].connect(layer)
    video_scope=globals().copy()
    exec((source/'video_filter.py').read_text(),video_scope)
    video_scope['install_video'](graph,source)
    final=create(nullTOP,'out_dial',(435,160))
    final.inputConnectors[0].connect(shader)
    stage.op('out1').par.top=final
    stage.par.top=stage.op('out1')
    refresh.text="""def onFrameStart(frame):
    root=parent()
    root.op('live_frame').cook(force=True)
    root.op('palm_hud').cook(force=True)
    root.op('cell_render').par.geometry=root.op('neuron').path
    root.op('xray_window').cook(force=True)
    root.op('out_dial').cook(force=True)
"""
    scanner_scope=globals().copy()
    exec((source/'scanner_network.py').read_text(),scanner_scope)
    scanner_scope['install_scanner'](graph,source)
    if probe is not None:
        check=create(executeDAT,'verification',(-880,0),framestart=True)
        check.text=probe.read_text()
    project.save(str(output))
