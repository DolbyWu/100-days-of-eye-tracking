import cv2

def perceptual_loss(frame, mask, strength):
    """Dark teaching mask with a narrow feather at the anatomical boundary."""
    if not mask.any() or strength <= 0:
        return frame
    if mask.all():
        return np.uint8(frame*(1-strength))
    inside=cv2.distanceTransform(mask.astype(np.uint8),cv2.DIST_L2,5)
    fade=np.clip(inside/max(2,frame.shape[0]*.025),0,1)
    alpha=(fade*fade*(3-2*fade)*strength)[:,:,None]
    return np.uint8(frame*(1-alpha))


def onCook(scriptOp):
    root=scriptOp.parent()
    base=scriptOp.inputs[0]
    scene=scene_frame(root).astype(np.float32)/255
    _=absTime.frame
    img=np.zeros((base.height,base.width,4),np.uint8)
    h,w=img.shape[:2]
    width=height=min(round(w*.225),round(h*.32))
    margin=max(12,round(w*.018))
    gap=max(10,round(w*.012))
    left=w-margin-2*width-gap
    y0=max(28,round(h*.046))
    draw_cards(img,root)
    mode=root.par.Visionfield.eval()
    if scene is None or not np.any(scene[:,:,3]):
        frame=np.zeros((height,width,3),np.uint8)
        cv2.putText(frame,'WAITING FOR SCENE VIDEO',(8,height//2),0,.42,(200,200,200),1,cv2.LINE_AA)
    else:
        source=scene[::-1,:,:3]
        sh,sw=source.shape[:2]
        side=min(sh,sw)
        source=source[(sh-side)//2:(sh+side)//2,(sw-side)//2:(sw+side)//2]
        frame=np.uint8(np.clip(cv2.resize(source,(width,height))*255,0,255))
    y,x=np.mgrid[0:height,0:width].astype(np.float32)
    y/=height
    x/=width
    circle=(x-.5)**2+(y-.5)**2 <= .5**2
    gaze=(.5,.5)
    if root.par.Followgaze.eval():
        osc=root.op('neon')
        gx,gy,valid=(osc[k] for k in ('gx','gy','valid'))
        if gx is not None and gy is not None and valid is not None and valid.eval() == 1:
            candidate=(gx.eval(),gy.eval())
            if all(0 <= value <= 1 for value in candidate):
                sw,sh=640,480
                gaze=((candidate[0]*sw-(sw-sh)/2)/sh,candidate[1])
    previews=[]
    draw_vision_dashboard(img,root,monotonic())
    for i,eye in enumerate(('L','R')):
        panel=frame.copy()
        mask=loss(mode,eye,x,y,gaze)
        if scene is not None and np.any(scene[:,:,3]):
            panel=perceptual_loss(panel,mask,root.par.Lossstrength.eval())
        if mode=='perception' and scene is not None and np.any(scene[:,:,3]):
            dx=round(8+4*np.sin(absTime.seconds*1.5))
            ghost=np.roll(panel,dx,axis=1)
            edge=cv2.Canny(cv2.cvtColor(ghost,cv2.COLOR_RGB2GRAY),65,145)
            panel=np.uint8(np.clip(panel.astype(np.float32)+edge[:,:,None]*np.array([.12,.34,.43]),0,255))
        previews.append(panel)
        x0=left+i*(width+gap)
        view=img[y0:y0+height,x0:x0+width]
        view[circle,:3]=panel[circle]
        view[circle,3]=255
        cv2.circle(img,(x0+width//2,y0+height//2),width//2-1,(118,192,195,255),1,cv2.LINE_AA)
        cv2.putText(img,'LEFT EYE' if i==0 else 'RIGHT EYE',(x0,y0-6),0,.45,(224,244,248,255),1,cv2.LINE_AA)
    captions={'righttract':'LEFT HOMONYMOUS HEMIANOPIA','rightv1':'LEFT HOMONYMOUS HEMIANOPIA',
              'lefttract':'RIGHT HOMONYMOUS HEMIANOPIA','leftv1':'RIGHT HOMONYMOUS HEMIANOPIA',
              'rightmeyer':'LEFT SUPERIOR QUADRANTANOPIA','leftmeyer':'RIGHT SUPERIOR QUADRANTANOPIA',
              'chiasm':'BITEMPORAL FIELD LOSS'}
    message=captions.get(mode) or next((symptom for site,symptom,_ in CARD_SITES if site==mode),'')
    draw_pathway(img,root,mode, y0+height+7,left,2*width+gap,previews)
    if message:
        font=max(.36,w/2950)
        tw=cv2.getTextSize(message,0,font,1)[0][0]
        pos=(max(5,(w-tw)//2),max(19,round(h*.034)))
        cv2.putText(img,message,pos,0,font,(232,237,232,180),2,cv2.LINE_AA)
        cv2.putText(img,message,pos,0,font,(0,0,0,255),1,cv2.LINE_AA)
    scriptOp.copyNumpyArray(img[::-1].copy())
