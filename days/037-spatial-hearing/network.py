def install_mirror(r,names):
    page=r.appendCustomPage('Mirror')
    flip=page.appendToggle('Mirrorhead',label='Mirror Skull + Brain')[0]
    flip.default=flip.val=True
    solo=r.create(renderTOP,'render_detached')
    solo.nodeX=300;solo.nodeY=800
    solo.par.camera='orbit'
    solo.par.lights='key_light rim_light'
    solo.par.geometry.expr="""' '.join(k for k in ('ear_L_solo','ear_R_solo') if (parent().par.Left if k.startswith('ear_L') else parent().par.Right).eval()) or 'ear_disabled_none'"""
    solo.par.outputresolution='custom'
    solo.par.resolutionw.expr='parent().par.Width.eval()'
    solo.par.resolutionh.expr='round(parent().par.Width.eval()*9/16)'
    glue=r.create(glslTOP,'mirror_anatomy')
    glue.nodeX=530;glue.nodeY=800
    shader=r.create(textDAT,'mirror_anatomy_shader')
    shader.nodeX=530;shader.nodeY=640
    shader.text="""out vec4 fragColor;
uniform vec4 options;
void main(){
    vec2 uv=vUV.st;
    vec2 headUV=vec2(options.x>0.5 ? 1.-uv.x : uv.x,uv.y);
    vec4 head=texture(sTD2DInputs[0],headUV);
    vec3 ears=texture(sTD2DInputs[1],uv).rgb;
    vec3 light=1.-exp(-max(ears,vec3(0.))*options.y);
    fragColor=TDOutputSwizzle(vec4(head.rgb+light*(1.-head.rgb),head.a));
}"""
    glue.par.pixeldat=shader.name
    glue.par.vec0name='options'
    glue.par.vec0valuex.expr='parent().par.Mirrorhead.eval()'
    glue.par.vec0valuey.expr='parent().par.Intensity.eval()*parent().par.Exposure.eval() if parent().par.Hearing.eval() else 0.'
    glue.inputConnectors[0].connect(r.op('with_clear_eyes'))
    glue.inputConnectors[1].connect(solo)
    r.op('gesture_composite').inputConnectors[0].connect(glue)
    for n in (solo,glue,r.op('gesture_composite')):
        n.cook(force=True)
        assert not n.errors(),n.errors()

