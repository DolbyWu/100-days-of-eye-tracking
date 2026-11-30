"""A pinch takes a card only on its down edge; tracking loss cancels the drag."""
CARD_SITES = (
    ('centralleft','Left central scotoma','Left central retinal pathway'),
    ('chiasm','Bitemporal hemianopia','Optic chiasm'),
    ('righttract','Left homonymous hemianopia','Right optic tract'),
    ('rightmeyer','Left superior quadrantanopia','Right Meyer loop'),
    ('rightparietal','Left inferior quadrantanopia','Right parietal optic radiation'),
)

class CardDrag:
    def __init__(self):
        self.pinched=False
        self.card=None
        self.anchor=None

    def update(self, point, ratio, hit, inside):
        if point is None:
            self.pinched=False
            self.card=None
            return None
        if not self.pinched and ratio < .36:
            self.pinched=True
            self.card=hit
        elif self.pinched and ratio > .62:
            self.pinched=False
            picked,self.card=self.card,None
            return picked if inside else None
        return None

card_drag=CardDrag()
thumbs={}
insertion=None

def draw_silk(img, texture, anchor, point, width, now):
    """Project the MRI onto a tapered ribbon stretched between both hands."""
    origin=np.asarray(anchor,dtype=np.float32)
    delta=np.asarray(point,dtype=np.float32)-origin
    length=float(np.linalg.norm(delta))
    if length<4:
        return
    along=delta/length
    across=np.array([-along[1],along[0]])
    spread=min(1.,length/(width*.85))
    half_width=width*(.16+.34*spread)
    extent=round(half_width+20)
    h,w=img.shape[:2]
    x0=max(0,min(anchor[0],point[0])-extent)
    y0=max(0,min(anchor[1],point[1])-extent)
    x1=min(w,max(anchor[0],point[0])+extent+1)
    y1=min(h,max(anchor[1],point[1])+extent+1)
    if x1<=x0 or y1<=y0:
        return
    yy,xx=np.mgrid[y0:y1,x0:x1].astype(np.float32)
    dx,dy=xx-origin[0],yy-origin[1]
    u=(dx*along[0]+dy*along[1])/length
    t=np.clip(u,0,1)
    wave=np.sin(t*10-now*7)*np.sin(np.pi*t)*min(14,length*.1)
    breadth=2+half_width*t**.82
    v=(dx*across[0]+dy*across[1]-wave)/breadth
    cloth=np.clip((1-np.abs(v))*6,0,1)*(u>=0)*(u<=1)
    grain=.78+.16*np.sin(v*35+t*19-now*4)
    alpha=cloth*grain*(.32+.57*t)
    th,tw=texture.shape[:2]
    sampled=cv2.remap(texture,np.clip(v*.5+.5,0,1).astype(np.float32)*(tw-1),
                      t.astype(np.float32)*(th-1),cv2.INTER_LINEAR)
    lit=np.clip(sampled*.86+np.array([24,31,38]),0,255)
    view=img[y0:y1,x0:x1]
    visible=alpha>.008
    view[visible,:3]=lit[visible].astype(np.uint8)
    view[visible,3]=(alpha[visible]*255).astype(np.uint8)


