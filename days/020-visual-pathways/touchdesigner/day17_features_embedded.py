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


saccade_task = SaccadeTask()

"""Timestamped combined-gaze adapter and illustrative region envelopes."""
import math

def demo(t):
    phase=t%5
    x=.26 if phase<1.6 else min(.76,.26+(phase-1.6)*4)
    if phase>2.5:
        x=.76-.49*(phase-2.5)/2.5
    return dict(session=0,gaze_t=t,valid=int(phase<4.8),gx=x,gy=.5+.02*math.sin(t),
                pupil_l=3.7+.35*math.sin(t),pupil_r=3.8+.35*math.sin(t),blink=int(t/5))

class Signals:
    def __init__(self,config):
        self.cfg=config
        self.session=None
        self.level={}
        self.reset()

    def reset(self):
        self.sample=None
        self.last_seen=-math.inf
        self.still=0
        self.moving=0
        self.event=''
        self.count=None
        self.flash_until=-math.inf
        self.baseline=None
        self.pupil=0
        self.direction=(0,0)
        self.last_frame=None
        self.level.clear()

    def step(self,p,now,manual=''):
        if self.session!=p.get('session'):
            self.reset()
            self.session=p.get('session')
        dt=0 if self.last_frame is None else max(0,now-self.last_frame)
        self.last_frame=now
        th=self.cfg['thresholds']
        stamp=p.get('gaze_t')
        count=p.get('blink')
        if count is not None and self.count is not None and count>self.count:
            self.flash_until=now+.16
        self.count=count
        good=p.get('valid')==1 and stamp is not None and math.isfinite(stamp) and all(
            v is not None and math.isfinite(v) and 0<=v<=1 for v in (p.get('gx'),p.get('gy')))
        if not good:
            self.sample=None
            self.event=''
            self.still=self.moving=self.pupil=0
        elif self.sample is None or stamp>self.sample[0]:
            x,y=p['gx'],p['gy']
            gap=stamp-self.sample[0] if self.sample else 0
            if 0<gap<th['stale_s']:
                speed=math.hypot(x-self.sample[1],y-self.sample[2])/gap
                threshold=th['saccade_off_uv_s'] if self.event=='saccade' else th['saccade_on_uv_s']
                self.still=self.still+gap if speed<th['still_uv_s'] else 0
                self.moving=self.moving+gap if th['still_uv_s']<=speed<threshold else 0
                self.event=('saccade' if speed>=threshold else 'fixation' if self.still>=th['fixation_s']
                            else 'smooth_motion' if self.moving>=.12 else '')
            else:
                self.still=self.moving=0
                self.event=''
            self.direction=(2*x-1,2*y-1)
            self.sample=(stamp,x,y)
            self.last_seen=now
            diam=[v for v in (p.get('pupil_l'),p.get('pupil_r')) if v is not None and 0<v<12]
            self.pupil=0
            if diam and now>self.flash_until:
                mean=sum(diam)/len(diam)
                if self.baseline is None: self.baseline=mean
                self.baseline+=(mean-self.baseline)*(-math.expm1(-min(gap,.4)/8))
                self.pupil=max(0,min(1,mean-self.baseline))
        stale=now-self.last_seen>=th['stale_s'] or not good
        if stale:
            self.event=''
            self.still=self.moving=self.pupil=0
            self.direction=(0,0)
        event=manual or ('blink' if now<self.flash_until else self.event)
        targets=self.cfg.get(event,{})
        for region in set(self.level)|set(targets):
            old=self.level.get(region,0)
            target=targets.get(region,0)
            tau=(.03 if event=='saccade' else .18) if target>old else .55
            self.level[region]=old+(target-old)*(-math.expm1(-dt/tau))
        return self.level

