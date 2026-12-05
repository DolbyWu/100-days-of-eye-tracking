"""Draw the film's seams, interactive tags and extracted planar MRI images."""
from dataclasses import dataclass

import cv2
import numpy as np

GOLD=(255,222,132)
WHITE=(235,237,228)
WIRE=(55,255,109)
PULSE=(255,255,255)
TAG_SHADOW=(8,13,14)
TAG_FONT=cv2.FONT_HERSHEY_SIMPLEX
TAG_SCALE=.32
TAG_TEXT_WIDTH,TAG_TEXT_HEIGHT=cv2.getTextSize('000',TAG_FONT,TAG_SCALE,1)[0]
PIXEL_FONT = {
    '0': (7,5,5,5,7), '1': (2,6,2,2,7), '2': (7,1,7,4,7),
    '3': (7,1,7,1,7), '4': (5,5,7,1,1), '5': (7,4,7,1,7),
    '6': (7,4,7,5,7), '7': (7,1,2,2,2), '8': (7,5,7,5,7),
    '9': (7,5,7,1,7), 'A': (2,5,7,5,5), 'S': (7,4,7,1,7), 'G': (7,4,5,5,7),
}


def rgba(color,opacity):
    opacity=np.clip(opacity,0.,1.)
    return tuple(float(c*opacity) for c in color)+(float(255.*opacity),)


def point(xy):
    return tuple(np.rint(xy).astype(int))


def pixel_text(image,text,xy,color,opacity):
    x,y=point(xy)
    ink=rgba(color,opacity)
    for i,char in enumerate(text):
        for row,bits in enumerate(PIXEL_FONT.get(char,())):
            for col,mask in enumerate((4,2,1)):
                if bits&mask:
                    px,py=x+i*8+col*2,y+row*2
                    cv2.rectangle(image,(px,py),(px+1,py+1),ink,-1)


def tag_targets(positions,marker_margin,show_eyes):
    x,y=positions.T
    visible=(x>=4)&(x<WIDTH-4)&(y>=4)&(y<HEIGHT-4)
    corners=((x<marker_margin)|(x>=WIDTH-marker_margin))&((y<marker_margin)|(y>=HEIGHT-marker_margin))
    visible&=~corners
    if show_eyes:
        left,top,width,height=EYE_INSET
        visible&=~((x>=left)&(x<left+width)&(y>=top)&(y<top+height))
    return np.where(visible[:,None],positions,np.inf)


def film_texture(image):
    gray=image.astype(np.float32)/255.
    return np.dstack((gray,np.ones_like(gray)))


class JitterStroke:
    """Stable spatial offsets with independent, continuous motion and light."""
    def __init__(self,seed):
        rng=np.random.default_rng(seed)
        self.t=np.r_[0.,np.sort(rng.uniform(.02,.98,70)),1.].astype('float32')
        self.offset=rng.uniform(-1.,1.,len(self.t)).astype('float32')
        self.phase=rng.uniform(0.,2*np.pi,len(self.t)).astype('float32')
        self.taper=np.maximum(0.,np.sin(np.pi*self.t))**.64
        self.taper[[0,-1]]=0.
        self.profile=rng.uniform(.58,1.22,8)
        self.breaks=tuple(int(i) for i in sorted(rng.choice(np.arange(8,64),3,replace=False)))
        self.grains=np.sort(rng.choice(np.arange(3,69),10,replace=False))
        self.speed=rng.uniform(1.30,2.35)
        self.delay=rng.random()
        self.direction=rng.choice((-1,1))

    def draw(self,image,base,now,color,opacity,amount,pulse=WHITE,oscilloscope=False):
        # Resample by arc length so the pulses move at a steady rate along the path.
        ranges=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(base,axis=0),axis=1))]
        length=ranges[-1]
        if length<2.:
            return
        sample=np.column_stack([np.interp(self.t*length,ranges,base[:,i]) for i in (0,1)])
        tangent=np.gradient(sample,axis=0)
        normal=np.column_stack((-tangent[:,1],tangent[:,0]))
        normal/=np.maximum(.01,np.linalg.norm(normal,axis=1,keepdims=True))
        width=min(amount,length*(.025 if oscilloscope else .085))
        drift=(.56*self.offset+.41*np.sin(self.phase+now*10.2)
               +.20*np.sin(self.phase*1.31-now*17.4))
        jitter=sample+normal*(width*self.taper*drift)[:,None]
        jitter[0],jitter[-1]=base[0],base[-1]
        coords=np.rint(jitter*8).astype(np.int32)

        def poly(points,color,alpha,width,line_type=cv2.LINE_AA):
            if len(points)>1:
                cv2.polylines(image,[points],False,rgba(color,alpha),width,line_type,shift=3)

        a=0
        for i,b in enumerate((*self.breaks,len(coords)-1)):
            middle=(a+b)//2
            thickness=2 if not oscilloscope and self.profile[i]>1.13 and length>55. else 1
            poly(coords[a:middle+1],color,opacity*self.profile[i],thickness)
            poly(coords[middle:b+1],color,opacity*self.profile[i+4],1)
            a=b+1
        # Brief echo strokes near two bends form small knots without closing the seam.
        if length>42.:
            for knot in (17,46):
                tail=jitter[knot:knot+5]+normal[knot:knot+5]*width*np.float32((0,.62,1.2,.67,0))[:,None]
                poly(np.rint(tail*8).astype(np.int32),color,opacity*.36,1)
            for j in self.grains:
                dot=jitter[j]+normal[j]*self.offset[j]*1.65
                cv2.circle(image,point(dot*8),4,rgba(color,opacity*.49),-1,cv2.LINE_AA,shift=3)

        phase=(now*self.speed*self.direction+self.delay)%1.
        head=int(np.argmin(abs(self.t-phase)))
        front=coords[max(0,head-3):min(len(coords),head+4)]
        quiet=.86+.14*np.sin(now*15.+self.phase[head])
        if oscilloscope:
            peak=min(1.,opacity*3.3)
            poly(front,pulse,peak*.11*quiet,6)
            poly(front,pulse,peak*.28,3)
            poly(front,pulse,peak,1,cv2.LINE_8)
            cv2.circle(image,tuple(map(int,coords[head])),14,rgba(pulse,peak),-1,
                       cv2.LINE_AA,shift=3)
        else:
            poly(front,color,opacity*.30*quiet,3)
            poly(front,pulse,min(.96,opacity*2.82)*quiet,1)


