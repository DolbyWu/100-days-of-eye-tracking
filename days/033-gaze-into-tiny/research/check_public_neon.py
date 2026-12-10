"""Check synchronized Neon fields and run the Day 033 adapter on public gaze."""
import argparse
import csv
import io
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np

DAY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DAY))

from gaze_input import SAMPLE_RATE, WINDOW_SAMPLES, _coordinates, decode_bridge_bundle, resample_gaze
from neon_bridge import Controls, cloud_rows

SOURCE = "https://osf.io/download/gv46n/"
CSV_NAMES = ("gaze.csv", "3d_eye_states.csv", "imu.csv", "world_timestamps.csv",
             "blinks.csv", "fixations.csv", "saccades.csv", "events.csv")


def read_rows(archive, path):
    with io.TextIOWrapper(archive.open(str(path)), encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def timestamps(rows, field="timestamp [ns]"):
    return np.array([int(row[field]) for row in rows], dtype=np.int64)


def time_stats(times):
    intervals = np.diff(times)
    if len(intervals) == 0 or np.any(intervals <= 0):
        raise ValueError("Expected increasing timestamps with at least two samples")
    return {
        "count": len(times),
        "span_s": float((times[-1] - times[0]) / 1e9),
        "median_spacing_hz": float(1e9 / np.median(intervals)),
    }


def offset_stats(query, source):
    indices = np.searchsorted(source, query)
    before = source[np.maximum(indices - 1, 0)]
    after = source[np.minimum(indices, len(source) - 1)]
    distance_ms = np.minimum(abs(query - before), abs(query - after)) / 1e6
    return {
        "median_ms": float(np.median(distance_ms)),
        "p95_ms": float(np.quantile(distance_ms, .95)),
    }


def sample(archive, folder):
    files = {name: read_rows(archive, folder / name) for name in CSV_NAMES}
    gaze = timestamps(files["gaze.csv"])
    eye = timestamps(files["3d_eye_states.csv"])
    imu = timestamps(files["imu.csv"])
    world = timestamps(files["world_timestamps.csv"])
    families = ("pupil diameter", "eyelid", "eyeball center", "optical axis")
    field_counts = {}
    for family in families:
        eye_states = files["3d_eye_states.csv"]
        columns = [key for key in eye_states[0] if family in key]
        field_counts[family] = {
            "columns": columns,
            "complete_rows": sum(all(np.isfinite(float(row[key] or "nan")) for key in columns)
                                 for row in eye_states) if columns else 0,
        }
    events = {}
    for kind in ("blinks", "fixations", "saccades"):
        rows = files[kind + ".csv"]
        starts = timestamps(rows, "start timestamp [ns]")
        ends = timestamps(rows, "end timestamp [ns]")
        events[kind] = {
            "count": len(rows),
            "overlap_gaze": int(np.sum((ends >= gaze[0]) & (starts <= gaze[-1]))),
            "ordered_intervals": int(np.sum(starts <= ends)),
        }
    inside = (world >= gaze[0]) & (world <= gaze[-1])
    metadata = json.loads(archive.read(str(folder / "scene_camera.json")))
    return {
        "gaze": time_stats(gaze),
        "eye_states": time_stats(eye),
        "imu": time_stats(imu),
        "scene_frames": time_stats(world),
        "exact_gaze_eye_timestamp_match": bool(np.array_equal(gaze, eye)),
        "eye_state_fields": field_counts,
        "gaze_fields": [key for key in files["gaze.csv"][0] if " id" not in key],
        "imu_fields": [key for key in files["imu.csv"][0] if " id" not in key],
        "gaze_to_nearest_imu": offset_stats(gaze, imu),
        "scene_frames_within_gaze_span": int(inside.sum()),
        "overlapping_scene_frames_to_nearest_gaze": offset_stats(world[inside], gaze),
        "scene_camera_has_intrinsics": "camera_matrix" in metadata,
        "eye_events": events,
        "custom_event_count": len(files["events.csv"]),
    }


class Capture:
    def sendto(self, packet, _):
        self.packet = packet


def bridge_windows(archive, recording):
    with TemporaryDirectory(prefix="day33-neon-") as root:
        folder = Path(root)
        for name in ("gaze.csv", "3d_eye_states.csv", "imu.csv", "blinks.csv",
                     "fixations.csv", "saccades.csv"):
            (folder / name).write_bytes(archive.read(str(recording / name)))
        events = sorted(cloud_rows(folder), key=lambda item: item[0])
        capture = Capture()
        controller = Controls(SimpleNamespace(host="localhost", port=9000, width=1600, height=1200), capture)
        rows = []
        pupil_samples = 0
        for stamp, kind, value in events:
            controller.ingest(stamp, kind, value)
            if kind != "gaze":
                continue
            controller.send()
            packet = decode_bridge_bundle(capture.packet)
            pupil_samples += packet["pupil_l"] > 0 and packet["pupil_r"] > 0
            rows.append(((stamp - controller.origin) / 1e9, *_coordinates(packet, False)))

    points = np.asarray(rows)
    windows = []
    for start in range(int(np.ceil(points[0, 0])), int(np.floor(points[-1, 0]))):
        grid = start + np.arange(WINDOW_SAMPLES) / SAMPLE_RATE
        window = resample_gaze(points[:, 0], points[:, 1:3], points[:, 3], grid)
        if window[:, 2].mean() >= 0.8:
            windows.append(window)
    if not windows:
        raise ValueError("Expected one complete gaze window in the public sample")
    return windows, {"frames_with_both_pupil_values_in_osc": pupil_samples,
                     "adapter_windows": len(windows)}


def ffmpeg(path, arguments):
    return subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), *arguments, "pipe:1"])


