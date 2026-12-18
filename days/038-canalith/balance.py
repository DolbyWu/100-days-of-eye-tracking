"""Illustrative, non-diagnostic vestibular response in a head-fixed frame."""
import cv2
import numpy as np
from time import monotonic
from math import sin,cos,exp
demo=False
armed=False
reference=None
steps=('TURN HEAD','LIE BACK','TURN ACROSS','ROLL TO SIDE','SIT UP')
stops=(0.,.14,.34,.54,.76,1.)
ear=1
progress=0.
running=False
gold=(255,193,65)

def seek(t):
    global progress,running,demo,armed,manual
    armed=False;manual=False;demo=True
    running=False
    progress=max(0.,min(1.,float(t)))

def control(key):
    global ear,running,demo,armed,reference,manual,progress
    armed=False;manual=False;reference=None
    if key=='head':
        reset()
        armed=True
        return
    if key in ('left','right'):
        ear=int(key=='right')
        reset()
    elif key=='move':
        if not demo or progress>=1:seek(0.)
        running=not running

def smooth(x):
    x=max(0.,min(1.,x))
    return x*x*(3.-2.*x)

# Virtual demonstration only. Use a compressed time scale and a diagram of the torso.
def epley(t,sign):
    a=smooth(t/.12)
    b=smooth((t-.15)/.14)
    c=smooth((t-.35)/.14)
    d=smooth((t-.55)/.14)
    e=smooth((t-.77)/.18)
    pitch=(108*b-18*d)*(1-e)
    yaw=sign*(-45*a+90*c)*(1-e)
    return (pitch,yaw,sign*90*d*(1-e))

def transport(t):
    return .23*smooth((t-.16)/.16)+.32*smooth((t-.36)/.16)+.30*smooth((t-.56)/.16)+.15*smooth((t-.78)/.15)

colors=((74,224,218),(251,172,80),(178,143,255))
white=(223,238,246)
muted=(125,154,172)
def reset():
    global last,start,source,center,pose,flow,phase,stones,velocity,trace
    global anchor,offset
    global demo,armed,reference,manual,progress,running,stage_id,hold,axes,visible,raised,action
    demo=armed=running=False
    reference=None
    manual=False
    global roll_ok,crystal,speed,route
    route=None
    roll_ok=False
    crystal=speed=0.
    axes=np.array([.5,0.,.5])
    stage_id=0
    hold=raised=0.
    visible=[False,False]
    action=0
    progress=0.
    anchor=None
    offset=np.zeros(2)
    last=start=monotonic()
    source=None
    center=pose=np.zeros(3)
    flow=np.zeros((2,3));phase=flow.copy()
    stones=np.zeros(2);velocity=stones.copy()
    trace=np.zeros((160,3))
reset()
def toggle():
    global demo
    reset()

def step(r,now):
    global last,source,center,pose,flow,phase,stones,velocity
    dt=max(.002,min(.06,now-last));last=now
    imu=r.fetch('balance_imu',None)
    cam,ts=r.fetch('face_pose',((0,0,0),0))
    acc=(0,0,0)
    global progress,running
    if manual:
        src='HANDS'
        angles=(axes[1]*108,axes[0]*270-135,axes[2]*180-90)
    elif demo:
        if running:
            progress=min(1.,progress+dt/9.)
            if progress>=1.:running=False
        src='VIRTUAL'
        t=progress
        sign=2*ear-1
        angles=epley(t,sign)
    elif imu and now-imu[3]<.25:
        angles,acc,side,_=imu
        src='AIRPODS '+('L' if side==1 else 'R')
    elif now-ts<.35:
        src='CAMERA';angles=cam
    else:src='WAITING';angles=(0,0,0)
    if source!=src:
        center=np.asarray(angles) if src not in ('VIRTUAL','HANDS') else np.zeros(3)
        pose=np.zeros(3);flow.fill(0);source=src
    target=(np.asarray(angles)-center+180)%360-180
    delta=(target-pose)*(1-exp(-dt/(.115 if src=='CAMERA' else .044)))
    pose=pose+delta
    pose=np.where(np.abs(target-pose)<1e-6,target,pose)
    p,y,z=delta
    # Horizontal and reciprocal vertical canal pairs. Damped relative fluid motion.
    a,b=(p+z)*.707,(p-z)*.707
    flow=flow*exp(-dt/.32)-np.array([[y,a,-b],[-y,b,-a]])*.052
    phase=(phase+flow*dt*.74)%1
    tilt=np.sin(np.radians(pose[[2,0]]))+np.asarray(acc[:2])*.55
    velocity+=(np.clip(tilt,-1,1)-stones)*dt*95
    velocity*=exp(-dt*9)
    stones+=velocity*dt
    trace[:-1]=trace[1:];trace[-1]=pose
    return src

