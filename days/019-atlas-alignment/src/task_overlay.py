"""Small stimulus strip shared by the live task and demo."""
def draw_task(img,root):
    task=root.op('features').par.callbacks.eval().module.saccade_task
    if task.mode=='Off':
        return
    h,w=img.shape[:2]
    k=min(w/960,h/540)
    center=w//2
    half=round(w*.14)
    y=round(h*.126)
    cyan=(134,234,247,255)
    white=(246,249,255,255)
    amber=(255,167,75,255)
    cv2.rectangle(img,(center-half-22,y-38),(center+half+22,y+20),(9,15,21,220),-1)
    status=('Demo  ' if task.mode=='Demo' else '')+task.condition.upper()
    status+='   Look at target' if task.condition=='Pro' else '   Look opposite target'
    target=0
    if task.phase=='calibration':
        target=task.side
        status='Calibration   Hold gaze on the cross'
    elif task.phase=='target':
        target=task.side
    if task.result:
        status+='   '+task.result.upper()
        if task.latency is not None and task.mode!='Demo':
            status+=f' {task.latency} ms'
    font=cv2.FONT_HERSHEY_SIMPLEX
    size=.34*k
    extent,_=cv2.getTextSize(status,font,size,1)
    cv2.putText(img,status,(center-extent[0]//2,y-22),font,size,white,1,cv2.LINE_AA)
    x=center+target*half
    if task.phase=='target':
        cv2.circle(img,(x,y),max(3,round(5*k)),amber,-1,cv2.LINE_AA)
    else:
        d=max(4,round(6*k))
        cv2.line(img,(x-d,y),(x+d,y),white,1,cv2.LINE_AA)
        cv2.line(img,(x,y-d),(x,y+d),white,1,cv2.LINE_AA)
    if task.xy and task.phase in ('fixation','target'):
        x=round(center+np.clip(task.xy[0]/.28,-1.1,1.1)*half)
        cy=round(y+13-np.clip(task.xy[1]/.28,-.3,.3)*10)
        cv2.circle(img,(x,cy),max(2,round(2.5*k)),cyan,1,cv2.LINE_AA)
