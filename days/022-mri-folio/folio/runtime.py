"""Read one Mac camera and keep Vision analysis off the render thread."""
from pathlib import Path
from time import monotonic


model = None
tracking = None
tracker_retry = 0.
source = None
base_frame = None
state = Folio()
focus = None
last_face = 0.
last_submit = 0.
demo_start = None
previous_time = None
last_orientation = None


def caption(canvas,title,detail):
    h,w = canvas.shape[:2]
    x,y = round(w*.034),round(h*.872)
    cv2.line(canvas,(x,y),(x+46,y),(198,224,225),1,cv2.LINE_AA)
    cv2.putText(canvas,title,(x,y+26),cv2.FONT_HERSHEY_SIMPLEX,.57,(7,13,18),3,cv2.LINE_AA)
    cv2.putText(canvas,title,(x,y+26),cv2.FONT_HERSHEY_SIMPLEX,.57,(237,243,242),1,cv2.LINE_AA)
    cv2.putText(canvas,detail,(x,y+47),cv2.FONT_HERSHEY_SIMPLEX,.41,(7,13,18),3,cv2.LINE_AA)
    cv2.putText(canvas,detail,(x,y+47),cv2.FONT_HERSHEY_SIMPLEX,.41,(215,228,230),1,cv2.LINE_AA)


def onCook(scriptOp):
    global model,tracking,tracker_retry,source,base_frame,state,focus,last_face
    global last_submit,demo_start,previous_time,last_orientation
    _ = absTime.frame
    root = scriptOp.parent()
    now = monotonic()
    dt = min(.18,max(.01,now-previous_time)) if previous_time is not None else .03
    previous_time = now
    mode = root.par.Foliosource.eval()
    mirror = bool(root.par.Foliomirror.eval())
    w,h = OUTPUT_SIZE
    folder = Path(project.folder)
    gap = root.par.Foliogap.eval()
    if model is None:
        model = Artwork(folder/'assets/folio.npz')
        base_frame = studio(w,h)
    if mode!=source or root.fetch('folio_reset',False) or last_orientation!=mirror:
        state,focus,last_face,demo_start = Folio(),None,0.,now
        source,last_orientation=mode,mirror
        root.store('folio_reset',False)
    manual = root.fetch('folio_trigger',False)
    helpers = folder/'folio/track'
    hands = []
    visibility = 1.
    if mode=='demo':
        if tracking is not None:
            tracking.close()
            tracking = None
        t = now-demo_start
        if t>=6.7:
            state,demo_start,t = Folio(),now,0.
        focus = demo_pose(w,h,t)
        advance_demo(state,model,focus,gap,w,h,t)
        canvas = base_frame.copy()
    else:
        frame = get_camera(scriptOp.inputs[0],mirror)
        canvas = frame if frame is not None else base_frame.copy()
        t = now
        if frame is not None and (tracking is None or not tracking.thread.is_alive()) and now>=tracker_retry:
            tracker_retry=now+3
            try:
                tracking = VisionTracker(helpers)
            except OSError:
                tracking = None
        if frame is not None and tracking is not None and tracking.thread.is_alive():
            if now-last_submit>.030:
                small = cv2.resize(frame,TRACK_SIZE,interpolation=cv2.INTER_AREA)
                tracking.send(cv2.cvtColor(small,cv2.COLOR_RGB2RGBA).tobytes(),now)
                last_submit = now
            stamp,reply = tracking.latest
            if now-stamp<.35:
                observation = reply.get('face')
                if observation is not None and stamp>last_face:
                    focus = blend_pose(focus,observation,w,h,root.par.Foliofit.eval(),
                                       (root.par.Foliox.eval(),root.par.Folioy.eval()),dt)
                    last_face = stamp
                hands = [hand for p in reply.get('hands',[]) if (hand:=recognize_hand(p,w,h)) is not None]
        visibility = 1-float(ease(.23,.61,now-last_face))
        pose = focus if visibility>.06 else None
        if manual and pose is not None:
            state.trigger(now,pose)
            root.store('folio_trigger',False)
        homes = model.projected_pages(pose,gap)[1] if pose is not None and state.started is not None else {}
        state.track(now,hands,pose,homes)
    compose(model,canvas,state,focus,t,root.par.Folioopacity.eval(),gap,root.par.Foliogust.eval(),visibility)
    if root.par.Foliohints.eval():
        age = state.age(t)
        if mode=='camera' and frame is None:
            title,detail='CAMERA','Waiting for the Mac camera'
        elif mode=='camera' and (tracking is None or not tracking.thread.is_alive()):
            title,detail='TRACKING','Vision helper unavailable'
        elif mode=='camera' and visibility<.08:
            title,detail='HEAD TRACKING','Look toward the camera'
        elif age is None:
            title,detail='SKULL','Open your palm'
        elif age<FILM_REVEAL:
            title,detail='DISSOLVE',''
        elif state.slot is None:
            title,detail='MRI FOLIO','Pinch a layer and pull it outward'
        elif state.holding:
            title,detail=f'AXIAL  {int(model.indices[state.slot]):03d}','Open your fingers to release'
        else:
            title,detail=f'AXIAL  {int(model.indices[state.slot]):03d}','ICBM152 reference MRI'
        caption(canvas,title,detail)
    if state.pointer is not None and state.hover is not None:
        location = tuple(np.rint(state.pointer).astype(int))
        cv2.circle(canvas,location,8,(207,241,237),1,cv2.LINE_AA)
    scriptOp.copyNumpyArray(np.ascontiguousarray(canvas[::-1]))
