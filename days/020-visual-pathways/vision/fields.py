"""Image coordinates: x goes viewer-left to right; y goes top to bottom."""
import numpy as np

MODES = ('normal','leftnerve','rightnerve','centralleft','centralright',
         'chiasm','lefttract','righttract','leftmeyer','rightmeyer',
         'leftparietal','rightparietal','perception','leftv1','rightv1')

def loss(mode, eye, x, y, gaze=(.5,.5)):
    dx, dy = x-gaze[0], y-gaze[1]
    if mode == 'chiasm':
        return dx < 0 if eye == 'L' else dx > 0
    if mode in ('leftnerve','rightnerve'):
        return np.full(x.shape, eye == mode[0].upper())
    if mode in ('centralleft','centralright'):
        return ((dx/.12)**2+(dy/.16)**2 < 1) & (eye == mode[7].upper())
    if mode in ('leftv1','rightv1'):
        return dx > 0 if mode == 'leftv1' else dx < 0
    for site in ('tract','meyer','parietal'):
        if mode in ('left'+site,'right'+site):
            half = dx > 0 if mode.startswith('left') else dx < 0
            return half if site == 'tract' else half & (dy < 0 if site=='meyer' else dy > 0)
    return np.zeros(x.shape,dtype=bool)
