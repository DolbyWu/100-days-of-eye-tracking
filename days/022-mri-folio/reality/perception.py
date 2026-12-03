"""Research-informed image treatments for the live Mac camera."""
from collections import deque
from functools import lru_cache
from math import cos, sin

import cv2
import numpy as np


class CameraPerception:
    def __init__(self):
        self.mode = None
        self.started = 0.
        self.history = deque(maxlen=22)

    def apply(self,frame,mode,now,face=None,visibility=1.):
        if self.mode!=mode:
            self.mode,self.started = mode,now
            self.history.clear()
        if mode=='reference' or frame is None:
            return frame
        elapsed = now-self.started
        h,w = frame.shape[:2]
        if mode=='fragmentation':
            return soften_contours(frame,elapsed)
        if mode=='micropsia':
            return micropsia(frame)
        if mode=='contrast':
            return contrast_veil(frame)
        if mode=='motion':
            if not self.history or now-self.history[-1][0]>=.018:
                self.history.append((now,frame.copy()))
            near = min(self.history,key=lambda item:abs(now-item[0]-.095))[1]
            far = min(self.history,key=lambda item:abs(now-item[0]-.22))[1]
            ghost = cv2.addWeighted(near,.60,far,.40,0)
            return cv2.addWeighted(frame,.58,ghost,.42,0)
        if mode=='depth':
            return depth_cues(frame,elapsed,w,h)
        if mode=='hallucination' and face is not None:
            return face_distortion(frame,face,elapsed,visibility)
        return frame


@lru_cache(maxsize=4)
def pixel_grid(height,width):
    return np.mgrid[:height,:width].astype(np.float32)


def smoothstep(low,high,value):
    t = np.clip((value-low)/(high-low),0,1)
    return t*t*(3-2*t)


def micropsia(frame):
    h,w = frame.shape[:2]
    y,x = pixel_grid(h,w)
    dx,dy = x-.52*(w-1),y-.43*(h-1)
    distance = np.hypot(dx,dy)/max(1,.72*min(h,w))
    weight = 1-smoothstep(.16,1.38,distance)
    scale = 1+.86*weight*.95
    return cv2.remap(frame,x+dx*(scale-1),y+dy*(scale-1),
                     cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)


