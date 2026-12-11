"""In-memory Day 34 Neon telemetry on a native media playhead.

Both packet arrivals and media observations use the receiver host's monotonic
clock. This is arrival-time alignment. It does not measure device clock offset,
network / decoder latency, sound output latency, or actual BOLD response time.
Neon source clocks only identify fresh samples and supply relative motion timing.
"""
from collections import deque
from math import hypot, isfinite


_NEON_EVENT_COUNTERS = ("blink", "fixation_onset", "fixation", "saccade_onset", "saccade")


def _neon_number(value):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if isfinite(number) else None


def _neon_counter(packet, name):
    value = _neon_number(packet.get(name))
    return int(value) if value is not None and value >= 0 and value.is_integer() else None


def _neon_epoch(packet):
    words = [_neon_counter(packet, f"epoch{i}") for i in range(4)]
    if any(word is None or word >= 65536 for word in words):
        return None
    return sum(word << (16 * i) for i, word in enumerate(words)) or None


def _neon_mm(packet, name, worn, *, allow_zero=False):
    value = _neon_number(packet.get(name))
    if not worn or value is None or value < 0 or (value == 0 and not allow_zero):
        return None
    return value


class NeonTimeline:
    """Map fresh decoded Day 12 OSC packets to one tracked media playback epoch."""

    def __init__(self, history_seconds=8.0, *, stale_seconds=0.30, seek_threshold_seconds=0.35):
        durations = (history_seconds, stale_seconds, seek_threshold_seconds)
        if any(not isfinite(value) or value <= 0 for value in durations):
            raise ValueError("Use positive finite Neon trace, staleness, and seek thresholds.")
        self.history_seconds = float(history_seconds)
        self.stale_seconds = float(stale_seconds)
        self.seek_threshold = float(seek_threshold_seconds)
        self.transport_epoch = 0
        self._transport_key = None
        self._anchors = deque(maxlen=96)
        self._samples = deque(maxlen=2048)
        self._events = deque(maxlen=384)
        self._source_key = None
        self._source_timestamp = None
        self._source_clock = None
        self._last_signature = None
        self._last_packet = None
        self._last_gaze = None
        self._last_gaze_monotonic = None
        self._counters = {}
        self._break_next = True

    def _reset_transport(self, key):
        self._transport_key = key
        self.transport_epoch += 1
        self._anchors.clear()
        self._samples.clear()
        self._events.clear()
        # Establish a new counter baseline; the first post-seek increment cannot
        # be located on one side of the seek from these cumulative counters.
        self._counters.clear()
        self._break_next = True

    def observe_transport(self, key, position, playing, now):
        """Record a native playhead observation. Return True on an epoch reset.

        Use a key such as ``(mode, path, seek_serial)`` so even tiny explicit
        seeks reset the epoch. Pass ``None`` when the active decoder is unready.
        Large unexpected playhead jumps also reset if no seek serial is available.
        """
        now = _neon_number(now)
        if now is None:
            raise ValueError("Transport observation needs a finite monotonic time.")
        position = _neon_number(position)
        if key is None or position is None or position < 0:
            changed = self._transport_key is not None
            if changed:
                self._reset_transport(None)
            return changed
        playing = bool(playing)
        changed = key != self._transport_key
        if not changed and self._anchors:
            previous_now, previous_position, previous_playing = self._anchors[-1]
            elapsed = now - previous_now
            expected = previous_position + (elapsed if previous_playing else 0.0)
            # Allow ordinary decoder frame quantization and pause/resume between
            # cooks. Explicit seeks should increment the key at the cue call.
            changed = (elapsed < 0 or position < previous_position - 0.08
                       or (previous_playing == playing and abs(position - expected) > self.seek_threshold))
            if playing != previous_playing:
                self._break_next = True
        if changed:
            self._reset_transport(key)
        if self._anchors and now == self._anchors[-1][0]:
            self._anchors[-1] = (now, position, playing)
        else:
            self._anchors.append((now, position, playing))
        self._prune(position)
        return changed

    def _transport_at(self, monotonic):
        following = None
        for observed, position, playing in reversed(self._anchors):
            if observed > monotonic:
                following = (observed, position, playing)
                continue
            elapsed = monotonic - observed
            if elapsed > self.stale_seconds:
                return None, False
            if playing and following is not None and following[2]:
                fraction = elapsed / (following[0] - observed)
                position += (following[1] - position) * fraction
            elif playing:
                position += elapsed
            return position, playing
        return None, False

    def _prune(self, position):
        minimum = position - self.history_seconds
        for series in (self._samples, self._events):
            while series and series[0]["time_seconds"] < minimum:
                series.popleft()

    def observe_packet(self, packet, packet_monotonic, now=None):
        """Accept a decoded bundle using host receive time; never write raw data."""
        arrival = _neon_number(packet_monotonic)
        now = arrival if now is None else _neon_number(now)
        if (arrival is None or now is None or arrival > now + 0.002
                or now - arrival > self.stale_seconds
                or (self._last_packet is not None and arrival < self._last_packet)):
            return False
        session = _neon_counter(packet, "session")
        source = (session, _neon_epoch(packet))
        changed_source = source != self._source_key
        if changed_source:
            self._source_key = source
            self._source_timestamp = None
            self._source_clock = None
            self._last_gaze = None
            self._last_gaze_monotonic = None
            self._counters.clear()
            self._break_next = True
        tick = _neon_number(packet.get("gaze_t"))
        if tick is not None and tick < 0:
            tick = None
        heartbeat = _neon_number(packet.get("clock"))
        if heartbeat is not None and self._source_clock is not None and heartbeat < self._source_clock:
            return False
        counters = {name: _neon_counter(packet, name) for name in _NEON_EVENT_COUNTERS}
        watched = ("raw_gx", "raw_gy", "gx", "gy", "valid", "worn", "pupil_l", "pupil_r", "aperture_l", "aperture_r")
        signature = (source, tick, heartbeat, *counters.values(), *(_neon_number(packet.get(key)) for key in watched))
        if signature == self._last_signature:
            return False  # e.g. a latched OSC CHOP being read again without a new packet
        self._last_signature = signature
        self._source_clock = heartbeat
        self._last_packet = arrival
        media_time, playing = self._transport_at(arrival)
        playing = playing and media_time is not None

        for name, count in counters.items():
            if count is None:
                continue
            previous = self._counters.get(name)
            self._counters[name] = count
            if (playing and previous is not None and count > previous
                    and (not self._events or media_time >= self._events[-1]["time_seconds"])):
                self._events.append({"time_seconds": media_time, "epoch": self.transport_epoch,
                                     "kind": name, "count": count - previous})

        worn_value = _neon_number(packet.get("worn"))
        valid_flag = _neon_number(packet.get("valid")) == 1.0
        worn = worn_value == 1.0 if worn_value is not None else valid_flag
        has_raw = "raw_gx" in packet and "raw_gy" in packet
        if has_raw:
            x, y = (_neon_number(packet.get(key)) for key in ("raw_gx", "raw_gy"))
            available = worn
            coordinate_space = "scene"
        else:
            x, y = (_neon_number(packet.get(key)) for key in ("gx", "gy"))
            y = None if y is None else 1.0 - y
            available = worn and valid_flag
            coordinate_space = "surface" if _neon_number(packet.get("surface_on")) == 1.0 else "scene"
        valid = bool(available and x is not None and y is not None and 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0)
        gaze = (x, y) if valid else None
        capture_clock = "neon_relative" if tick is not None else "packet_arrival"
        if tick is not None:
            fresh_sample = self._source_timestamp is None or tick > self._source_timestamp
        else:
            fresh_sample = self._source_timestamp is None and (x is not None or y is not None)
        if not fresh_sample:
            # A newer heartbeat can explicitly invalidate a held gaze sample.
            if self._last_gaze is not None and not valid and self._last_gaze["valid"]:
                self._last_gaze = {**self._last_gaze, "valid": False, "gaze": None, "worn": worn,
                                   "pupil_mm": (None, None), "aperture_mm": (None, None) if not worn else self._last_gaze["aperture_mm"],
                                   "speed_uv_s": None}
                if playing and (not self._samples or media_time >= self._samples[-1]["time_seconds"]):
                    self._samples.append({**self._last_gaze, "time_seconds": media_time, "received_at": arrival,
                                          "epoch": self.transport_epoch, "break_before": True})
                self._break_next = True
            return True

        previous = self._last_gaze
        delta = (tick - self._source_timestamp if tick is not None and self._source_timestamp is not None
                 else arrival - self._last_gaze_monotonic if self._last_gaze_monotonic is not None
                 else 0.0)
        source_gap = (not 0.0 < delta <= self.stale_seconds
                      or (self._last_gaze_monotonic is not None and arrival - self._last_gaze_monotonic > self.stale_seconds)
                      or (previous is not None and previous["coordinate_space"] != coordinate_space))
        speed = None
        if previous is not None and previous["valid"] and valid and not source_gap:
            old_x, old_y = previous["gaze"]
            speed = hypot(x - old_x, y - old_y) / delta
        pupils = tuple(_neon_mm(packet, side, worn) for side in ("pupil_l", "pupil_r"))
        apertures = tuple(_neon_mm(packet, side, worn, allow_zero=True) for side in ("aperture_l", "aperture_r"))
        sample = {"time_seconds": media_time, "epoch": self.transport_epoch, "valid": valid,
                  "worn": worn, "gaze": gaze, "pupil_mm": pupils, "aperture_mm": apertures,
                  "received_at": arrival, "source_tick": tick, "source_key": source,
                  "speed_uv_s": speed, "sample_clock": capture_clock, "coordinate_space": coordinate_space,
                  "break_before": self._break_next or source_gap or not valid or previous is None or not previous["valid"]}
        self._source_timestamp = tick
        self._last_gaze = sample
        self._last_gaze_monotonic = arrival
        if playing:
            if self._samples and media_time < self._samples[-1]["time_seconds"]:
                # A decoder may briefly quantize backward by one frame.
                self._break_next = True
            else:
                self._samples.append(sample)
                self._break_next = not valid
                self._prune(media_time)
        return True

    def snapshot(self, now):
        """Expose current quality and the bounded in-memory, playback-aligned trace."""
        now = _neon_number(now)
        if now is None:
            raise ValueError("Neon snapshot needs a finite monotonic time.")
        position, playing = self._transport_at(now)
        connected = self._last_packet is not None and 0.0 <= now - self._last_packet <= self.stale_seconds
        fresh = (connected and self._last_gaze_monotonic is not None
                 and 0.0 <= now - self._last_gaze_monotonic <= self.stale_seconds)
        sample = self._last_gaze if fresh else None
        return {"connected": connected, "valid": bool(sample and sample["valid"]),
                "worn": bool(sample and sample["worn"]), "gaze": sample["gaze"] if sample else None,
                "pupil_mm": sample["pupil_mm"] if sample else (None, None),
                "aperture_mm": sample["aperture_mm"] if sample else (None, None),
                "transport_epoch": self.transport_epoch, "media_time": position, "playing": playing,
                "sample_time_seconds": sample["time_seconds"] if sample and sample["epoch"] == self.transport_epoch else None,
                "received_at": sample["received_at"] if sample else None,
                "source_tick": sample["source_tick"] if sample else None,
                "source_key": sample["source_key"] if sample else None,
                "speed_uv_s": sample["speed_uv_s"] if sample else None,
                "sample_clock": sample["sample_clock"] if sample else None,
                "coordinate_space": sample["coordinate_space"] if sample else None,
                "samples": tuple(dict(item) for item in self._samples),
                "events": tuple(dict(item) for item in self._events), "sync": "host_arrival"}
