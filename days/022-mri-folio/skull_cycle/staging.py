"""Shared live and preview compositor for the reversible skull."""
import numpy as np


def draw_skull_cycle(model,canvas,state,head, now, strength, gust, visibility=1.):
    age = state.age(now)
    phase = state.phase
    if phase=='carried' and state.object is not None and state.parked_openness is None:
        model.skull(canvas,state.object,1.,None,solid=True)
    elif phase=='attached' and head is not None:
        model.skull(canvas,head,strength*visibility,None)
    elif phase=='forming' and head is not None:
        reverse = .77*(1-ease(0,.65,age))
        model.dust(canvas,head,float(reverse),gust)
        model.skull(canvas,head,strength*visibility*float(ease(.04,.57,age)),float(reverse))
    elif phase=='dissolving':
        if head is not None and age<.86:
            model.skull(canvas,head,strength*visibility,age)
        model.dust(canvas,state.origin,age,gust)
    return canvas
