"""Package the visual-field panel into a copy of Day19 using TouchDesigner CLI."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

folder=Path(__file__).resolve().parents[1]
tools=Path('/Applications/TouchDesigner 2025.33230.app/Contents/MacOS')
name='Day20-MRI-Insert.toe'
with tempfile.TemporaryDirectory() as temp:
    work=Path(temp)
    shutil.copy2(sys.argv[1],work/name)
    subprocess.run([tools/'toeexpand',name],cwd=work)
    project=work/(name+'.dir')/'project1'
    p=project/'seeing_brain/slice_overlay_callbacks.text'
    b=p.read_bytes()
    assert int.from_bytes(b[23:27],'big')==len(b)-27
    old=b[27:].decode().replace('def onCook(scriptOp):','def archive_cook(scriptOp):',1)
    panel=(folder/'vision/panel.py').read_text()
    panel=panel.replace('    base=scriptOp.inputs[0]',
                        """    if not root.par.Visionenabled.eval():
        scene_frame(root)
        root.store('vision_dragging',False)
        card_drag.update(None,1,None,False)
        return archive_cook(scriptOp)
    base=scriptOp.inputs[0]""")
    body='\n'.join(['import json',old,*[(folder/'vision'/x).read_text() for x in ('fields.py','scene.py','cards.py','pathway_diagram.py','dashboard.py')],panel]).encode()
    compile(body,str(p),'exec')
    p.write_bytes(b[:23]+len(body).to_bytes(4,'big')+body)
    dashboard=project/'seeing_brain/hand_overlay_callbacks.text'
    raw=dashboard.read_bytes()
    assert int.from_bytes(raw[23:27],'big')==len(raw)-27
    code=raw[27:].decode()
    call='    draw_dashboard(img,parent,now)'
    assert call in code
    code=code.replace(call,'    if not parent.par.Visionenabled.eval():\n    '+call,1)
    compile(code,str(dashboard),'exec')
    body=code.encode()
    dashboard.write_bytes(raw[:23]+len(body).to_bytes(4,'big')+body)
    p=project/'seeing_brain.cparm'
    s=p.read_text().replace('pages 7','pages 8',1).replace('"Slice Mode"\n','"Slice Mode" "Visual Pathways"\n',1)
    eye=next(line for line in s.splitlines() if ' Eyeurl ' in line)
    string_type=eye.split()[0]
    from runpy import run_path
    names=run_path(str(folder/'vision/fields.py'))['MODES']
    labels=['Intact','Left optic nerve','Right optic nerve','Left central scotoma','Right central scotoma',
            'Optic chiasm','Left post-chiasmal','Right post-chiasmal','Left temporal radiation',
            'Right temporal radiation','Left parietal radiation','Right parietal radiation','Perceptual echo','Left visual cortex','Right visual cortex']
    choices=' '.join(f'{n} "{label}"' for n,label in zip(names,labels))
    new=f'''772804867 Visionenabled "Show Eye Views" 1 1 0 0 1 1 1 2 1 "" "" "Visual Pathways" 70
{string_type} Sceneurl "Neon Scene RTSP URL" 1 1 0 0 1 1 1 2 0 "" "" "Visual Pathways" 71
772804867 Followgaze "Center on Live Gaze" 1 1 0 0 1 1 1 2 0 "" "" "Visual Pathways" 72
772804865 Lossstrength "Mask Opacity" 1 3 0 0 3 1 1 2 1 "" "" "Visual Pathways" 73
772804879 Visionfield "Pathway / Field Pattern" 1 1 0 0 1 1 1 2 0 normal "" "Visual Pathways" 4097 {len(names)} {choices} 74
'''
    end=s.rfind('?')
    p.write_text(s[:end]+new+s[end:])
    import re
    settings=project/'seeing_brain.parm'
    text=settings.read_text()
    text=re.sub(r'(?m)^(Emotionmode \d+) .*$',r'\1 off',text)
    text=re.sub(r'(?m)^(Taskmode \d+) .*$',r'\1 off',text)
    settings.write_text(text)
    hand=project/'seeing_brain/hand_callbacks.text'
    raw=hand.read_bytes()
    assert int.from_bytes(raw[23:27],'big')==len(raw)-27
    code=raw[27:].decode()
    start=code.index('    if explode.controls_paused or explode.active:')
    stop=code.index('    lines = []',start)
    code=code[:start]+"""    right = np.asarray(hands.get('right'))
    pinch = None
    if right.shape == (21,3) and np.min(right[[0,4,8,9],2]) > .28:
        xy = right[:,:2]*ASPECT
        palm = np.linalg.norm(xy[0]-xy[9])
        if palm > .035:
            midpoint = (right[4]+right[8])*.5
            pinch = (stamp,1-float(midpoint[0]),1-float(midpoint[1]),
                     float(np.linalg.norm(xy[4]-xy[8])/palm))
    scriptOp.store('vision_pinch',pinch)