# Three oblique loops share a vestibule. Perspective is exaggerated for legibility.
u=np.linspace(0,2*np.pi,120,endpoint=False)
loops=[]
for a,b in [((116,16,0),(0,32,90)),((55,-122,33),(57,19,-36)),((-56,-90,-27),(41,-36,50))]:
    loops.append(.5*(1-np.cos(u[:,None]))*np.array(a)+np.sin(u[:,None])*np.array(b))
def target_axes(n):
    p,y,z=epley(stops[min(n+1,5)],2*ear-1)
    return np.array([(y+135)/270,p/108,(z+90)/180])

def hand_goal(ends,z):
    # In screen pixels, up is negative. Positive roll raises the right hand.
    dx=abs(ends[1][0]-ends[0][0])
    if dx<=.16*720:return None
    tilt=0 if abs(z-.5)<.001 else np.sign(z-.5)*(4+42*abs(z-.5))
    dy=dx*np.tan(np.radians(tilt))
    mid=np.clip(.5*(ends[0][1]+ends[1][1]),45+abs(dy)/2,675-abs(dy)/2)
    return [(ends[0][0],mid+dy/2),(ends[1][0],mid-dy/2)]

def guide_input(r,now,dt):
    global demo,progress,armed,running,reference,manual,stage_id,hold,visible,raised,action
    hands,t=r.fetch('pinch_points',((None,None),0.))
    if now-t>.24:hands=(None,None)
    visible=[v is not None for v in hands]
    if armed:
        if source in ('WAITING',None):
            reference=None
        elif reference is None or reference[0]!=source:
            reference=(source,pose.copy())
        elif np.max(np.abs(pose-reference[1]))>4.:
            armed=False;running=True;demo=True;progress=0.
        return
    if not manual:
        if demo:return
        raised=raised+dt if visible[0] else 0.
        if raised<.16:return
        demo=manual=True
    if stage_id==5:return
    global roll_ok,route
    if action==3:
        hold+=dt
        if hold>=.6:
            stage_id+=1
            progress=stops[stage_id]
            action=0
            hold=0.
            route=None
        return
    target=target_axes(stage_id)
    roll_ok=False
    value=None
    if action<2:
        if visible[action]:
            value=np.clip((hands[action][2]-.12)/1.18,0.,1.)
    elif all(visible):
        left,right=hands
        dx=abs(right[0]-left[0])*16/9
        if dx>.16:
            angle=np.degrees(np.arctan2(right[1]-left[1],dx))
            value=.5+.5*np.sign(angle)*np.clip((abs(angle)-4.)/21.,0.,1.)
            roll_ok=True
    if value is None:
        hold=0.
        route=None
    else:
        axes[action]+=(value-axes[action])*(1-exp(-dt/.074))
        tol=(.052,.078,.073)[action]
        aligned=max(abs(value-target[action]),abs(axes[action]-target[action]))<=tol
        hold=hold+dt if aligned else 0.
        if hold>=.48:
            axes[action]=target[action]
            action+=1
            hold=0.
            route=None
    fraction=min(.99,(action+hold/.48)/3.)
    progress=stops[stage_id]+(stops[stage_id+1]-stops[stage_id])*fraction