import json
from pathlib import Path
from time import monotonic
engine=None
def _cook_seeing_brain(scriptOp):
    global engine
    _=absTime.frame
    root=scriptOp.parent()
    if engine is None:
        engine=Signals(json.loads(root.op('mapping').text))
    t=monotonic()
    mode="Off" if root.par.Emotionmode.eval() != "off" else root.par.Taskmode.eval().title()
    if root.par.Mock and mode not in ('Pro','Anti'):
        packet=demo(absTime.seconds)
    else:
        osc=root.op('neon')
        packet={k:(osc[k].eval() if osc[k] is not None else None)
                for k in ('session','gaze_t','valid','gx','gy','blink','pupil_l','pupil_r')}
        words=[osc['epoch'+str(i)] for i in range(4)]
        if all(c is not None for c in words) and packet['gaze_t'] is not None:
            epoch=sum((int(c.eval()) & 65535) << (16*i) for i,c in enumerate(words))
            scriptOp.store('source_gaze_ns',epoch+round(packet['gaze_t']*1e9))
    packet=saccade_task.update(mode,t,packet,root.par.Taskduration.eval(),root.par.Tasktolerance.eval())
    task_levels=saccade_task.activation(t)
    event,until=root.fetch('trigger',('',0))
    levels=engine.step(packet,t,event if t<until else '')
    scriptOp.clear()
    for k in ('V1','SC','LGN','FEF','IPS','MT_MST','cerebellum','brainstem'):
        val=max(levels.get(k,0),task_levels.get(k,0))
        for name in (['activation_'+k+'_'+s for s in 'LR'] if k.isupper() else ['activation_'+k]):
            scriptOp.appendChan(name)[0]=val
    for k,v in zip(('look_x','look_y','dilation','flow'),(*engine.direction,engine.pupil,
            0 if (event if t<until else engine.event) in ('','blink') or t<engine.flash_until else .18+.65*levels.get('FEF',0)+.25*levels.get('V1',0))):
        scriptOp.appendChan(k)[0]=v

    pupils=[packet.get('pupil_'+side) for side in ('l','r')]
    for side,diameter in zip(('l','r'),pupils):
        usable=diameter is not None and 0<diameter<12 and packet.get('valid')==1 and t-engine.last_seen<.4
        scriptOp.appendChan('diameter_'+side)[0]=diameter if usable else 4.
    scriptOp.appendChan('fixation')[0]=float(engine.event=='fixation')

    scriptOp.appendChan('trial_preparation_color')[0]=saccade_task.color
    scriptOp.appendChan('trial_number')[0]=saccade_task.trial
    scriptOp.appendChan('trial_condition')[0]=0 if mode=='Off' else (1 if saccade_task.condition=='Pro' else 2)
    scriptOp.appendChan('target_side')[0]=saccade_task.side if saccade_task.phase=='target' else 0
    scriptOp.appendChan('trial_phase')[0]=('off','calibration','fixation','target','return').index(saccade_task.phase)
    scriptOp.appendChan('response_latency_ms')[0]=saccade_task.latency if saccade_task.latency is not None else -1
    scriptOp.appendChan('response_correct')[0]={'correct':1,'error':0}.get(saccade_task.result,-1)




"""Causal eye measurements shared by OSC and labeled replay."""
from collections import deque
from dataclasses import dataclass
import csv
import math
from pathlib import Path
from statistics import mean, pstdev
from typing import Optional

EMOTIONS = ("Happiness", "Sadness", "Fear", "Anger", "Disgust", "Surprise", "Neutral")
MEASURES = (
    "pupil_mm", "pupil_sd_mm", "pupil_delta_mm", "dilation_mm_s",
    "fixation_ms", "fixations_min", "saccade_uv", "saccade_uv_s",
    "saccades_min", "blinks_min", "dispersion_uv", "coverage", "window_s",
)


