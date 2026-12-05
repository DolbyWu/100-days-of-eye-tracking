"""TouchDesigner callbacks for hand depth, rendering state and screen interaction."""
from pathlib import Path
from time import monotonic


class NeuralFilm:
    def __init__(self,folder):
        self.folder=folder
        self.tracker=None
        self.next_tracking=0.
        self.last_submit=-float('inf')
        self.last_landmarks=None
        self.cube_turn=None
        self.last_seen=-float('inf')
        self.last_frame=None
        self.cage=None
        self.raw_cage=None
        self.identities=None
        self.visibility=0.
        self.hands_present=False
        self.inspecting=False
        self.movement=0.
        self.stock=0.
        self.state=np.zeros((3,SLICES,4),np.float32)
        self.palm_reset=PalmReset()
        samples=np.load(folder/'assets/particle-seeds.npy')
        self.seed_count=len(samples)
        rows=(self.seed_count+SEED_TEXTURE_WIDTH-1)//SEED_TEXTURE_WIDTH
        self.seeds=np.zeros((rows,SEED_TEXTURE_WIDTH,4),np.float32)
        self.seeds.reshape(-1,4)[:self.seed_count]=samples
        self.gaze=ScreenGaze(folder/'.gaze-calibration.json')
        self.selection=Selection()
        self.marks=Marks(folder)
        self.state[0,10,:3]=self.marks.cube.center
        self.eyes=NeonEyes(folder)
        self.positions=None
        self.tag_positions=None
        self.debug_gaze=None
        self.gaze_cursor=None
        self.gaze_cursor_at=-float('inf')
        self.keys=[]
        self.scene=self.demo_background()
        self.epoch=monotonic()
        self.previous_source=None
        self.previous_gaze_source=None
        self.surface=False
        self.neon_status=''

    @staticmethod
    def demo_background():
        y,x=np.mgrid[:HEIGHT,:WIDTH].astype(np.float32)
        glow=np.exp(-((x-WIDTH*.5)/(WIDTH*.51))**2-((y-HEIGHT*.51)/(HEIGHT*.59))**2)
        fall=np.clip(14.+18.*glow+2.*np.sin(y*.003),0,255)
        return np.uint8(fall[...,None]*np.float32((.90,1.,1.13)))

    def track(self,frame,now):
        if frame is None:
            return None
        if (self.tracker is None or not self.tracker.thread.is_alive()) and now>=self.next_tracking:
            self.next_tracking=now+3.
            helper=self.folder/'hand_pose'
            if not helper.is_file():
                helper=self.folder.parent/'022-mri-folio/folio/track'
            try:
                self.tracker=VisionTracker(helper)
            except OSError:
                self.tracker=None
        if self.tracker is None or not self.tracker.thread.is_alive():
            return None
        if now-self.last_submit>.028:
            reduced=cv2.resize(frame,TRACK_SIZE,interpolation=cv2.INTER_AREA)
            self.tracker.send(cv2.cvtColor(reduced,cv2.COLOR_RGB2RGBA).tobytes(),now)
            self.last_submit=now
        stamp,packet=self.tracker.latest
        if stamp==self.last_landmarks or now-stamp>.24:
            return None
        self.last_landmarks=stamp
        hands=packet.get('hands',())
        self.cube_turn=right_hand_turn(hands,packet.get('handSides',()))
        if self.palm_reset.update(hands,stamp):
            self.marks.clear()
            self.selection=Selection()
            self.identities=self.cage=self.raw_cage=None
            self.positions=self.tag_positions=None
            self.last_seen=-float('inf')
            self.stock=self.movement=0.
        if self.palm_reset.paused:
            return None
        pose=hand_pair(hands,self.identities)
        if pose is None:
            return None
        self.raw_cage,self.identities=pose
        return self.raw_cage

    def update(self,root,camera,now):
        dt=.016 if self.last_frame is None else np.clip(now-self.last_frame,.001,.13)
        self.last_frame=now
        par=root.par
        hand_source=par.Handsource.eval()
        if hand_source!=self.previous_source:
            self.last_seen=-float('inf')
            self.identities=self.cage=self.raw_cage=None
            self.stock=0.
            self.cube_turn=None
            self.palm_reset=PalmReset()
            self.previous_source=hand_source
        source=par.Gazesource.eval()
        surface=source=='surface'
        self.surface=surface
        new_cage=demo_cage(now-self.epoch) if hand_source=='demo' else self.track(camera,now)
        if new_cage is not None:
            self.raw_cage=new_cage
            self.last_seen=now
        paused=self.palm_reset.paused
        present=not paused and now-self.last_seen<.27
        self.hands_present=present
        rotating=(not paused and not present and self.cube_turn is not None and now-self.last_landmarks<.24)
        inspecting=(not paused and not present and (rotating or surface or (source!='mouse' and self.gaze.matrix is not None))
                    and self.gaze.targets is None)
        if inspecting and not self.inspecting:
            # Let the wearer put both hands down to work the keyboard or look at a tag.
            # Fall back to a central pose if no usable hand frame has appeared yet.
            current=self.positions[GUIDE_TAGS] if self.cage is not None else None
            if current is None or np.count_nonzero(np.all((current>24.)&(current<SIZE-24.),axis=1))<8:
                self.cage=inspection_cage()
        self.inspecting=inspecting
        if not present and now-self.last_seen>.65:
            self.identities=None
        if present:
            if self.cage is None or self.visibility<.035:
                self.cage=self.raw_cage.copy()
            else:
                speed=np.linalg.norm(self.raw_cage[:,0]-self.cage[:,0],axis=1).mean()
                amount=1.-np.exp(-dt/max(.016,par.Handsmoothing.eval()/(1.+speed*.03)))
                self.cage+=amount*(self.raw_cage-self.cage)
                self.movement+=.18*(min(1.,speed/35.)-self.movement)
        visible=present or inspecting
        if paused:
            self.visibility=0.
        else:
            self.visibility+=(float(visible)-self.visibility)*(1.-np.exp(-dt/(.08 if visible else .15)))
        if self.cage is not None:
            self.state[:2,:8,:3]=self.cage
            self.state[1,8,0]=film_opening(self.cage)
            self.state[0,14:16,:3]=film_support(self.cage)
            world_tags=deform(self.cage,TAG_LOCALS)
            self.positions=project_points(world_tags)
            margin=self.marks.surface_margin if surface else 0
            self.tag_positions=tag_targets(self.positions,margin,par.Showeyes.eval())
            requested=particle_stock(self.cage)
            self.stock+=(requested-self.stock)*(1.-np.exp(-dt/.12))
        self.state[0,9,0]=self.stock
        population=self.seed_count+int(np.ceil(self.seed_count*min(1.,self.stock+.035)))
        geometry=root.op('mri_cloud')
        if geometry.par.numinstances.eval()!=population:
            geometry.par.numinstances=population
        self.state[0,8]=self.visibility*par.Opacity.eval(),now-self.epoch,self.movement,par.Scanlines.eval()

        osc=root.op('neon')
        def channel(name):
            value=osc[name]
            if value is None:
                value=osc['/'+name]
            return float(value[0]) if value is not None and np.isfinite(value[0]) else None

        session=channel('session')
        new_session=self.gaze.stream!=session
        surface_visible=surface and channel('surface_visible')==1
        valid=channel('valid')==1 and (not surface or surface_visible and channel('surface_on')==1)
        stamp=gaze_packet_stamp(channel('gaze_t'),channel('clock'))
        neon=self.gaze.observe(now,session,stamp,valid,channel('gx'),channel('gy'),mapped=surface)
        blink=session is not None and self.gaze.completed_blink(channel('blink'))
        panel=root.parent().panel
        mouse=np.float32((float(panel.u),1-float(panel.v))) if panel.inside else None
        using_neon=surface or source=='neon' or (source=='auto' and self.gaze.matrix is not None
                                     and now-self.gaze.received<.62)
        gaze_source=(using_neon,surface)
        if self.previous_gaze_source!=gaze_source or (using_neon and new_session):
            self.selection=Selection()
            self.gaze_cursor=None
            self.previous_gaze_source=gaze_source
        reset=False
        while self.keys:
            key=self.keys.pop(0)
            if key=='r':
                self.marks.clear()
                reset=True
            elif key=='d':
                par.Debug=not par.Debug.eval()
            elif key=='c':
                if surface:
                    par.Gazesource='neon'
                self.gaze.start()
            elif key=='a':
                self.gaze.targets=None
                par.Gazesource='neon' if surface else 'surface'
            elif key=='escape':
                self.gaze.targets=None
            elif key=='space':
                self.gaze.sample(now)
        coordinates=neon if using_neon else mouse
        self.debug_gaze=None if paused or coordinates is None else coordinates*SIZE
        if paused or self.gaze.targets is not None:
            self.gaze_cursor=None
        elif self.debug_gaze is not None:
            self.gaze_cursor,self.gaze_cursor_at=self.debug_gaze,now
        elif not (surface and not surface_visible and now-self.gaze_cursor_at<=.18):
            # Grace for the drawing only. Fixation still needs current gaze.
            self.gaze_cursor=None
        status=root.op('neon_status')
        message=self.gaze.status(now,int(channel('marker_count') or 0) if surface else None,surface_visible)
        self.neon_status=message
        if status.text!=message:
            status.text=message
        enabled=self.cage is not None and visible and self.visibility>.52 and self.gaze.targets is None
        can_blink=enabled and not reset and using_neon and (not surface or surface_visible)
        if can_blink and blink:
            # A completed blink can arrive alongside the first gaze sample after reopening.
            tag=self.selection.confirm_blink(now)
            if tag is not None:
                self.marks.launch(tag,now,self.cage)
        if reset or not enabled or coordinates is None:
            self.selection.focus(now,None,self.tag_positions,par.Gazeradius.eval(),preserve_blink=can_blink)
        elif not using_neon or self.gaze.received==now:
            contact=self.gaze.screen if using_neon else mouse
            tag=self.selection.focus(now,contact*SIZE,self.tag_positions,par.Gazeradius.eval())
            if tag is not None and (using_neon or source=='mouse'):
                self.marks.launch(tag,now,self.cage)
        self.marks.settle(now,par.Extraction.eval())
        cube=self.marks.cube
        if rotating and not reset:
            difference=self.cube_turn-cube.yaw
            angle=self.cube_turn if abs(difference)<.015 else cube.yaw+difference*(1.-np.exp(-dt/.055))
            if angle!=cube.yaw:
                cube.set_yaw(angle)
        self.state[0,11:14,:3]=cube.basis()
        deposited=cube.deposited
        self.state[2,:,0]=deposited
        assembled=root.op('cube_cloud')
        on=not paused and bool(deposited.any())
        if assembled.render!=on:
            assembled.render=on


