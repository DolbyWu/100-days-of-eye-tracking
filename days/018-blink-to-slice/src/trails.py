def onCook(scriptOp):
    _=absTime.frame
    scriptOp.clear()
    module=parent().op('silk_source').module
    frames=getattr(module,'history',())
    if len(frames)<2:return
    for index in range(0,1200,2):
        line=scriptOp.appendPoly(len(frames),closed=False,addPoints=True)
        for k,(_,positions) in enumerate(frames):
            line[k].point.P=tuple(positions[index])
