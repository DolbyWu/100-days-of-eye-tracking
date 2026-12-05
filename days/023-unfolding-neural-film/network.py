"""Build the TouchDesigner network using native operator parameters."""


def install(graph,source,output,probe=None):
    import runpy
    import numpy as np
    geometry = runpy.run_path(str(source/'geometry.py'))
    particles_per_side = geometry['PARTICLE_GRID']
    slices = geometry['SLICES']
    seed_width = geometry['SEED_TEXTURE_WIDTH']
    seed_count = len(np.load(source/'assets/particle-seeds.npy',mmap_mode='r'))
    stage=graph.parent()
    graph.name='neural_film'
    camera=graph.op('camera')
    refresh=graph.op('refresh')
    for node in list(graph.children):
        if node not in (camera,refresh):
            node.destroy()
    graph.destroyCustomPars()
    graph.nodeX,graph.nodeY=0,0

    def create(kind,name,x,y,**parameters):
        node=graph.create(kind,name)
        node.nodeX,node.nodeY=x,y
        for key,value in parameters.items():
            getattr(node.par,key).val=value
        return node

    def text(name,body,x,y,language='python'):
        node=create(textDAT,name,x,y,language=language)
        node.text=body
        return node

    def script(name,cb,x,y,**kwargs):
        placeholder=graph.op(name+'_callbacks')
        node=create(scriptTOP,name,x,y,**kwargs)
        created=node.par.callbacks.eval()
        callback=text(name+'_cook',
                      "def onCook(scriptOp):\n    parent().op('film_source').module."+cb+"(scriptOp)\n",
                      x,y-120)
        node.par.callbacks=callback
        if created is not None and created!=placeholder:
            created.destroy()
        return node

    page=graph.appendCustomPage('Neural Film')
    for name,label,names,labels,default in (
        ('Handsource','Hands',('live','demo'),('Live webcam','Animated demo'),'live'),
        ('Gazesource','Gaze',('surface','neon','auto','mouse'),
         ('Neon AprilTags','Calibrated Neon','Auto','Mouse'),'surface'),
    ):
        par=page.appendMenu(name,label=label)[0]
        par.menuNames,par.menuLabels=names,labels
        par.default=default
        par.val=default
    for name,label,value,low,high in (
        ('Opacity','Film Intensity',1.38,.1,2.4),
        ('Scanlines','Scanlines and Drift',.63,0.,1.),
        ('Handsmoothing','Hand Smoothing',.105,.025,.25),
        ('Gazeradius','Gaze Radius px',24.,8.,60.),
        ('Extraction','Film Flight Seconds',.60,.35,1.8),
    ):
        par=page.appendFloat(name,label=label)[0]
        par.default=par.val=value
        par.normMin,par.normMax=low,high
        par.min,par.max=low,high
        par.clampMin=par.clampMax=True
    port=page.appendInt('Port',label='Neon OSC Port')[0]
    port.default=port.val=9000
    surface_port=page.appendInt('Surfaceport',label='AprilTag OSC Port')[0]
    surface_port.default=surface_port.val=9023
    page.appendToggle('Debug',label='Gaze Debug')
    video=graph.appendCustomPage('Neon Video')
    show_eyes=video.appendToggle('Showeyes',label='Show Eye Video')[0]
    show_eyes.default=show_eyes.val=True
    video.appendStr('Eyeurl',label='Neon Eye RTSP')
    graph.par.opviewer='out_film'

    camera.nodeX,camera.nodeY=-640,280
    if camera.par.device.menuNames:
        camera.par.device=camera.par.device.menuNames[0]
    camera.par.active.expr="parent().par.Handsource.eval() == 'live'"
    camera.par.outputresolution='custom'
    camera.par.resolutionw,camera.par.resolutionh=1280,720
    osc=create(oscinCHOP,'neon',-650,-230)
    osc.par.port.expr="parent().par.Surfaceport.eval() if parent().par.Gazesource.eval() == 'surface' else parent().par.Port.eval()"
    text('neon_status','Neon: waiting for gaze stream',-450,-230)

    previous=source.parent/'022-mri-folio'
    shared=(previous/'folio/camera.py',previous/'reality/feeds.py')
    local=(source/name for name in ('geometry.py','cube.py','gaze.py','eye_inset.py','marks.py','runtime.py'))
    code='\n'.join(path.read_text() for path in (*shared,*local))
    text('film_source',code,-640,-485)
    live=script('live_frame','camera_cook',-420,280,resolutionw=1280,resolutionh=720)
    live.inputConnectors[0].connect(camera)
    state=script('cage_data','data_cook',-190,90,format='rgba32float',resolutionw=slices,resolutionh=3)
    seeds=script('particle_seeds','seeds_cook',-190,-230,format='rgba32float',
                 resolutionw=seed_width,resolutionh=(seed_count+seed_width-1)//seed_width)
    marks=script('film_marks','overlay_cook',365,100,resolutionw=1280,resolutionh=720)

    keyboard=create(keyboardinDAT,'keys',-650,-350)
    keyboard.par.keys='a c d r space escape'
    key_callbacks=keyboard.par.callbacks.eval()
    key_callbacks.text="""def onKey(dat,key,character,alt,lAlt,rAlt,ctrl,lCtrl,rCtrl,shift,lShift,rShift,state,time):
    if state and not (alt or ctrl):
        root=dat.parent()
        parent().op('film_source').module.instance(root).keys.append(key.lower())

def onShortcut(dat,shortcutName,time):
    pass
"""

    sagittal=create(moviefileinTOP,'sagittal',-405,-215,alwaysloadinitial=True,
                    playmode='specify',index=0)
    sagittal.par.file.expr="project.folder + '/assets/sagittal.png'"

    constants = (f'const int SAMPLE_GRID = {particles_per_side};\n'
                 f'const int SLICE_COUNT = {slices};\n'
                 f'const int SEED_WIDTH = {seed_width};\n'
                 f'const int SEED_COUNT = {seed_count};\n'
                 f'const int ATLAS_GRID = {geometry["ATLAS_GRID"]};\n'
                 f'const float ATLAS_TILE = {geometry["ATLAS_TILE"]}.0;\n')
    vertex=(source/'shaders/slices.vert').read_text()
    fragment=(source/'shaders/slices.frag').read_text()

    def volume(name,material,prefix,x,y,assembled=False):
        mat=create(glslMAT,material,x,y-100)
        defaults=(mat.par.vdat.eval(),mat.par.pdat.eval())
        definition='#define ASSEMBLED_MRI\n' if assembled else ''
        mat.par.vdat=text(prefix+'_vertex',definition+constants+vertex,x,y-215,'glsl')
        mat.par.pdat=text(prefix+'_fragment',fragment,x,y-305,'glsl')
        for default in defaults:
            if default is not None:
                default.destroy()
        mat.par.sampler=3
        for i,(name_,texture) in enumerate(zip(('uCage','uSagittal','uSeeds'),(state,sagittal,seeds))):
            getattr(mat.par,f'sampler{i}name').val=name_
            getattr(mat.par,f'sampler{i}top').val=texture
            getattr(mat.par,f'sampler{i}filter').val='linear' if i==1 else 'nearest'
        mat.par.blending=True
        mat.par.destblend='omsa'
        mat.par.depthtest=mat.par.depthwriting=False
        mat.par.premultrgbbyalpha=False
        mat.par.postmultalpha=False
        geo=create(geometryCOMP,name,x,y,material=mat,instancing=True,
                   instancecountmode='manual',numinstances=seed_count)
        for child in list(geo.children):
            child.destroy()
        sprite=geo.create(fileSOP,'particle')
        sprite.par.file.expr="project.folder + '/assets/grain.obj'"
        sprite.render=sprite.display=True
        return geo

    geo=volume('mri_cloud','film_material','slice',260,-140)
    cube=volume('cube_cloud','cube_material','cube',460,-140,assembled=True)
    cube.render=False

    cam=create(cameraCOMP,'film_camera',620,-245,tz=4.)
    render=create(renderTOP,'layered_mri',160,90,camera=cam,geometry=f'{geo.path} {cube.path}',
                  resolutionw=1280,resolutionh=720,format='rgba16float',antialias='aa1',dither=False)
    end=create(glslTOP,'composite',600,280)
    shader=text('composite_shader',(source/'shaders/composite.frag').read_text(),596,130,'glsl')
    default=end.par.pixeldat.eval()
    end.par.pixeldat=shader
    if default is not None:
        default.destroy()
    for i,node in enumerate((live,render,marks)):
        end.inputConnectors[i].connect(node)
    final=create(nullTOP,'out_film',820,280)
    final.inputConnectors[0].connect(end)

    pas=stage.op('out1')
    if pas is not None:
        pas.destroy()
    pas=stage.create(selectTOP,'out1')
    pas.par.top=final
    stage.par.top=pas
    stage.par.w,stage.par.h=1280,720
    refresh.nodeX,refresh.nodeY=-640,25
    refresh.text="""def onFrameStart(frame):
    graph=parent()
    if graph.op('out_film') is None:
        return
    graph.op('live_frame').cook(force=True)
    graph.op('cage_data').cook(force=True)
    graph.op('film_marks').cook(force=True)
    graph.op('out_film').cook(force=True)
"""
    if probe is not None:
        qa=create(executeDAT,'verification',-850,20,framestart=True)
        qa.text=probe.read_text()
    project.save(str(output))