def instance(owner):
    if not hasattr(owner.op('film_source').module,'show'):
        owner.op('film_source').module.show=NeuralFilm(Path(project.folder))
    return owner.op('film_source').module.show


def camera_cook(node):
    root=node.parent()
    film=instance(root)
    frame=None if root.par.Handsource.eval()=='demo' else get_camera(node.inputs[0],True)
    now=monotonic()
    film.update(root,frame,now)
    rgb=film.scene if frame is None or root.par.Handsource.eval()=='demo' else frame
    node.copyNumpyArray(np.ascontiguousarray(rgb[::-1]))


def data_cook(node):
    node.copyNumpyArray(instance(node.parent()).state)


def seeds_cook(node):
    node.copyNumpyArray(instance(node.parent()).seeds)


def overlay_cook(node):
    root=node.parent()
    film=instance(root)
    raw=None if film.palm_reset.paused else film.gaze.raw
    now=monotonic()
    show_eyes=root.par.Showeyes.eval()
    eyes=film.eyes.frame(now,show_eyes,root.par.Eyeurl.eval())
    layer=film.marks.draw(film.cage,film.selection,film.tag_positions,now,film.hands_present,
                          film.visibility,root.par.Extraction.eval(),root.par.Gazeradius.eval(),
                          root.par.Debug.eval(),None if raw is None else raw*SIZE,film.gaze_cursor,
                          film.gaze,film.surface,film.neon_status,show_eyes,eyes)
    node.copyNumpyArray(np.ascontiguousarray(layer[::-1]))