def pinna(r,source,names):
    import json
    page=r.appendCustomPage('AirPods')
    archive=r.op('slice_overlay_callbacks')
    archive.text=archive.text.replace("        cv2.putText(img,f'SLICE ARCHIVE", "        if entries:cv2.putText(img,f'SLICE ARCHIVE")
    mirror=page.appendToggle('Mirrorcam',label='Mirror Camera')[0]
    mirror.val=mirror.default=True
    direction=page.appendToggle('Flipimu',label='Reverse Yaw + Roll')[0]
    direction.default=direction.val=False
    smooth=page.appendFloat('Imusmooth',label='IMU Smoothing (ms)')[0]
    smooth.default=smooth.val=0
    smooth.min=smooth.normMin=0;smooth.max=smooth.normMax=100
    smooth.clampMin=smooth.clampMax=True
    mix=r.op('gesture_mix')
    assert 'vec2(1.-uv.x,uv.y)' in mix.text
    mix.text='uniform vec4 cameraFlip;\n'+mix.text.replace('vec2(1.-uv.x,uv.y)','vec2(mix(uv.x,1.-uv.x,cameraFlip.x),uv.y)')
    camera=r.op('gesture_composite')
    camera.par.vec0name='cameraFlip'
    camera.par.vec0valuex.expr='parent().par.Mirrorcam.eval()'
    marks=r.op('hand_overlay_callbacks')
    marks.text=marks.text.replace('int(x*w),int((1-y)*h)','int((x if parent.par.Mirrorcam.eval() else 1-x)*w),int((1-y)*h)')
    fallback=page.appendToggle('Wristfallback',label='Wrist Roll When IMU Missing')[0]
    fallback.val=fallback.default=True
    mode=page.appendMenu('Earpreview',label='Ear Display')[0]
    mode.menuNames=['auto','off','left','right','both']
    mode.menuLabels=['Auto / Core Audio','Preview off','Preview left','Preview right','Preview both']
    mode.val=mode.default='auto'
    motion=r.create(textDAT,'ear_motion')
    motion.nodeX=2850;motion.nodeY=1850
    motion.text=(source/'ear_motion.py').read_text()
    motion.module.tick(r)
    anchors=json.loads((source/'pinna/anchors.json').read_text())
    for i,side in enumerate('LR'):
        state=f"parent().fetch('pinna{i}',(0.,0.,0.,0.,0.))"
        for j,tail in enumerate(['','_link']):
            g=r.create(geometryCOMP,'ear_'+side+'_pinna'+tail)
            for c in list(g.children):c.destroy()
            g.nodeX=2200+420*(i*2+j);g.nodeY=2090
            g.par.parentxformsrc='specify';g.par.parentobject=r.op('anatomy_transform').path
            f=g.create(fileinSOP,'surface')
            f.par.file.expr=f"project.folder+'/pinna/{side}{tail}.obj'"
            f.display=f.render=True
            f.cook(force=True)
            assert f.numPoints>0
            for k,axis in enumerate('xyz'):
                getattr(g.par,'p'+axis).val=anchors[side][k]
                if not j:getattr(g.par,'r'+axis).expr=f'{state}[{k+1}]'
            g.par.scale.expr=f'max(.0001,{state}[0])'
            mat=r.create(phongMAT,'mat_'+g.name)
            mat.nodeX=g.nodeX-170;mat.nodeY=g.nodeY
            for axis,value in zip('rgb',(.98,.47,.115) if not i else (.12,.65,1.)):
                getattr(mat.par,'diff'+axis).val=.7*value
                getattr(mat.par,'emit'+axis).expr=f"{value}*(.11+.15*{state}[0]+2*op('stereo_stimulus').fetch('levels',(0.,)*14)[{i}])"
            g.par.material=mat.path
            names.append(g.name)

        solo=r.create(geometryCOMP,'ear_'+side+'_solo')
        for c in list(solo.children):c.destroy()
        solo.nodeX=2280+440*i;solo.nodeY=2380
        f=solo.create(fileinSOP,'auricle')
        f.par.file.expr=f"project.folder+'/pinna/{side}_solo.obj'"
        f.display=f.render=True
        f.cook(force=True)
        assert f.numPoints>0
        solo.par.material=r.op('mat_ear_'+side+'_pinna').path
        solo.par.scale.expr=f"max(.0001,1.58*{state}[4]/parent().par.Zoom.eval())"
        loc=f"parent().fetch('earpos{i}',({.19 if not i else .81},.47))"
        solo.par.tx.expr=f"({loc}[0]-.5)*4.5/parent().par.Zoom.eval()"
        solo.par.ty.expr=f"(.5-{loc}[1])*4.5*9/16/parent().par.Zoom.eval()"
        solo.par.rx.expr=f'{state}[1]'
        solo.par.ry.expr=f'parent().par.Azimuth.eval()+{(-70 if not i else 70)}+{state}[2]'
        solo.par.rz.expr=f'{state}[3]'
        names.append(solo.name)

