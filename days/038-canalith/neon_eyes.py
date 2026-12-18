from threading import Thread
from time import monotonic
from pathlib import Path
import subprocess,shutil,numpy as np
latest=None
worker=None
wanted=0.
current=''
def receive(folder):
    global latest
    py=folder.parents[2]/'touchdesigner/.venv/bin/python'
    ff=shutil.which('ffmpeg') or '/opt/homebrew/bin/ffmpeg'
    while monotonic()-wanted<2:
        try:
            url=current or subprocess.check_output([str(py) if py.exists() else 'python3',str(folder/'find_eyes.py')],timeout=14,stderr=subprocess.DEVNULL).decode().strip()
            if url.startswith('rtsp://'):
                args=[ff,'-nostdin','-loglevel','error','-rtsp_transport','udp','-timeout','3500000','-analyzeduration','200000','-probesize','160000','-i',url,'-vf','fps=30,scale=384:192','-f','rawvideo','-pix_fmt','gray','pipe:1']
                with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as child:
                    try:
                        while monotonic()-wanted<2:
                            buf=child.stdout.read(384*192)
                            if len(buf)!=384*192:break
                            latest=(monotonic(),np.frombuffer(buf,np.uint8).reshape(192,384))
                    finally:
                        if child.poll() is None:child.terminate()
        except (OSError,subprocess.SubprocessError):pass
        __import__('time').sleep(1.)
def onCook(scriptOp):
    global wanted,current,worker
    wanted=monotonic()
    current=parent().par.Eyeurl.eval().strip()
    if worker is None or not worker.is_alive():
        worker=Thread(target=receive,args=(Path(project.folder),),daemon=True)
        worker.start()
    item=latest
    rgba=np.zeros((192,384,4),np.uint8)
    if item and wanted-item[0]<.45:rgba[:,:,:3]=item[1][::-1,:,None]
    rgba[:,:,3]=255
    scriptOp.copyNumpyArray(rgba)
