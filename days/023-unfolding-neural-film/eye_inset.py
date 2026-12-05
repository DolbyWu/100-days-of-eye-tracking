"""Day 23 placement and Companion selection for the infrared eye inset."""
import plistlib


EYE_INSET=(163,17,288,144)


class NeonEyes:
    def __init__(self,folder):
        self.receiver=EyeReceiver(folder.parent/'022-mri-folio')
        self.preference=Path.home()/'Library/Preferences/art.gazefluid.neonbridge.plist'
        self.sources=()
        self.next_lookup=0.

    def frame(self,now,enabled,url):
        if not enabled:
            return self.receiver.get(())
        url=url.strip()
        if url:
            return self.receiver.get((url,))
        if now>=self.next_lookup:
            self.next_lookup=now+2.
            try:
                data=plistlib.loads(self.preference.read_bytes())
                host=str(data.get('device','')).strip()
            except (OSError,ValueError,TypeError,plistlib.InvalidFileException):
                host=''
            if ':' in host and not host.startswith('['):
                host=f'[{host}]'
            preferred=f'rtsp://{host}:8086/?camera=eyes' if host else ''
            local='rtsp://neon.local:8086/?camera=eyes'
            self.sources=tuple(dict.fromkeys(source for source in (preferred,local) if source))
        return self.receiver.get(self.sources)


def draw_eye_inset(canvas,frame):
    # The corner AprilTag ends at x=148. Keep its white margin and the eye feed separate.
    x,y,width,height=EYE_INSET
    panel=canvas[y:y+height,x:x+width]
    if frame is None:
        panel[:]=(10,16,18,255)
        message='WAITING FOR NEON EYES'
        font=cv2.FONT_HERSHEY_SIMPLEX
        (text_width,_),_=cv2.getTextSize(message,font,.47,1)
        cv2.putText(panel,message,((width-text_width)//2,height//2+5),
                    font,.47,(176,200,202,255),1,cv2.LINE_AA)
    else:
        panel[:,:,:3]=cv2.resize(frame,(width,height),interpolation=cv2.INTER_AREA)
        panel[:,:,3]=255
    cv2.rectangle(panel,(0,0),(width-1,height-1),(111,205,205,255),1)


def draw_gaze_capture(canvas,gaze,show_eyes,target=None):
    x,y=point(gaze)
    on_tag=target is not None
    radius=12 if on_tag else 10
    if show_eyes:
        tx,ty=point(target) if target is not None else (x,y)
        gap=6 if target is not None else radius
        left,top,width,height=EYE_INSET
        start=(left+width//2,top+height)
        # Route along the lower edge of the video before dropping toward the gaze.
        if ty>=start[1]+12:
            knee=(start[0],start[1]+min(20,max(7,(ty-start[1])//3)))
            end=(tx,ty-gap)
            path=(start,knee,end)
        else:
            side=1 if tx>=start[0] else -1
            start=(left+width if side>0 else left,top+height//2)
            knee=(start[0]+side*11,start[1])
            path=(start,knee,(tx-side*gap,ty))
        line=np.int32(path)
        cv2.polylines(canvas,[line],False,rgba(TAG_SHADOW,.45 if on_tag else .29),3,cv2.LINE_AA)
        cv2.polylines(canvas,[line],False,rgba(PULSE,.90 if on_tag else .64),1,cv2.LINE_AA)
        cv2.circle(canvas,start,1,rgba(PULSE,.95),-1,cv2.LINE_AA)
    for sx in (-1,1):
        for sy in (-1,1):
            cx,cy=x+sx*radius,y+sy*radius
            corner=((cx-sx*6,cy),(cx,cy),(cx,cy-sy*6))
            cv2.polylines(canvas,[np.int32(corner)],False,rgba(TAG_SHADOW,.68),3,cv2.LINE_AA)
            cv2.polylines(canvas,[np.int32(corner)],False,rgba(PULSE,.98),1,cv2.LINE_AA)