def hand_install(r,source):
    r.par.Emotionmode='off'
    r.par.Emotionmode.enable=False
    active=r.op('render_activity').par.geometry
    active.val=' '.join(x.path for x in active.eval() if 'emotion_region_' not in x.name)
    dashboard=r.op('hand_overlay_callbacks')
    dashboard.text=dashboard.text.replace('        draw_emotion(img,parent)','        pass')
    page=r.appendCustomPage('Hand Audio')
    par=page.appendToggle('Handaudio',label='Hands Gate Audio')[0]
    par.default=par.val=True;par.enable=False
    page.appendToggle('Swaphands',label='Swap Left / Right')
    cb=r.op('hand_callbacks')
    code=cb.text.replace("hand-pose","hand-face")
    code=code.replace('    amount = explode.update',"""    face=hands.get('face')
    hands={k:v for k,v in hands.items() if k in ('left','right')}
    conf=scriptOp.parent().par
    scriptOp.parent().store('grips',(grips(hands,conf.Swaphands.eval()),now))
    scriptOp.parent().store('sources',(source_points(hands,face,conf.Swaphands.eval()),now))
    pair=measure(hands,face,conf.Swaphands.eval())
    scriptOp.parent().store('fingertips',(fingertips(hands,conf.Swaphands.eval()),now))
    scriptOp.parent().store('palm_points',(palm_points(hands,conf.Swaphands.eval()),now))
    scriptOp.parent().store('wrist_roll',(hand_roll(hands,conf.Swaphands.eval()),now))
    scriptOp.parent().store('hand_pair',(pair,now))
    if conf.Swaphands.eval():
        hands={('right' if k=='left' else 'left'):v for k,v in hands.items()}
    if len(hands)!=2:hands={}
    amount = explode.update""")
    code=code[:code.index('placement = [PlacementControl')] + """values = [INITIAL_POSE[0],0.]
previous_sample = None
""" + code[code.index('def onCook(scriptOp):',code.index('placement = [PlacementControl')):]
    code=code[:code.index('    if explode.controls_paused:')]+code[code.index("    scriptOp.store('lines',lines)"):]
    assert 'control.update' not in code and 'explode.update' in code
    assert 'hand_pair' in code and 'hand-face' in code
    cb.text=code+'\n'+(source/'proximity.py').read_text()
    r.op('hand_input').cook(force=True)
    assert not r.op('hand_input').errors(),r.op('hand_input').errors()
    for axis in 'xyz':
        getattr(r.op('anatomy_transform').par,'r'+axis).val=0.
    r.op('anatomy_transform').par.scale.val=float(cb.module.INITIAL_POSE[0])
    assert cb.module.values[1]==0.

def setup(r,source):
    page=r.appendCustomPage('Stereo Stimulus')
    page.appendToggle('Playtones',label='Play Audio')
    page.appendToggle('Music',label='Music / Off = Tone')
    track=page.appendToggle('Headtrack',label='AirPods Head Tracking')[0]
    track.val=track.default=True
    mode=page.appendMenu('Soundmode',label='Channel Mode')[0]
    mode.menuNames=['both']
    mode.menuLabels=['Hand Stereo']
    mode.default=mode.val='both'
    for name,label,val,lo,hi in [('Sourcedepth','Depth (face widths)',.5,.18,2.),('Volume','Level',.25,0,1),('Pitchhz','Tone (Hz)',440,150,1500),('Interval','Onset Interval (s)',1.6,1.,4.),('Visualdelay','Visual Delay (ms)',0,0,600)]:
        p=page.appendFloat(name,label=label)[0];p.default=p.val=val
        p.min=p.normMin=lo;p.max=p.normMax=hi;p.clampMin=p.clampMax=True
    def node(kind,name,x,y):
        n=r.create(kind,name);n.nodeX=x;n.nodeY=y;return n
    clk=node(audiooscillatorCHOP,'sample_clock',2000,580)
    clk.par.amp=0;clk.par.timeslice=True
    cb=node(textDAT,'stereo_source',2230,390)
    cb.text=(source/'stimulus.py').read_text()+'\n'+(source/'binaural.py').read_text()
    audio=node(scriptCHOP,'stereo_stimulus',2230,580)
    old=audio.par.callbacks.eval();audio.par.callbacks=cb
    if old is not None:old.destroy()
    audio.par.timeslice=True;audio.inputConnectors[0].connect(clk)
    out=node(audiodeviceoutCHOP,'headphones',2470,580)
    out.par.active=False
    out.inputConnectors[0].connect(audio)
    audio.cook(force=True)
    if audio.errors():raise RuntimeError(audio.errors())
    from time import monotonic
    r.store('connected',(True,True))
    r.store('hand_pair',(((1.,0.),(0.,0.)),monotonic()))
    r.par.Playtones=True
    audio.cook(force=True)
    assert not audio.errors(),audio.errors()
    assert audio.numChans==2,(audio.numChans,audio.numSamples)
    assert audio.fetch('levels')[0]>0 and audio.fetch('levels')[1]==0,audio.fetch('levels')
    r.par.Playtones=False
    audio.cook(force=True)
    out.par.active.expr='parent().par.Playtones.eval()'

