"""Build the skull study with the published Day20 anatomical render network."""
import argparse
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
DAY20_REF = '0cc7f4d4ec0b33c1c4fd109e7421ca46a481ff70'
DAY20_TOE = 'days/020-visual-pathways/Day20-MRI-Insert.toe'
DAY20_PLACEMENT = 'days/020-visual-pathways/src/placement_controls.py'
STUDIES_SOURCE = ROOT/'reality/studies.py'
STRAND_SOURCE = ROOT/'reality/strand.py'
study_data = runpy.run_path(str(STUDIES_SOURCE))
STUDIES = study_data['STUDIES']
MICROPSIA_REGIONS = study_data['MICROPSIA_REGIONS']
OUT = ROOT/'Day22-Skull-Cycle.toe'
TOOLS = Path('/Applications/TouchDesigner 2025.33230.app/Contents/MacOS')
DAY20_GEOMETRY = (
    'skull','face_dense','brain_L','brain_R','brainstem','cerebellum','chiasm',
    'eye_L','eye_R','iris_L','iris_R','tract_L','tract_R','LGN_L','LGN_R',
    'V1_L','V1_R','FEF_L','FEF_R','IPS_L','IPS_R','MT_MST_L','MT_MST_R',
)
DAY20_RENDERS = ('render_skull','render_cortex','render_activity','render_face','render_clear_eyes')


def write_dat(path,source,*,python=True):
    raw = path.read_bytes()
    if len(raw)<27 or int.from_bytes(raw[23:27],'big')!=len(raw)-27:
        raise ValueError(f'Unknown DAT format for {path}')
    if python:
        compile(source,str(path),'exec')
    body=source.encode()
    path.write_bytes(raw[:23]+len(body).to_bytes(4,'big')+body)


def controls():
    page = 'Skull Cycle'
    specs = [
        ('65','Maskfit','Head Coverage','1 3 0.75 0.55 3 1.70 2 2 1.30 "" ""'),
        ('65','Maskopacity','Mask Opacity','1 3 0 0 3 1 1 2 0.91 "" ""'),
        ('65','Maskx','Head Offset X','1 3 -0.65 -1 3 0.65 1 2 0 "" ""'),
        ('65','Masky','Head Offset Y','1 3 -0.65 -1 3 0.65 1 2 0.025 "" ""'),
        ('65','Maskspread','Particle Spread','1 3 0.25 0.25 3 1.6 1.9 2 1.05 "" ""'),
        ('69','Maskform','Form Skull','1 1 0 0 1 1 1 2 0 "" ""'),
        ('69','Maskdissolve','Dissolve Skull','1 1 0 0 1 1 1 2 0 "" ""'),
        ('69','Maskreset','Reset to Face','1 1 0 0 1 1 1 2 0 "" ""'),
    ]
    lines=[f'7728048{kind} {key} "{label}" {values} "{page}" {i}'
           for i,(kind,key,label,values) in enumerate(specs)]
    choices = [('reference','Reference'),*((key,study.title) for key,study in STUDIES.items()),
               ('micropsia','Micropsia (Day21)')]
    menu = ' '.join(f'{key} "{title}"' for key,title in choices)
    lines.extend([
        '772804867 Realityshow "Show Eyes and MRI Cards" 1 1 0 0 1 1 1 2 1 "" "" "Perception" 8',
        '772804879 Realitycase "Study Card" 1 1 0 0 1 1 1 2 0 reference "" "Perception" '
        f'4097 {len(choices)} {menu} 9',
        '772804868 Eyeurl "Neon Eye RTSP" 1 1 0 0 1 1 1 2 0 "" "" "Perception" 10',
        '772804869 Realityclear "Clear Study" 1 1 0 0 1 1 1 2 0 "" "" "Perception" 11',
        '772804865 Strandpull "MRI Pull Distance" 1 3 0.40 0.40 3 1.60 1.60 2 0.95 "" "" "Perception" 12',
    ])
    return '\n'.join(['?',f'pages 2 "{page}" "Perception"',*lines,'?',''])