def number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class EyeSample:
    time: float
    gaze: Optional[tuple]
    diameter: Optional[float]
    blinks: Optional[int]

    @classmethod
    def from_packet(cls, packet):
        stamp = number(packet.get("gaze_t"))
        if stamp is None or stamp < 0:
            return None
        xy = tuple(number(packet.get(axis)) for axis in ("gx", "gy"))
        valid = number(packet.get("valid")) == 1
        gaze = xy if valid and all(v is not None and 0 <= v <= 1 for v in xy) else None
        pupils = [number(packet.get(name)) for name in ("pupil_l", "pupil_r")]
        pupils = [v for v in pupils if valid and v is not None and 0 < v < 12]
        blink = number(packet.get("blink"))
        count = int(blink) if blink is not None and blink >= 0 and blink.is_integer() else None
        return cls(stamp, gaze, mean(pupils) if pupils else None, count)


class TemporalEye:
    def __init__(self, thresholds, window=5.0, baseline=25.0):
        self.window = window
        self.baseline = baseline
        self.still = thresholds["still_uv_s"]
        self.saccade_on = thresholds["saccade_on_uv_s"]
        self.saccade_off = thresholds["saccade_off_uv_s"]
        self.fixation_min = thresholds["fixation_s"]
        self.gap = min(.25, thresholds["stale_s"])
        self.clear()

    def clear(self):
        self.rows = deque()
        self.history = deque()

    def add(self, sample):
        if sample is None:
            return False
        if self.rows and sample.time <= self.rows[-1].time:
            return False
        if self.rows and sample.time - self.rows[-1].time > self.gap:
            self.clear()
        if self.rows and self.blinked(self.rows[-1], sample):
            sample = EyeSample(sample.time, None, None, sample.blinks)
        self.rows.append(sample)
        if sample.diameter is not None:
            self.history.append(sample)
        while self.rows[0].time < sample.time - self.window:
            self.rows.popleft()
        while self.history and self.history[0].time < sample.time - self.baseline:
            self.history.popleft()
        return True

    @staticmethod
    def blinked(a, b):
        return a.blinks is not None and b.blinks is not None and b.blinks > a.blinks

    def summary(self):
        values = dict.fromkeys(MEASURES)
        if not self.rows:
            return values
        last = self.rows[-1]
        span = last.time - self.rows[0].time
        values["window_s"] = span
        diameters = [r.diameter for r in self.rows if r.diameter is not None]
        if diameters:
            values["pupil_mm"] = mean(diameters)
            values["pupil_sd_mm"] = pstdev(diameters) if len(diameters) > 1 else None
        reference = [r for r in self.history if r.time < last.time - self.window]
        if diameters and len(reference) > 1 and reference[-1].time - reference[0].time >= 2:
            values["pupil_delta_mm"] = values["pupil_mm"] - mean(r.diameter for r in reference)
        gazes = [r.gaze for r in self.rows if r.gaze is not None]
        values["coverage"] = len(gazes) / len(self.rows)
        if len(gazes) > 1:
            xs, ys = zip(*gazes)
            values["dispersion_uv"] = math.hypot(pstdev(xs), pstdev(ys))
        if span <= 0:
            return values
        fixations, amplitudes, saccade_times, saccade_distances = [], [], [], []
        gaze_time = diameter_time = diameter_change = blink_time = blink_count = 0.
        event = ""
        saccade_distance = 0.
        start = end = self.rows[0]

        def finish():
            duration = end.time - start.time
            if event == "fixation" and duration >= self.fixation_min:
                fixations.append(duration)
            if event == "saccade" and duration > 0:
                amplitudes.append(math.dist(start.gaze, end.gaze))
                saccade_times.append(duration)
                saccade_distances.append(saccade_distance)

        prev = self.rows[0]
        for current in list(self.rows)[1:]:
            dt = current.time - prev.time
            if current.blinks is not None and prev.blinks is not None and current.blinks >= prev.blinks:
                blink_time += dt
                blink_count += current.blinks - prev.blinks
            if current.diameter is not None and prev.diameter is not None:
                diameter_time += dt
                diameter_change += current.diameter - prev.diameter
            next_event = ""
            segment_distance = 0.
            if current.gaze is not None and prev.gaze is not None:
                gaze_time += dt
                segment_distance = math.dist(prev.gaze, current.gaze)
                speed = segment_distance / dt
                saccade_threshold = self.saccade_off if event == "saccade" else self.saccade_on
                if speed >= saccade_threshold:
                    next_event = "saccade"
                elif speed < self.still:
                    next_event = "fixation"
            if event != next_event:
                finish()
                start = prev
                event = next_event
                saccade_distance = 0.
            if event == "saccade":
                saccade_distance += segment_distance
            end = prev = current
        finish()
        if diameter_time:
            values["dilation_mm_s"] = diameter_change / diameter_time
        if blink_time >= 1:
            values["blinks_min"] = 60 * blink_count / blink_time
        if gaze_time >= 1:
            values["fixations_min"] = 60 * len(fixations) / gaze_time
            values["saccades_min"] = 60 * len(amplitudes) / gaze_time
        if fixations:
            values["fixation_ms"] = 1000 * mean(fixations)
        if amplitudes:
            values["saccade_uv"] = mean(amplitudes)
            values["saccade_uv_s"] = sum(saccade_distances) / sum(saccade_times)
        return values


