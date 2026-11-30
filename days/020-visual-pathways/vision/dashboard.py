dashboard_clock=None
dashboard_seen=-1e9

def draw_vision_dashboard(img,r,now):
    global dashboard_clock,dashboard_seen
    h,w=img.shape[:2]
    osc=r.op('neon')
    packet={c.name:c.eval() for c in osc.chans()}
    mock=r.par.Mock.eval()
    module=r.op('features_source').module
    if mock:
        packet=module.demo(absTime.seconds)
    clock=packet.get('clock')
    if clock is not None and clock!=dashboard_clock:
        dashboard_clock,dashboard_seen=clock,now
    live=mock or now-dashboard_seen<.55
    valid=live and packet.get('valid')==1
    def value(name,digits=2,gaze=False):
        v=packet.get(name)
        return f'{v:.{digits}f}' if live and (valid or not gaze) and v is not None and np.isfinite(v) else '–'
    def pair(a,b):
        return value(a,gaze=True)+' / '+value(b,gaze=True)
    engine=module.engine
    state=engine.event if engine else ''
    if engine and now<engine.flash_until:
        state='blink'
    columns=[
        ('PUPIL L/R',pair('pupil_l','pupil_r'),'Delta '+value('pupil_delta',gaze=True)),
        ('GAZE X/Y',pair('gx','gy'),'Speed '+value('speed',gaze=True)),
        ('BLINKS',value('blink',0),'Fixations '+value('fixation',0)),
        ('STATE',state.replace('_',' ').title() or 'Idle' if live else 'Offline',
         'Saccades '+value('saccade',0)),
    ]
    width=round(w*.39)
    height=max(44,round(h*.102))
    x=w-width-max(10,round(w*.018))
    y=h-height-max(18,round(h*.038))
    r.store('vision_dashboard_top',y/h)
    cv2.rectangle(img,(x,y),(x+width,y+height),(10,20,27,244),-1)
    cv2.line(img,(x,y),(x+width,y),(101,186,195,255),1,cv2.LINE_AA)
    scale=w/1280
    for i,(label,main,detail) in enumerate(columns):
        left=x+round(i*width/4)
        if i:
            cv2.line(img,(left,y+7),(left,y+height-7),(53,80,92,255),1,cv2.LINE_AA)
        for line,at,font,color in [
            (label,.27,.40,(143,214,221,255)),
            (main,.60,.56,(247,251,252,255)),
            (detail,.84,.37,(208,225,227,255)),
        ]:
            text=line.replace('–','--')
            max_width=width/4-14
            actual=cv2.getTextSize(text,0,font*scale,1)[0][0]
            size=font*scale*min(1,max_width/max(1,actual))
            cv2.putText(img,text,(left+round(7*scale),y+round(height*at)),0,size,color,1,cv2.LINE_AA)