def configure_day20(scene,entries):
    # Keep the original mesh, light, material and shader operators. Their saved
    # parameter values provide the neutral anatomy pose without live Day20 inputs.
    materials = tuple(f'mat_{name}' for name in DAY20_GEOMETRY if name!='face_dense')
    keep = set((*DAY20_GEOMETRY,*materials,*DAY20_RENDERS,
                'anatomy_transform','orbit','key_light','rim_light',
                'scan','composite_shader','scan_compute','gradient_probe','gradient_probe_vertex',
                'gradient_probe_pixel','with_dense_face','face_composite_shader',
                'with_dense_face_compute','with_clear_eyes','clear_eyes_shader','with_clear_eyes_compute'))
    files = []
    for entry in entries:
        path = Path(entry)
        if path.parts[:2] == ('project1','seeing_brain') and len(path.parts)>2:
            node = path.parts[2].split('.',1)[0]
            if node in keep:
                files.append(scene.joinpath(*path.parts[2:]))

    def params(name,text):
        (scene/f'{name}.parm').write_text('?\n'+text+'\n?\n')

    for name in (*DAY20_GEOMETRY,*materials):
        p = scene/f'{name}.parm'
        data = re.sub(r'^(\w+) 1[67] ("[^"]*"|[^ ]+) .+$',r'\1 0 \2',p.read_text(),flags=re.M)
        p.write_text(data)
    for name in DAY20_GEOMETRY:
        p = scene/name/'surface.parm'
        p.write_text(p.read_text().replace("project.folder+'/assets/","project.folder+'/../020-visual-pathways/assets/"))

    params('anatomy_transform','rord 0 yxz\npx 0 0\npy 0 -0.096\npz 0 0.642\n'
           'tx 0 0\nty 0 0.096\ntz 0 -0.642')
    params('orbit','tz 0 10.5263157894737\nprojection 0 perspective\nviewanglemethod 0 horzfov\n'
           'near 0 1\nfar 0 30\nfov 0 37')
    for name in DAY20_RENDERS:
        p = scene/f'{name}.parm'
        data = re.sub(r'^resolutionw .*$', 'resolutionw 0 1280',p.read_text(),flags=re.M)
        data = re.sub(r'^resolutionh .*$', 'resolutionh 0 720',data,flags=re.M)
        if name=='render_face':
            data = re.sub(r'^geometry .*$', 'geometry 0 face_dense',data,flags=re.M)
        if name=='render_skull':
            data = re.sub(r'^geometry .*$', 'geometry 0 skull',data,flags=re.M)
        if name=='render_activity':
            activity = ' '.join(node for node in DAY20_GEOMETRY
                                if node not in ('skull','face_dense','brain_L','brain_R'))
            data = re.sub(r'^geometry .*$',f'geometry 0 "{activity}"',data,flags=re.M)
        p.write_text(data)
    params('scan','pixeldat 0 composite_shader\ncomputedat 0 scan_compute\n'
           'vec0name 0 levels\nvec0valuex 0 0.62\nvec0valuey 0 0.48\nvec0valuez 0 2.7\n'
           'vec0valuew 0 0\nvec1name 0 optics\nvec1valuex 0 0.28\nvec1valuey 0 0')

    for suffix in ('n','parm','text'):
        shutil.copyfile(scene/f'gesture_mix.{suffix}',scene/f'day20_view_shader.{suffix}')
        files.append(scene/f'day20_view_shader.{suffix}')
    write_dat(scene/'day20_view_shader.text',(ROOT/'skull_cycle/day20_view.glsl').read_text(),python=False)
    files.append(scene/'parked_view.n')
    (scene/'parked_view.n').write_text(
        'TOP:glsl\ntile 200 350 150 92\ninputs\n{\n0 \tmask_camera\n'
        '1 \trender_skull\n2 \twith_clear_eyes\n}\nend\n')
    params('parked_view','pixeldat 0 day20_view_shader\nvec0name 0 reveal\nvec1name 0 cursor')
    files.append(scene/'parked_view.parm')
    files.append(scene/'parked_output.n')
    (scene/'parked_output.n').write_text(
        'TOP:switch\ntile 410 350 150 92\ninputs\n{\n0 \tmask_camera\n1 \tparked_study_view\n}\nend\n')
    return files


