"""Read source-timed Neon gaze windows from the existing OSC bridges."""

from __future__ import annotations

import argparse
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass
import math
import socket
import struct
import time

import numpy as np


SAMPLE_RATE = 50
MAX_INTERPOLATION_GAP_S = 0.075
WINDOW_SAMPLES = SAMPLE_RATE


@dataclass(frozen=True)
class GazeWindow:
    """Top-left normalized x/y and a validity mask sampled at 50 Hz."""

    samples: np.ndarray
    start_s: float
    session: int
    epoch_ns: int | None
    coordinate_space: str


def resample_gaze(timestamps, xy, valid, sample_times, *, max_gap=MAX_INTERPOLATION_GAP_S):
    """Interpolate only between nearby valid samples. Missing rows are all zero.

    All timestamps are in seconds relative to the same epoch, increasing in
    the source. Invalid samples must stay in the sequence to interrupt gaps.
    """
    timestamps = np.asarray(timestamps, dtype=np.float64)
    xy = np.asarray(xy, dtype=np.float64)
    valid = np.asarray(valid, dtype=bool)
    grid = np.asarray(sample_times, dtype=np.float64)
    if timestamps.ndim != 1 or grid.ndim != 1:
        raise ValueError("Timestamp arrays must be one-dimensional")
    if xy.shape != (timestamps.size, 2) or valid.shape != timestamps.shape:
        raise ValueError("Expected one x, y pair and validity flag per source timestamp")
    if (not np.isfinite(timestamps).all() or not np.isfinite(grid).all()
            or np.any(np.diff(timestamps) <= 0) or not math.isfinite(max_gap) or max_gap <= 0):
        raise ValueError("Use finite, strictly increasing source times and a positive maximum gap")
    output = np.zeros((grid.size, 3), dtype=np.float32)
    if timestamps.size == 0:
        return output

    in_bounds = np.isfinite(xy).all(axis=1) & ((xy >= 0) & (xy <= 1)).all(axis=1)
    valid = valid & in_bounds
    right_index = np.searchsorted(timestamps, grid, side="left")
    right = np.minimum(right_index, timestamps.size - 1)
    left = np.maximum(right - 1, 0)
    exact_right = np.abs(timestamps[right] - grid) <= 1e-7
    exact_left = np.abs(timestamps[left] - grid) <= 1e-7
    exact = exact_right | exact_left
    source = np.where(exact_right, right, left)
    have_exact = exact & valid[source]
    output[have_exact, :2] = xy[source[have_exact]]
    output[have_exact, 2] = 1

    span = timestamps[right] - timestamps[left]
    between = ((~exact) & (right_index > 0) & (right_index < timestamps.size)
               & valid[left] & valid[right] & (span <= max_gap))
    fraction = ((grid[between] - timestamps[left[between]]) / span[between])[:, None]
    output[between, :2] = xy[left[between]] * (1 - fraction) + xy[right[between]] * fraction
    output[between, 2] = 1
    return output


