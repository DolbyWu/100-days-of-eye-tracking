"""Relay the existing Neon OSC stream into Tiny and TouchDesigner on loopback."""
from __future__ import annotations

import argparse
from contextlib import suppress
import fcntl
import json
from pathlib import Path
import socket
import sys
from time import monotonic, sleep

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gaze_adapter import ENCODER_ID, REVISION, load_adapter
from gaze_input import SAMPLE_RATE, iter_live_windows

LIVE_STRIDE_SAMPLES = 10


def analyze_gaze(samples, registers, forecast):
    """Measure eye movement in normalized frame coordinates and run the readout."""
    valid = samples[:, 2] > .5
    consecutive = valid[1:] & valid[:-1]
    analysis = {"valid_fraction": float(valid.mean())}
    if consecutive.any():
        velocity = np.linalg.norm(np.diff(samples[:, :2], axis=0)[consecutive], axis=1) * SAMPLE_RATE
        analysis["speed_norm_s"] = float(velocity.mean())
    if forecast is not None and forecast.has_discrimination:
        score = forecast.shift_score(samples, registers)
        if score is not None and np.isfinite(score):
            analysis.update(shift_score=float(score), horizon_ms=forecast.horizon_ms)
    return analysis


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=9000, help="Existing TD-Neon Bridge destination.")
    parser.add_argument("--mirror-port", type=int, default=9033, help="Unchanged OSC forwarded to TouchDesigner.")
    parser.add_argument("--surface", action="store_true", help="Require the bridge's AprilTag screen mapping.")
    parser.add_argument("--device-host", help="Optional specific Neon Companion host for the scene camera.")
    parser.add_argument("--checkpoint", type=Path, default=ROOT / "results/gaze_adapter.pt")
    parser.add_argument("--forecast", type=Path, default=ROOT / "results/gaze_forecast.npz")
    parser.add_argument("--state", type=Path, default=ROOT / "results/touchdesigner_state.json")
    parser.add_argument("--replay", action="store_true", help="Label output when driving the relay from OSC playback.")
    parser.add_argument("--limit", type=int, default=0, help="Stop after this many windows; zero runs continuously.")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or not 1 <= args.mirror_port <= 65535 or args.port == args.mirror_port:
        parser.error("Use two different UDP ports in the range 1–65535.")
    if args.limit < 0:
        parser.error("--limit must be non-negative.")
    args.state.parent.mkdir(parents=True, exist_ok=True)
    with args.state.with_suffix(".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.exit(1, "A Tiny gaze relay already owns this state file.\n")
        run(args)


def run(args):
    torch.set_num_threads(4)
    count = 0
    packets = 0
    started = monotonic()
    calibration_ok = None
    space = "surface" if args.surface else "scene"
    tmp = args.state.with_suffix(".tmp")

    def write(status, message, **data):
        payload = {
            "status": status,
            "message": message,
            "input_port": args.port,
            "output_port": args.mirror_port,
            "device_host": args.device_host,
            "clock": monotonic(),
            "coordinate_space": space,
            "packets_received": packets,
            "windows_encoded": count,
            "model": ENCODER_ID,
            "revision": REVISION,
            "heldout_beats_mean": calibration_ok,
            "window_interval_s": LIVE_STRIDE_SAMPLES / SAMPLE_RATE,
            "forecast_kind": (
                "tiny_and_gaze_score" if forecast is not None and forecast.has_discrimination else None
            ),
            **data,
        }
        tmp.write_text(json.dumps(payload, separators=(",", ":"), allow_nan=False))
        tmp.replace(args.state)

    forecast = None
    write("waiting", "Loading frozen Meta Tiny.")
    try:
        adapter, metadata = load_adapter(args.checkpoint)
        calibration_ok = metadata["heldout_adapter_nmse"] < metadata["heldout_mean_nmse"]
        if args.forecast.is_file():
            from gaze_forecast import load_forecast

            try:
                forecast = load_forecast(args.forecast)
            except (OSError, ValueError, KeyError) as exc:
                print(f"Gaze forecast unavailable: {exc}", file=sys.stderr, flush=True)
        write("waiting", f"Listening for the existing Neon Bridge on UDP {args.port}.")
        print(f"Tiny ready in {monotonic() - started:.2f}s; receiving UDP {args.port} and mirroring to {args.mirror_port}",
              flush=True)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as relay:
            def mirror(payload):
                nonlocal packets
                packets += 1
                relay.sendto(payload, ("127.0.0.1", args.mirror_port))

            while True:
                previous = packets
                try:
                    for window in iter_live_windows(
                        port=args.port, timeout=3.5, surface=args.surface, on_packet=mirror,
                        stride_samples=LIVE_STRIDE_SAMPLES,
                    ):
                        with torch.inference_mode():
                            values = adapter(torch.from_numpy(window.samples[None]))[0].numpy()
                        count += 1
                        status = "replay" if args.replay else "live"
                        write(status, "Recorded eye data via OSC." if args.replay else "Receiving Neon gaze.",
                              start_seconds=window.start_s,
                              source_session=window.session,
                              source_epoch_ns=str(window.epoch_ns) if window.epoch_ns is not None else None,
                              analysis=analyze_gaze(window.samples, values, forecast),
                              valid_fraction=float(window.samples[:, 2].mean()),
                              gaze_window=window.samples.tolist(),
                              registers=values.tolist())
                        if count == 1:
                            print(f"First {status} gaze window encoded as {tuple(values.shape)}.", flush=True)
                        if args.limit and count >= args.limit:
                            return
                except TimeoutError:
                    if packets == previous:
                        write("waiting", f"No OSC packets on UDP {args.port}. Waiting for Neon Companion.")
                    else:
                        write("waiting", f"Bridge packets received. Waiting for one second of usable {space} gaze.")
                except OSError as exc:
                    write("error", f"UDP {args.port}: {exc}. Close duplicate receivers if this port is already in use.")
                    print(f"OSC receiver error: {exc}", file=sys.stderr, flush=True)
                    sleep(2)
    except KeyboardInterrupt:
        write("waiting", "Model relay stopped.")
    except Exception as exc:
        write("error", f"{type(exc).__name__}: {exc}")
        raise
    finally:
        with suppress(FileNotFoundError):
            tmp.unlink()


if __name__ == "__main__":
    main()
