def reset_slice_session(root, features, module):
    module.archive.clear()
    module.serial = 0
    module.gate = module.CaptureGate()
    module.slice_gaze_engine = None
    features.store('slice_processed_request', root.fetch('slice_request', 0))
    root.par.Slicedepth.val = 0
    root.par.Manualemotion.val = 'neutral'
    root.par.Emotionmode.val = 'manual'
    if module.emotion_study is not None:
        study = module.emotion_study
        study.levels = dict.fromkeys(study.levels, 0.)
        study.emission = dict.fromkeys(study.emission, (0., 0., 0.))
