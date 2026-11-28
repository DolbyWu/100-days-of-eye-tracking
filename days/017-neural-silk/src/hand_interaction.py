# Appended to the existing camera worker and gesture classes in TouchDesigner.
explode = SkullExplodeGesture()
placement = [PlacementControl(INITIAL_POSE[0],.65,1.59),
             PlacementControl(INITIAL_POSE[1],-115.,115.)]
values = list(INITIAL_POSE)
previous_sample = None


def onCook(scriptOp):
    global worker, retry, scan, previous, previous_sample
    _ = absTime.frame
    now = monotonic()
    if (worker is None or not worker.worker.is_alive()) and now >= retry:
        retry = now+3
        helper = Path(project.folder)/'scripts/hand-pose'
        if helper.is_file():
            worker = Hands(helper)

    old_rotation = values[1]
    dt = min(.08,max(0,now-previous))
    previous = now
    hands, stamp = {}, 0.
    if worker and worker.worker.is_alive():
        if now-scan > .04:
            frame = scriptOp.inputs[0].numpyArray(delayed=True)
            if frame is not None and frame.shape == (360,640,4):
                worker.submit(np.clip(frame[::-1]*255,0,255).astype('uint8').tobytes())
            scan = now
        stamp, hands = worker.latest
        if now-stamp >= .25 or not isinstance(hands,dict):
            hands = {}

    amount = explode.update(hands,stamp,now,dt)
    fresh = stamp != previous_sample
    sample_dt = min(.08,max(0,stamp-previous_sample)) if previous_sample else dt
    previous_sample = stamp
    lines = []
    if explode.active and explode.centers:
        lines.append((f'EXPLODE {round(amount*100)}%',explode.centers))
    if explode.controls_paused:
        for control in placement:
            control.hold()
    else:
        for index, (side,label) in enumerate((('left','scale'),('right','rotate'))):
            control = placement[index]
            hand = np.asarray(hands.get(side))
            if hand.shape != (21,3) or np.min(hand[[0,4,8,9],2]) < .28:
                control.hold()
                continue
            xy = hand[:,:2]*ASPECT
            palm = np.linalg.norm(xy[0]-xy[9])
            if palm < .035:
                control.hold()
                continue
            gap = np.clip((np.linalg.norm(xy[4]-xy[8])/palm-.10)/1.35,0,1)
            if fresh:
                values[index] = control.update(gap,stamp,sample_dt)
            suffix = ' HOLD' if control.locked else ''
            lines.append((label+suffix,[(1-hand[k,0],hand[k,1]) for k in (4,8)]))
    scriptOp.store('lines',lines)
    scriptOp.store('speed',(values[1]-old_rotation)/max(dt,.001))
    scriptOp.copyNumpyArray(np.array([[[values[0],values[1],amount,1]]],np.float32))
    scriptOp.store('pose',tuple(values))
