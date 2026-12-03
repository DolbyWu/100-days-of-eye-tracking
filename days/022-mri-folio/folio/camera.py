"""Shared local camera and Vision subprocess for Day22."""
import cv2
import numpy as np

import json
from queue import Empty, Full, Queue
import subprocess
from threading import Thread


TRACK_SIZE = (512,288)
OUTPUT_SIZE = (1280,720)


class VisionTracker:
    def __init__(self,path):
        self.queue = Queue(maxsize=1)
        self.latest = (0.,{})
        self.process = subprocess.Popen([str(path),*map(str,TRACK_SIZE)],stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        self.thread = Thread(target=self.read,daemon=True)
        self.thread.start()

    def read(self):
        try:
            while self.process.poll() is None:
                try:
                    image,stamp = self.queue.get(timeout=.5)
                except Empty:
                    continue
                self.process.stdin.write(image)
                self.process.stdin.flush()
                row = self.process.stdout.readline()
                if not row:
                    return
                self.latest = (stamp,json.loads(row))
        except (OSError,ValueError):
            return
        finally:
            self.close()

    def send(self, data, stamp):
        try:
            self.queue.get_nowait()
        except Empty:
            pass
        try:
            self.queue.put_nowait((data,stamp))
        except Full:
            pass

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()


def get_camera(top,mirror):
    if top.width < 16 or top.height < 16:
        return None
    frame = top.numpyArray(delayed=True)
    if frame is None:
        return None
    rgb = np.uint8(np.clip(frame[::-1,:,:3]*255,0,255))
    if rgb.max()<4:
        return None
    if mirror:
        rgb = rgb[:,::-1]
    out_w,out_h = OUTPUT_SIZE
    h,w = rgb.shape[:2]
    crop_w,crop_h = min(w,round(h*out_w/out_h)),min(h,round(w*out_h/out_w))
    x,y = (w-crop_w)//2,(h-crop_h)//2
    return cv2.resize(rgb[y:y+crop_h,x:x+crop_w],OUTPUT_SIZE,interpolation=cv2.INTER_LINEAR)
