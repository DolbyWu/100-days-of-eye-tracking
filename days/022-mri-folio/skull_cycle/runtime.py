"""Apply the skull cycle to one mirrored Mac camera."""
from pathlib import Path
from time import monotonic


cycle = SkullCycle(PlacementControl,PINCH_CLOSED,PINCH_OPEN)
palm_reset = PalmReset()
reality_gesture = RealityGesture()
mac_perception = CameraPerception()
tracker = None
artwork = None
head = None
last_head = -float('inf')
last_frame = -float('inf')
last_submit = 0.
last_reply = 0.
retry = 0.
rotation_hold = None
rebind_pending = False
MIRRORED_HAND_SIDE = {'left':'right','right':'left'}


def preserve_fingertips(canvas,frame,actions,w,h):
    """Keep the physical grab points registered while the camera image distorts."""
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(21,21))
    for _,landmarks in actions:
        points = landmarks[landmarks[:,2]>.22,:2]*(w,h)
        if len(points)<3:
            continue
        (x,y),(r,b) = clip_rect(canvas,points,28)
        if x>=r or y>=b:
            continue
        hull = cv2.convexHull(np.int32(np.rint(points-(x,y))))
        alpha = np.zeros((b-y,r-x),np.float32)
        cv2.fillConvexPoly(alpha,hull,1.)
        alpha = cv2.GaussianBlur(cv2.dilate(alpha,kernel),(0,0),6.)
        composite(canvas[y:b,x:r],np.ascontiguousarray(frame[y:b,x:r]),alpha)


def reset_scene(root,now,rebind=False):
    global cycle,reality_gesture,rebind_pending
    cycle = SkullCycle(PlacementControl,PINCH_CLOSED,PINCH_OPEN)
    reality_gesture = RealityGesture()
    rebind_pending = rebind
    root.par.Realitycase = 'reference'
    root.store('day20_pose',None)
    root.store('mask_command','')
    root.store('mask_reset',False)
    # Allow the reset to settle before accepting a new single-hand gesture.
    cycle.quiet_until = now+.5


