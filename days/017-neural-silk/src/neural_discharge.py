"""Activation-driven Physarum-style agents on the projected anatomy."""
import json
from time import monotonic

import cv2
import numpy as np

WIDTH, HEIGHT = 320, 180
rng = np.random.default_rng(173)
trail = np.zeros((HEIGHT, WIDTH), np.float32)
positions = np.empty((0, 2))
heading = np.empty(0)
remaining = np.empty(0)
landmarks = None
last = None
view_state = None
gx, gy = np.meshgrid(np.arange(WIDTH), np.arange(HEIGHT))


def onCook(scriptOp):
    global positions, heading, remaining, landmarks, last, view_state
    _ = absTime.frame
    root = scriptOp.parent()
    now = monotonic()
    if last is not None and now-last < 1/35:
        return
    dt = 1/30 if last is None else min(now-last, .12)
    last = now
    pivot = root.op('anatomy_transform')
    az, el, yaw = (root.par.Azimuth.eval(), root.par.Elevation.eval(), pivot.par.ry.eval())
    scale = pivot.par.scale.eval()
    view = np.array([az-yaw, el, 80*scale])
    if view_state is None or np.max(abs(view-view_state)) > 2.5 or not root.par.Growth.eval():
        trail.fill(0)
        positions = positions[:0]
        heading = heading[:0]
        remaining = remaining[:0]
        view_state = view

    cortex = scriptOp.inputs[0].numpyArray(delayed=True) if root.par.Growth.eval() else None
    rgba = np.zeros((HEIGHT, WIDTH, 4), np.float32)
    if cortex is not None:
        if landmarks is None:
            landmarks = json.loads(root.op('landmarks').text)
        features = root.op('features')
        az, el = np.radians([az-yaw, el])
        projection = scale*WIDTH/root.op('orbit').par.orthowidth.eval()
        mask = cv2.resize(cortex[:,:,:3].max(2), (WIDTH, HEIGHT)) > .032
        attractors = np.zeros_like(trail)
        seeds, weights = [], []
        for key, (x, y, z) in landmarks.items():
            channel = features['activation_'+key]
            if channel is None:
                continue
            suffix = key.replace('_','').lower()
            gain = getattr(root.par,'Gain'+suffix).eval()
            manual = getattr(root.par,'Emit'+suffix).eval()
            level = max(channel.eval(), manual)*gain
            if not np.isfinite(level) or level < .065:
                continue
            px = WIDTH/2 + projection*(np.cos(az)*x-np.sin(az)*z)
            py = HEIGHT/2 + projection*(np.cos(el)*y-np.sin(el)*(np.sin(az)*x+np.cos(az)*z))
            distance2 = (gx-px)**2+(gy-py)**2
            attractors += np.exp(-distance2/48)*min(level,1.)
            if key in ('brainstem','cerebellum'):
                mask |= distance2 < 72
            nearby = np.argwhere(mask & (distance2 < 85))
            if len(nearby):
                seeds.append(nearby[:,::-1])
                weights.append(np.full(len(nearby), min(level,1.)/len(nearby)))

        remaining -= dt
        alive = remaining > 0
        positions, heading, remaining = positions[alive], heading[alive], remaining[alive]
        if seeds:
            seeds = np.concatenate(seeds)
            weights = np.concatenate(weights)
            count = int(min(220, 4800*dt*weights.sum()))
            new = seeds[rng.choice(len(seeds),count,p=weights/weights.sum())].astype(float)
            positions = np.concatenate((positions,new))[-2400:]
            heading = np.r_[heading,rng.uniform(-np.pi,np.pi,count)][-2400:]
            remaining = np.r_[remaining,rng.uniform(.23,.75,count)][-2400:]

        trail[:] *= np.exp(-dt*3.1)
        if len(positions):
            field = cv2.GaussianBlur(trail,(3,3),.65) + .18*attractors
            def offset(angle, dist):
                return np.clip(positions+dist*np.column_stack((np.cos(angle),np.sin(angle))),
                               [0,0],[WIDTH-1,HEIGHT-1])
            def sample(angle):
                x,y = offset(angle,3.6).astype(int).T
                return field[y,x]
            left, right = sample(heading+.65), sample(heading-.65)
            turn = np.where(np.maximum(left,right)>sample(heading),np.sign(left-right)*.44,0.)
            heading += turn + rng.normal(0,.18,len(heading))
            next_position = offset(heading,min(5.,dt*100))
            x,y = next_position.astype(int).T
            valid = mask[y,x]
            heading[~valid] += 2.1
            old = positions[valid].copy()
            positions[valid] = next_position[valid]
            for t in (.33,.66,1.):
                x,y = (old*(1-t)+positions[valid]*t).astype(int).T
                np.add.at(trail,(y,x),.055)
            x,y = positions[valid].astype(int).T
            rgba[y,x,:3] = (1.0,.29,.016)
        trail[:] = np.minimum(trail,1)*mask
        glow = cv2.GaussianBlur(trail,(5,5),1.)
        rgba[:,:,:3] += trail[:,:,None]*np.array([1.18,.31,.018])
        rgba[:,:,:3] += glow[:,:,None]*np.array([.48,.10,.008])
    rgba[:,:,3] = 1
    scriptOp.copyNumpyArray(rgba)
    scriptOp.store('active_agents',len(positions))