def configure_reality(scene):
    files = []
    regions = [('micropsia',region,f'assets/micropsia/{region}.obj',
                tuple(v/255 for v in rgb)) for region,rgb in MICROPSIA_REGIONS]
    regions.extend((mode,region,f'assets/study-{region}.obj',tuple(v/255 for v in rgb))
                   for mode,study in STUDIES.items() for region,rgb in study.regions)
    names = []
    for index,(mode,region,asset,rgb) in enumerate(regions):
        geo = f'{mode}_{region}'
        mat = f'mat_{geo}'
        names.append(geo)
        for suffix in ('.n','.parm','.gnode'):
            source = scene/('V1_L'+suffix)
            if source.is_file():
                path = scene/(geo+suffix)
                shutil.copyfile(source,path)
                files.append(path)
        (scene/geo).mkdir()
        sop = scene/geo/'surface.n'
        shutil.copyfile(scene/'V1_L/surface.n',sop)
        parm = scene/geo/'surface.parm'
        parm.write_text(f'?\nfile 17 "" project.folder+\'/{asset}\'\n?\n')
        files.extend((sop,parm))
        geo_parm = scene/f'{geo}.parm'
        data = geo_parm.read_text().replace('/mat_V1_L','/'+mat)
        data = re.sub(r'^render .*\n','',data,flags=re.M)
        geo_parm.write_text(data.replace('?\n',
            f'?\nrender 17 0 "parent().par.Realityshow.eval() and parent().par.Realitycase.eval() == \'{mode}\'"\n',1))
        mat_parm = scene/f'{mat}.parm'
        color = '\n'.join(f'color{c} 0 {v:.6f}' for c,v in zip('rgb',rgb))
        mat_parm.write_text(f'?\n{color}\nalpha 0 1\n?\n')
        mat_node = scene/f'{mat}.n'
        mat_node.write_text(f'MAT:constant\ntile {900+index*180} 560 150 92\nend\n')
        geo_node = scene/f'{geo}.n'
        geo_node.write_text(re.sub(r'^tile .*$',f'tile {900+index*180} 720 150 92',
                                  geo_node.read_text(),flags=re.M))
        files.extend((mat_node,mat_parm))

    preview_camera = scene/'study_orbit.n'
    preview_camera.write_text('COMP:cam\ntile 825 1095 150 92\nend\n')
    preview_parm = preview_camera.with_suffix('.parm')
    preview_parm.write_text(
        '?\nparentxformsrc 0 specify\nparentobject 0 /project1/seeing_brain/anatomy_transform\n'
        'tx 0 2.478\nty 0 1.53\ntz 0 2.59\nrx 0 -17\nry 0 43\n'
        'projection 0 ortho\northowidth 0 1.88\nnear 0 0.1\nfar 0 20\n?\n')
    files.extend((preview_camera,preview_parm))

    region_geometry = ' '.join(names)
    for name,camera,geometry,width,height,x,y in (
        ('render_study_regions','orbit',region_geometry,1280,720,900,945),
        ('study_brain_base','study_orbit','brain_L brain_R cerebellum brainstem',480,480,1000,1095),
        ('study_brain_regions','study_orbit',region_geometry,480,480,1174,1095),
    ):
        render = scene/f'{name}.n'
        render.write_text(f'TOP:render\ntile {x} {y} 150 92\nend\n')
        render_parm = render.with_suffix('.parm')
        render_parm.write_text(
            f'?\ncamera 0 {camera}\ngeometry 0 "{geometry}"\nlights 0 "key_light rim_light"\n'
            f'dither 0 off\nresolutionw 0 {width}\nresolutionh 0 {height}\n?\n')
        files.extend((render,render_parm))

    for name,shader,base_layer,region_layer,x,y in (
        ('parked_study_view','study_regions','parked_view','render_study_regions',200,475),
        ('study_brain_preview','brain_preview','study_brain_base','study_brain_regions',1348,1095),
    ):
        shader_dat = f'{shader}_shader'
        for suffix in ('n','parm','text'):
            target = scene/f'{shader_dat}.{suffix}'
            shutil.copyfile(scene/f'gesture_mix.{suffix}',target)
            files.append(target)
        write_dat(scene/f'{shader_dat}.text',(ROOT/f'reality/{shader}.glsl').read_text(),python=False)
        layer = scene/f'{name}.n'
        layer.write_text(
            f'TOP:glsl\ntile {x} {y} 150 92\ninputs\n{{\n0 \t{base_layer}\n1 \t{region_layer}\n}}\nend\n')
        layer_parm = layer.with_suffix('.parm')
        layer_parm.write_text(f'?\npixeldat 0 {shader_dat}\n?\n')
        files.extend((layer,layer_parm))

    for suffix in ('n','parm','text'):
        target = scene/f'reality_view_callbacks.{suffix}'
        shutil.copyfile(scene/f'slice_overlay_callbacks.{suffix}',target)
        files.append(target)
    sources = (STUDIES_SOURCE,STRAND_SOURCE,ROOT/'reality/feeds.py',ROOT/'reality/runtime.py')
    write_dat(scene/'reality_view_callbacks.text','\n'.join(path.read_text() for path in sources))
    for name,body in (
        ('reality_view','TOP:script\ntile 600 350 150 92\ninputs\n{\n0 \tparked_output\n}\nend\n'),
        ('reality_output','TOP:switch\ntile 800 350 150 92\ninputs\n{\n0 \tparked_output\n1 \treality_view\n}\nend\n'),
    ):
        path = scene/f'{name}.n'
        path.write_text(body)
        files.append(path)
    for name,body in (('reality_view','callbacks 0 reality_view_callbacks'),
                      ('reality_output','index 0 1')):
        path = scene/f'{name}.parm'
        path.write_text(f'?\n{body}\n?\n')
        files.append(path)
    return files