def inspect_media(archive, folder):
    scene_member = next(member for member in archive.infolist()
                        if PurePosixPath(member.filename).parent == folder and member.filename.endswith(".mp4"))
    eye_member = next(member for member in archive.infolist()
                      if PurePosixPath(member.filename).name.startswith("Neon Sensor Module")
                      and member.filename.endswith(".mp4"))
    with TemporaryDirectory(prefix="day33-neon-media-") as destination:
        scene_file, eye_file = (Path(destination) / filename for filename in ("scene.mp4", "eyes.mp4"))
        scene_file.write_bytes(archive.read(scene_member))
        eye_file.write_bytes(archive.read(eye_member))
        probe = ["ffprobe", "-v", "error", "-show_entries",
                 "stream=codec_type,codec_name,width,height,nb_frames,channels,sample_rate", "-of", "json"]
        scene_streams = json.loads(subprocess.check_output([*probe, str(scene_file)]))["streams"]
        eye_streams = json.loads(subprocess.check_output([*probe, str(eye_file)]))["streams"]
        raw = ffmpeg(scene_file, ["-map", "0:v:0", "-vf", "scale=320:240,setpts=N", "-fps_mode", "passthrough",
                                  "-pix_fmt", "gray", "-f", "rawvideo"])
        cells = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 240, 320)
        audio = ffmpeg(scene_file, ["-map", "0:a:0", "-ac", "1", "-ar", "16000", "-f", "f32le"])
        waveform = np.frombuffer(audio, dtype="<f4")
        full_seconds = len(waveform) // 16000
        rms = np.sqrt(np.mean(waveform[:full_seconds * 16000].reshape(-1, 16000) ** 2, axis=1))
        first_eye_frame = ffmpeg(eye_file, ["-map", "0:v:0", "-frames:v", "1", "-pix_fmt", "gray",
                                           "-f", "rawvideo"])

    world = timestamps(read_rows(archive, folder / "world_timestamps.csv"))
    gaze = read_rows(archive, folder / "gaze.csv")
    gaze_times = timestamps(gaze)
    if len(world) != len(cells):
        raise ValueError("Decoded frame count differs from the scene timestamp table")
    luminance = []
    for frame, stamp in zip(cells, world):
        if not gaze_times[0] <= stamp <= gaze_times[-1]:
            continue
        index = int(np.searchsorted(gaze_times, stamp))
        closest = min((index - 1, index), key=lambda j: abs(gaze_times[j] - stamp)) if index else 0
        row = gaze[closest]
        if row["worn"] != "1" or abs(gaze_times[closest] - stamp) > 20_000_000:
            continue
        x = int(float(row["gaze x [px]"]) / 5)
        y = int(float(row["gaze y [px]"]) / 5)
        if 0 <= x < 320 and 0 <= y < 240:
            patch = frame[max(0, y - 4):y + 5, max(0, x - 4):x + 5]
            luminance.append(float(patch.mean()))
    eye = np.frombuffer(first_eye_frame, dtype=np.uint8).reshape(192, 384)
    return {
        "scene_streams": scene_streams,
        "native_eye_streams": eye_streams,
        "scene_frames_decoded": len(cells),
        "scene_frames_with_valid_gaze_luminance_patch": len(luminance),
        "gaze_luminance_patch_has_variation": bool(np.std(luminance) > 0),
        "both_eye_image_halves_decoded": bool(eye[:, :192].std() > 0 and eye[:, 192:].std() > 0),
        "audio_rms_one_second_windows": full_seconds,
        "audio_rms_is_finite": bool(rms.size and np.isfinite(rms).all()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--encoder", action="store_true")
    parser.add_argument("--media", action="store_true", help="Decode one scene and one eye clip using FFmpeg")
    args = parser.parse_args()
    report = {"source": SOURCE, "scope": "Public Neon recordings without EEG. Aggregate results only."}
    with ZipFile(args.archive) as archive:
        folders = [PurePosixPath(name).parent for name in archive.namelist()
                   if name.endswith("/gaze.csv") and "Timeseries Data + Scene Video" in name]
        if not folders:
            parser.error("Expected PyNeon simple cloud sample CSVs")
        report["recordings"] = [sample(archive, folder) for folder in folders]
        if args.media:
            report["media"] = inspect_media(archive, folders[0])
        if args.encoder:
            import torch
            from gaze_adapter import load_adapter

            batch = []
            for folder, recording in zip(folders, report["recordings"]):
                windows, bridge = bridge_windows(archive, folder)
                recording["bridge"] = bridge
                batch.extend(windows)
            torch.set_num_threads(3)
            encoder, _ = load_adapter(DAY / "results" / "gaze_adapter.pt")
            with torch.inference_mode():
                results = encoder(torch.from_numpy(np.stack(batch)))
            assert results.shape == (len(batch), 4, 192) and torch.isfinite(results).all()
            report["adapter"] = {
                "input_shape": [len(batch), WINDOW_SAMPLES, 3],
                "output_shape": list(results.shape),
                "finite": True,
                "model_input_columns": ["x", "y", "valid"],
            }
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
