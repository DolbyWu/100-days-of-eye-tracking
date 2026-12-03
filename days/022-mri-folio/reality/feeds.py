"""Read Neon eye video through the local bridge environment, with FFmpeg fallback."""
from pathlib import Path
import shutil
import subprocess
from threading import Thread
from time import monotonic

import numpy as np


class EyeReceiver:
    width, height = 512, 256

    def __init__(self, folder):
        self.process = None
        self.sources = ()
        self.next_source = 0
        self.frame = None
        self.retry = 0.
        self.started = 0.
        self.attempts = ()
        runner = folder.parents[2]/'touchdesigner/.venv/bin/python'
        helper = folder/'reality/neon_video.py'
        self.bridge = (str(runner),str(helper)) if runner.is_file() and helper.is_file() else ()
        self.executable = shutil.which('ffmpeg') or next(
            (p for p in ('/opt/homebrew/bin/ffmpeg','/usr/local/bin/ffmpeg') if Path(p).is_file()), None)

    def read(self, process):
        try:
            while process is self.process:
                payload = process.stdout.read(self.width*self.height*3)
                if len(payload) != self.width*self.height*3 or process is not self.process:
                    break
                frame = np.frombuffer(payload,np.uint8).reshape(self.height,self.width,3)
                self.frame = (process,monotonic(),frame)
        finally:
            process.stdout.close()
            process.wait()

    def get(self, sources):
        now = monotonic()
        process = self.process
        frame = self.frame
        current_frame = frame is not None and frame[0] is process and process is not None
        last = frame[1] if current_frame else self.started
        sources_changed = sources != self.sources
        if sources_changed:
            self.sources, self.next_source, self.retry = sources, 0, 0.
            self.attempts = tuple((address,driver) for driver,program in
                                  (('bridge',self.bridge),('ffmpeg',self.executable))
                                  if program for address in sources)
        timeout = 5. if current_frame else 10.
        if sources_changed or process is not None and now-last > timeout:
            self.process, self.frame = None, None
            if process is not None and process.poll() is None:
                process.terminate()
        elif current_frame and now-last < 1.:
            return frame[2]
        if self.attempts and now >= self.retry and (
            self.process is None or self.process.poll() is not None
        ):
            address,driver = self.attempts[self.next_source]
            self.next_source = (self.next_source+1) % len(self.attempts)
            command = ([*self.bridge,address,str(self.width),str(self.height)]
                       if driver=='bridge' else
                       [self.executable,'-nostdin','-loglevel','error','-rtsp_transport','udp',
                        '-timeout','4000000','-i',address,'-map','0:v:0','-an',
                        '-vf',f'scale={self.width}:{self.height}', '-fps_mode','passthrough',
                        '-pix_fmt','rgb24','-f','rawvideo','pipe:1'])
            self.retry = now+2.
            try:
                self.process = subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            except OSError:
                self.process = None
                return None
            self.started = now
            Thread(target=self.read,args=(self.process,),daemon=True).start()
        return None