def update_head(r):
    global anchor,offset
    now=monotonic()
    dt=max(.002,min(.06,now-last))
    guide_input(r,now,dt)
    step(r,now)
    face,ts=r.fetch('face_center',((.5,.5),0))
    target=np.zeros(2)
    if not demo and now-ts<.35:
        if anchor is None:anchor=np.asarray(face)
        target=np.clip((np.asarray(face)-anchor)*[3.2,2.1],[-.50,-.26],[.50,.26])
    target=np.nan_to_num(target)
    offset+=(target-offset)*(1-exp(-dt/.085))
    # Subnormal transform values blank both Render TOPs on macOS.
    offset=np.where(np.abs(target-offset)<1e-7,target,offset)
    offset[np.abs(offset)<1e-7]=0.
    p,y,z=pose if demo else np.clip(pose,[-42,-65,-50],[42,65,50])
    node=r.op('anatomy_transform')
    for key,val in zip(('rx','ry','rz','tx','ty'),(-p,y,-z,*offset)):
        value=float(val) if np.isfinite(val) and abs(val)>1e-8 else 0.
        getattr(node.par,key).val=value
        getattr(r.op("solid_skull").par,key).val=value

    goal=r.op('goal_skull')
    target=target_axes(stage_id)
    for key,value in zip(('rx','ry','rz'),(-108*target[1],270*target[0]-135,90-180*target[2])):
        getattr(goal.par,key).val=float(value)
    r.op('mirror_anatomy').par.vec0valuez=float(.88 if manual and stage_id<5 else 0.)
    r.op('mirror_anatomy').par.vec0valuew=float(manual and action==3)
    # Project world gravity into the local canal. A stage spring keeps the
    # illustration on its scripted route instead of implying clinical accuracy.
    global crystal,speed
    a,b,c=np.radians([-p,y,-z])
    gravity=np.array([-sin(c)*cos(b)-cos(c)*sin(a)*sin(b),-cos(c)*cos(a),-sin(c)*sin(b)+cos(c)*sin(a)*cos(b)])
    idx=int((.285+.715*crystal)*119)
    tangent=loops[2][(idx+1)%120]-loops[2][idx]
    tangent*=np.array([2*ear-1,-1.,1.])
    pull=float(gravity@tangent/max(1e-5,np.linalg.norm(tangent)))
    # The final descent is gated by the last pose, including its dwell.
    aim=1. if progress>=1. else .79*transport(progress)
    speed+=(55*(aim-crystal)+pull*2.8*sin(np.pi*aim)-12*speed)*dt
    crystal=float(np.clip(crystal+speed*dt,0.,1.))
    if progress<1.:crystal=min(.80,crystal)
    if progress>=1 and crystal>.98:crystal=1.;speed=0.