def soften_contours(frame,elapsed):
    # Continuous, local warps stand in for difficulty grouping neighboring edges.
    h,w = frame.shape[:2]
    y,x = pixel_grid(h,w)
    u,v = x/w,y/h
    center = .48+.065*sin(.50*elapsed)
    field = np.exp(-3.5*(u-center)**2-4.2*(v-.49)**2)
    bend = np.sin(14.0*v+2.9*u+.85*elapsed)
    cross = np.sin(11.0*u-2.3*v-.66*elapsed)
    shifted = cv2.remap(frame,x+w*.021*field*bend,y+h*.019*field*cross,
                        cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
    drift = cv2.GaussianBlur(shifted,(0,0),max(.7,h*.004))
    weight = (.31*field*(.5+.5*np.sin(23.*v-4.*u+.47*elapsed))**2)[:,:,None]
    return np.uint8(shifted*(1.-weight)+drift*weight)


def contrast_veil(frame):
    # Reduce local contrast and let the scene's actual highlights bloom.
    h,w = frame.shape[:2]
    gray = cv2.cvtColor(frame,cv2.COLOR_RGB2GRAY)
    base = cv2.cvtColor(cv2.GaussianBlur(gray,(0,0),1.8),cv2.COLOR_GRAY2RGB)
    flat = cv2.addWeighted(frame,.38,base,.37,29).astype(np.float32)
    low = cv2.resize(gray,(max(8,w//5),max(8,h//5)),interpolation=cv2.INTER_AREA)
    threshold = float(np.clip(np.percentile(low,87),72,222))
    highlights = smoothstep(threshold-16.,min(255.,threshold+34.),low.astype(np.float32))
    sigma = max(1.1,low.shape[0]*.035)
    halo = cv2.GaussianBlur(highlights,(0,0),sigma*2.6)
    inner = cv2.GaussianBlur(highlights,(0,0),sigma)
    glow = cv2.resize(.33*halo+.43*inner,(w,h),interpolation=cv2.INTER_LINEAR)
    colors = np.float32((.86,.94,1.))
    return np.uint8(np.clip(flat+(255.-flat)*glow[:,:,None]*colors,0,255))


def depth_cues(frame,elapsed,w,h):
    y,x = pixel_grid(h,w)
    luminance = cv2.cvtColor(frame,cv2.COLOR_RGB2GRAY)
    lighting = cv2.GaussianBlur(luminance,(0,0),max(2,w*.024)).astype(np.float32)/255
    slabs = np.floor(lighting*4.99)*.25-.5
    shift = slabs*w*(.047+.016*sin(elapsed*1.1))*(.78+.22*np.cos(y/h*6.28))
    displaced = cv2.remap(frame,x+shift,y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
    return cv2.convertScaleAbs(displaced,alpha=.85,beta=15)


def face_distortion(frame,face,elapsed,visibility):
    # Use only the current live camera. The glasses, facial texture and surroundings
    # stay registered while small parts of the image shift and separate in color.
    h,w = frame.shape[:2]
    scale = max(15.,float(face.scale))
    cx,cy = float(face.x),float(face.y)+.21*scale
    radius = 1.06*scale
    left,right = max(0,int(cx-radius)),min(w,int(cx+radius)+1)
    top,bottom = max(0,int(cy-radius)),min(h,int(cy+radius)+1)
    if left>=right or top>=bottom:
        return frame
    y,x = pixel_grid(bottom-top,right-left)
    x,y = x+left,y+top
    dx,dy = (x-cx)/scale,(y-cy)/scale
    turn,lean = cos(face.roll),sin(face.roll)
    u,v = dx*turn-dy*lean,dx*lean+dy*turn
    r = np.hypot(u/.65,v/.80)
    inner = 1.-smoothstep(.53,1.12,r)
    edge = np.exp(-((r-.87)/.21)**2)*(1.-smoothstep(1.11,1.30,r))
    fade = visibility*float(smoothstep(0.,.45,elapsed))
    drift = .60+.40*sin(1.4*elapsed)
    dx = scale*.044*inner*np.sin(6.3*v+1.1*elapsed)
    dy = scale*.017*inner*np.sin(5.1*u-1.0*elapsed)
    # Two edge strips slide in opposite directions in a slow, localized pulse.
    strips = np.exp(-((v+.22)/.027)**2)*smoothstep(.06,.53,u)
    strips -= np.exp(-((v-.26)/.034)**2)*smoothstep(.04,.55,-u)
    glitch = strips*edge*(.32+.68*max(0.,cos(2.1*elapsed))**3)
    sample_x = np.float32(x+fade*(dx+scale*.092*glitch))
    sample_y = np.float32(y+fade*dy)
    sample = cv2.remap(frame,sample_x,sample_y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
    separation = np.float32(fade*scale*.045*edge*(.65+.35*drift))
    channels = (
        cv2.remap(frame[:,:,0],sample_x-separation,sample_y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101),
        sample[:,:,1],
        cv2.remap(frame[:,:,2],sample_x+separation,sample_y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101),
    )
    base = frame[top:bottom,left:right]
    weight = (fade*(1.-smoothstep(.87,1.18,r)))[:,:,None]
    colors = np.float32(np.dstack(channels))
    layer = base*(1.-weight)+colors*weight
    teal = fade*(.29*edge*smoothstep(-.20,.56,u)*(.7+.3*drift)+.18*np.maximum(glitch,0.))
    violet = fade*(.25*edge*smoothstep(-.12,.50,-u)+.15*np.maximum(-glitch,0.))
    layer += (255.-layer)*(teal[:,:,None]*np.float32((.03,.65,1.))
                           +violet[:,:,None]*np.float32((.89,.14,.73)))
    result = frame.copy()
    result[top:bottom,left:right] = np.uint8(np.clip(layer,0,255))
    return result
