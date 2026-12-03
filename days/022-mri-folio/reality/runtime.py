"""Composite the live Neon eyes and the selected MRI and 3D brain views."""
import plistlib

CASE_DETAILS = {
    'micropsia': ('Micropsia','Alice in Wonderland syndrome','Occipital / parietal case fMRI',
                  'Brumm et al. 2010', study_colors('micropsia')),
    **{key:(study.title,'Live face / Keane et al. 2018' if key=='hallucination' else 'Schizophrenia research',
            study.caption,study.credit,study_colors(key))
       for key,study in STUDIES.items()},
}
SYMPTOM_DESCRIPTIONS = {
    'fragmentation': 'Edges and shapes break apart.',
    'contrast': 'Fine details fade as contrast drops.',
    'motion': 'Moving objects leave afterimages.',
    'depth': 'Near and far cues conflict.',
    'hallucination': 'Your own face appears distorted.',
    'micropsia': 'Objects appear smaller than they are.',
}
SYMPTOM_RESEARCH = {
    'fragmentation': ('Lateral occipital / superior parietal lobule', 'Contour integration'),
    'contrast': ('Pericalcarine cortex (early visual proxy)', 'Early visual fMRI'),
    'motion': ('Middle temporal gyrus (MT+ proxy)', 'Motion processing'),
    'depth': ('Primary visual / lateral occipital cortex', 'Hollow-mask connectivity'),
    'hallucination': ('Amygdala / lingual gyrus (related atlas)', 'Visual hallucinations'),
    'micropsia': ('Occipital / parietal cortex', 'Single-case fMRI'),
}
WHITE = (241,246,249)
DIM = (172,193,204)
TEAL = (144,224,227)
DARK = (11,17,23)
YELLOW = (255,241,28)
eye_receiver = EyeReceiver(Path(project.folder))
tiles = {}
brain_preview_mode = None
brain_preview_image = None
bridge_host = ''
bridge_poll = 0.


def neon_eye_urls(root,now):
    global bridge_host,bridge_poll
    if now>=bridge_poll:
        bridge_poll = now+2.
        try:
            path = Path.home()/'Library/Preferences/art.gazefluid.neonbridge.plist'
            with path.open('rb') as file:
                bridge_host = str(plistlib.load(file).get('device','')).strip()
        except (OSError,ValueError,plistlib.InvalidFileException):
            bridge_host = ''
    eyes = root.par.Eyeurl.eval().strip()
    host = f'[{bridge_host}]' if ':' in bridge_host else bridge_host
    preferred = f'rtsp://{host}:8086/?camera=eyes' if host else ''
    local = 'rtsp://neon.local:8086/?camera=eyes'
    return (eyes,) if eyes else tuple(dict.fromkeys(url for url in (local,preferred) if url))


def text_at(canvas,message,x,y,scale=.43,color=WHITE):
    font = cv2.FONT_HERSHEY_SIMPLEX
    cv2.putText(canvas,message,(x,y),font,scale,DARK,3,cv2.LINE_AA)
    cv2.putText(canvas,message,(x,y),font,scale,color,1,cv2.LINE_AA)


