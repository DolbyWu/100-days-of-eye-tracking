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
