"""Render a clipped, scrolling caption above the short strand."""
from functools import lru_cache

import cv2
import numpy as np

STRAND_FONT = cv2.FONT_HERSHEY_DUPLEX
STRAND_SCALE = .56
STRAND_PADDING = 8
STRAND_GAP = 21


def strand_caption(mode):
    return STUDIES[mode].title


@lru_cache(maxsize=5)
def strand_size(mode):
    (width,height),_ = cv2.getTextSize(strand_caption(mode),STRAND_FONT,STRAND_SCALE,1)
    return width+STRAND_PADDING,height+10


@lru_cache(maxsize=5)
def ticker_mask(mode):
    width,height = strand_size(mode)
    sampling = 3
    size = width+STRAND_GAP,height
    border = np.zeros((height*sampling,size[0]*sampling),np.uint8)
    fill = border.copy()
    origin = 4*sampling,(height-6)*sampling
    message = strand_caption(mode)
    cv2.putText(border,message,origin,STRAND_FONT,STRAND_SCALE*sampling,255,10,cv2.LINE_AA)
    cv2.putText(fill,message,origin,STRAND_FONT,STRAND_SCALE*sampling,255,4,cv2.LINE_AA)
    return tuple(cv2.resize(mask,size,interpolation=cv2.INTER_AREA) for mask in (border,fill))


def strand_columns(mode,length,age):
    width,_ = strand_size(mode)
    visible = max(0,int(length))
    if visible>=width:
        # Once stretched far enough, show the entire phrase against the yellow strand.
        return (visible-width)//2,np.arange(width)
    phase = int(max(0.,age)*30)
    return 0,(np.arange(visible)+phase)%(width+STRAND_GAP)
