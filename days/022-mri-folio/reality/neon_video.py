"""Pipe capped RGB frames from the existing Pupil Labs companion environment."""
import asyncio
import socket
import sys
from time import monotonic
from urllib.parse import urlsplit, urlunsplit

from pupil_labs.realtime_api import receive_video_frames


def resolved_url(url):
    parts = urlsplit(url)
    if not parts.hostname:
        return url
    info = socket.getaddrinfo(parts.hostname,parts.port or 554,type=socket.SOCK_STREAM)
    address = info[0][4][0]
    host = f'[{address}]' if ':' in address else address
    auth,separator,_ = parts.netloc.rpartition('@')
    return urlunsplit((parts.scheme,f'{auth}{separator}{host}:{parts.port or 554}',
                       parts.path,parts.query,parts.fragment))


async def receive(url,width,height):
    last = 0.
    async for video in receive_video_frames(resolved_url(url),run_loop=False):
        now = monotonic()
        if now-last<1/30:
            continue
        last = now
        resized = video.av_frame.reformat(width=width,height=height,format='rgb24')
        sys.stdout.buffer.write(resized.to_ndarray().tobytes())
        sys.stdout.buffer.flush()


if __name__ == '__main__':
    asyncio.run(receive(sys.argv[1],int(sys.argv[2]),int(sys.argv[3])))