def onCook(scriptOp):
    global tracker,artwork,head,last_head,last_frame,last_submit,last_reply,retry,rotation_hold,rebind_pending
    _ = absTime.frame
    root = scriptOp.parent()
    now = monotonic()
    dt = min(.16,max(.009,now-last_frame))
    last_frame = now
    if root.fetch('mask_reset',False):
        reset_scene(root,now)

    frame = get_camera(scriptOp.inputs[0],True)
    w,h = OUTPUT_SIZE
    if frame is None:
        canvas = np.zeros((h,w,3),np.uint8)
        cv2.putText(canvas,'Waiting for Mac camera',(22,h-26),cv2.FONT_HERSHEY_SIMPLEX,
                    .55,(225,228,227),1,cv2.LINE_AA)
    else:
        canvas = frame
    if frame is not None and (tracker is None or not tracker.thread.is_alive()) and now>=retry:
        retry = now+3.
        try:
            tracker = VisionTracker(Path(project.folder)/'folio/track')
        except OSError:
            tracker = None

    actions = []
    stamp = None
    if frame is not None and tracker is not None and tracker.thread.is_alive():
        if now-last_submit>.029:
            sample = cv2.resize(frame,TRACK_SIZE,interpolation=cv2.INTER_AREA)
            tracker.send(cv2.cvtColor(sample,cv2.COLOR_RGB2RGBA).tobytes(),now)
            last_submit = now
        stamp,data = tracker.latest
        if now-stamp<.32:
            if stamp!=last_reply:
                face = data.get('face')
                if face is not None:
                    head = blend_pose(head if now-last_head<.6 else None,face,w,h,
                                      root.par.Maskfit.eval(),(root.par.Maskx.eval(),root.par.Masky.eval()),dt)
                    last_head = stamp
                last_reply = stamp
            sides = data.get('handSides',[])
            for index,points in enumerate(data.get('hands',[])):
                # Vision sees the mirrored camera pixels, so convert to the performer's sides.
                observed = sides[index] if index<len(sides) else 'unknown'
                hand = skull_hand(points,w,h,MIRRORED_HAND_SIDE.get(observed,'unknown'))
                if hand is not None:
                    actions.append((hand,np.asarray(points)))
    visibility = 1-float(ease(.20,.57,now-last_head))
    pose = head if visibility>.08 else None
    if palm_reset.update(now,stamp,actions,w,h):
        reset_scene(root,now,rebind=True)
    if rebind_pending and pose is not None:
        cycle.force_form(now,pose)
        rebind_pending = False
    command = root.fetch('mask_command','')
    if command and pose is not None:
        if command=='form':
            cycle.force_form(now,pose)
        else:
            cycle.force_dissolve(now,pose)
        root.store('mask_command','')
    resting = cycle.pick_pose(pose)
    hit = artwork.skull_hit_area(resting) if resting is not None and artwork is not None else None
    menu_on = root.par.Realityshow.eval()
    display = root.op('reality_output').par.index
    if display.eval()!=int(menu_on):
        display.val = int(menu_on)
        if not menu_on:
            receiver = root.op('reality_view_callbacks').module
            receiver.eye_receiver.get(())
    fingertips_active = menu_on and cycle.phase=='parked' and not palm_reset.paused
    if fingertips_active:
        reality_gesture.align_target(Path(project.folder),cycle.object,
                                     skull_spin_offset(cycle.object,cycle.placement_yaw))
    blocked,selected = reality_gesture.update(now,actions,fingertips_active,w,h,root.par.Strandpull.eval())
    if selected is not None:
        root.par.Realitycase = selected
    controls = [hand for hand,_ in actions if not palm_reset.paused and hand is not blocked
                and (cycle.phase!='parked' or hand.side=='left')]
    cycle.update(now,controls,pose,hit)
    right = next((hand for hand,_ in actions if hand.side=='right' and hand.pinch is not None),None)
    rotation_paused = (palm_reset.paused or reality_gesture.presenter_open
                       or blocked is not None or reality_gesture.card is not None)
    cycle.update_parked_yaw(now,stamp,right,rotation_paused)
    rotation_hold = (right.point if right is not None and not rotation_paused
                     and cycle.rotation is not None and cycle.rotation.locked else None)
    mode = root.par.Realitycase.eval() if menu_on else 'reference'
    if mode!='reference' and frame is not None:
        if mode=='hallucination':
            anchor = None if pose is None else pose._replace(
                x=pose.x-root.par.Maskx.eval()*pose.scale,
                y=pose.y-root.par.Masky.eval()*pose.scale,
                scale=pose.scale/root.par.Maskfit.eval())
            canvas = mac_perception.apply(frame,mode,now,face=anchor,visibility=visibility)
        else:
            small = cv2.resize(frame,(w//2,h//2),interpolation=cv2.INTER_AREA)
            changed = mac_perception.apply(small,mode,now)
            expanded = cv2.resize(changed,(w,h),interpolation=cv2.INTER_LINEAR)
            canvas = cv2.addWeighted(expanded,.86,frame,.14,0)
        if fingertips_active and actions:
            preserve_fingertips(canvas,frame,actions,w,h)
    else:
        mac_perception.apply(None,'reference',now)
    day20_active = cycle.phase in ('carried','parked') and cycle.parked_openness is not None
    switch = root.op('parked_output').par.index
    if switch.eval()!=int(day20_active):
        switch.val = int(day20_active)
    if day20_active:
        show_day20(root,cycle,w,h)
    elif cycle.phase!='bare':
        if artwork is None:
            artwork = Artwork(Path(project.folder)/'assets/folio.npz',include_mri=False,dense_dust=True,
                              mask_lighting=True)
        draw_skull_cycle(artwork,canvas,cycle,head,now,root.par.Maskopacity.eval(),
                        root.par.Maskspread.eval(),visibility)
    if cycle.cue is not None and not day20_active:
        x,y = (round(float(n)) for n in cycle.cue)
        cv2.circle(canvas,(x,y),7,(20,18,14),2,cv2.LINE_AA)
        cv2.circle(canvas,(x,y),6,(244,215,165),1,cv2.LINE_AA)
        if cycle.phase=='carried':
            cv2.circle(canvas,(x,y),2,(250,233,198),-1,cv2.LINE_AA)
    scriptOp.copyNumpyArray(np.ascontiguousarray(canvas[::-1]))