def decode_bridge_bundle(packet: bytes) -> dict[str, float]:
    """Decode Day 12's immediate OSC bundle of named float32 samples."""
    if len(packet) < 16 or packet[:8] != b"#bundle\0":
        raise ValueError("Expected a Day 12 OSC bundle")
    values = {}
    offset = 16
    while offset < len(packet):
        if len(packet) - offset < 4:
            raise ValueError("Truncated OSC element length")
        size = struct.unpack_from(">I", packet, offset)[0]
        offset += 4
        end = offset + size
        if size < 12 or size % 4 or end > len(packet):
            raise ValueError("Invalid OSC element size")
        address_end = packet.find(b"\0", offset, end)
        if address_end <= offset or packet[offset] != 47:  # '/'
            raise ValueError("Invalid OSC address")
        tags = offset + ((address_end - offset + 4) // 4 * 4)
        if tags + 8 == end and packet[tags:tags + 4] == b",f\0\0":
            address = packet[offset + 1:address_end].decode("ascii")
            values[address] = struct.unpack_from(">f", packet, tags + 4)[0]
        offset = end
    return values


def _coordinates(packet: dict[str, float], surface: bool) -> tuple[float, float, bool]:
    if surface:
        x, y = packet.get("gx", -1), 1 - packet.get("gy", -1)
        available = packet.get("valid") == 1 and packet.get("surface_on") == 1
    elif "raw_gx" in packet and "raw_gy" in packet:
        x, y = packet.get("raw_gx", -1), packet.get("raw_gy", -1)
        available = packet.get("worn") == 1
    else:
        # TD-Neon.app's original bridge outputs smoothed, bottom-origin gaze.
        x, y = packet.get("gx", -1), 1 - packet.get("gy", -1)
        available = packet.get("valid") == 1
    return x, y, available and 0 <= x <= 1 and 0 <= y <= 1


def _epoch_ns(packet: dict[str, float]) -> int | None:
    words = [packet.get(f"epoch{i}", -1) for i in range(4)]
    if not all(0 <= word < 65536 and word.is_integer() for word in words):
        return None
    value = sum(int(word) << (16 * index) for index, word in enumerate(words))
    return value or None


def iter_live_windows(
    port=9012, *, timeout=10.0, surface=False, min_valid=0.8,
    stride_samples=WINDOW_SAMPLES,
    on_packet: Callable[[bytes], None] | None = None,
) -> Iterator[GazeWindow]:
    """Read one-second windows over loopback from Day 12.

    The timeout is the maximum wait for a usable window. Session changes and
    source gaps over 300 ms break a window instead of joining unrelated data.
    """
    if not 1 <= port <= 65535 or not math.isfinite(timeout) or timeout <= 0 or not 0 < min_valid <= 1:
        raise ValueError("Use a valid UDP port, positive timeout and 0 < min_valid <= 1")
    if not isinstance(stride_samples, int) or not 1 <= stride_samples <= WINDOW_SAMPLES:
        raise ValueError("Stride must be a number of samples between 1 and the window length")
    rows = deque()
    session = None
    epoch = None
    last_time = -math.inf
    first_index = 0
    grid_offsets = np.arange(WINDOW_SAMPLES)
    space = "surface" if surface else "scene"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(("127.0.0.1", port))
        deadline = time.monotonic() + timeout
        while True:
            message = f"No usable Neon {space} gaze window on 127.0.0.1:{port} within {timeout:g}s"
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(message)
            listener.settimeout(remaining)
            try:
                payload = listener.recv(65535)
                packet = decode_bridge_bundle(payload)
            except TimeoutError as exc:
                raise TimeoutError(message) from exc
            except ValueError:
                continue  # Other or malformed UDP traffic is not gaze data.
            if on_packet is not None:
                on_packet(payload)

            stamp, source = packet.get("gaze_t", -1), packet.get("session", -1)
            if not (math.isfinite(stamp) and stamp >= 0 and 1 <= source <= 2**23
                    and source.is_integer()):
                continue
            source = int(source)
            source_epoch = _epoch_ns(packet)
            if (source, source_epoch) != (session, epoch):
                session, epoch = source, source_epoch
                last_time = -math.inf
            if stamp <= last_time:
                continue  # Heartbeats can repeat the last captured sample.
            if stamp - last_time > 0.3:
                rows.clear()
                first_index = math.ceil(stamp * SAMPLE_RATE - 1e-7)
            last_time = stamp
            rows.append((stamp, *_coordinates(packet, surface)))
            grid = (first_index + grid_offsets) / SAMPLE_RATE
            if stamp + 1e-7 < grid[-1]:
                continue

            records = np.asarray(rows, dtype=np.float64)
            samples = resample_gaze(records[:, 0], records[:, 1:3], records[:, 3], grid)
            first_index += stride_samples
            while len(rows) > 1 and rows[1][0] < first_index / SAMPLE_RATE:
                rows.popleft()
            if samples[:, 2].mean() >= min_valid:
                yield GazeWindow(samples, float(grid[0]), session, epoch, space)
                deadline = time.monotonic() + timeout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=9012)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--surface", action="store_true", help="Require a valid Day 12 AprilTag surface")
    args = parser.parse_args()
    try:
        windows = iter_live_windows(args.port, timeout=args.timeout, surface=args.surface)
        try:
            window = next(windows)
        finally:
            windows.close()
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    count = int(window.samples[:, 2].sum())
    print(f"Received {count}/{WINDOW_SAMPLES} valid {window.coordinate_space} gaze samples at {SAMPLE_RATE} Hz")


if __name__ == "__main__":
    main()
