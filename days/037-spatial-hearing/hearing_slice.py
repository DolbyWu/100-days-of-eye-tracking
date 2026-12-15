# Keep only serializable values in each pre-blink snapshot.
def hearing_snapshot(root):
    p=root.par
    flags=root.fetch('connected',(False,False))
    levels=root.op('stereo_stimulus').fetch('levels',(0.,)*14)
    return dict(visible=[bool(p.Hearing.eval() and side.eval()) for side in (p.Left,p.Right)],
                attached=list(map(bool,flags)),mirror=bool(p.Mirrorhead.eval()),
                levels=[float(v) if flags[j%2] and p.Playtones.eval() else 0. for j,v in enumerate(levels)],
                routes=bool(p.Routes.eval()),vest=bool(p.Vestibular.eval()),
                intensity=float(p.Intensity.eval()),projection='frontal model overlay')

_hearing_masks={}
def hearing_masks():
    if _hearing_masks:return _hearing_masks
    folder=Path(project.folder)
    paths=sorted((folder/'ear').glob('*.obj'))+sorted((folder/'pinna').glob('*.obj'))
    for path in paths:
        if 'solo' in path.stem:continue
        vertices=[];faces=[]
        for line in path.read_text().splitlines():
            if line.startswith('v '):vertices.append(list(map(float,line.split()[1:4])))
            if line.startswith('f '):faces.append([int(v.split('/')[0])-1 for v in line.split()[1:]])
        pts=np.rint(np.asarray(vertices)[:,:2]*[-133,-113]+[127.5,104]).astype(np.int32)
        mask=np.zeros((204,256),np.uint8)
        cv2.polylines(mask,[pts[f] for f in faces],True,255,1,cv2.LINE_AA)
        _hearing_masks[path.stem]=mask
    return _hearing_masks

def draw_hearing(tile,s):
    if not s or not any(s['visible']) or not s['intensity']:return
    light=np.zeros((204,256,3),np.float32)
    for key,mask in hearing_masks().items():
        side=int(key.startswith('R'))
        if not s['visible'][side]:continue
        outer=len(key)==1 or key.endswith('_link')
        if outer and not s['attached'][side]:continue
        vest='Vestibular' in key or 'Vestibule' in key
        if vest and not s['vest'] or 'schematic' in key and not s['routes']:continue
        stage=next((i for i,k in enumerate(('Cochlea.','nerve','nucleus','schematic','colliculus','geniculate','temporal')) if k in key),0)
        level=0 if vest else s['levels'][stage*2+side]
        color=(34,179,255) if side else (255,129,34)
        if vest:color=(23,205,196)
        if key.endswith('_Cochlea'):color=(255,192,79)
        m=mask if s['mirror'] else mask[:,::-1]
        intensity=min(1.,(.34+.92*level)*s['intensity'])
        np.maximum(light,m[:,:,None]*(np.float32(color)*intensity/255.),out=light)
    halo=cv2.GaussianBlur(light,(0,0),2.3)
    base=tile[:204,:,:3]
    base[:]=np.clip(base*(1-.78*np.max(light,axis=2,keepdims=True)/255)+light+.38*halo,0,255)
    cv2.putText(tile,'FRONTAL OVERLAY',(7,13),cv2.FONT_HERSHEY_SIMPLEX,.30,(171,191,200,255),1,cv2.LINE_AA)
