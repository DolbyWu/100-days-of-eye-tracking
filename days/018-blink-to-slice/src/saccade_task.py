"""Pro/anti trial timing and scoring in calibrated display coordinates."""
from math import hypot, isfinite
from statistics import median

TARGET = .28
CENTER_RADIUS = .085
BASELINE_SECONDS = .18
MIN_LATENCY = .085
ENDPOINT_SECONDS = .05
RETURN_SECONDS = .85
CALIBRATION_SECONDS = 1.5
CUES = (0, -1, 1)
TARGET_ORDER = (1, -1, -1, 1, -1, 1)


class SaccadeTask:
    def __init__(self):
        self.mode = 'Off'
        self.phase = 'off'
        self.condition = 'Pro'
        self.trial = 0
        self.side = 0
        self.result = ''
        self.latency = None
        self.xy = None
        self.color = 0.
        self.started = 0.
        self.pulse = 0.
        self.packet = {}

    def configure(self, mode, now):
        if mode == self.mode:
            return
        self.__init__()
        self.mode = mode
        self.started = now
        if mode == 'Off':
            return
        if mode == 'Demo':
            self.begin(now)
        else:
            self.phase = 'calibration'
            self.condition = mode
            self.calibration = []
            self.points = []
            self.side = CUES[0]
            self.last_stamp = None

    def begin(self, now):
        self.trial += 1
        self.condition = (('Pro','Anti')[(self.trial-1)%2] if self.mode == 'Demo' else self.mode)
        self.side = TARGET_ORDER[(self.trial-1)%len(TARGET_ORDER)]
        self.phase = 'fixation'
        self.started = now
        self.result = ''
        self.latency = None
        self.last_seen = None
        self.last_stamp = None
        self.center_since = None
        self.baseline = (0.,0.)
        self.first_side = 0
        self.endpoint_since = None
        self.good_target_samples = 0
        self.onset = None
        self.xy = None

    def demo_packet(self, now):
        x = 0.
        if self.phase == 'target':
            response_side = self.side if self.condition == 'Pro' else -self.side
            x = response_side * TARGET * max(0.,min(1.,(now-self.started-.24)/.065))
        return dict(session=-7,gaze_t=now,valid=1,gx=.5+x,gy=.5,
                    pupil_l=3.7,pupil_r=3.8,blink=0)

    @staticmethod
    def sample(packet):
        x,y,stamp = (packet.get(k) for k in ('gx','gy','gaze_t'))
        if packet.get('valid') != 1 or not all(v is not None and isfinite(v) for v in (x,y,stamp)):
            return None
        if not 0<=x<=1 or not 0<=y<=1:
            return None
        return x,y,stamp

    def calibrate(self, now, raw):
        elapsed=now-self.started
        if raw and elapsed>=.55 and raw[2]!=self.last_stamp:
            self.points.append(raw[:2])
            self.last_stamp=raw[2]
        if elapsed<CALIBRATION_SECONDS:
            return
        if len(self.points)<6:
            self.result='waiting for live gaze'
            self.started=now
            self.points=[]
            return
        self.calibration.append(tuple(median(axis) for axis in zip(*self.points)))
        self.points=[]
        self.result=''
        if len(self.calibration)<3:
            self.side=CUES[len(self.calibration)]
            self.started=now
            return
        center,left,right=self.calibration
        dx,dy=right[0]-left[0],right[1]-left[1]
        length=hypot(dx,dy)
        self.axis=(dx/max(length,1e-6),dy/max(length,1e-6))
        low=self.project(left,center)
        high=self.project(right,center)
        if low>=-.012 or high<=.012:
            self.calibration=[]
            self.side=0
            self.result='repeat calibration'
            self.started=now
            return
        self.center,self.spans=center,(-low,high)
        self.begin(now)

    def project(self, xy, center):
        return sum((a-b)*d for a,b,d in zip(xy,center,self.axis))

    def map_point(self, raw):
        if self.mode == 'Demo':
            return raw[0]-.5, raw[1]-.5
        x=self.project(raw,self.center)
        dy=(raw[1]-self.center[1])*self.axis[0]-(raw[0]-self.center[0])*self.axis[1]
        return TARGET*x/self.spans[int(x>=0)], TARGET*dy/(sum(self.spans)*.5)

    def finish(self, now, result):
        self.result=result
        self.phase='return'
        self.started=now

    def update(self, mode, now, packet, duration=1.3, tolerance=.095):
        self.configure(mode,now)
        if mode == 'Off':
            return packet
        if mode == 'Demo':
            packet=self.demo_packet(now)
        self.packet=packet
        raw=self.sample(packet)
        if self.phase == 'calibration':
            self.calibrate(now,raw)
            return packet
        elapsed=now-self.started
        if self.phase=='return':
            if elapsed>=RETURN_SECONDS:
                self.begin(now)
            return packet
        fresh=raw is not None and raw[2]!=self.last_stamp
        if fresh:
            self.last_stamp=raw[2]
            self.last_seen=now
            self.xy=self.map_point(raw)
        elif not raw or self.last_seen is None or now-self.last_seen>.22:
            self.xy=None

        if self.phase=='fixation':
            if fresh and self.xy and hypot(*self.xy)<CENTER_RADIUS:
                if self.center_since is None:
                    self.center_since=now
                if now-self.center_since>=BASELINE_SECONDS and elapsed>=.62:
                    self.baseline=self.xy
                    self.phase='target'
                    self.started=now
            elif fresh or self.xy is None:
                self.center_since=None
            if self.phase=='fixation' and elapsed>=3.5:
                self.finish(now,'invalid')
            return packet

        if fresh:
            self.good_target_samples+=1
            x,y=self.xy
            displacement=x-self.baseline[0]
            if self.onset is None and abs(displacement)>.075 and abs(y-self.baseline[1])<.20:
                self.onset=now
                self.latency=round(elapsed*1000)
                self.first_side=1 if displacement>0 else -1
                if elapsed<MIN_LATENCY:
                    self.finish(now,'invalid')
                    return packet
                self.pulse=now
            if self.first_side and hypot(x-self.first_side*TARGET,y)<tolerance:
                if self.endpoint_since is None:
                    self.endpoint_since=now
                if now-self.endpoint_since>=ENDPOINT_SECONDS:
                    expected=self.side if self.condition=='Pro' else -self.side
                    self.finish(now,'correct' if self.first_side==expected else 'error')
                    return packet
            else:
                self.endpoint_since=None
        elif self.xy is None:
            self.endpoint_since=None
        if elapsed>=duration:
            result='invalid' if not self.good_target_samples or self.xy is None else 'no response'
            self.finish(now,result)
        return packet

    def activation(self, now):
        if self.mode=='Off':
            return {}
        prepare=(self.phase=='fixation' and self.center_since is not None)
        response=max(0.,1.-(now-self.pulse)/.48) if self.pulse else 0.
        prep=.24*min(1.,(now-self.center_since)/.35) if prepare else 0.
        self.color=(.75*prep/.24 if self.condition=='Anti' else 0.)
        return {'FEF':max(prep,response*.82),'IPS':max(prep*.72,response*.65),'SC':response*.78}
