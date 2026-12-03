"""Project the skull surfels, coherent airborne sheets and MRI planes."""
from math import cos, sin

import cv2
import numpy as np


EYES = np.float32((0.,-.096,.642))
OFF_WHITE = (227,239,241)
FILM_REVEAL = 1.72
FILM_READY = 2.05
BASE_DUST_COUNT = 74_000


def ease(a,b,t):
    p = np.clip((t-a)/(b-a),0,1)
    return p*p*(3-2*p)


def rotate(pose):
    a,b,c = pose.yaw,pose.pitch,pose.roll
    ca,sa,cb,sb,cc,sc = cos(a),sin(a),cos(b),sin(b),cos(c),sin(c)
    yaw = np.array(((ca,0,sa),(0,1,0),(-sa,0,ca)),np.float32)
    pitch = np.array(((1,0,0),(0,cb,-sb),(0,sb,cb)),np.float32)
    roll = np.array(((cc,-sc,0),(sc,cc,0),(0,0,1)),np.float32)
    return np.einsum("ij,jk,kl->il",roll,pitch,yaw)


def project_pts(points, pose, matrix, offset=None):
    p = np.einsum("ni,ji->nj",points-EYES,matrix)
    if offset is not None:
        p += offset
    perspective = 1/np.maximum(.68,1.-.095*p[:,2])
    return np.column_stack((pose.x+pose.scale*p[:,0]*perspective,
                            pose.y-pose.scale*p[:,1]*perspective,p[:,2])).astype(np.float32,copy=False)


def clip_rect(canvas,xy,pad):
    a = np.maximum(np.floor(xy.min(0)).astype(int)-pad,0)
    b = np.minimum(np.ceil(xy.max(0)).astype(int)+pad,(canvas.shape[1],canvas.shape[0]))
    return a,b


def composite(canvas,rgb,alpha):
    cv2.blendLinear(rgb,canvas,alpha.astype(np.float32),1.-alpha.astype(np.float32),dst=canvas)


