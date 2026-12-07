"""Install the licensed Neuro3DModels video as the terminal screen-space filter."""
def install_video(root,folder):
    path=folder/'assets/action-potentials.mp4'
    if not path.is_file():
        raise FileNotFoundError(path)
    movie=root.op('action_potentials')
    if movie is None:
        movie=root.create(moviefileinTOP,'action_potentials')
    movie.nodeX,movie.nodeY=45,470
    movie.par.file.expr="project.folder + '/assets/action-potentials.mp4'"
    movie.par.playmode='specify'
    movie.par.index.expr='(absTime.seconds * 60.) % 180.'
    movie.par.alwaysloadinitial=True
    compose=root.op('compose')
    compose.inputConnectors[5].connect(movie)
    pixel=compose.par.pixeldat.eval()
    start=pixel.text.index('    // Reconstructed cellular material spans')
    end=pixel.text.index('    scene=scene*(1.-hud.a)+hud.rgb;',start)
    pixel.text=pixel.text[:start]+"""    // Neuro3DModels Action Potentials; portrait source fitted to fill the screen.
    vec2 videoUV=vUV.st;
    vec2 videoSize=vec2(textureSize(sTD2DInputs[5],0));
    float aspect=videoSize.x/max(videoSize.y,1.);
    float outputAspect=1280./720.;
    if(aspect<outputAspect) videoUV.y=(videoUV.y-.5)*aspect/outputAspect+.5;
    else videoUV.x=(videoUV.x-.5)*outputAspect/aspect+.5;
    vec3 video=texture(sTD2DInputs[5],videoUV).rgb;
    vec3 film=base.rgb*.28+video*.92;
    scene=mix(scene,film,window.b);
"""+pixel.text[end:]
    return movie
