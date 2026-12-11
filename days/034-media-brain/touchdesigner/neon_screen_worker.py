"""Publish Day 23 screen homographies without retaining any scene-camera frames."""
import argparse
import asyncio
import json
from time import monotonic

from neon_eye_stream import resolved_url
from pupil_labs.realtime_api import receive_video_frames
from surface_mapping import SurfaceMapper


async def track(url, mapper):
    last_scan = 0.
    async for frame in receive_video_frames(resolved_url(url), run_loop=True):
        now = monotonic()
        if now - last_scan < .065:
            continue
        last_scan = now
        pixels = frame.bgr_buffer()
        valid = mapper.update(pixels, now)
        print(json.dumps({
            "at": now, "width": pixels.shape[1], "height": pixels.shape[0],
            "markers": mapper.marker_count,
            "matrix": mapper.matrix.tolist() if valid else None,
        }, allow_nan=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("layout")
    args = parser.parse_args()
    try:
        asyncio.run(track(args.url, SurfaceMapper(args.layout)))
    except BrokenPipeError:
        pass


if __name__ == "__main__":
    main()