def draw_insertion(img,texture,origin,target,width,elapsed):
    h,w=img.shape[:2]
    t=min(1.,elapsed/.30)
    ease=t*t*(3-2*t)
    x,y=(round(a+(b-a)*ease) for a,b in zip(origin,target))
    if t<1:
        tw=max(8,round(width*(1-.81*ease)))
        th=max(2,round(width*texture.shape[0]/texture.shape[1]*(1-.96*ease)))
        tile=cv2.resize(texture,(tw,th),interpolation=cv2.INTER_AREA)
        x0=max(0,min(w-tw,x-tw//2))
        y0=max(0,min(h-th,y-th//2))
        area=img[y0:y0+th,x0:x0+tw]
        area[:,:,:3]=tile
        area[:,:,3]=round(255*(1-.75*ease))
        cv2.line(img,(x0,y),(x0+tw-1,y),(255,241,100,round(210*ease)),1,cv2.LINE_AA)
    else:
        fade=max(0.,1-(elapsed-.30)/.21)
        radius=round(6+19*(1-fade))
        cv2.ellipse(img,(x,y),(radius,max(3,radius//3)),0,0,360,
                    (255,240,96,round(200*fade)),1,cv2.LINE_AA)


def draw_cards(img,root):
    global insertion
    h,w=img.shape[:2]
    cw=round(w*.17)
    if not thumbs:
        folder=Path(project.folder)/'assets/mri'
        landmarks=json.loads((folder.parent/'visual_pathway/markers.json').read_text())
        with np.load(folder/'atlas-slices.npz') as data:
            images=data['axial_mri']
            masks=data['axial_labels']
            axes=json.loads((folder/'atlas.json').read_text())['indices']['axial']
            for site,_,_ in CARD_SITES:
                label={'leftv1':57,'rightv1':6}.get(site)
                if label:
                    i=int(np.argmax(np.sum(masks==label,axis=(1,2))))
                    lesion=masks[i]==label
                else:
                    vx,vy,vz=landmarks[site]
                    i=int(np.argmin(np.abs(np.asarray(axes)-vz)))
                    lesion=np.zeros(images.shape[1:],np.uint8)
                    cv2.circle(lesion,(round(vx),lesion.shape[0]-1-round(vy)),5,1,-1)
                    lesion=lesion.astype(bool)
                tile=np.repeat(images[i,:,:,None],3,axis=2)
                tile[lesion]=np.uint8(tile[lesion]*.36+np.array([255,237,61])*.64)
                thumbs[site]=tile
    hand=root.op('hand_input')
    raw=hand.fetch('vision_pinch',None)
    menu=hand.fetch('vision_menu',None)
    dots=[]
    if menu is not None and monotonic()-menu[0]<.25:
        dots=[(round(x*w),round(y*h)) for x,y in menu[1]]
    point=None
    ratio=1.
    if raw is not None and monotonic()-raw[0]<.25:
        point=(round(raw[1]*w),round(raw[2]*h))
        ratio=raw[3]
    hit=None
    inside=False
    if point:
        px,py=point
        if dots:
            distances=[(px-x)**2+(py-y)**2 for x,y in dots]
            nearest=int(np.argmin(distances))
            if distances[nearest]<=max(23,w*.026)**2:
                hit=nearest
        inside=((px/w-.50)/.145)**2+((py/h-.39)/.235)**2 <= 1
    released=card_drag.update(point,ratio,hit,inside)
    if card_drag.card is not None and dots:
        card_drag.anchor=dots[card_drag.card]
    elif card_drag.card is None:
        card_drag.anchor=None
    if released is not None and insertion is None:
        insertion=(released,point,monotonic())
    if insertion is not None:
        index,origin,started=insertion
        elapsed=monotonic()-started
        target=(round(w*.50),round(h*.39))
        site=CARD_SITES[index][0]
        if elapsed>=.30 and root.par.Visionfield.eval()!=site:
            root.par.Visionfield.val=site
        if elapsed>=.51:
            insertion=None
        else:
            draw_insertion(img,thumbs[site],origin,target,cw,elapsed)
    root.store('vision_dragging',card_drag.card is not None or insertion is not None)
    if dots:
        labels=('L central field','Chiasm','R tract','R Meyer loop','R parietal radiation')
        font=max(.47,w/1850)
        center=np.mean(dots,axis=0)
        occupied=[]
        for index,(x,y) in enumerate(dots):
            label=labels[index]
            (tw,th),baseline=cv2.getTextSize(label,0,font,1)
            preferred=x+10 if x>=center[0] else x-tw-10
            options=[(preferred,y-9),(preferred,y+th+8),
                     (x-tw//2,y-th-12),(x-tw//2,y+2*th+9)]
            choices=[(max(4,min(w-tw-4,tx)),max(th+4,min(h-baseline-4,ty)))
                     for tx,ty in options]
            def overlap(candidate):
                tx,ty=candidate
                return sum(max(0,min(tx+tw+5,r)-max(tx-5,l))*
                           max(0,min(ty+baseline+4,b)-max(ty-th-4,t))
                           for l,t,r,b in occupied)
            tx,ty=min(choices,key=overlap)
            occupied.append((tx-5,ty-th-4,tx+tw+5,ty+baseline+4))
            accent=(255,251,170,255) if index==hit else (255,231,99,255)
            cv2.circle(img,(x,y),6 if index==hit else 4,(7,8,9,255),-1,cv2.LINE_AA)
            cv2.putText(img,label,(tx,ty),0,font,(12,16,11,255),3,cv2.LINE_AA)
            cv2.putText(img,label,(tx,ty),0,font,accent,1,cv2.LINE_AA)
    if point and card_drag.card is not None:
        cv2.ellipse(img,(round(w*.50),round(h*.39)),(round(w*.145),round(h*.235)),0,0,360,
                    (110,236,197,255) if inside else (140,169,177,255),1,cv2.LINE_AA)
        if card_drag.anchor is not None:
            site=CARD_SITES[card_drag.card][0]
            start=np.asarray(card_drag.anchor)
            delta=np.asarray(point)-start
            distance=np.linalg.norm(delta)
            if distance<100:
                draw_silk(img,thumbs[site],card_drag.anchor,point,round(cw*.26),monotonic())
            if distance>=22:
                progress=float(np.clip((distance-22)/65,0,1))
                view=thumbs[site]
                width=max(12,round(cw*(.22+.78*progress)))
                height=round(width*view.shape[0]/view.shape[1])
                x=max(0,min(w-width,point[0]-width//2))
                y=max(0,min(h-height,point[1]-height//2))
                tile=img[y:y+height,x:x+width]
                tile[:,:,:3]=cv2.resize(view,(width,height))
                tile[:,:,3]=round(110+145*progress)
                cv2.rectangle(img,(x,y),(x+width-1,y+height-1),(196,223,229,255),1,cv2.LINE_AA)
                if progress>=.9:
                    symptom=CARD_SITES[card_drag.card][1]
                    font=max(.5,w/1850)
                    scale=4
                    (tw,th),baseline=cv2.getTextSize(symptom,0,font*scale,scale)
                    pad=8*scale
                    caption=np.full((th+baseline+pad*2,tw+pad*2,4),255,np.uint8)
                    caption[:,:,:3]=(247,248,244)
                    cv2.putText(caption,symptom,(pad,pad+th),0,font*scale,(0,0,0,255),scale,cv2.LINE_AA)
                    caption=cv2.resize(caption,(round(caption.shape[1]/scale),round(caption.shape[0]/scale)),interpolation=cv2.INTER_AREA)
                    ch,caption_width=caption.shape[:2]
                    tx=max(3,min(w-caption_width-3,x+(width-caption_width)//2))
                    ty=y+height+5
                    if ty+ch>=h:
                        ty=max(0,y-ch-5)
                    img[ty:ty+ch,tx:tx+caption_width]=caption


def black_caption(img,message,center,top):
    h,w=img.shape[:2]
    scale=4
    font=max(.44,w/2100)
    (tw,th),base=cv2.getTextSize(message,0,font*scale,scale)
    pad=7*scale
    label=np.full((th+base+2*pad,tw+2*pad,4),251,np.uint8)
    label[:,:,3]=255
    cv2.putText(label,message,(pad,pad+th),0,font*scale,(0,0,0,255),scale,cv2.LINE_AA)
    label=cv2.resize(label,(round(label.shape[1]/scale),round(label.shape[0]/scale)),interpolation=cv2.INTER_AREA)
    lh,lw=label.shape[:2]
    x=max(0,min(w-lw,center-lw//2))
    y=max(0,min(h-lh,top))
    img[y:y+lh,x:x+lw]=label
