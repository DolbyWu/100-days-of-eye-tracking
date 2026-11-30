def left_menu(hands, stamp, aspect):
    left = np.asarray(hands.get('left'))
    tips = [4,8,12,16,20]
    if left.shape != (21,3) or np.min(left[[0,9,*tips],2]) <= .23:
        return None
    xy = left[:,:2]*aspect
    palm = np.linalg.norm(xy[0]-xy[9])
    if palm <= .035:
        return None
    reach = np.linalg.norm(xy[tips]-xy[0],axis=1)/palm
    if np.count_nonzero(reach[1:] > 1.4) < 3:
        return None
    return stamp, [(1-float(left[k,0]),1-float(left[k,1])) for k in tips]
