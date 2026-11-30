"""Add the optional task to the open Day17 scene and save a separate project."""
from pathlib import Path

folder=Path(project.folder)
assert folder.name=='017-neural-silk',folder
root=op('/project1/seeing_brain')
feature=root.op('features').par.callbacks.eval()
overlay=root.op('hand_overlay').par.callbacks.eval()
if getattr(root.par,'Taskmode',None) is None:
    page=root.appendCustomPage('Saccade Task')
    mode=page.appendMenu('Taskmode',label='Task Mode')[0]
    mode.menuNames=['off','pro','anti','demo']
    mode.menuLabels=['Off','Pro','Anti','Demo']
    mode.default=mode.val='off'
    duration=page.appendFloat('Taskduration',label='Response Window (s)')[0]
    duration.default=duration.val=1.3
    duration.min=.5
    duration.max=4.
    duration.clampMin=duration.clampMax=True
    tolerance=page.appendFloat('Tasktolerance',label='Endpoint Tolerance')[0]
    tolerance.default=tolerance.val=.095
    tolerance.min=.04
    tolerance.max=.15
    tolerance.clampMin=tolerance.clampMax=True

if 'saccade_task = SaccadeTask()' not in feature.text:
    code=feature.text
    old="    if root.par.Mock:\n"
    assert old in code
    code=code.replace(old,"    mode=root.par.Taskmode.eval().title()\n    if root.par.Mock and mode not in ('Pro','Anti'):\n",1)
    old="    event,until=root.fetch('trigger',('',0))"
    assert old in code
    code=code.replace(old,"""    packet=saccade_task.update(mode,t,packet,root.par.Taskduration.eval(),root.par.Tasktolerance.eval())
    task_levels=saccade_task.activation(t)
"""+old,1)
    code=code.replace('        val=levels.get(k,0)','        val=max(levels.get(k,0),task_levels.get(k,0))',1)
    code+="\n    scriptOp.appendChan('trial_preparation_color')[0]=saccade_task.color\n"
    code+="    scriptOp.appendChan('trial_number')[0]=saccade_task.trial\n"
    code+="    scriptOp.appendChan('trial_condition')[0]=0 if mode=='Off' else (1 if saccade_task.condition=='Pro' else 2)\n"
    code+="    scriptOp.appendChan('target_side')[0]=saccade_task.side if saccade_task.phase=='target' else 0\n"
    code+="    scriptOp.appendChan('trial_phase')[0]=('off','calibration','fixation','target','return').index(saccade_task.phase)\n"
    code+="    scriptOp.appendChan('response_latency_ms')[0]=saccade_task.latency if saccade_task.latency is not None else -1\n"
    code+="    scriptOp.appendChan('response_correct')[0]={'correct':1,'error':0}.get(saccade_task.result,-1)\n"
    code=(folder/'src/saccade_task.py').read_text()+'\n\nsaccade_task = SaccadeTask()\n\n'+code
    compile(code,feature.path,'exec')
    feature.text=code

if 'def draw_task(' not in overlay.text:
    code=overlay.text.replace("    draw_dashboard(img,parent,now)","    draw_dashboard(img,parent,now)\n    draw_task(img,parent)")
    code=code.replace('    mock=bool(r.par.Mock)',"""    mode=r.par.Taskmode.eval()
    mock=mode=='demo' or (mode=='off' and bool(r.par.Mock))""",1)
    code=code.replace('        packet=module.demo(absTime.seconds)','        packet=module.saccade_task.packet if mode==\'demo\' else module.demo(absTime.seconds)',1)
    code=(folder/'src/task_overlay.py').read_text()+'\n\n'+code
    compile(code,overlay.path,'exec')
    overlay.text=code

color="op('features')['trial_preparation_color'].eval()"
for region in ('FEF','IPS'):
    for side in 'LR':
        mat=root.op(f'mat_{region}_{side}')
        for channel,multiplier in (('emitr',-.64),('emitg',.26),('emitb',.86)):
            par=getattr(mat.par,channel)
            current=par.expr
            if not current or 'trial_preparation_color' in current:
                continue
            red=mat.par.emitr.expr.split("*(1.-.64*",1)[0]
            if channel=='emitr':
                par.expr=f"({current})*(1.-.64*{color})"
            else:
                par.expr=f"({current})+({red})*{multiplier}*{color}"

root.par.Taskmode='off'
root.op('out_scan').cook(force=True)
assert not root.errors(recurse=True),root.errors(recurse=True)
project.save(str(folder/'Day17-Saccade-Study.toe'))