def video_panel(canvas,image,x,y,w,h,title,waiting):
    panel = canvas[y:y+h,x:x+w]
    panel[:] = DARK
    if image is not None:
        panel[19:] = cv2.resize(image,(w,h-19),interpolation=cv2.INTER_AREA)
    else:
        text_at(canvas,waiting,x+11,y+h//2,.46,DIM)
    cv2.rectangle(canvas,(x,y),(x+w-1,y+h-1),(98,170,177),1,cv2.LINE_AA)
    text_at(canvas,title,x+8,y+14,.40,TEAL)


def symptom_panel(out,mode):
    if mode not in CASE_DETAILS:
        return
    title,_,_,credit,colors = CASE_DETAILS[mode]
    region,topic = SYMPTOM_RESEARCH[mode]
    study = f"{credit.removeprefix('Related atlas / ')} / {topic}"
    related_interview = mode=='hallucination'
    x,y,w,h = out.shape[1]-378,47,358,195 if related_interview else 177
    out[y:y+h,x:x+w] = DARK
    accent = colors[0]
    cv2.rectangle(out,(x,y),(x+w-1,y+h-1),(54,74,86),1)
    cv2.line(out,(x,y),(x+w-1,y),accent,1,cv2.LINE_AA)
    text_at(out,'SIMULATED SYMPTOM',x+13,y+19,.43,accent)
    text_at(out,title,x+13,y+47,.77,WHITE)
    text_at(out,SYMPTOM_DESCRIPTIONS[mode],x+13,y+70,.50,DIM)
    cv2.line(out,(x+13,y+83),(x+w-14,y+83),(54,74,86),1,cv2.LINE_AA)
    text_at(out,'BRAIN REGIONS SHOWN',x+13,y+102,.42,TEAL)
    text_at(out,region,x+13,y+122,.47,WHITE)
    text_at(out,'RELATED RESEARCH',x+13,y+145,.42,TEAL)
    text_at(out,study,x+13,y+164,.45,DIM)
    if related_interview:
        text_at(out,'Keane et al. 2018 / Self-face interviews',x+13,y+182,.45,DIM)


def study_tile(mode):
    if mode not in tiles:
        folder = Path(project.folder)
        if mode=='micropsia':
            path,key = folder/'assets/micropsia/mri-views.npz','micropsia_coronal'
        else:
            path,key = folder/'assets/study-atlas.npz',mode
        with np.load(path) as source:
            tiles[mode] = source[key].copy()
    return tiles[mode]


def get_brain_preview(root,mode):
    global brain_preview_mode,brain_preview_image
    if mode!=brain_preview_mode:
        brain_preview_image = None
        if mode in CASE_DETAILS:
            preview = root.op('study_brain_preview')
            preview.cook()
            pixels = preview.numpyArray()
            if pixels is None:
                return None
            brain_preview_image = np.uint8(np.clip(pixels[::-1,:,:3]*255,0,255))
        brain_preview_mode = mode
    return brain_preview_image


def fit_study_image(panel,image):
    if image is None:
        return
    height,width = panel.shape[:2]
    scale = min(width/image.shape[1],height/image.shape[0])
    w,h = round(image.shape[1]*scale),round(image.shape[0]*scale)
    x,y = (width-w)//2,(height-h)//2
    panel[y:y+h,x:x+w] = cv2.resize(image,(w,h),interpolation=cv2.INTER_AREA)


def study_card(out,mode,x,y,small=False,brain=None):
    if mode not in CASE_DETAILS:
        return
    title,subtitle,region,byline,colors = CASE_DETAILS[mode]
    w,h = (255,181) if small else (358,280)
    x = int(np.clip(x,5,out.shape[1]-w-5))
    y = int(np.clip(y,5,out.shape[0]-h-5))
    panel = out[y:y+h,x:x+w]
    panel[:] = DARK
    if small:
        fit_study_image(panel[47:164,8:w-8],study_tile(mode))
    else:
        for left,label,image in ((9,'MRI',study_tile(mode)),(183,'3D BRAIN',brain)):
            fit_study_image(panel[67:235,left:left+165],image)
            cv2.rectangle(panel,(left,66),(left+164,234),(54,74,86),1)
            text_at(out,label,x+left+5,y+60,.42,TEAL)
    cv2.rectangle(out,(x,y),(x+w-1,y+h-1),colors[0],1,cv2.LINE_AA)
    text_at(out,title,x+10,y+21,.55,WHITE)
    text_at(out,subtitle,x+10,y+39,.44,colors[0])
    if not small:
        text_at(out,region,x+10,y+h-16,.40,DIM)
        text_at(out,byline,x+10,y+h-32,.41,WHITE)
    for i,color in enumerate(reversed(colors)):
        cv2.circle(out,(x+w-18-13*i,y+17),3,color,-1,cv2.LINE_AA)


def draw_fingertips(out,menu):
    occupied = []
    accent = (250,224,125)
    width,height = out.shape[1],out.shape[0]
    for _,label,(x,y) in menu:
        xi,yi = round(x),round(y)
        cv2.circle(out,(xi,yi),5,DARK,-1,cv2.LINE_AA)
        cv2.circle(out,(xi,yi),5,accent,1,cv2.LINE_AA)
        size = cv2.getTextSize(label,cv2.FONT_HERSHEY_SIMPLEX,.46,1)[0][0]
        lx = int(np.clip(xi-size-11 if xi>width*.52 else xi+10,7,width-size-8))
        ly = int(np.clip(yi-8,18,height-8))
        for offset in (0,-18,18,-36,36):
            candidate = ly+offset
            if 16<=candidate<=height-8 and all(
                abs(candidate-py)>=17 or lx+size+6<px or px+span+6<lx
                for px,py,span in occupied
            ):
                ly = candidate
                break
        occupied.append((lx,ly,size))
        if abs(ly-(yi-8))>8:
            link = lx-3 if lx>xi else lx+size+3
            cv2.line(out,(xi,yi),(link,ly-4),accent,1,cv2.LINE_AA)
        text_at(out,label,lx,ly,.46,accent)


def draw_thread(out,mode,origin,point,length_limit,now,opacity):
    if opacity<=.01:
        return
    start,end = np.float32(origin),np.float32(point)
    delta = end-start
    span = float(np.linalg.norm(delta))
    if span<1:
        return
    end = start+delta*min(1.,length_limit/span)
    if end[0]<start[0]:
        start,end = end,start
    span = min(span,length_limit)
    unit = (end-start)/span
    across = np.float32((-unit[1],unit[0]))
    a,b = tuple(np.rint(start).astype(int)),tuple(np.rint(end).astype(int))
    line = tuple(round(value*(.55+.45*opacity)) for value in YELLOW)
    cv2.line(out,a,b,DARK,3,cv2.LINE_AA)
    cv2.line(out,a,b,line,1,cv2.LINE_AA)

    masks = ticker_mask(mode)
    offset,columns = strand_columns(mode,span,now)
    if not len(columns):
        return
    padding = masks[0].shape[0]+4
    lo = np.maximum(np.floor(np.minimum(start,end)-padding).astype(int),0)
    hi = np.minimum(np.ceil(np.maximum(start,end)+padding).astype(int),(out.shape[1],out.shape[0]))
    x,y = lo
    width,height = hi-lo
    if width<1 or height<1:
        return
    pos = start + unit*offset - across*(masks[0].shape[0]+1) - lo
    transform = np.column_stack((unit,across,pos)).astype(np.float32)
    area = out[y:y+height,x:x+width]
    for mask,color in zip(masks,(DARK,YELLOW)):
        strip = mask[:,columns]
        weight = cv2.warpAffine(strip,transform,(width,height),flags=cv2.INTER_LINEAR)
        alpha = np.float32(weight[:,:,None])*(opacity/255.)
        area[:] = np.uint8(np.float32(area)*(1-alpha)+np.float32(color)*alpha)


@lru_cache(maxsize=5)
def handheld_card(mode):
    image = np.zeros((191,265,3),np.uint8)
    study_card(image,mode,5,5,small=True)
    return image[5:186,5:260]


def floating_card(out,mode,anchor,scale,opacity=1.,at_center=False):
    card = handheld_card(mode)
    w,h = max(2,round(card.shape[1]*scale)),max(2,round(card.shape[0]*scale))
    x = int(np.clip(anchor[0]-w*.5,0,out.shape[1]-w))
    y = int(np.clip(anchor[1]-(h*.5 if at_center else h+11),0,out.shape[0]-h))
    patch = cv2.resize(card,(w,h),interpolation=cv2.INTER_AREA)
    area = out[y:y+h,x:x+w]
    cv2.addWeighted(patch,opacity,area,1-opacity,0,dst=area)


def draw_insertion(out,interaction,now,duration):
    if interaction.card and interaction.point:
        progress = interaction.progress
        draw_thread(out,interaction.card,interaction.origin,interaction.point,
                    interaction.pull_length+min(12.,float(np.linalg.norm(interaction.grab_offset))),
                    now-interaction.grabbed_at,1-progress)
        if progress>0:
            floating_card(out,interaction.card,interaction.point,.22+.68*progress, min(1.,progress*2.8))
        if progress==1. and interaction.target is not None:
            color = YELLOW if interaction.valid_drop else (92,103,104)
            cv2.polylines(out,[np.rint(interaction.target).astype(np.int32)],True,color,1,cv2.LINE_AA)
            if interaction.valid_drop:
                x,y = np.rint(interaction.point).astype(int)
                cv2.circle(out,(x,y),8,YELLOW,1,cv2.LINE_AA)
    if interaction.inserted:
        mode,source,target,stamp = interaction.inserted
        t = (now-stamp)/duration
        if 0<=t<1:
            shape = t*t*(3-2*t)
            point = tuple(a+(b-a)*shape for a,b in zip(source,target))
            floating_card(out,mode,point,.86*(1-shape)+.08,1-t,at_center=True)
            x,y = tuple(map(round,target))
            cv2.circle(out,(x,y),round(5+33*t),tuple(round(v*(1-t)) for v in YELLOW),1,cv2.LINE_AA)


def onCook(scriptOp):
    root = scriptOp.parent()
    now = monotonic()
    pixels = scriptOp.inputs[0].numpyArray(delayed=True)
    if pixels is None:
        return
    out = np.uint8(np.clip(pixels[::-1,:,:3]*255,0,255))
    eye = eye_receiver.get(neon_eye_urls(root,now))
    mode = root.par.Realitycase.eval()
    video_panel(out,eye,19,47,246,142,'NEON / EYE CAMERAS','Waiting for Neon eyes')
    study_card(out,mode,902,344,brain=get_brain_preview(root,mode))
    tracking = root.op('mask_camera_callbacks').module
    interaction = tracking.reality_gesture
    draw_fingertips(out,interaction.menu)
    draw_insertion(out,interaction,now,tracking.INSERT_ANIMATION)
    displayed_mode = interaction.card if interaction.progress>0. else mode
    symptom_panel(out,displayed_mode)
    if tracking.rotation_hold is not None:
        x,y = tracking.rotation_hold
        text_at(out,'ROTATE HOLD',int(np.clip(x+12,8,out.shape[1]-112)),
                int(np.clip(y-9,15,out.shape[0]-8)),.43,YELLOW)
    if mode!='reference':
        text_at(out,'Research atlas  /  Simulated perception',902,646,.40,DIM)
    scriptOp.copyNumpyArray(np.ascontiguousarray(out[::-1]))
