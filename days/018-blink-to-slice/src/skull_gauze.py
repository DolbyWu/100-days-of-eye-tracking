"""Birth, advection and short position histories for particles shed by the skull."""
from pathlib import Path
from time import monotonic

import numpy as np

rng = np.random.default_rng(47)
base = None
previous_angle = None
last_time = None
last_frame = None
last_motion = -np.inf
positions = np.empty((0, 3))
velocities = np.empty((0, 3))
births = np.empty(0)
lifetimes = np.empty(0)
phase = np.empty(0)
trail = np.empty((0, 5, 3))
trail_time = 0.
LIMIT = 7500


def onCook(scriptOp):
    global base, previous_angle, last_time, last_frame, last_motion, trail_time
    global positions, velocities, births, lifetimes, phase, trail
    frame = absTime.frame
    if frame == last_frame:
        return
    last_frame = frame
    root = scriptOp.parent()
    if base is None:
        base = np.load(Path(project.folder) / 'assets/skull_surface.npy')

    now = monotonic()
    elapsed = .016 if last_time is None else max(.001, now-last_time)
    last_time = now
    dt = min(.05, elapsed)
    angle = root.op('anatomy_transform').par.ry.eval()
    delta = 0. if previous_angle is None else (angle-previous_angle+180.) % 360.-180.
    previous_angle = angle
    speed = delta / elapsed
    if abs(speed) > 2.5:
        last_motion = now

    alive = (now-births < lifetimes) & (now-last_motion < .96)
    positions, velocities, births, lifetimes, phase, trail = [
        a[alive] for a in (positions, velocities, births, lifetimes, phase, trail)]
    if len(positions):
        rad = np.radians(-delta)
        c, s = np.cos(rad), np.sin(rad)
        # Keep existing particles and their histories in scene space as the parent turns.
        inverse_turn = np.array([[c,0,s], [0,1,0], [-s,0,c]])
        positions = positions @ inverse_turn.T
        velocities = velocities @ inverse_turn.T
        trail = trail @ inverse_turn.T
        x, y, z = positions.T
        curl = np.column_stack((np.sin(y*7+z*4), np.cos(z*6-x*4), np.sin(x*7-y*4)))
        velocities += curl * dt * .42
        velocities *= np.exp(-dt * .85)
        positions += velocities * dt

    if now-trail_time >= .044:
        trail[:, 1:] = trail[:, :-1].copy()
        trail[:, 0] = positions
        trail_time = now

    if abs(speed) > 2.5:
        count = min(900, int(dt * min(17000, 6000+abs(speed)*160)))
        x, y, z = base.T
        # Two thin moving contours shed adjacent strands with correlated velocities.
        turn_phase = np.radians(angle)
        fold = y + .16*np.sin(5*z+turn_phase) + .09*np.sin(7*x-2*turn_phase)
        lower = np.exp(-((fold+.30+.085*np.sin(turn_phase))/.105)**2)
        upper = np.exp(-((fold-.37+.12*np.cos(turn_phase))/.12)**2)
        weight = lower + .85*upper + .008
        points = base[rng.choice(len(base), size=count, p=weight/weight.sum())]
        radial = points - np.array([0,.05,0])
        radial /= np.maximum(.1, np.linalg.norm(radial, axis=1))[:, None]
        tangent = np.column_stack((points[:,2], np.zeros(count), -points[:,0]))
        ripple = np.sin(points[:,0]*8 + points[:,2]*5 + turn_phase)
        lift = (.08 + .22*ripple)[:, None]
        launch = (tangent*np.clip(np.radians(speed)*1.25,-2.8,2.8)
                  + radial*(.37+.14*ripple[:,None])
                  + lift*np.array([0.,1.,0.]))
        positions = np.vstack((positions, points))[-LIMIT:]
        velocities = np.vstack((velocities, launch))[-LIMIT:]
        births = np.r_[births, np.full(count, now)][-LIMIT:]
        lifetimes = np.r_[lifetimes, rng.uniform(.45,.92,count)][-LIMIT:]
        phase = np.r_[phase, points[:,1]*4+points[:,0]*3+angle*.026][-LIMIT:]
        trail = np.concatenate((trail, np.repeat(points[:, None], 5, axis=1)))[-LIMIT:]

    age = now-births
    fade = np.clip((lifetimes-age)/.26,0,1)*np.clip(age/.028,0,1)
    brightness = (.82+.18*np.cos(phase+age*2.4))*fade
    colors = np.repeat(brightness[:, None],3,axis=1)
    # The history taps fade toward each filament's tip.
    knots = trail[::2]
    segments = np.concatenate((positions[::2,None,:], knots), axis=1)
    strands = np.stack((.72*segments[:, :-1]+.28*segments[:, 1:],
                        .27*segments[:, :-1]+.73*segments[:, 1:]),axis=2)
    tail_colors = colors[::2,None,None,:]*np.array(
        [[.65,.58],[.51,.45],[.39,.33],[.27,.22],[.16,.10]])[None,:,:,None]
    xyz = np.concatenate((positions, strands.reshape(-1,3))) if len(positions) else np.zeros((1,3))
    rgb = np.concatenate((colors, tail_colors.reshape(-1,3))) if len(positions) else np.zeros((1,3))
    scriptOp.clear()
    scriptOp.numSamples = len(xyz)
    for name, values in zip('xyzrgb', (*xyz.T, *rgb.T)):
        scriptOp.appendChan(name).vals = values.tolist()
    scriptOp.store('alive', len(positions))