"""+code[stop:]
    hook = '    amount = explode.update(hands,stamp,now,dt)'
    assert hook in code
    code=code.replace(hook,"""    owner = scriptOp.parent()
    enabled = owner.par.Visionenabled.eval()
    menu = left_menu(hands,stamp,ASPECT) if enabled else None
    scriptOp.store('vision_menu',menu)
    busy = enabled and (menu is not None or owner.fetch('vision_dragging',False))
    amount = scriptOp.fetch('vision_explode_amount',0.) if busy else explode.update(hands,stamp,now,dt)
    scriptOp.store('vision_explode_amount',amount)""",1)
    code=code.replace('    if explode.controls_paused:\n','    if busy or explode.controls_paused:\n',1)
    code+='\n'+(folder/'vision/hand_menu.py').read_text()
    compile(code,str(hand),'exec')
    body=code.encode()
    hand.write_bytes(raw[:23]+len(body).to_bytes(4,'big')+body)
    activity=project/'seeing_brain/render_activity.parm'
    content=activity.read_text()
    for side in ('L','R'):
        geo=f'LGN_{side}'
        surface=project/'seeing_brain'/geo/'surface.parm'
        source=re.sub(r"project.folder\+'/assets/meshes/[^']+\.obj'",
                      f"project.folder+'/assets/visual_pathway/fibers_{side}.obj'",surface.read_text())
        assert f'fibers_{side}.obj' in source
        surface.write_text(source)
        needle=' /project1/seeing_brain/pulses'
        content=content.replace(needle,f' /project1/seeing_brain/{geo}'+needle,1)
        material=project/'seeing_brain'/f'mat_{geo}.parm'
        source=material.read_text()
        for channel,value in zip('rgb',(.045,.29,.32)):
            source=re.sub(rf'^emit{channel} .*$',f'emit{channel} 0 {value}',source,flags=re.M)
        material.write_text(source)
    for node,asset,mode_name in [('SC_R','meyer_R','rightmeyer'),
                                 ('SC_L','parietal_R','rightparietal')]:
        surface=project/'seeing_brain'/node/'surface.parm'
        source=re.sub(r"project.folder\+'/assets/meshes/[^']+\.obj'",
                      f"project.folder+'/assets/visual_pathway/{asset}.obj'",surface.read_text())
        assert f'{asset}.obj' in source
        surface.write_text(source)
        needle=' /project1/seeing_brain/pulses'
        content=content.replace(needle,f' /project1/seeing_brain/{node}'+needle,1)
        marker=project/'seeing_brain'/f'{node}.parm'
        line=f'render 17 0 "parent().par.Visionenabled.eval() and parent().par.Visionfield.eval() == {mode_name!r}"'
        source,count=re.subn(r'(?m)^render .*$',line,marker.read_text())
        if not count:
            source=source.replace('?\n','?\n'+line+'\n',1)
        marker.write_text(source)
    activity.write_text(content)
    for structure, mode_name in [('chiasm','chiasm'),('tract_L','lefttract'),('tract_R','righttract'),('V1_L','leftv1'),('V1_R','rightv1'),('SC_R','rightmeyer'),('SC_L','rightparietal'),('eye_L','centralleft')]:
        material=project/'seeing_brain'/f'mat_{structure}.parm'
        content=material.read_text()
        for channel,value in zip('rgb',(1.,.88,.055)):
            expr=f"{value} if parent().par.Visionenabled.eval() and parent().par.Visionfield.eval() == '{mode_name}' else 0"
            line=f'emit{channel} 17 0 "{expr}"'
            content,count=re.subn(rf'^emit{channel} .*$',line,content,flags=re.M)
            if not count:
                content=content.replace('?\n', '?\n'+line+'\n',1)
        material.write_text(content)
    (work/name).unlink()
    subprocess.run([tools/'toecollapse',name],cwd=work,check=True)
    shutil.copy2(work/name,folder/name)
