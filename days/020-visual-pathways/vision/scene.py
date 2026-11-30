import shutil
import subprocess
from pathlib import Path
from threading import Thread
from time import monotonic
from urllib.parse import urlsplit, urlunsplit

W,H=640,480
worker = None
address = ''
latest = None
retry = 0.
last_frame = 0.

def read_scene(child):
    global latest,last_frame
    try:
        while True:
            frame=child.stdout.read(W*H*3)
            if len(frame)!=W*H*3 or child is not worker:
                break
            latest=np.frombuffer(frame,np.uint8).reshape(H,W,3)
            last_frame=monotonic()
    finally:
        child.stdout.close()
        child.wait()

def scene_frame(root):
    global worker,address,latest,retry,last_frame
    _=absTime.frame
    now=monotonic()
    url=''
    if root.par.Visionenabled.eval():
        url=root.par.Sceneurl.eval().strip()
        if not url:
            eye=urlsplit(root.par.Eyeurl.eval().strip())
            if eye.scheme=='rtsp' and eye.netloc:
                url=urlunsplit((eye.scheme,eye.netloc,eye.path or '/','camera=world&audioenable=off',''))
    if url!=address or worker and worker.poll() is None and now-last_frame>8:
        if worker and worker.poll() is None:
            worker.terminate()
        worker,latest,address,retry=None,None,url,0.
    if url and (worker is None or worker.poll() is not None) and now>=retry:
        retry=now+3
        latest=None
        ffmpeg=shutil.which('ffmpeg') or next((p for p in ('/opt/homebrew/bin/ffmpeg','/usr/local/bin/ffmpeg') if Path(p).is_file()),None)
        if ffmpeg:
            worker=subprocess.Popen([ffmpeg,'-nostdin','-loglevel','error','-rtsp_transport','udp','-timeout','4000000',
                   '-i',url,'-an','-vf',f'scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2',
                   '-pix_fmt','rgb24','-f','rawvideo','pipe:1'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            last_frame=now
            Thread(target=read_scene,args=(worker,),daemon=True).start()
    rgba=np.zeros((H,W,4),np.uint8)
    frame=latest
    if frame is not None and now-last_frame<2:
        rgba[:,:,:3]=frame[::-1]
        rgba[:,:,3]=255
    return rgba
