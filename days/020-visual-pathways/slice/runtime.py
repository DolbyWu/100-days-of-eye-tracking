import cv2
import numpy as np
from datetime import datetime, timezone

gate = CaptureGate()
archive = []
serial = 0
cache = None
slice_gaze_engine = None


class SliceEmissionChannels:
    def __init__(self, features, levels, task_levels):
        self.features = features
        self.levels = levels
        self.task_levels = task_levels

    def __getitem__(self, name):
        if not name.startswith('activation_'):
            return self.features[name]
        region = name.removeprefix('activation_')
        if region.endswith(('_L', '_R')):
            region = region[:-2]
        return _SliceValue(max(self.levels.get(region, 0), self.task_levels.get(region, 0)))


class _SliceValue(float):
    def eval(self):
        return float(self)


def capture(root, state, trigger):
    global serial, cache
    if cache is None:
        folder = Path(project.folder)/'assets/mri'
        with np.load(folder/'atlas-slices.npz') as data:
            cache = json.loads((folder/'atlas.json').read_text()), dict(data)
    manifest, data = cache
    orient = root.par.Sliceorientation.eval()
    planes, masks = data[orient+'_mri'], data[orient+'_labels']
    last = len(planes)-1
    index = round(root.par.Slicedepth.eval()*last)
    mapping = manifest['mapping']
    strongest = max(mapping,key=lambda key:max(state['emission'].get(key,(0,0,0))))
    if max(state['emission'].get(strongest,(0,0,0))) >= .015:
        area = np.count_nonzero(np.isin(masks,mapping[strongest]),axis=(1,2))
        candidates = np.flatnonzero(area >= max(1,area.max()*.55))
        if candidates.size:
            index = int(candidates[np.argmin(abs(candidates-index))])
    image = planes[index]
    tile = np.zeros((232,256,4),np.uint8)
    tile[:,:,3] = 255
    height,width = image.shape
    factor = min(244/width,204/height)
    resized = cv2.resize(image,(round(width*factor),round(height*factor)),interpolation=cv2.INTER_CUBIC)
    h,w = resized.shape
    x,y = (256-w)//2,(204-h)//2
    tile[y:y+h,x:x+w,:3] = resized[:,:,None]
    highlighted = []
    label_plane = cv2.resize(masks[index],(w,h),interpolation=cv2.INTER_NEAREST)
    canvas = tile[y:y+h,x:x+w,:3]
    for region, rgb in sorted(state['emission'].items(),key=lambda item:max(item[1])):
        strength = max(rgb)
        if region not in mapping or strength < .015:
            continue
        mask = np.isin(label_plane,mapping[region])
        if not mask.any():
            continue
        tint = np.asarray(rgb)/strength*255
        opacity = min(.83,.36+strength*.35)
        canvas[mask] = np.uint8(canvas[mask]*(1-opacity)+tint*opacity)
        rim = mask & ~cv2.erode(mask.astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)
        canvas[rim] = np.uint8(tint)
        highlighted.append(region)
    cv2.rectangle(tile,(0,0),(255,231),(105,105,105,255),1)
    serial += 1
    stamp = datetime.now(timezone.utc)
    label = f'{serial:03d}   {orient.upper()} {index+1:03d}   {stamp:%H:%M:%S}'
    cv2.putText(tile,label,(8,223),cv2.FONT_HERSHEY_SIMPLEX,.44,(220,220,220,255),1,cv2.LINE_AA)
    metadata = dict(state,index=serial,captured_utc=stamp.isoformat(),orientation=orient,
                    depth=index/last,voxel_index=manifest['indices'][orient][index],
                    affine=manifest['affine'],highlighted_regions=highlighted,
                    registration='Shared CerebrA label and MRI voxel grid',trigger=trigger,anatomical_source='CerebrA / ICBM152 2009c symmetric')
    archive.append((monotonic(), tile, metadata))
    del archive[:-int(root.par.Slicemax)]
    step = root.par.Slicestep.eval()
    next_index = index + max(3,round(step*last)) if step else index
    root.par.Slicedepth = (next_index if next_index<=last else 0)/last

def slice_before(root, packet, now, source):
    gate.double_s = root.par.Blinkwindow.eval()
    state = gate.observe(packet,now,source,root.par.Slicemode.eval())
    if state is not None:
        try:
            capture(root,state,'double blink')
        except (OSError, ValueError, KeyError) as exc:
            gate.reason = str(exc)

def slice_after(scriptOp):
    root = scriptOp.parent()
    if not root.par.Slicemode.eval():
        return
    global slice_gaze_engine
    packet,now = slice_packet
    if slice_gaze_engine is None:
        slice_gaze_engine = Signals(json.loads(root.op('mapping').text))
    event,until = root.fetch('trigger',('',0))
    event = event if now < until and event != 'blink' else ''
    gaze_levels = slice_gaze_engine.step(dict(packet,blink=0),now,event)
    channels = SliceEmissionChannels(scriptOp,gaze_levels,saccade_task.activation(now))
    request = root.fetch('slice_request',0)
    manual = request != scriptOp.fetch('slice_processed_request',0)
    if not gate.fresh and not manual:
        return
    emission = {}
    for name,fn in slice_materials.items():
        emission[name] = tuple(fn(root,scriptOp if manual else channels))
    state = dict(emission=emission, mode=root.par.Emotionmode.eval(), task=root.par.Taskmode.eval(),
                 source='mock' if root.par.Mock.eval() else 'Neon OSC')
    gate.remember(packet,now,state,pulse=now<engine.flash_until or root.fetch('trigger',('',0))[0]=='blink' and now<root.fetch('trigger',('',0))[1])
    if manual:
        scriptOp.store('slice_processed_request',request)
        try:
            capture(root,dict(state,source_timestamp_s=packet.get('gaze_t')),'manual')
        except (OSError,ValueError,KeyError) as exc:
            gate.reason = str(exc)
