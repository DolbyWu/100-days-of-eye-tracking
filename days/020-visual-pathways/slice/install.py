"""Run in the Day18 copy of the Day17 project via Textport."""
from pathlib import Path
folder=Path(project.folder)
assert folder.name=='018-blink-to-slice'
root=op('/project1/seeing_brain')
feature=root.op('features').par.callbacks.eval()
page=root.appendCustomPage('Slice Mode')
def control(kind,name,label,value,low=None,high=None):
    p=getattr(page,'append'+kind)(name,label=label)[0]
    p.default=p.val=value
    if low is not None:
        p.min=p.normMin=low
        p.max=p.normMax=high
        p.clampMin=p.clampMax=True
    return p
control('Toggle','Slicemode','Slice Mode',True)
control('Float','Slicedepth','Depth',0,0,1)
control('Float','Slicestep','Step',.006,0,1)
control('Float','Blinkwindow','Double Blink Window (s)',.65,.2,1)
control('Int','Slicemax','Max Slices',24,1,24)
p=page.appendMenu('Sliceorientation',label='Orientation')[0]
p.menuNames=['coronal','axial','sagittal']
p.menuLabels=['Coronal','Axial','Sagittal']
p.default=p.val='axial'
for name,label in [('Slicecapture','Manual Capture'),('Sliceclear','Clear Archive'),('Sliceexport','Export Archive JSON')]:
    page.appendPulse(name,label=label)
src=feature.text
src=src.replace('    packet=saccade_task.update(', '''    global slice_packet
    if root.par.Mock.eval() and mode not in ("Pro","Anti"):
        demo_time = packet["gaze_t"]
        packet["blink"] = 2 * int(demo_time / 5) + int(demo_time % 5 >= .32)
    slice_packet = (packet,t)
    slice_before(root,packet,t, 'mock' if root.par.Mock.eval() and mode not in ('Pro','Anti') else 'neon')
    packet=saccade_task.update(''',1)
assert 'slice_before(root,packet,t' in src
materials={}
for mat in root.children:
    if mat.name.startswith('emotion_mat_'):
        key='emotion_'+mat.name.removeprefix('emotion_mat_')
    elif mat.name.startswith('mat_'):
        key=mat.name[4:]
    else:
        continue
    if key not in __import__('json').loads((folder/'assets/slice_cache/manifest.json').read_text())['regions']:
        continue
    values=[]
    for axis in 'rgb':
        p=getattr(mat.par,'emit'+axis,None)
        expr=p.expr if p is not None else ''
        values.append(expr.replace("op('features')","features").replace('parent()','root') if expr else repr(float(p.eval()) if p is not None else 0.))
    materials[key]='lambda root, features: ('+', '.join(values)+')'
src+='\n'+(folder/'slice/capture.py').read_text()+'\n'+(folder/'slice/runtime.py').read_text()
src+='\nslice_materials = {'+', '.join(repr(k)+': '+v for k,v in materials.items())+'}\n'
src+='\n_original_onCook = onCook\ndef onCook(scriptOp):\n    _original_onCook(scriptOp)\n    slice_after(scriptOp)\n'
compile(src,feature.path,'exec')
feature.text=src
control_dat=root.create(parameterexecuteDAT,'slice_controls')
control_dat.par.op=root.path
control_dat.par.pars='Slicecapture Sliceclear Sliceexport'
control_dat.par.onpulse=True
control_dat.text="""from pathlib import Path
import json
def onPulse(par):
    root=parent()
    features=root.op('features')
    mod=features.par.callbacks.eval().module
    if par.name=='Slicecapture':
        root.store('slice_request',root.fetch('slice_request',0)+1)
        features.cook(force=True)
    elif par.name=='Sliceclear':
        mod.archive.clear()
    else:
        path=Path(project.folder)/'exports/slice-archive.json'
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps([x[2] for x in mod.archive],indent=2))
"""
out=root.op('out_scan')
base=out.inputs[0]
dat=root.create(textDAT,'slice_overlay_callbacks')
dat.text=(folder/'slice/overlay.py').read_text()
overlay=root.create(scriptTOP,'slice_overlay')
overlay.par.callbacks=dat.name
overlay.inputConnectors[0].connect(base)
shader=root.create(textDAT,'slice_composite_shader')
shader.text="""out vec4 fragColor;
void main(){
    vec4 base=texture(sTD2DInputs[0],vUV.st);
    vec4 layer=texture(sTD2DInputs[1],vUV.st);
    fragColor=TDOutputSwizzle(vec4(mix(base.rgb,layer.rgb,layer.a),base.a));
}"""
composite=root.create(glslTOP,'with_slice_archive')
composite.par.pixeldat=shader.name
composite.inputConnectors[0].connect(base)
composite.inputConnectors[1].connect(overlay)
out.inputConnectors[0].connect(composite)
root.par.Emotionmode='off'
root.par.Eyeurl=''
root.op('disclosure').par.text.expr="'Neuroscience-informed simulation · Not measured brain activity.' if parent().par.Slicemode else ('Research-informed emotion visualization. Estimated affect, not measured brain activity.' if parent().par.Emotionmode.eval() != 'off' else 'Neuroscience-informed simulation · Not measured brain activity.')"
for i,node in enumerate((dat,overlay,shader,composite,control_dat)):
    node.nodeX=out.nodeX+i*160
    node.nodeY=out.nodeY-180
out.cook(force=True)
assert not root.scriptErrors(recurse=True),root.scriptErrors(recurse=True)
assert not root.errors(recurse=True),root.errors(recurse=True)
project.save(str(folder/'Day18-Blink-to-Slice.toe'))
