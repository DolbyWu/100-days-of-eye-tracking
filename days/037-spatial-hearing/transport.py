import cv2
from time import monotonic
reset_until=0.
down=False
hover=-1
def layout(p):
    yield 'play','PAUSE' if p.Playtones.eval() else 'PLAY',576,704
def action(r,key):
    global reset_until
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
        reset_until=monotonic()+.8
    if key=='record':
        r.par.Record=not r.par.Record.eval()
    if key=='play':
        r.store('paused',bool(r.par.Playtones.eval()))
        r.par.Playtones=not r.par.Playtones.eval()
def tick(r):
    global down,hover
    panel=r.parent().panel
    x,y=float(panel.u)*1280,(1-float(panel.v))*720
    hover=next((key for key,l,a,b in layout(r.par) if a<=x<b and 635<=y<678 and panel.inside),None)
    if panel.inside and 1152<=x<1266 and 15<=y<55:hover='record'
    if panel.inside and 1152<=x<1266 and 67<=y<107:hover='reset'
    held=bool(panel.lselect)
    if held and not down and hover:action(r,hover)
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
    recording=bool(p.Record.eval())
    color=(244,68,68,255) if recording else (24,32,43,255)
    cv2.rectangle(img,(round(1152*k),round(15*k)),(round(1266*k),round(55*k)),color,-1)
    cv2.rectangle(img,(round(1152*k),round(15*k)),(round(1266*k),round(55*k)),(255,255,255,255) if hover=='record' else (156,171,183,255),1)
    if recording:cv2.rectangle(img,(round(1168*k),round(29*k)),(round(1180*k),round(41*k)),(255,255,255,255),-1)
    else:cv2.circle(img,(round(1174*k),round(35*k)),round(6*k),(255,79,79,255),-1,cv2.LINE_AA)
    cv2.putText(img,'STOP' if recording else 'REC',(round(1191*k),round(42*k)),cv2.FONT_HERSHEY_SIMPLEX,.59*k,(255,255,255,255),max(1,round(1.5*k)),cv2.LINE_AA)
    pair,stamp=r.fetch('hand_pair',(((0.,0.),(0.,0.)),0.))
    for i,(gain,angle) in enumerate(pair):
        if __import__('time').monotonic()-stamp>.26 or not r.fetch('connected',(False,False))[i]:gain=0
        az,el=r.op('stereo_stimulus').fetch('direction',((0.,0.),)*2)[i]
        label=('R   ' if i else 'L   ')+(f'{gain:.0%}   {az:+.0f} / {el:+.0f}' if gain else 'OFF')
        col=(78,203,255,255) if i else (255,166,73,255)
        cv2.putText(img,label,(round((420+370*i)*k),round(142*k)),cv2.FONT_HERSHEY_SIMPLEX,.44*k,col,1,cv2.LINE_AA)
    wear=r.fetch('wear',(-1,-1))
    tag='PREVIEW' if p.Earpreview.eval()!='auto' else 'AIRPODS'
    msg=tag+'    L '+('IN' if wear[0]==1 else 'OUT' if wear[0]==0 else '--')+'    R '+('IN' if wear[1]==1 else 'OUT' if wear[1]==0 else '--')
    cv2.putText(img,msg,(round(1010*k),round(165*k)),cv2.FONT_HERSHEY_SIMPLEX,.41*k,(144,219,206,255),1,cv2.LINE_AA)
    for i in (0,1):
        status=r.fetch('detached'+str(i),'')
        if status:
            color=(78,203,255,255) if i else (255,166,73,255)
            cv2.putText(img,('R' if i else 'L')+' / '+r.fetch('posmode'+str(i),'HOLD')+' + '+status,(round((920 if i else 95)*k),round(228*k)),cv2.FONT_HERSHEY_SIMPLEX,.5*k,color,1,cv2.LINE_AA)
    for key,label,a,b in layout(p):
        x,y,w,h=round(a*k),round(635*k),round((b-a)*k),round(43*k)
        active=(key=='hand' and p.Handaudio.eval()) or key==p.Soundmode.eval() or key=='play'
        col={'left':(255,169,82,255),'right':(80,192,255,255),'play':(255,186,111,255)}.get(key,(117,229,204,255))
        bg=col if active else ((50,79,88,255) if hover==key else (13,29,39,255))
        cv2.rectangle(img,(x,y),(x+w,y+h),bg,-1)
        cv2.rectangle(img,(x,y),(x+w,y+h),(255,255,255,255) if hover==key else col if active else (61,87,96,255),1)
        font=cv2.FONT_HERSHEY_SIMPLEX
        scale=(.69 if key in ('plus','minus') else .49)*k
        tw,th=cv2.getTextSize(label,font,scale,1)[0]
        cv2.putText(img,label,(x+(w-tw)//2,y+(h+th)//2),font,scale,(8,24,32,255) if active else (225,241,245,255),1,cv2.LINE_AA)