def film_paths():
    paths=[]
    seams=((20,30,42,56,66),(135,128,114,102,88))
    # Store just the ends of each straight connection and branch.
    for index,(v,w) in enumerate(TIP_SLOTS):
        paths.append((((-1.,v,w),(1.,v,w)),.69,2.8))
        for side,leaves in zip((-1.,1.),seams):
            level=2.*leaves[index]/(SLICES-1)-1.
            paths.append((((side,v,w),(level,.82*v,.78*w)),.57,2.3))
    return [(np.float32(path),opacity,amount,JitterStroke(49+i*271))
            for i,(path,opacity,amount) in enumerate(paths)]


@dataclass
class Film:
    started: float
    origin: np.ndarray
    anchor: np.ndarray
    image: np.ndarray
    destination: np.ndarray | None = None


class Marks:
    def __init__(self,folder):
        self.films={}
        with np.load(folder/'assets/sagittal-cards.npz') as cards:
            self.slices=dict(zip(cards['levels'],cards['images']))
        self.overlay=np.zeros((HEIGHT,WIDTH,4),np.uint8)
        markers=cv2.imread(str(folder/'assets/screen-apriltags.png'),cv2.IMREAD_UNCHANGED)
        self.surface_pixels=np.nonzero(markers[:,:,3])
        self.surface_colors=markers[self.surface_pixels]
        rows=self.surface_pixels[0]
        self.surface_margin=int(rows[rows<HEIGHT//2].max())+1
        self.paths=film_paths()
        self.tethers=[JitterStroke(840+i*537) for i in range(len(TAG_LEVELS))]
        self.cube=CubeAssembly()

    def clear(self):
        self.films.clear()
        self.cube.clear()

    def launch(self,tag,now,cage):
        level=TAG_LEVELS[tag]
        if tag in self.films or self.cube.deposited[level]:
            return
        local=TAG_LOCALS[tag]
        axes=np.float32(((0,1,-1),(0,1,1),(0,-1,1),(0,-1,-1)))
        origin=deform(cage,local+axes*.11)
        self.films[tag]=Film(now,origin,deform(cage,local),film_texture(self.slices[level]))

    def settle(self,now,duration):
        for tag,film in tuple(self.films.items()):
            if now>=film.started+duration:
                self.cube.deposited[TAG_LEVELS[tag]]=1.
                del self.films[tag]

    def draw(self,cage,selection,positions,now,hands,visibility,duration,radius,debug,raw,gaze,
             registration,surface,status,show_eyes,eyes):
        im=self.overlay
        im.fill(0)
        if show_eyes:
            draw_eye_inset(im,eyes)
        show_tags=cage is not None and visibility>.015 and registration.targets is None
        if cage is not None and visibility>.015 and hands:
            for path,opacity,amount,stroke in self.paths:
                stroke.draw(im,project_points(cage_anchor(cage,path)),now,WIRE,opacity*visibility,amount,PULSE,True)
            u=np.repeat((-1.,1.),len(TIP_SLOTS))
            anchor_local=np.column_stack((u,np.tile(TIP_SLOTS,(2,1))))
            for p in project_points(cage_anchor(cage,anchor_local)):
                cv2.circle(im,point(p),3,rgba(WIRE,.58*visibility),1,cv2.LINE_AA)
                cv2.circle(im,point(p),1,rgba(PULSE,.76*visibility),-1,cv2.LINE_AA)
        if gaze is not None and registration.targets is None:
            target=None
            if show_tags and selection.hover is not None:
                p=positions[selection.hover]
                if np.isfinite(p).all():
                    target=p
            draw_gaze_capture(im,gaze,show_eyes,target)
        if show_tags:
            self.draw_assembly(im,visibility)
            remaining=~self.cube.deposited[TAG_LEVELS].astype(bool)&np.isfinite(positions).all(axis=1)
            for tag in self.films:
                remaining[tag]=False
            for p in positions[remaining]:
                cv2.circle(im,point(p),1,rgba(PULSE,.22*visibility),-1,cv2.LINE_AA)
            for tag in GUIDE_TAGS[remaining[GUIDE_TAGS]]:
                cv2.circle(im,point(positions[tag]),1,rgba(PULSE,.64*visibility),-1,cv2.LINE_AA)
            tag=selection.hover
            if tag is not None and np.isfinite(positions[tag]).all():
                x,y=point(positions[tag])
                age=now-selection.entered
                if 0<=age<.24:
                    cv2.circle(im,(x,y),5,rgba(PULSE,.66*visibility*(1.-age/.24)),1,cv2.LINE_AA)
                cv2.circle(im,(x,y),2,rgba(PULSE,visibility),-1,cv2.LINE_AA)
                if remaining[tag] and selection.progress>0.:
                    cv2.ellipse(im,(x,y),(8,8),0,-90,-90+360*selection.progress,
                                rgba(PULSE,.88*visibility),1,cv2.LINE_AA)
                # Keep the number next to the selected point and away from the screen edge.
                label=(x+14 if x+TAG_TEXT_WIDTH+18<WIDTH else x-TAG_TEXT_WIDTH-14,
                       max(TAG_TEXT_HEIGHT+2,y-6))
                number=f'{int(TAG_LEVELS[tag]):03d}'
                cv2.putText(im,number,label,TAG_FONT,TAG_SCALE,rgba(TAG_SHADOW,.65*visibility),2,cv2.LINE_AA)
                cv2.putText(im,number,label,TAG_FONT,TAG_SCALE,rgba(PULSE,visibility),1,cv2.LINE_AA)
                if debug:
                    cv2.circle(im,(x,y),round(radius),rgba(WIRE,.22),1,cv2.LINE_AA)
            for tag,film in self.films.items():
                self.draw_film(im,tag,film,cage,now,duration,visibility)
        if debug:
            for coordinates,color in ((raw,WIRE),(gaze,GOLD)):
                if coordinates is not None:
                    cv2.drawMarker(im,point(coordinates),rgba(color,.95),cv2.MARKER_CROSS,20,1,cv2.LINE_AA)
            state='ON TAG' if selection.hover is not None else 'SCANNING'
            cv2.putText(im,state,(162 if surface else 23,HEIGHT-25),
                        cv2.FONT_HERSHEY_SIMPLEX,.47,rgba(WHITE,.92),1,cv2.LINE_AA)
            cv2.putText(im,status,(162 if surface else 23,HEIGHT-47),cv2.FONT_HERSHEY_SIMPLEX,
                        .49,rgba(WHITE,.95),1,cv2.LINE_AA)
        if surface:
            im[self.surface_pixels]=self.surface_colors
            if not debug and gaze is None and show_tags:
                cv2.putText(im,status,(162,HEIGHT-25),cv2.FONT_HERSHEY_SIMPLEX,
                            .48,rgba(WHITE,.94),1,cv2.LINE_AA)
        if registration.targets is not None:
            aim=CALIBRATION[len(registration.targets)]*SIZE
            cv2.circle(im,point(aim),11,rgba(GOLD,.97),2,cv2.LINE_AA)
            cv2.circle(im,point(aim),2,rgba(WHITE,1.),-1,cv2.LINE_AA)
            message=registration.status(now) if now-registration.received>.54 else registration.message
            cv2.putText(im,message,(20,HEIGHT-23),cv2.FONT_HERSHEY_SIMPLEX,.50,
                        rgba(WHITE,.94),1,cv2.LINE_AA)
        return im

    def draw_assembly(self,image,visibility):
        cube=self.cube
        for left,right in cube.edges:
            opacity=.61 if (left&1)==0 and (right&1)==0 else .36
            cv2.line(image,point(cube.corners[left]),point(cube.corners[right]),
                     rgba(PULSE,opacity*visibility),1,cv2.LINE_AA)
        for corner in cube.corners:
            cv2.circle(image,point(corner),2,rgba(PULSE,.88*visibility),-1,cv2.LINE_AA)
        count=np.count_nonzero(cube.deposited)
        label=f'{count:03d}/{len(TAG_LEVELS)}'
        x=int(round(project_points(cube.center)[0]))
        y=int(round(cube.corners[:,1].max()+20.))
        width=cv2.getTextSize(label,TAG_FONT,.42,1)[0][0]
        anchor=(x-width//2,y)
        cv2.putText(image,label,anchor,TAG_FONT,.42,rgba(TAG_SHADOW,.81*visibility),2,cv2.LINE_AA)
        cv2.putText(image,label,anchor,TAG_FONT,.42,rgba(PULSE,.87*visibility),1,cv2.LINE_AA)

    def draw_film(self,image,tag,film,cage,now,duration,visibility):
        t=np.clip((now-film.started)/duration,0.,1.)
        local=TAG_LOCALS[tag]
        current=deform(cage,local)
        anchor=film.anchor*(1.-t)+current*t
        anchor_pixel=project_points(anchor)
        if film.destination is None:
            x=np.clip((anchor_pixel[0]+1037.)*.5,560.,881.)
            y=np.clip(anchor_pixel[1]-25.,240.,466.)
            film.destination=np.float32((x,y))
        square=np.float32(((-1,-1),(1,-1),(1,1),(-1,1)))
        preview=unproject(film.destination+square*81.,np.full(4,-141.))
        lead=self.cube.plane(TAG_LEVELS[tag])
        pull=np.clip((t-np.float32((.11,0.,0.,.11)))/.38,0.,1.)[:,None]
        pull=pull*pull*(3.-2.*pull)
        seat=np.clip((t-.53)/.47,0.,1.)
        seat=seat*seat*(3.-2.*seat)
        floating=film.origin*(1.-pull)+preview*pull
        quad=project_points(floating*(1.-seat)+lead*seat).astype(np.float32)
        alpha=visibility*min(1.,t*5.)*(1.-np.clip((t-.83)/.17,0.,1.))
        end=quad[[0,3]].mean(axis=0)
        anchor_path=np.stack((anchor_pixel,anchor_pixel*.69+end*.31+(14.,-10.),end))
        self.tethers[tag].draw(image,anchor_path,now,WHITE,.52*alpha,10.5)
        if t<.018 or alpha<.01:
            return
        self.draw_plate(image,film.image,quad,alpha)
        if .29<t<.82:
            p=quad[3]+(0,14.)
            pixel_text(image,f'SAG {int(TAG_LEVELS[tag]):03d}',p,WHITE,.93*alpha)

    @staticmethod
    def draw_plate(image,using,quad,alpha):
        h,w=using.shape[:2]
        corner=np.float32(((0,0),(w-1,0),(w-1,h-1),(0,h-1)))
        a=np.maximum(0,np.floor(quad.min(0)).astype(int)-2)
        b=np.minimum(SIZE.astype(int),np.ceil(quad.max(0)).astype(int)+3)
        size2=b-a
        if min(size2)<=1:
            return
        homography=cv2.getPerspectiveTransform(corner,(quad-a).astype('float32'))
        shape=tuple(map(int,size2))
        patch=cv2.warpPerspective(using,homography,shape,flags=cv2.INTER_LINEAR)
        patch*=alpha
        coverage=patch[:,:,1:2]
        target_roi=image[a[1]:b[1],a[0]:b[0]]
        target_roi[:,:,:3]=np.uint8(np.clip(target_roi[:,:,:3]*(1.-coverage)+patch[:,:,0:1]*255.,0.,255.))
        target_roi[:,:,3:4]=np.uint8(np.clip(target_roi[:,:,3:4]*(1.-coverage)+coverage*255.,0.,255.))
        cv2.polylines(image,[np.rint(quad).astype(np.int32)],True,
                      rgba((130,136,141),alpha),1,cv2.LINE_AA)
