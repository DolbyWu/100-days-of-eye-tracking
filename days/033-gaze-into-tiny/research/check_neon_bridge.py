"""Exercise the current bridge and encoder with synthetic protocol fixtures."""
import argparse
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gaze_input import _coordinates, decode_bridge_bundle
from neon_bridge import Controls


class PacketCapture:
    def __init__(self):
        self.packet = None

    def sendto(self, packet, _):
        self.packet = packet


def packet_for(gaze, events=()):
    capture = PacketCapture()
    args = SimpleNamespace(host="localhost", port=9000, width=1600, height=1200)
    controller = Controls(args, capture)
    controller.ingest(1_000_000_000, "gaze", gaze)
    for label, measurement in events:
        controller.ingest(1_100_000_000, label, measurement)
    controller.send()
    return decode_bridge_bundle(capture.packet)


def check_protocol():
    gaze = {"x": 400, "y": 300, "worn": True}
    with_pupil = {"pupil_diameter_left": 3.4, "pupil_diameter_right": 3.6}
    with_lids = {"eyelid_aperture_left": 8.1, "eyelid_aperture_right": 8.5}
    basic = packet_for(gaze)
    pupil = packet_for({**gaze, **with_pupil})
    lids = packet_for({**gaze, **with_lids})
    mono = packet_for({**gaze, "mono_left_x": 405, "mono_left_y": 301,
                       "mono_right_x": 394, "mono_right_y": 298})
    monocular_only = packet_for({"left": (405, 301), "right": (394, 298), "worn": True})
    events = packet_for(gaze, [(kind, {}) for kind in ("blink", "fixation", "saccade")])
    imu = packet_for(gaze, [("imu", {
        "accel_data": {"x": 1.2, "y": .4, "z": 9.7},
        "gyro_data": {"x": .4, "y": .2, "z": .3},
        "quaternion": {"x": 0, "y": 0, "z": 0, "w": 1},
    })])
    media = packet_for(gaze, [("scene", {}), ("eyes", {}), ("audio", {})])
    invalid = packet_for({**gaze, **with_pupil, "worn": False})
    surface = {**basic, "gx": .2, "gy": .3, "surface_on": 1}
    raw_scene = {**basic, "raw_gx": .7, "raw_gy": .4, "worn": 1}

    assert _coordinates(basic, False) == (.25, .25, True)
    assert np.allclose([pupil["pupil_l"], pupil["pupil_r"]], [3.4, 3.6])
    assert np.allclose([lids["aperture_l"], lids["aperture_r"]], [8.1, 8.5])
    assert all(events[k] == 1 for k in ("blink", "fixation", "saccade"))
    assert np.isclose(imu["accel_data_z"], 9.7) and imu["quaternion_w"] == 1
    assert all(_coordinates(row, False) == (.25, .25, True)
               for row in (pupil, lids, mono, events, imu, media))
    assert "mono_left_x" not in mono and not _coordinates(monocular_only, False)[2]
    assert invalid["pupil_l"] == -1 and not _coordinates(invalid, False)[2]
    assert _coordinates(surface, True) == (.2, .7, True)
    assert _coordinates(raw_scene, False) == (.7, .4, True)
    assert "audio" not in media and "eyes" not in media and "scene" not in media

    capture = PacketCapture()
    controller = Controls(SimpleNamespace(host="localhost", port=9000, width=1600, height=1200), capture)
    controller.ingest(1_000_000_000, "gaze", {**gaze, **with_pupil})
    controller.last_gaze -= 1
    controller.send()
    stale = decode_bridge_bundle(capture.packet)
    assert stale["valid"] == 0 and stale["pupil_l"] == -1 and stale["pupil_r"] == -1
    return {
        "source": "synthetic bridge fixtures",
        "tested": ["binocular_gaze", "raw_scene_coordinates", "screen_coordinates",
                   "sample_validity_and_staleness", "bilateral_pupil", "eyelid_aperture",
                   "monocular_only_and_combined", "eye_events", "imu", "scene_eye_video_and_audio"],
        "adapter_columns": ["x", "y", "valid"],
        "checks": "Optional fields did not alter adapter coordinates; media are separate from OSC.",
    }


def check_encoder(checkpoint):
    import torch
    from gaze_adapter import load_adapter

    torch.set_num_threads(3)
    adapter, _ = load_adapter(checkpoint)
    x = np.linspace(.25, .75, 50, dtype=np.float32)
    a = np.column_stack((x, np.full(50, .35, np.float32), np.ones(50, np.float32)))
    b = a.copy()
    b[:, 0] = b[::-1, 0]
    with torch.inference_mode():
        result = adapter(torch.from_numpy(np.stack((a, a.copy(), b)))).cpu().numpy()
    assert result.shape == (3, 4, 192) and np.isfinite(result).all()
    assert np.allclose(result[0], result[1], atol=1e-6)
    rms_difference = float(np.sqrt(np.mean((result[0] - result[2]) ** 2)))
    assert rms_difference > 1e-4
    return {"source": "synthetic gaze with the published checkpoint",
            "output_shape": list(result.shape), "reverse_direction_rms_change": rms_difference}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--encoder", action="store_true")
    args = cli.parse_args()
    report = {"protocol": check_protocol()}
    if args.encoder:
        report["encoder"] = check_encoder(ROOT / "results" / "gaze_adapter.pt")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