def install(r,original,source,output,probe):
    page=r.appendCustomPage('Hearing')
    for name,value in [('Hearing',True),('Left',True),('Right',True),('Routes',True),('Vestibular',True),('Pulse',True)]:
        p=page.appendToggle(name)[0];p.default=p.val=value
    for name,value,low,high in [('Intensity',1.,0,3),('Context',.22,0,1),('Zoom',1.,.6,4)]:
        p=page.appendFloat(name)[0];p.default=p.val=value;p.normMin=low;p.normMax=high;p.min=low;p.max=high;p.clampMin=p.clampMax=True
    r.op('orbit').par.orthowidth.expr='4.5/parent().par.Zoom.eval()'
    hand_install(r,source)
    setup(r,source)
    names=[]
    for i,path in enumerate(sorted((source/'ear').glob('*.obj'))):
        key=path.stem
        side='Left' if key.startswith('L') else 'Right'
        route='schematic' in key
        vest='Vestibular' in key or 'Vestibule' in key
        g=r.create(geometryCOMP,'ear_'+key)
        for c in list(g.children):c.destroy()
        g.nodeX=2200+i//6*420;g.nodeY=1800-i%6*170
        g.par.parentxformsrc='specify';g.par.parentobject=r.op('anatomy_transform').path
        mesh=g.create(fileinSOP,'surface')
        mesh.par.file.expr="project.folder+'/ear/"+path.name+"'"
        mesh.display=mesh.render=True
        mesh.cook(force=True)
        assert mesh.numPoints>0,key
        mat=r.create(phongMAT,'sound_'+key)
        mat.nodeX=g.nodeX-170;mat.nodeY=g.nodeY
        g.par.material=mat.path
        names.append(g.name)
        color=(.04,.58,.62) if vest else ((1,.33,.045) if side=='Left' else (.035,.62,1))
        if 'Cochlea.' in path.name:color=(1,.74,.31)
        delay=next((d for word,d in [('Cochlea.',0),('nerve',1),('nucleus',2),('schematic',3),('colliculus',4),('geniculate',5),('temporal',6)] if word in path.name),0)
        for a,v in zip('rgb',color):
            getattr(mat.par,'diff'+a).val=.35*v
            idx=delay*2+int(side=='Right')
            levels="op('stereo_stimulus').fetch('levels',(0.,)*14)"
            drive=f"{levels}[{idx}]"

            if vest:drive="0."
            getattr(mat.par,'emit'+a).expr=f"{v}*(.028+(4.3*({drive}) if parent().par.Playtones.eval() and parent().fetch('connected',(False,False))[{idx%2}] and absTime.frame>=0 else 0.))"
    assert len(names)==24
    r.op('headphones').par.active=False
    from time import monotonic
    r.store('connected',(True,True))
    r.store('hand_pair',(((1.,0.),(0.,0.)),monotonic()))
    r.par.Playtones=True
    r.op('stereo_stimulus').cook(force=True)
    l=r.op('sound_L_Cochlea').par.emitr.eval()
    right=r.op('sound_R_Cochlea').par.emitr.eval()
    assert l>right,(l,right,r.op('stereo_stimulus').fetch('levels'))
    r.par.Playtones=False
    r.op('headphones').par.active.expr='parent().par.Playtones.eval()'
    r.op('stereo_stimulus').cook(force=True)
    pinna(r,source,names)
    names=[x for x in names if not x.endswith("_solo")]
    layer=r.create(renderTOP,'render_hearing')
    layer.nodeX=710;layer.nodeY=480
    layer.par.camera='orbit';layer.par.lights='key_light rim_light'
    layer.par.outputresolution='custom'
    layer.par.resolutionw.expr='parent().par.Width.eval()'
    layer.par.resolutionh.expr='round(parent().par.Width.eval()*9/16)'
    layer.par.geometry.expr=f"""' '.join(k for k in {names!r} if (parent().par.Left if k.startswith('ear_L') else parent().par.Right).eval() and (parent().par.Routes.eval() or 'schematic' not in k) and (parent().par.Vestibular.eval() or ('Vestibular' not in k and 'Vestibule' not in k))) or 'ear_disabled_none'"""
    scan=r.op('scan')
    r.par.Azimuth=0
    r.par.Elevation=0
    r.par.Azimuth.enable=False
    r.par.Elevation.enable=False
    mix=r.create(glslTOP,'mix_hearing')
    mix.nodeX=960;mix.nodeY=480
    code=r.create(textDAT,'hearing_shader')
    code.nodeX=960;code.nodeY=640
    code.text='''out vec4 fragColor;
uniform vec4 sound;
void main(){
 vec2 uv=vUV.st;
 vec3 base=texture(sTD2DInputs[0],uv).rgb;
 vec3 ear=texture(sTD2DInputs[1],uv).rgb;
 fragColor=TDOutputSwizzle(vec4(base*sound.x+ear*sound.y,1.));
}'''
    mix.par.pixeldat=code.name
    mix.par.vec0name='sound'
    mix.par.vec0valuex.expr='parent().par.Context.eval() if parent().par.Hearing.eval() else 1.'
    mix.par.vec0valuey.expr='parent().par.Intensity.eval() if parent().par.Hearing.eval() else 0.'
    mix.inputConnectors[0].connect(r.op('render_activity'))
    mix.inputConnectors[1].connect(layer)
    scan.inputConnectors[2].connect(mix)
    install_mirror(r,names)
    page=r.appendCustomPage('Gaze Audio')
    show=page.appendToggle('Gazering',label='Gaze Ring')[0]
    show.val=show.default=False
    page.appendToggle('Loggaze',label='Record Gaze + Sound CSV')
    link=r.create(textDAT,'gaze_audio')
    link.nodeX=2570;link.nodeY=360
    link.text=(source/'gaze_link.py').read_text()
    features=r.op('features_source')
    marker='    slice_packet = (packet,t)'
    assert marker in features.text
    features.text=features.text.replace(marker,marker+"\n    root.op('gaze_audio').module.update(root,packet,root.par.Mock.eval() and mode not in ('Pro','Anti'))")
    body=features.text
    assert 'state = dict(emission=emission,' in body and '    serial += 1' in body
    body=body.replace('state = dict(emission=emission,','state = dict(emission=emission, hearing=hearing_snapshot(root),')
    body=body.replace('    serial += 1',"    draw_hearing(tile,state.get('hearing'))\n    serial += 1")
    features.text=body+'\n'+(source/'hearing_slice.py').read_text()
    r.par.Slicemode=True
    pg=r.appendCustomPage('Oscilloscope')
    q=pg.appendToggle('Scopes',label='Show L + R')[0];q.val=q.default=True
    for nm,label,val,lo,hi in [('Scopegain','Display Gain',4.5,1.,100.),('Windowms','Time Window (ms)',20.,5.,40.),('Scopey','Vertical Position',.014,0.,1.)]:
        q=pg.appendFloat(nm,label=label)[0];q.default=q.val=val
        q.min=q.normMin=lo;q.max=q.normMax=hi;q.clampMin=q.clampMax=True
    wave=pg.appendToggle('Soundwaves',label='Fingertip Sound Waves')[0]
    wave.default=wave.val=True
    speed=pg.appendFloat('Wavespeed',label='Wave Speed')[0]
    speed.default=speed.val=1.;speed.normMin=.25;speed.normMax=2.
    waves=r.create(textDAT,'sound_waves')
    waves.nodeX=2820;waves.nodeY=510
    waves.text=(source/'sound_waves.py').read_text()
    scope=r.create(textDAT,'dual_scope')
    scope.nodeX=2820;scope.nodeY=350
    scope.text=(source/'scopes.py').read_text()
    cb=r.op('slice_overlay').par.callbacks.eval()
    cb.text=cb.text.replace('    scriptOp.copyNumpyArray',"    root.op('sound_waves').module.draw(img,root)\n    root.op('dual_scope').module.draw(img,root)\n    scriptOp.copyNumpyArray")
    ui=r.create(textDAT,'transport')
    ui.nodeX=2800;ui.nodeY=100
    ui.text=(source/'transport.py').read_text()
    cb.text=cb.text.replace('    scriptOp.copyNumpyArray',"    root.op('transport').module.draw(img,root)\n    scriptOp.copyNumpyArray")
    r.parent().par.top=r.op('out_scan')
    original=original.replace("    root.op('live_eyes')","    root.op('transport').module.tick(root)\n    root.op('live_eyes')")
    overlay=r.op('with_slice_archive')
    shader=r.op('slice_composite_shader')
    shader.text=shader.text.replace('void main()', 'uniform vec4 gaze;\nvoid main()').replace('    fragColor=TDOutputSwizzle(vec4(mix(base.rgb,layer.rgb,layer.a),base.a));',"""    vec3 rgb=mix(base.rgb,layer.rgb,layer.a);
    if(gaze.w>0.5 && gaze.z>0.5){
        float d=length((vUV.st-gaze.xy)*uTD2DInfos[0].res.zw);
        float ring=1.-smoothstep(1.,2.6,abs(d-14.));
        vec3 col=gaze.z>1.5?vec3(.12,1.,.78):vec3(1.,.46,.12);
        rgb=mix(rgb,col,max(ring,1.-smoothstep(2.,3.,d)));
    }
    fragColor=TDOutputSwizzle(vec4(rgb,base.a));""")
    assert 'float ring' in shader.text
    overlay.par.vec0name='gaze'
    for i,a in enumerate('xyz'):
        getattr(overlay.par,'vec0value'+a).expr=f"parent().fetch('eargaze',(.5,.5,0,0))[{i}]+0*absTime.frame"
    overlay.par.vec0valuew.expr="parent().par.Gazering.eval()"
    r.store('eargaze',(.5,.5,0,0))
    r.par.Mock=True
    r.op('features').cook(force=True)
    assert r.fetch('eargaze')[2]==1,r.op('features').errors()
    overlay.cook(force=True)
    assert not overlay.errors(),overlay.errors()
    r.par.Mock=False
    r.store('eargaze',(.5,.5,0,0))
    r.op('eye_refresh').text=original.replace('    root=parent()',"    root=parent()\n    root.op('ear_motion').module.tick(root)\n    root.op('stereo_stimulus').cook()")
    for n in (layer,mix,scan):
        n.cook(force=True)
        if n.errors():raise RuntimeError(n.errors())
    r.par.Soundmode='both'
    ui.module.tick(r)
    r.op('headphones').par.active=False
    for k in ['play','play']:
        ui.module.action(r,k)
    assert not r.par.Playtones.eval() and r.par.Soundmode.eval()=='both'
    r.op('headphones').par.active.expr='parent().par.Playtones.eval()'
    if probe:
        import numpy as np
        audio=r.op('stereo_stimulus')
        t=np.arange(4096)/48000.
        music=audio.par.callbacks.eval().module.musicblock(44100*15,4096,44100,'both',.25,1.6)
        assert music.shape==(2,4096) and np.std(music[0]-music[1])>1e-6
        r.par.Earpreview='off'
        r.op('ear_motion').module.growth[:]=[0.,0.]
        r.op('ear_motion').module.tick(r)
        layer.cook(force=True)
        for g in names[-4:]:
            if r.op(g).errors():raise RuntimeError(r.op(g).errors())
        scan.cook(force=True)
        r.op('mirror_anatomy').cook(force=True)
        r.op('mirror_anatomy').save(str(source/'front-detached.png'))
        r.par.Earpreview='both'
        r.op('ear_motion').module.growth[:]=[1.,1.]
        r.op('ear_motion').module.tick(r)
        for value,name in [(False,'original'),(True,'flipped')]:
            r.par.Mirrorhead=value
            r.op('mirror_anatomy').cook(force=True)
            r.op('mirror_anatomy').save(str(source/('front-'+name+'.png')))
        audio.par.callbacks.eval().module.samples[:]=music
        r.op('slice_overlay').cook(force=True)
        assert not r.op('slice_overlay').errors(),r.op('slice_overlay').errors()
        overlay.cook(force=True)
        overlay.save(str(probe))
        audio.cook(force=True)
    r.par.Music.val=r.par.Music.default=True
    r.par.Soundmode.val=r.par.Soundmode.default='both'
    r.par.Playtones=False
    r.store('hand_pair',(((0.,0.),(0.,0.)),0.))
    r.par.Earpreview='auto'
    r.op('ear_motion').module.growth[:]=[0.,0.]
    r.op('ear_motion').module.tick(r)
    movie=r.op('record_scan')
    movie.par.audiochop=r.op('stereo_stimulus').path
    movie.par.audiocodec='pcm16'
    r.par.Mock=True
    r.op('features').cook(force=True)
    r.par.Mock=False
    r.par.Eyeurl=''
    for x in [r]+list(r.children):
        for key in list(x.storage):
            if key in ('fingertips','sources','direction','headpose','connected','posmode0','posmode1','grips','earpos0','earpos1','palm_points','lines','speed','pose','wrist_roll','eargaze','hand_pair','source_gaze_ns','palm_gain','pinna0','pinna1','imu','wear','imusource','detached0','detached1','samples','blockstats','levels'):
                x.unstore(key)
    project.save(str(output))
