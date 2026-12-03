"""Align Day20's native meshes to Day22's tracked screen pose."""
from math import atan, degrees


def skull_spin_offset(pose,placement_yaw):
    if placement_yaw is None or pose.yaw==placement_yaw:
        return np.zeros(3,np.float32)
    # Keep the skull center fixed even though tracked placement uses the eye plane.
    resting = rotate(pose._replace(yaw=placement_yaw))
    return (rotate(pose)-resting) @ EYES


def show_day20(root,cycle,width,height):
    pose = cycle.object
    if root.fetch('day20_pose',None)!=pose:
        root.store('day20_pose',pose)
        camera = root.op('orbit')
        # Match the screen-space projection used by the on-face skull.
        camera.par.fov = degrees(2*atan(.095*width/(2*pose.scale)))
        camera.par.winx = .5-pose.x/width
        camera.par.winy = pose.y/height-.5
        transform = root.op('anatomy_transform')
        transform.par.rx = degrees(pose.pitch)
        transform.par.ry = degrees(pose.yaw)
        transform.par.rz = degrees(pose.roll)
        offset = skull_spin_offset(pose,cycle.placement_yaw)
        transform.par.tx,transform.par.ty,transform.par.tz = (float(v) for v in offset-EYES)
    layer = root.op('parked_view')
    case_active = root.par.Realityshow.eval() and root.par.Realitycase.eval()!='reference'
    threading_card = reality_gesture.card not in (None,'reference')
    layer.par.vec0valuex = 1. if case_active or threading_card else cycle.parked_openness
    if cycle.cue is None:
        layer.par.vec1valuez = 0
    else:
        layer.par.vec1valuex = cycle.cue[0]
        layer.par.vec1valuey = cycle.cue[1]
        layer.par.vec1valuez = 2 if cycle.phase=='carried' else 1