def configure(expanded,toc,probe=None):
    parent = expanded/'project1'
    scene = parent/'seeing_brain'
    (parent/'seeing_brain.cparm').write_text(controls())
    (parent/'seeing_brain.parm').write_text('?\nopviewer 0 /project1/seeing_brain/out_scan\n?\n')
    base = parent/'seeing_brain.n'
    base.write_text(re.sub(r'^dict .*\n','',base.read_text(),flags=re.M))

    entries = toc.read_text().splitlines()
    files = configure_day20(scene,entries)
    files.extend(configure_reality(scene))
    for original,clone,location in (('hand_camera','camera','0 160 150 92'),
                ('slice_overlay','mask_camera','200 160 150 92'),
                ('slice_overlay_callbacks','mask_camera_callbacks','200 0 150 92'),
                ('slice_controls','mask_controls','0 0 150 92'),
                ('eye_refresh','refresh','410 0 150 92'),('out_scan','out_scan','410 160 150 92')):
        for suffix in ('.n','.parm','.text'):
            old,new = scene/(original+suffix),scene/(clone+suffix)
            if not old.is_file():
                continue
            if old!=new:
                shutil.copy2(old,new)
            files.append(new)
            if suffix=='.n':
                new.write_text(re.sub(r'^tile .*$',f'tile {location}',new.read_text(),flags=re.M))

    for node,old,new in [('mask_camera','disclosure','camera'),('out_scan','with_slice_archive','reality_output')]:
        p=scene/(node+'.n')
        p.write_text(p.read_text().replace(f'0 \t{old}',f'0 \t{new}'))
    (scene/'mask_camera.parm').write_text('?\ncallbacks 0 mask_camera_callbacks\n?\n')
    pieces = [ROOT/'folio'/f for f in ('interaction.py','render.py','camera.py')]
    pieces.extend(ROOT/'skull_cycle'/f for f in ('gestures.py','staging.py','day20_view.py'))
    pieces.extend((STUDIES_SOURCE,STRAND_SOURCE,ROOT/'reality/perception.py',
                   ROOT/'reality/gesture.py',ROOT/'skull_cycle/runtime.py'))
    placement = subprocess.check_output(
        ['git','-C',str(REPO),'show',f'{DAY20_REF}:{DAY20_PLACEMENT}'],text=True)
    write_dat(scene/'mask_camera_callbacks.text','\n'.join((placement,*(path.read_text() for path in pieces))))
    (scene/'mask_controls.parm').write_text(
        '?\nop 0 /project1/seeing_brain\npars 0 "Maskform Maskdissolve Maskreset Realityclear"\nlanguage 0 python\n?\n')
    write_dat(scene/'mask_controls.text',"""def onPulse(par):
    owner = parent()
    if par.name=='Maskreset':
        owner.store('mask_reset',True)
        owner.store('mask_command','')
    elif par.name=='Realityclear':
        owner.par.Realitycase = 'reference'
        gesture = owner.op('mask_camera_callbacks').module.reality_gesture
        gesture.finish_drag()
        gesture.inserted = None
    else:
        owner.store('mask_command','form' if par.name=='Maskform' else 'dissolve')
""")
    refresh = """def onFrameStart(frame):
    root = parent()
    root.op('mask_camera').cook(force=True)
    root.op('out_scan').cook(force=True)
"""
    write_dat(scene/'refresh.text',refresh+'\n'+probe.read_text() if probe else refresh)
    start = expanded/'.start'
    start.write_text(re.sub(r'^#expectednodes.*\n','',start.read_text(),flags=re.M))
    op = parent/'out1.n'
    op.write_text(op.read_text().replace('geo1/out1','seeing_brain/out_scan'))
    outer = [s for s in entries if not s.startswith('project1/')]
    top = ['project1/out1.n','project1/seeing_brain.n','project1/seeing_brain.cparm','project1/seeing_brain.parm']
    toc.write_text('\n'.join([*outer,*top,*(str(f.relative_to(expanded)) for f in files),'']))


def build(output=OUT,tools=TOOLS,probe=None):
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        toe = work/output.name
        with toe.open('wb') as file:
            subprocess.run(['git','-C',str(REPO),'show',f'{DAY20_REF}:{DAY20_TOE}'],stdout=file,check=True)
        subprocess.run([tools/'toeexpand',toe.name],cwd=work)
        configure(work/(toe.name+'.dir'),work/(toe.name+'.toc'),probe)
        toe.unlink()
        subprocess.run([tools/'toecollapse',toe.name],cwd=work,check=True)
        shutil.copy2(toe,output)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path,default=OUT)
    args = ap.parse_args()
    build(args.output.resolve())