def read_replay(path):
    """Stream one file of time-aligned eye samples and their provided labels."""
    required = {"timestamp_s", "emotion", "valid", "gx", "gy", "pupil_l", "pupil_r", "blink"}
    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file)
        if not required.issubset(rows.fieldnames or ()):
            raise ValueError("CSV is missing required columns")
        previous = None
        for line, row in enumerate(rows, 2):
            label = str(row.get("emotion", "")).strip().title()
            label = "Neutral" if label == "Neutrality" else label
            sample = EyeSample.from_packet(dict(row, gaze_t=row.get("timestamp_s")))
            if label not in EMOTIONS or not sample:
                raise ValueError(f"Invalid label or time at row {line}")
            if previous is not None and sample.time <= previous:
                raise ValueError(f"Non-increasing timestamp at row {line}")
            previous = sample.time
            yield sample, label
        if previous is None:
            raise ValueError("Replay CSV contains no samples")


emotion_study = None

"""TouchDesigner adapter embedded in the feature DAT by the installer."""

EMOTION_DISCLOSURE = "Research-informed emotion visualization. Estimated affect, not measured brain activity."
EMOTION_OSC = ("session", "gaze_t", "valid", "gx", "gy", "pupil_l", "pupil_r", "blink")


class EmotionStudy:
    def __init__(self, root):
        self.config = json.loads(root.op("emotion_mapping").text)
        thresholds = json.loads(root.op("mapping").text)["thresholds"]
        self.eye = TemporalEye(thresholds)
        self.stale_after = thresholds["stale_s"]
        self.last_eye = -math.inf
        self.session = None
        self.last_stamp = None
        self.mode = ""
        self.replay_key = None
        self.reader = iter(())
        self.pending = None
        self.levels = dict.fromkeys(self.config["regions"], 0.)
        self.emission = dict.fromkeys(self.levels, (0., 0., 0.))
        self.label = "Unknown"
        self.source = ""
        self.status = ""
        self.measures = dict.fromkeys(MEASURES)
        self.last_frame = None
        self.replay_time = 0.

    def step(self, root, now):
        mode = root.par.Emotionmode.eval()
        if self.mode != mode:
            self.eye.clear()
            self.last_eye = -math.inf
            self.session = None
            self.replay_key = None
            self.close_replay()
            self.mode = mode
            self.label = "Unknown"
        if mode in ("manual", "live"):
            self.update_neon(root, now)
            self.source = "Manual selection" if mode == "manual" else "Neon OSC"
            self.label = root.par.Manualemotion.eval().title() if mode == "manual" else "Unknown"
            if mode == "live":
                self.status = "No validated eye-only model"
            else:
                self.status = "Eye metrics from Neon OSC"
            if now - self.last_eye >= self.stale_after:
                self.eye.clear()
                self.status += " | waiting for samples" if mode == "manual" else " | no fresh gaze"
        elif mode == "replay":
            self.update_replay(root, now)
        else:
            self.label = "Unknown"

        if mode != "off":
            self.measures = self.eye.summary()
        entries = self.config["emotions"].get(self.label, ())
        active = {entry["region"] for entry in entries}
        tint = self.config["palette"].get(self.label, (0., 0., 0.))
        dt = 0. if self.last_frame is None else max(0., now - self.last_frame)
        self.last_frame = now
        for name, old in self.levels.items():
            target = float(name in active)
            tau = .15 if target > old else .23
            decay = math.exp(-dt / tau)
            level = target + (old - target) * decay
            self.levels[name] = level if level > .004 else 0.
            if self.levels[name]:
                self.emission[name] = tuple(
                    previous * decay + channel * 1.16 * target * (1. - decay)
                    for previous, channel in zip(self.emission[name], tint)
                )
            else:
                self.emission[name] = (0., 0., 0.)

    def update_neon(self, root, now):
        osc = root.op("neon")
        packet = {key: osc[key].eval() if osc[key] is not None else None for key in EMOTION_OSC}
        session = packet["session"]
        if session != self.session:
            self.eye.clear()
            self.session = session
            self.last_eye = -math.inf
            self.last_stamp = None
        sample = EyeSample.from_packet(packet)
        if sample is None or (self.last_stamp is not None and sample.time <= self.last_stamp):
            return
        self.last_stamp = sample.time
        if self.eye.add(sample):
            self.last_eye = now

    def close_replay(self):
        if hasattr(self.reader, "close"):
            self.reader.close()
        self.reader = iter(())
        self.pending = None

    def update_replay(self, root, now):
        raw_path = root.par.Replayfile.eval().strip()
        fixture = not raw_path
        path = Path(raw_path).expanduser() if raw_path else Path(project.folder) / "assets/emotion_demo.csv"
        if not path.is_absolute():
            path = Path(project.folder) / path
        key = path, root.fetch("emotion_replay_revision", 0)
        self.source = "Synthetic replay" if fixture else "Labeled CSV replay"
        try:
            if key != self.replay_key:
                self.replay_key = key
                self.close_replay()
                self.eye.clear()
                self.replay_time = 0.
                self.label = "Unknown"
                self.reader = read_replay(path)
                self.pending = next(self.reader)
                self.replay_origin = self.pending[0].time
                self.replay_start = now
                self.status = "Playing labeled eye samples"
            for _ in range(3000):
                if self.pending is None or self.pending[0].time - self.replay_origin > now - self.replay_start:
                    break
                sample, self.label = self.pending
                self.replay_time = sample.time - self.replay_origin
                self.eye.add(sample)
                self.pending = next(self.reader, None)
                if self.pending is None:
                    self.status = "End of recording | press Restart Replay"
        except (OSError, UnicodeError, ValueError, csv.Error) as exc:
            self.close_replay()
            self.eye.clear()
            self.label = "Unknown"
            self.status = str(exc) if isinstance(exc, ValueError) else "Could not read replay CSV"


def onCook(scriptOp):
    global emotion_study
    _cook_seeing_brain(scriptOp)
    root = scriptOp.parent()
    if emotion_study is None:
        emotion_study = EmotionStudy(root)
    emotion_study.step(root, monotonic())
    for name, level in emotion_study.levels.items():
        scriptOp.appendChan("emotion_" + name)[0] = level
        for axis, strength in zip("rgb", emotion_study.emission[name]):
            scriptOp.appendChan(f"emotion_{name}_{axis}")[0] = strength