def draw(img,r):
    now=monotonic()
    src=source or 'WAITING'
    k=img.shape[1]/1280
    def xy(x,y):return round(x*k),round(y*k)
    def col(c,v=1.):return tuple(min(255,int(i*v)) for i in c)+(255,)
    def text(s,x,y,c=muted,f=.45):
        cv2.putText(img,s,xy(x,y),cv2.FONT_HERSHEY_SIMPLEX,k*f,col(c),max(1,round(k)),cv2.LINE_AA)
    def line(a,b,c,w=1):cv2.line(img,xy(*a),xy(*b),col(c),max(1,round(k*w)),cv2.LINE_AA)
    def dot(a,size,c):cv2.circle(img,xy(*a),max(1,round(k*size)),col(c),-1,cv2.LINE_AA)
    text('038   /   EPLEY MANEUVER',36,43,white,.64)
    text('HEAD   /   '+src,36,72,colors[0])
    text('SIMULATION  /  NOT CLINICAL GUIDANCE',450,34,white,.44)
    landed=progress>=1 and crystal>=1
    current=min(4,stage_id) if manual else sum(progress>=q for q in (.15,.35,.55,.77))
    for j,name in enumerate(steps):
        x=78+j*158
        active=j==current and progress<1
        done=j<current or progress>=1
        c=gold if active else colors[0] if done else muted
        cv2.rectangle(img,xy(x,96),xy(x+150,134),col((11,21,31)), -1)
        line((x,133),(x+150,133),c,3 if active else 1)
        text('0'+str(j+1),x+12,121,c,.50)
        text(name,x+40,120,c,.416)

    p,y,z=pose
    if demo:
        stage=current
        label=('SEATED TURN','RECLINE','TURN ACROSS','SIDE ROLL','SIT UP')[stage]
        text('0%d / 05     %s'%(stage+1,label),475,82,gold,.55)
    # Oblique figure. The face follows both rotation axes while the trunk rolls
    # only for the side-lying phase. Everything is projected in the same frame.
    line((895,113),(1120,113),(72,101,122),3)
    lean=np.radians(np.clip(p*90/108,0,90))
    turn=np.radians(y)
    roll=np.radians(z)
    hip=np.array([997.,94.])
    up=np.array([sin(lean),-cos(lean)])
    forward=np.array([-.84*cos(lean),-.91*sin(lean)])
    across=np.array([.53,-.24])
    lateral=across*cos(roll)-forward*sin(roll)
    chest=hip+up*49
    head=chest+up*24
    for sign in (-1,1):
        tone=(95,137,165) if sign<0 else (208,232,244)
        knee=hip+[-48.,2.]+sign*lateral*9
        foot=knee+[-38*sin(lean),25*cos(lean)]+sign*lateral*4
        line(hip+sign*lateral*8,knee,tone,7)
        line(knee,foot,tone,6)
        line(foot,foot+[-8,-2],tone,5)
    line(hip,chest,white,15)
    line(chest,head,muted,6)
    for sign in (-1,1):
        shoulder=chest+sign*lateral*17
        elbow=shoulder-up*24+forward*5
        wrist=hip+sign*lateral*12+forward*11
        tone=(56,120,146) if sign<0 else colors[0]
        line(chest,shoulder,tone,6)
        line(shoulder,elbow,tone,5)
        line(elbow,wrist,tone,4)
        dot(wrist,3,white)
    dot(head,13,gold)
    face=forward*cos(turn+roll)+across*sin(turn+roll)
    nose=head+face*18
    line(head,nose,(255,220,142),5)
    dot(head+face*9+up*3,2,(15,27,32))
    line(nose,nose+face*11,gold,2)
    text('BODY  /  HEAD',1009,139,white,.36)
    for j,(label,v) in enumerate(zip(('YAW','PITCH','ROLL'),(y,p,z)) if not demo else []):
        text('%s  %+.0f'%(label,v),458+j*135,80,colors[j],.5)
    for i,side in enumerate((-1,1)):
        cx=640+side*415
        text(('L    /    LEFT' if i==0 else 'R    /    RIGHT'),cx-129,167,white,.57)
        line((cx-127,182),(cx+127,182),(42,66,81))
        selected=i==ear
        if selected:
            text('CANALITHS',cx-128,204,gold,.42)
            line((cx-127,182),(cx+127,182),gold,2)
        for j,path in enumerate(loops):
            c=colors[j]
            X,Y,Z=path.T
            angle=np.radians(z)*.3
            x=side*(X*cos(angle)-Y*sin(angle))+Z*sin(np.radians(y))*.42
            yy=X*sin(angle)+Y*cos(angle)+Z*sin(np.radians(p))*.45
            pts=np.column_stack((cx-side*22+x,357+yy))
            if j==2 and selected:
                canal_path=np.vstack((pts,pts[:1]))
            pixels=np.rint(pts*k).astype(np.int32)
            e=min(1.,abs(flow[i,j])*1.8)
            if j==2 and selected:e=max(e,.82)
            for width,light in [(20,.075+.12*e),(13,.18+.21*e),(9,.05+.08*e),(2,.32+.55*e)]:
                cv2.polylines(img,[pixels],True,col(c,light),max(1,round(width*k)),cv2.LINE_AA)
            for m in range(19):
                idx=int((m/19+phase[i,j])*120)%120
                dot(pts[idx],1.4+e*1.7,col(c,.56+.6*e)[:3])
                if m%4==0:dot(pts[idx],1,white)
            xx=cx-126
            text(('LATERAL','ANTERIOR','POSTERIOR')[j],xx,471+24*j,c,.4)
            line((xx+100,466+j*24),(xx+250,466+j*24),(28,47,60),4)
            line((xx+100,466+j*24),(xx+101+149*e,466+j*24),c,4)
        center=(cx-side*22,357)
        dot(center,23,(41,63,81));dot(center,20,(12,26,39))
        for m in range(19):
            rad=3.2*(m**.5)
            dot((center[0]+stones[0]*10+rad*cos(m*2.4),center[1]+stones[1]*10+rad*sin(m*2.4)),1.9,(255,222,160))
        text('UTRICLE   /   OTOCONIA',cx-126,550,(223,193,145),.4)
        if selected:
            for m in range(8):
                f=max(0.,min(1.,crystal-speed*.012*m))
                u=(.285+.715*f)*120
                ix=min(119,int(u))
                q=canal_path[ix]+(canal_path[ix+1]-canal_path[ix])*(u-ix)
                radius=4.+8.*smooth((f-.88)/.12)
                q=q+radius*np.array([cos(m*2.4),sin(m*2.4)])
                dot(q,4.7,(108,65,13));dot(q,3.7,gold);dot(q-[.7,1],1.4,(255,251,211))
            if landed:
                cv2.circle(img,xy(*center),round(26*k),col((85,255,161)),max(1,round(2*k)),cv2.LINE_AA)
            q=canal_path[min(120,round((.285+.715*crystal)*120))]
            a=(q[0]-side*29,q[1]-29)
            line(q,a,gold)
            line(a,(a[0]-side*23,a[1]),gold)
            text('UTRICLE' if landed else 'CRYSTALS',a[0]-(98 if side==1 else -27),a[1]+4,gold,.38)
    if demo:
        text('IN UTRICLE' if landed else 'SETTLING' if progress>=1 else 'POSTERIOR CANAL',448,588,gold,.44)
        text('MODEL   %02d%%'%round(100*progress),719,588,muted,.42)
        line((450,609),(830,609),(50,69,84),4)
        line((450,609),(450+380*progress,609),gold,4)
        dot((450+380*progress,609),6,gold)
    else:
        text('TURN TO START' if armed else 'RAISE LEFT HAND TO START',460,599,colors[0],.48)

    frame=r.op('eye_video_source').module.latest
    live=frame is not None and now-frame[0]<.45
    x0,y0=xy(35,575);x1,y1=xy(299,707)
    if live:
        eye_img=cv2.resize(frame[1],(x1-x0,y1-y0),interpolation=cv2.INTER_AREA)
        img[y0:y1,x0:x1,:3]=eye_img[:,:,None]
        img[y0:y1,x0:x1,3]=255
    else:
        cv2.rectangle(img,(x0,y0),(x1,y1),col((9,19,28)),-1)
        text('WAITING FOR NEON',81,646,muted,.45)
    cv2.rectangle(img,(x0,y0),(x1,y1),col(colors[0] if live else muted),1)
    text('NEON',316,617,white,.55)
    text('LIVE' if live else 'OFFLINE',316,642,colors[0] if live else muted,.46)
    text('EYE CAMERA',316,673,muted,.38)
    cv2.rectangle(img,xy(865,548),xy(1265,713),(8,17,28,243),-1)
    title='COMPLETE' if landed else 'SETTLING' if progress>=1 else 'HOLD STEADY' if hold else 'AUTO' if demo and not manual else 'FOLLOW DOTS' if manual else 'RAISE LEFT HAND'
    if manual and stage_id<5:
        title='STEP LOCKED' if action==3 else 'ACTION %d / 3'%(action+1)
    text(title,880,569,gold,.42)
    text('DEG    /    GOAL',1100,569,muted,.39)
    if manual and action<3 and hold:line((880,575),(880+185*hold/.48,575),gold,2)
    target=target_axes(current)
    readings=np.array([(y+135)/270,p/108,(z+90)/180])
    tips,stamp=r.fetch('pinch_points',((None,None),0.))

    hint=axes if manual else readings

    ink=(6,14,23)
    mint=(85,255,161)
    def tag(s,x,y,c):
        w=cv2.getTextSize(s,cv2.FONT_HERSHEY_SIMPLEX,.5*k,max(1,round(k)))[0][0]/k+18
        x=np.clip(x-w/2,3,1277-w);y=np.clip(y,16,704)
        cv2.rectangle(img,xy(x,y-15),xy(x+w,y+14),col(ink),-1)
        text(s,x+9,y+5,c,.5)
    def screen(v):return np.array([(1-v[0] if r.par.Mirrorcam.eval() else v[0])*1280,(1-v[1])*720])
    global route
    if manual and stage_id<5:
        focus=action
        prefix='%d/3   '%(focus+1)
        if focus==3:
            tag('STEP %d LOCKED'%(stage_id+1),640,540,mint)
        elif now-stamp>.24 or not (tips[focus] if focus<2 else all(tips)):
            tag(prefix+('SHOW LEFT HAND','SHOW RIGHT HAND','SHOW BOTH HANDS')[focus],640,540,gold)
        elif focus==2 and not roll_ok:
            tag(prefix+'SPREAD YOUR HANDS APART',640,540,gold)
        else:
            ends=[screen(v) if v else None for v in tips]
            if route is None or route[0]!=current:
                # Freeze the paths once per action, independent of later hand motion.
                goals=hand_goal(ends,target[2]) if focus==2 else None
                tracks=[]
                for i,v in enumerate(tips):
                    if v is None:
                        tracks.append(None)
                        continue
                    a,b=(screen(v[3]),screen(v[4])) if len(v)>=6 else (ends[i]-[0,10],ends[i]+[0,10])
                    direction=b-a
                    length=np.linalg.norm(direction)
                    unit=direction/length if length>6 else np.array([0.,-1.])
                    radius=(.12+1.18*target[i])*(v[5] if len(v)>=6 else .16)*360
                    tracks.append((a,b,ends[i]-unit*radius,ends[i]+unit*radius))
                route=(current,ends,goals,tracks,now)
            _,starts,goals,tracks,born=route
            travel=smooth(((now-born)%2.2)/1.65)
            def path(a,b):
                a=np.asarray(a);b=np.asarray(b)
                dist=float(np.linalg.norm(b-a))
                if dist>9:
                    for t in np.linspace(0.,1.,max(3,int(dist/13)+1))[1:-1]:
                        dot(a+(b-a)*t,2,gold)
                    dot(a,4,white)
                dot(b,4,gold)
                q=a+(b-a)*travel
                dot(q,3,white)
            if focus in (0,1):
                a,b,c,d=tracks[focus]
                path(a,c);path(b,d)
                cmd='OPEN' if target[focus]>axes[focus] else 'CLOSE'
                msg=('LEFT' if focus==0 else 'RIGHT')+' HAND   /   '+cmd+' TO THE GOLD DOTS'
            elif focus==2:
                for t in np.linspace(.04,.96,25):dot(goals[0]+(goals[1]-goals[0])*t,2,gold)
                for a,b in zip(starts,goals):path(a,b)
                msg='LEVEL BOTH HANDS' if target[2]==.5 else ('RIGHT UP   /   LEFT DOWN' if target[2]>.5 else 'LEFT UP   /   RIGHT DOWN')
            if hold:msg='HOLD STEADY   %d%%'%min(100,round(hold/.48*100))
            tag(prefix+msg,640,540,mint if hold else gold)
            for i,v in enumerate(tips):
                if v is None or (focus<2 and i!=focus):continue
                c=mint if hold else colors[i]
                if len(v)>=6:
                    a,b=screen(v[3]),screen(v[4])
                    line(a,b,c,1)
                    for pt in (a,b):dot(pt,3,c)
                else:dot(ends[i],3,c)
    else:
        route=None
    for i,c in enumerate(colors):
        yy=593+i*45
        v=readings[i]
        delta=target[i]-hint[i]
        cmd='HOLD' if abs(delta)<(.052,.078,.073)[i] else ('R UP' if delta>0 else 'L UP') if i==2 else 'OPEN' if delta>0 else 'CLOSE'
        if i==2 and abs(target[i]-.5)<.01 and cmd!='HOLD':cmd='LEVEL'
        if (not demo or manual) and not (visible[i] if i<2 else roll_ok):cmd='RAISE' if i<2 else 'BOTH'
        if manual and i==2 and all(visible) and not roll_ok:cmd='APART'
        if manual:
            if stage_id==5 or i<action:cmd='LOCKED';c=mint
            elif i>action:cmd='WAIT';c=muted
            elif hold:cmd='HOLD'
        elif not demo:cmd='RAISE' if i==0 else 'WAIT'
        if landed:cmd='DONE'
        elif demo and not manual:cmd='AUTO'
        text(('LEFT  Y / TURN','RIGHT X / TILT','BOTH  Z / ROLL')[i],880,yy,c,.42)
        text(cmd,1010,yy,c if cmd in ('WAIT','LOCKED','DONE') else gold,.44)
        scale=(270,108,180)[i];bias=(135,0,90)[i]
        text('%+4d    /   %+4d'%(round(v*scale-bias),round(target[i]*scale-bias)),1090,yy,white,.44)
        line((882,yy+13),(1243,yy+13),(58,76,88),3)
        line((882,yy+13),(882+361*np.clip(v,0,1),yy+13),c,3)
        dot((882+361*np.clip(v,0,1),yy+13),4,white)
        tx=882+361*target[i]
        line((tx,yy+6),(tx,yy+20),gold,3)
    if manual and action<3 and hold:line((556,559),(556+168*min(1.,hold/.48),559),mint,4)
    r.store("visible_stage",current)
    r.store("landed",bool(landed))