class Artwork:
    def __init__(self, path, include_mri=True, dense_dust=False, mask_lighting=False):
        self.mask_lighting = mask_lighting
        with np.load(path) as asset:
            self.points,self.normals = asset['points'],asset['normals']
            if include_mri:
                self.pages,self.films,self.indices = asset['pages'],asset['film'],asset['indices']
                self.height = asset['height']
                left,right,front,back = asset['edges']
                self.quads = np.array([[(left,y,front),(right,y,front),(right,y,back),(left,y,back)]
                                       for y in self.height],np.float32)
        rng = np.random.default_rng(2022)
        pts = self.points if dense_dust else self.points[:BASE_DUST_COUNT]
        x,y,z = pts.T
        self.phase = np.arctan2(x,z-.11)*2.8+y*2.2
        self.sheet = (np.floor((self.phase+10.)*1.04)%8).astype(int)
        base_count = min(BASE_DUST_COUNT,len(self.points))
        base_seed = rng.random(base_count,dtype=np.float32)
        self.grain = rng.uniform(.78,1.22,len(self.points)).astype(np.float32)
        extra_seed = rng.random(len(pts)-base_count,dtype=np.float32)
        seed = np.concatenate((base_seed,extra_seed))
        self.delay = np.float32(.07+.41*ease(-.83,.93,y)+.13*(np.sin(self.phase*1.7)*.5+.5)+seed*.11)
        # Lock the solid surface's breakup to the original timing as dust density changes.
        self.surface_drop = np.resize(self.delay[:base_count],len(self.points))+.03*np.sin(self.points[:,0]*13)
        self.fade = 1.06+.43*seed
        self.ribbon_force = np.float32(.10+.36*(np.sin(self.phase*2.18)+1)*.5)
        self.outward = np.column_stack((x*1.18, .36+y*.64,z*.64+.1))
        self.tint = np.float32(.35+.33*np.sin(self.phase*1.54)+seed*.16)
        self.plume_contrast = np.float32(.42+.58*(.5+.5*np.sin(self.phase*7.5+z*3.1))**2)
        if mask_lighting:
            self.sparkle = seed>.93
            x,y,z = self.points.T
            orbit = np.hypot((np.abs(x)-.30)/.205,(y+.073)/.177)
            self.orbit_shadow = (1-ease(.60,1.15,orbit))*(1-ease(.49,.71,z))*ease(-.13,.28,z)

    def skull_hit_area(self,pose):
        points = project_pts(self.points[::90],pose,rotate(pose))
        outline = cv2.convexHull(np.ascontiguousarray(points[:,:2],dtype=np.float32))
        tolerance = max(16.,pose.scale*.16)

        def accepts(point):
            xy = float(point[0]),float(point[1])
            return cv2.pointPolygonTest(outline,xy,True)>=-tolerance

        return accepts

    def skull(self,canvas,pose,opacity,age,solid=False):
        m = rotate(pose)
        if age is None:
            retained = slice(None)
        else:
            retained = self.surface_drop>age
        positions,normals,grain = self.points[retained],self.normals[retained],self.grain[retained]
        if len(positions)==0:
            return
        pix = project_pts(positions,pose,m)
        h,w = canvas.shape[:2]
        valid = (pix[:,0]>=0)&(pix[:,0]<w-1)&(pix[:,1]>=0)&(pix[:,1]<h-1)
        pix,normals,grain = pix[valid],normals[valid],grain[valid]
        if len(pix)==0:
            return
        normal = np.einsum("ni,ji->nj",normals,m)
        light = np.maximum(0,np.einsum("ni,i->n",normal,np.array((-.36,.55,.75),np.float32)))
        rim = (1-np.minimum(1,np.abs(normal[:,2])))**2
        xy = np.rint(pix[:,:2]).astype(int)
        (x,y),(r,b) = clip_rect(canvas,xy,4)
        index = (xy[:,1]-y)*(r-x)+xy[:,0]-x
        nearest = np.zeros((b-y)*(r-x),np.int64)
        order = ((np.maximum(0,((pix[:,2]+5)*2300).astype(np.int64))<<20)
                 | (np.arange(len(xy))+1))
        np.maximum.at(nearest,index,order)
        nearest = nearest.reshape(b-y,r-x)
        if self.mask_lighting and not solid:
            orbit = self.orbit_shadow[retained][valid]
            rgb,alpha = self.lit_surface(nearest,normal,light,rim,grain,orbit,pose.scale,age)
        else:
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(3,3))
            shade = (.26+.63*light+.11*rim)*(grain*.35+.65)
            ivory = np.float32((242,227,196))
            color = np.uint8(np.clip(shade[:,None]*ivory + rim[:,None]*(6,9,15),0,255))
            ids = (nearest&((1<<20)-1))-1
            alpha = (nearest>0).astype(np.float32)
            rgb = color[np.maximum(0,ids)]
            rgb[alpha==0] = 0
            rgb = cv2.dilate(rgb,kernel)
            alpha = cv2.dilate(alpha,kernel)
        if solid:
            # Fill subpixel gaps while retaining the nasal and orbital cavities.
            alpha = cv2.morphologyEx(alpha,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
            weights = cv2.GaussianBlur((rgb.max(2)>0).astype(np.float32),(5,5),.89)
            rgb = np.uint8(np.clip(cv2.GaussianBlur(rgb.astype(np.float32),(5,5),.89)
                                  /np.maximum(.025,weights[:,:,None]),0,255))
        alpha = cv2.GaussianBlur(alpha,(3,3),.48)*opacity
        if age is not None:
            alpha *= 1-ease(.43,.83,age)
        composite(canvas[y:b,x:r],rgb,alpha)

    def lit_surface(self,nearest,normal,light,rim,grain,orbit,scale,age):
        # Draw overlapping depth-ordered surfels so the back wall cannot leak
        # through gaps in the brow. Nearer surfaces still cast local depth shadows.
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(5,5))
        filled = cv2.dilate(nearest.astype(np.float64),kernel).astype(np.int64)
        ids = np.maximum(0,(filled&((1<<20)-1))-1)
        covered = filled>0
        depth = (filled>>20).astype(np.float32)/2300.-5.
        span = max(3,round(scale*.065))*2+1
        local_front = cv2.dilate(depth,np.ones((span,span),np.uint8))
        occlusion = ease(.05,.33,local_front-depth)
        socket = 1.-.88*orbit[ids]
        key = light[ids]**.81 * (1.-.67*occlusion)
        chisel = rim[ids]*(.42+.58*np.maximum(0.,normal[ids,0]))*(1.-.55*occlusion)
        shade = (.19+.76*key)*(grain[ids]*.14+.86)
        color = np.float32((226,198,165))*shade[:,:,None]+np.float32((43,65,93))*chisel[:,:,None]
        rgb = np.uint8(np.clip(color*socket[:,:,None],0,255))
        # A dark backing follows the skull silhouette as the bone assembles.
        alpha = covered.astype(np.float32)
        if age is None or age<.34:
            closed = cv2.morphologyEx(covered.astype(np.uint8),cv2.MORPH_CLOSE,kernel)
            contours,_ = cv2.findContours(closed,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
            silhouette = np.zeros_like(closed)
            cv2.drawContours(silhouette,contours,-1,1,cv2.FILLED)
            alpha = np.maximum(alpha,silhouette*np.float32(1. if age is None else 1.-ease(.12,.34,age)))
        rgb[~covered] = (17,15,20)
        smooth = cv2.GaussianBlur(rgb,(7,7),1.24)
        rgb = cv2.addWeighted(smooth,.76,rgb,.24,0)
        return rgb,alpha

    def dust(self, canvas, pose, t, gust):
        if pose is None or not .035<t<FILM_REVEAL:
            return
        clock = np.maximum(0.,t-self.delay)
        visible = (t>self.delay)&(clock<self.fade)
        age = clock[visible]
        p = self.points[:len(clock)][visible].copy()
        arc,phase = self.sheet[visible],self.phase[visible]
        wind = np.float32((.55,.18,-.33,-.62,-.38,.34,.73,.6))[arc]
        loft = np.float32((.38,1.08,.76,.42,.25,.43,.73,.47))[arc]
        progress = (1-np.exp(-1.9*age))*.88 + age*.32
        if self.mask_lighting:
            gust *= 1.16
        p += self.outward[visible]*progress[:,None]*(.57+.23*gust)
        fold = age*(.19+np.sin(phase*1.86+age*4.2)*.25)
        p[:,0] += progress*(wind*gust) + fold*np.sin(phase+age*2.)
        p[:,1] += progress*loft*gust + fold*np.cos(phase*1.4)
        p[:,2] += progress*(.24+wind*.19)+np.sin(phase*2.65-age*3.4)*self.ribbon_force[visible]*progress
        proj = project_pts(p,pose,rotate(pose))
        h,w = canvas.shape[:2]
        good = (proj[:,0]>=0)&(proj[:,0]<w-1)&(proj[:,1]>=0)&(proj[:,1]<h-1)
        if not good.any():
            return
        tail = self.fade[visible][good]
        a = age[good]
        weight = (1.-ease(tail*.32,tail,a))*(.28+.72*ease(0,.18,a))
        weight *= self.plume_contrast[visible][good]*(.55+.43*ease(.06,.45,a))
        tint = self.tint[visible][good]
        xy = np.rint(proj[good,:2]).astype(int)
        (x,y),(r,b) = clip_rect(canvas,xy,7)
        index = (xy[:,1]-y)*(r-x)+xy[:,0]-x
        n = (r-x)*(b-y)
        density = np.bincount(index,weight,minlength=n).reshape(b-y,r-x).astype(np.float32)
        amber = np.bincount(index,weight*tint,minlength=n).reshape(b-y,r-x).astype(np.float32)
        soft = cv2.GaussianBlur(density,(5,5),1.15)
        glints = cv2.GaussianBlur(density,(3,3),.43)
        warmth = cv2.GaussianBlur(amber,(5,5),.95)/np.maximum(.04,soft)
        if self.mask_lighting:
            sparkle = self.sparkle[visible][good]
            sparks = np.bincount(index[sparkle],weight[sparkle],minlength=n)
            sparks = cv2.GaussianBlur(sparks.reshape(b-y,r-x).astype(np.float32),(3,3),.53)
            core = np.clip(.36*glints+1.9*sparks,0,1)
            color = (np.float32((105,69,40))+np.float32((60,36,32))*np.clip(warmth,0,1)[:,:,None]
                     +np.float32((100,148,173))*core[:,:,None])
            rgb = np.uint8(np.clip(color,0,255))
            alpha = (1-np.exp(-2.28*(.88*soft+.78*glints+sparks)))*(1-ease(1.34,FILM_REVEAL,t))
            composite(canvas[y:b,x:r],rgb,alpha)
            return
        body = soft*.68+glints*.50
        shade = .61+.37*np.minimum(1,glints*.85)
        rgb = np.uint8(np.clip(shade[:,:,None]*(np.array([232,198,144],np.float32)
                        +warmth[:,:,None]*[14,22,46]),0,255))
        alpha = np.float32(1-np.exp(-body*1.47))*(1-ease(1.34,FILM_REVEAL,t))
        composite(canvas[y:b,x:r],rgb,alpha)

    def projected_pages(self,pose,gap):
        # Tilt about the eye plane to keep the axial film surfaces legible.
        spread = self.quads.copy()
        spread[:,:,1] += (self.height[:,None]-.37)*gap
        tilted = pose._replace(pitch=pose.pitch+.55,yaw=pose.yaw+.25)
        projected = project_pts(spread.reshape(-1,3),tilted,rotate(tilted)).reshape(-1,4,3)
        points = projected[:,:,:2].astype(np.float32)
        near = points[:,:2]*.79+points[:,(3,2)]*.21
        homes = {i:np.array([a+(b-a)*t for t in (.17,.50,.83)])
                 for i,(a,b) in enumerate(near)}
        return projected,homes

    def draw_page(self, canvas, texture, xy, opacity):
        (x,y),(r,b) = clip_rect(canvas,xy,1)
        if x>=r or y>=b or abs(cv2.contourArea(np.ascontiguousarray(xy,dtype=np.float32)))<2:
            return
        height,width = texture.shape[:2]
        source = np.float32(((0,0),(width-1,0),(width-1,height-1),(0,height-1)))
        matrix = cv2.getPerspectiveTransform(source,np.float32(xy-(x,y)))
        patch = cv2.warpPerspective(texture,matrix,(r-x,b-y),flags=cv2.INTER_LINEAR)
        rgb = np.ascontiguousarray(patch[:,:,:3])
        composite(canvas[y:b,x:r],rgb,np.float32(patch[:,:,3])*(opacity/255.))

    def brain(self,canvas,projected,state,opacity,now):
        for i in np.argsort(projected[:,:,2].mean(axis=1)):
            if i==state.slot:
                continue
            xy = projected[i,:,:2]
            self.draw_page(canvas,self.pages[i],xy,opacity)
            if i==state.hover:
                a,b = np.rint(xy[:2]).astype(int)
                cv2.line(canvas,tuple(a),tuple(b),(184,242,242),1,cv2.LINE_AA)
        if state.slot is not None:
            self.floating_page(canvas,projected,state,now)

    def floating_page(self,canvas,projected,state,now):
        i = state.slot
        h,w = canvas.shape[:2]
        target = np.clip(state.destination,(w*.16,h*.17),(w*.84,h*.83))
        t = float(ease(0,.40,now-state.pulled_at))
        width = min(.27*w,.44*h)
        height = width*.89
        quad = np.array(([-.5,-.52],[.51,-.47],[.47,.50],[-.53,.46]),np.float32)*(width,height)
        normal = quad+target
        xy = ((1-t)*projected[i,:,:2]+t*normal).astype(np.float32)
        alpha = float(ease(.46,.94,t))
        if t<.98:
            self.draw_page(canvas,self.pages[i],xy,.96*(1-alpha))
        if alpha>.001:
            frame = np.empty((*self.films[i].shape,4),np.uint8)
            gray = self.films[i]
            frame[:,:,:3] = gray[:,:,None]
            frame[:,:,3] = round(239*alpha)
            self.draw_page(canvas,frame,xy,1.)
            if alpha<.55:
                return
            edge = np.rint(xy).astype(np.int32)
            cv2.polylines(canvas,[edge],True,(163,220,228),1,cv2.LINE_AA)
            x,y = edge[0]
            cv2.putText(canvas,f'AXIAL  {int(self.indices[i]):03d}',(x+6,y+16),
                        cv2.FONT_HERSHEY_SIMPLEX,.39,OFF_WHITE,1,cv2.LINE_AA)



def studio(width,height):
    y,x = np.mgrid[:height,:width]
    spot = np.exp(-((((x/width)-.45)*2.8)**2+(((y/height)-.39)*2.)**2))
    noise = np.random.default_rng(120).normal(0,.43,spot.shape)
    return np.uint8(np.clip(np.array([11,14,20])+spot[:,:,None]*[24,24,21]+noise[:,:,None],0,255))


def compose(model,canvas,state,pose,now,opacity=.91,gap=.49,gust=1.,visibility=1.):
    age = state.age(now)
    if pose is not None and (age is None or age<.86):
        model.skull(canvas,pose,opacity*visibility,age)
    if pose is not None and age is not None and age>FILM_REVEAL:
        planes,_ = model.projected_pages(pose,gap)
        model.brain(canvas,planes,state,float(ease(FILM_REVEAL,FILM_READY,age))*visibility,now)
    if age is not None:
        model.dust(canvas,state.launch,age,gust)
    return canvas
