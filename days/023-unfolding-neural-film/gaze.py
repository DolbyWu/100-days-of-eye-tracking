"""Screen registration and tag contact for the Neon OSC bridge."""
import json

import cv2
import numpy as np

CALIBRATION = np.float32(((.14,.16),(.86,.16),(.86,.84),(.14,.84)))
DWELL_SECONDS = 1.0
MAX_GAZE_GAP = .25
BLINK_TARGET_WINDOW = .55


def gaze_packet_stamp(stamp,bridge_clock):
    # Absolute seconds lose subsecond precision when OSC carries them as float32.
    # The bridge separately clears validity when fresh eye samples stop arriving.
    if stamp is not None and abs(stamp)>=2**20 and bridge_clock is not None:
        return bridge_clock
    return stamp


class ScreenGaze:
    def __init__(self,path):
        self.path = path
        self.raw = None
        self.filtered = None
        self.screen = None
        self.stamp = None
        self.received = -float('inf')
        self.packet = -float('inf')
        self.stream = None
        self.blink_count = None
        self.samples = []
        self.targets = None
        self.matrix = None
        self.message = ''
        try:
            matrix = np.asarray(json.loads(path.read_text()),np.float64)
            if matrix.shape==(3,3) and np.isfinite(matrix).all():
                self.matrix=matrix
        except (OSError,ValueError,TypeError):
            pass

    def observe(self,now,session,stamp,valid,gx,gy,mapped=False):
        self.screen=None
        if session is None:
            return None
        if self.stream!=session:
            self.stream=session
            self.blink_count=None
            self.packet=self.received=-float('inf')
            self.stamp,self.raw,self.filtered=None,None,None
            self.samples.clear()
        fresh=stamp is not None and stamp!=self.stamp
        if fresh:
            self.stamp=stamp
            self.packet=now
            if valid and gx is not None and gy is not None and 0<=gx<=1 and 0<=gy<=1:
                self.received=now
                self.raw=np.float32((gx,1.-gy))
                self.samples=[(t,p) for t,p in self.samples if now-t<.4]
                self.samples.append((now,self.raw.copy()))
            else:
                self.raw=None
        if self.raw is None or now-self.received>.34 or not valid:
            self.filtered=None
            return None
        if self.matrix is None and not mapped:
            return None
        point=self.raw if mapped else cv2.perspectiveTransform(self.raw.reshape(1,1,2),self.matrix)[0,0]
        if not np.isfinite(point).all() or np.any(point<-.10) or np.any(point>1.10):
            self.filtered=None
            return None
        self.screen=point
        if self.filtered is None:
            self.filtered=point
        elif fresh:
            self.filtered=self.filtered*.44+point*.56
        return self.filtered

    def completed_blink(self,count):
        if count is None:
            return False
        previous,self.blink_count=self.blink_count,count
        return previous is not None and count>previous

    def status(self,now,markers=None,surface_visible=False):
        if now-self.packet>.65:
            return 'Neon: waiting for gaze stream'
        if markers is not None:
            count=f'AprilTags {markers}/4'
            if not surface_visible:
                return f'{count} / show the screen corners' if markers<3 else f'{count} / screen mapping lost'
            return f'{count} / screen mapped' if now-self.received<=.54 else f'{count} / look at the screen'
        if now-self.received>.54:
            return 'Neon: waiting for valid gaze'
        if self.targets is not None:
            return f'Neon: calibrating {len(self.targets)+1}/4'
        if self.matrix is None:
            return 'Neon: live / press C to calibrate'
        return 'Neon: live / calibrated'

    def start(self):
        self.targets=[]
        self.samples.clear()
        self.message='Look at the dot and press Space'

    def sample(self,now):
        if self.targets is None:
            return
        valid=[p for t,p in self.samples if now-t<.32]
        if len(valid)<5 or np.max(np.std(valid,axis=0))>.038:
            self.message='Hold your gaze, then press Space'
            return
        self.targets.append(np.median(valid,axis=0))
        self.samples.clear()
        self.message='Look at the dot and press Space'
        if len(self.targets)==4:
            source=np.float32(self.targets)
            polygon=cv2.convexHull(source)
            if len(polygon)!=4 or cv2.contourArea(polygon)<.014 or not cv2.isContourConvex(source):
                self.targets=[]
                self.message='Calibration points too close. Try again.'
                return
            self.matrix=cv2.getPerspectiveTransform(source,CALIBRATION)
            self.targets=None
            self.message=''
            try:
                self.path.write_text(json.dumps(self.matrix.tolist())+'\n')
            except OSError:
                pass


class Selection:
    def __init__(self):
        self.hover=None
        self.entered=-float('inf')
        self.last_sample=-float('inf')
        self.progress=0.
        self.triggered=False
        self.blink_tag=None
        self.blink_seen=-float('inf')

    def focus(self,now,gaze,positions,tolerance,preserve_blink=False):
        choice=None
        if gaze is not None:
            distance=np.linalg.norm(positions-gaze,axis=1)
            nearest=int(np.argmin(distance))
            if distance[nearest]<=tolerance:
                choice=nearest
                if self.hover is not None and self.hover!=nearest and distance[self.hover]<=tolerance:
                    separation=np.linalg.norm(positions[self.hover]-positions[nearest])
                    if distance[self.hover]-distance[nearest]<=min(4.,.35*separation):
                        choice=self.hover
        if choice!=self.hover or now-self.last_sample>MAX_GAZE_GAP:
            self.hover=choice
            self.entered=now
            self.progress=0.
            self.triggered=False
        self.last_sample=now
        if choice is None:
            if not preserve_blink:
                self.blink_tag=None
            return None
        if not self.triggered:
            self.blink_tag,self.blink_seen=choice,now
            self.progress=min(1.,(now-self.entered)/DWELL_SECONDS)
            if self.progress>=1.:
                return self._confirm(choice)
        return None

    def confirm_blink(self,now):
        if self.blink_tag is not None and now-self.blink_seen<=BLINK_TARGET_WINDOW:
            return self._confirm(self.blink_tag)
        return None

    def _confirm(self,tag):
        self.triggered=True
        self.blink_tag=None
        return tag
