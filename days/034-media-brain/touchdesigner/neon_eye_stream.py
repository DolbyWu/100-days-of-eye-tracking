"""Decode the Neon eye RTSP stream with the SDK from the bridge environment."""

import argparse
import asyncio
import socket
import sys
from time import monotonic
from urllib.parse import urlsplit, urlunsplit

import numpy as np
from pupil_labs.realtime_api import receive_video_frames


def resolved_url(url):
    # The SDK's async DNS resolver does not use the system's mDNS resolution.
    address = urlsplit(url)
    if address.scheme != "rtsp" or not address.hostname:
        raise ValueError("Expected an RTSP URL for the Neon eye stream.")
    host = socket.getaddrinfo(address.hostname, address.port or 554, type=socket.SOCK_STREAM)[0][4][0]
    authority = f"[{host}]" if ":" in host else host
    if address.port is not None:
        authority += f":{address.port}"
    if "@" in address.netloc:
        authority = f"{address.netloc.rsplit('@', 1)[0]}@{authority}"
    return urlunsplit(address._replace(netloc=authority))


async def stream(url, width, height):
    next_frame = 0.
    output = sys.stdout.buffer
    async for frame in receive_video_frames(url, run_loop=True):
        now = monotonic()
        if now < next_frame:
            continue
        next_frame = max(now, next_frame + 1 / 30)
        source = frame.av_frame
        scale = min(width / source.width, height / source.height)
        w, h = max(1, round(source.width * scale)), max(1, round(source.height * scale))
        eyes = frame.to_ndarray(format="rgb24", width=w, height=h)
        if (w, h) != (width, height):
            x, y = (width - w) // 2, (height - h) // 2
            canvas = np.zeros((height, width, 3), np.uint8)
            canvas[y:y + h, x:x + w] = eyes
            eyes = canvas
        output.write(eyes.tobytes())
        output.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("width", type=int)
    parser.add_argument("height", type=int)
    args = parser.parse_args()
    try:
        asyncio.run(stream(resolved_url(args.url), args.width, args.height))
    except BrokenPipeError:
        pass


if __name__ == "__main__":
    main()
