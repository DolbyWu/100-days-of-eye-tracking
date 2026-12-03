"""Landmark fixture used to exercise gestures without recording the camera."""
import numpy as np


def marks(x,y,kind):
    hand = np.ones((21,3),float)
    hand[0,:2] = x,y+55
    for finger in range(4):
        start = 5+finger*4
        offset = (-21,-7,8,21)[finger]
        hand[start,:2] = x+offset,y+12
        hand[start+1,:2] = x+offset,y-3
        hand[start+2,:2] = x+offset,y-13
        hand[start+3,:2] = x+offset,y-40 if kind=='palm' else y-7
        if kind=='fist':
            hand[start+2,:2] = x+offset,y+1
            hand[start+3,:2] = x+offset,y+15
        if kind=='pinch':
            hand[start+3,:2] = x+offset,y-3
    hand[1:5,:2] = ((x-26,y+40),(x-33,y+28),(x-42,y+17),(x-48,y))
    if kind=='pinch':
        hand[4,:2]=x-2,y
        hand[8,:2]=x+2,y
    hand[:,:2] /= (1280,720)
    return hand
