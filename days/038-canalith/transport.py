import cv2
from time import monotonic
reset_until=0.
down=False
hover=-1
def layout(r):
    p=r.par
    b=r.op('balance').module
    yield 'left','LEFT',450,523
    yield 'move','PAUSE' if b.running else ('REPLAY' if b.progress>=1 else 'RESUME' if b.progress>0 and b.demo and not b.manual else 'AUTO'),532,680
    yield 'right','RIGHT',689,762
    yield 'play','MUTE' if p.Playtones.eval() else 'AUDIO',771,847
def action(r,key):
    global reset_until
    if key in ('left','right','move'):r.op('balance').module.control(key)
    if key=='reset':
        r.par.Playtones=False
        r.store('paused',False)
        audio=r.op('stereo_source').module
        audio.pos=0
        audio.phase=0.
        audio.origin=None
        audio.samples.fill(0)
        audio.history.clear()
        audio.delay_lines[:]=[None,None]
        audio.last_filters[:]=[None,None]
        r.op('stereo_stimulus').store('levels',(0.,)*14)
        r.op('dual_scope').module.meters[:]=[0.,0.]
        waves=r.op('sound_waves').module
        waves.hands[:]=[None,None]
        waves.power[:]=[0.,0.]
        hand=r.op('hand_callbacks').module
        hand.explode=hand.SkullExplodeGesture()
        r.par.Reset.pulse()
        f=r.op('features_source').module
        f.archive.clear()
        f.serial=0
        f.gate=f.CaptureGate()
        r.par.Slicedepth=0.
        r.op("balance").module.reset()
        reset_until=monotonic()+.8
    if key=='free':
        m=r.op('balance').module
        if m.demo or m.armed:m.reset()
        else:m.control('head')
    if key=='record':
        r.par.Record=not r.par.Record.eval()
    if key=='play':
        r.store('paused',bool(r.par.Playtones.eval()))
        r.par.Playtones=not r.par.Playtones.eval()
def tick(r):
    global down,hover
    panel=r.parent().panel
    x,y=float(panel.u)*1280,(1-float(panel.v))*720
    hover=next((key for key,l,a,b in layout(r) if a<=x<b and 635<=y<678 and panel.inside),None)
    if panel.inside and 1152<=x<1266 and 15<=y<55:hover='record'
    if panel.inside and 1152<=x<1266 and 67<=y<107:hover='reset'
    if panel.inside and 1152<=x<1266 and 119<=y<159:hover='free'
    held=bool(panel.lselect)
    if held and not down and panel.inside and 440<=x<=840 and 596<=y<=623:hover='scrub'
    if held and not down and hover:action(r,hover)
    if held and (hover=='scrub' or getattr(tick,'drag',False)):
        tick.drag=True
        r.op('balance').module.seek((x-450)/380.)
    if not held:tick.drag=False
    down=held
def draw(img,r):
    p=r.par;k=img.shape[1]/1280
    done=monotonic()<reset_until
    a,b=(round(1152*k),round(67*k)),(round(1266*k),round(107*k))
    cv2.rectangle(img,a,b,(28,99,88,255) if done else (24,32,43,255),-1)
    cv2.rectangle(img,a,b,(255,255,255,255) if hover=='reset' else (156,171,183,255),1)
    label='READY' if done else 'RESET'
    font=cv2.FONT_HERSHEY_SIMPLEX
    thick=max(1,round(1.5*k))
    width=cv2.getTextSize(label,font,.56*k,thick)[0][0]
    cv2.putText(img,label,(round(1209*k-width/2),round(93*k)),font,.56*k,(232,242,250,255),thick,cv2.LINE_AA)
    free=r.op('balance').module.demo or r.op('balance').module.armed
    a,b=(round(1152*k),round(119*k)),(round(1266*k),round(159*k))
    cv2.rectangle(img,a,b,(25,110,114,255) if free else (24,32,43,255),-1)
    cv2.rectangle(img,a,b,(255,255,255,255) if hover=='free' else (156,171,183,255),1)
    cv2.putText(img,'LIVE' if free else 'HEAD',(round(1185*k),round(145*k)),font,.56*k,(232,242,250,255),thick,cv2.LINE_AA)
    recording=bool(p.Record.eval())
    color=(244,68,68,255) if recording else (24,32,43,255)
    cv2.rectangle(img,(round(1152*k),round(15*k)),(round(1266*k),round(55*k)),color,-1)
    cv2.rectangle(img,(round(1152*k),round(15*k)),(round(1266*k),round(55*k)),(255,255,255,255) if hover=='record' else (156,171,183,255),1)
    if recording:cv2.rectangle(img,(round(1168*k),round(29*k)),(round(1180*k),round(41*k)),(255,255,255,255),-1)
    else:cv2.circle(img,(round(1174*k),round(35*k)),round(6*k),(255,79,79,255),-1,cv2.LINE_AA)
    cv2.putText(img,'STOP' if recording else 'REC',(round(1191*k),round(42*k)),cv2.FONT_HERSHEY_SIMPLEX,.59*k,(255,255,255,255),max(1,round(1.5*k)),cv2.LINE_AA)
    for key,label,a,b in layout(r):
        x,y,w,h=round(a*k),round(635*k),round((b-a)*k),round(43*k)
        state=r.op('balance').module
        active=key=='move' or (key=='play' and p.Playtones.eval()) or (key==('right' if state.ear else 'left'))
        col={'move':(255,198,78,255),'left':(255,169,82,255),'right':(80,192,255,255),'play':(255,186,111,255)}.get(key,(117,229,204,255))
        bg=col if active else ((50,79,88,255) if hover==key else (13,29,39,255))
        cv2.rectangle(img,(x,y),(x+w,y+h),bg,-1)
        cv2.rectangle(img,(x,y),(x+w,y+h),(255,255,255,255) if hover==key else col if active else (61,87,96,255),1)
        font=cv2.FONT_HERSHEY_SIMPLEX
        scale=(.69 if key in ('plus','minus') else .49)*k
        tw,th=cv2.getTextSize(label,font,scale,1)[0]
        cv2.putText(img,label,(x+(w-tw)//2,y+(h+th)//2),font,scale,(8,24,32,255) if active else (225,241,245,255),1,cv2.LINE_AA)
