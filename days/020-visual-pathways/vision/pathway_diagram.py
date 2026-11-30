"""Display the unmodified Wikimedia illustration with separate live markers."""

pathway_image = None
MARKERS = {
    'chiasm':(.405,.59,'Optic chiasm'),
    'leftnerve':(.323,.48,'Left optic nerve'),
    'rightnerve':(.473,.48,'Right optic nerve'),
    'centralleft':(.277,.35,'Left central field'),
    'centralright':(.514,.35,'Right central field'),
    'lefttract':(.367,.632,'Left optic tract'),
    'righttract':(.433,.632,'Right optic tract'),
    'leftmeyer':(.255,.746,'Left Meyer loop'),
    'rightmeyer':(.533,.746,'Right Meyer loop'),
    'leftparietal':(.304,.83,'Left parietal radiation'),
    'rightparietal':(.497,.83,'Right parietal radiation'),
    'leftv1':(.363,.910,'Left visual cortex'),
    'rightv1':(.422,.910,'Right visual cortex'),
}

# The points follow the original artwork in normalized image coordinates.
SEGMENTS={
    'chiasm':[(.386,.55),(.405,.59),(.425,.63)],
    'lefttract':[(.401,.59),(.374,.637),(.337,.66)],
    'righttract':[(.410,.59),(.435,.637),(.458,.66)],
    'leftmeyer':[(.335,.66),(.275,.65),(.256,.72),(.273,.83)],
    'rightmeyer':[(.458,.66),(.517,.65),(.539,.72),(.522,.83)],
    'leftv1':[(.365,.86),(.355,.92)],
    'rightv1':[(.416,.86),(.437,.92)],
    'rightparietal':[(.457,.674),(.491,.736),(.490,.818)],
}

def draw_pathway(img,root,mode,top_limit,left,width,previews):
    global pathway_image
    h,w=img.shape[:2]
    bottom=min(h-20,round(h*root.fetch('vision_dashboard_top',.84))-8)
    room=bottom-top_limit
    if room<80:
        return
    if pathway_image is None:
        path=Path(project.folder)/'assets/visual_pathway/Human_visual_pathway.png'
        source=cv2.imread(str(path),cv2.IMREAD_UNCHANGED)
        if source is None:
            return
        pathway_image=cv2.cvtColor(source,cv2.COLOR_BGRA2RGBA)
    sh,sw=pathway_image.shape[:2]
    axis=.397
    center=left+width/2
    padding=max(8,round(w*.01))
    # Center the anatomical axis rather than the asymmetric label margins.
    fit=min((center-padding)/axis,(w-padding-center)/(1-axis))
    ratio=min(width/sw,room/sh,fit/sw)
    iw,ih=round(sw*ratio),round(sh*ratio)
    x,y=round(center-axis*iw),top_limit
    right=x+iw
    tile=cv2.resize(pathway_image,(iw,ih),interpolation=cv2.INTER_AREA)
    def pt(a,b):
        return round(a*iw),round(b*ih)
    # Separate windows for field halves; each samples that half of the
    # processed scene preview. The SVG itself remains unchanged on disk.
    for index,polygon in enumerate((
        ((.197,.111),(.333,.083),(.393,.085),(.393,.195),(.301,.273)),
        ((.398,.085),(.458,.083),(.598,.111),(.495,.273),(.398,.195)),
    )):
        poly=np.asarray([pt(*v) for v in polygon],np.int32)
        xx,yy,ww,hh=cv2.boundingRect(poly)
        mask=np.zeros((ih,iw),np.uint8)
        cv2.fillConvexPoly(mask,poly,255,cv2.LINE_AA)
        video=previews[index]
        middle=video.shape[1]//2
        half=video[:,:middle] if index==0 else video[:,middle:]
        patch=cv2.resize(half,(ww,hh),interpolation=cv2.INTER_AREA)
        view=tile[yy:yy+hh,xx:xx+ww]
        visible=mask[yy:yy+hh,xx:xx+ww]>0
        view[visible,:3]=patch[visible]
        view[visible,3]=255
    if mode in MARKERS:
        fx,fy,_=MARKERS[mode]
        anchors=SEGMENTS.get(mode,[(fx-.012,fy),(fx+.012,fy)])
        path=np.asarray([pt(*v) for v in anchors],np.int32)
        cv2.polylines(tile,[path],False,(255,227,45,135),max(6,iw//37),cv2.LINE_AA)
        cv2.polylines(tile,[path],False,(255,244,75,255),max(3,iw//75),cv2.LINE_AA)
    region=img[y:y+ih,x:right]
    valid=tile[:,:,3]>0
    region[valid]=tile[valid]
