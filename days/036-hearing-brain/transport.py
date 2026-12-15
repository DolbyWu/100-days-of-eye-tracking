import cv2
down=False
hover=-1
def layout(p):
    yield 'play','PAUSE' if p.Playtones.eval() else 'PLAY',576,704
def action(r,key):
    if key=='play':
        r.store('paused',bool(r.par.Playtones.eval()))
        r.par.Playtones=not r.par.Playtones.eval()
def tick(r):
    global down,hover
    panel=r.parent().panel
    x,y=float(panel.u)*1280,(1-float(panel.v))*720
    hover=next((key for key,l,a,b in layout(r.par) if a<=x<b and 635<=y<678 and panel.inside),None)
    held=bool(panel.lselect)
    if held and not down and hover:action(r,hover)
    down=held
def draw(img,r):
    p=r.par;k=img.shape[1]/1280
    pair,stamp=r.fetch('hand_pair',(((0.,0.),(0.,0.)),0.))
    for i,(gain,angle) in enumerate(pair):
        if __import__('time').monotonic()-stamp>.26:gain=0
        label=('R   ' if i else 'L   ')+(f'{gain:.0%}   {angle:+.0f} deg' if gain else 'OFF')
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
            cv2.putText(img,('R' if i else 'L')+'   /   '+status,(round((985 if i else 205)*k),round(218*k)),cv2.FONT_HERSHEY_SIMPLEX,.5*k,color,1,cv2.LINE_AA)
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
