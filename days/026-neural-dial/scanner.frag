out vec4 fragColor;
vec4 state(int i){return texelFetch(sTD2DInputs[1],ivec2(i,0),0);}
float tissueSlice(vec2 pixel,int layer){
    int page=layer/SLICES_PER_PAGE;
    int slot=layer%SLICES_PER_PAGE;
    vec2 tile=vec2(slot%ATLAS_COLUMNS,slot/ATLAS_COLUMNS);
    vec2 texel=tile*ATLAS_TILE+ATLAS_BORDER+.5+pixel*(TEXTURE_PLANE-1.)/(SOURCE_PLANE-1.);
    vec2 uv=texel/ATLAS_SIZE;
    return sampleAtlasPage(page,vec2(uv.x,1.-uv.y));
}
float mri(vec3 voxel,int lastSlice){
    float z=clamp(voxel.z,0.,float(lastSlice));
    int i=int(floor(z));
    return mix(tissueSlice(voxel.xy,i),tissueSlice(voxel.xy,min(i+1,lastSlice)),fract(z));
}
void main(){
    vec2 uv=vUV.st;
    vec2 pixel=vec2(uv.x,1.-uv.y)*vec2(1280.,720.);
    vec3 base=texture(sTD2DInputs[0],uv).rgb;
    vec4 mode=state(6);
    if(mode.x*mode.y*mode.w<.001){
        fragColor=TDOutputSwizzle(vec4(base,mode.x));
        return;
    }
    float edge=1e5;
    vec2 inward=vec2(0.);
    vec2 center=vec2(0.);
    // Convex hull is returned in screen coordinates. Accept either winding.
    float winding=0.;
    for(int i=0;i<4;i++){
        vec2 a=state(i).xy,b=state((i+1)%4).xy;
        winding+=a.x*b.y-a.y*b.x;
        center+=a*.25;
    }
    float direction=winding<0.?-1.:1.;
    for(int i=0;i<4;i++){
        vec2 a=state(i).xy,d=state((i+1)%4).xy-a;
        vec2 normal=direction*vec2(-d.y,d.x)/max(length(d),.01);
        float edgeDistance=dot(normal,pixel-a);
        if(edgeDistance<edge){
            edge=edgeDistance;
            inward=normal;
        }
    }
    float pane=smoothstep(-1.,2.,edge)*mode.y*mode.w;
    if(pane<.001){
        fragColor=TDOutputSwizzle(vec4(base,mode.x));
        return;
    }
    vec4 face=state(4),scan=state(5),turn=state(7);
    vec2 across=turn.zw;
    vec2 paneDown=vec2(-across.y,across.x);
    vec2 fromCenter=pixel-center;
    vec2 paneLocal=vec2(dot(fromCenter,across),dot(fromCenter,paneDown));
    float bevel=exp(-max(edge,0.)*.20);
    vec2 shift=(inward*(5.5*bevel)+paneDown*1.25)/vec2(1280.,-720.);
    vec3 glass=texture(sTD2DInputs[0],uv+shift).rgb;
    vec2 split=inward*(.8*bevel)/vec2(1280.,-720.);
    glass.r=texture(sTD2DInputs[0],uv+shift+split).r;
    glass.b=texture(sTD2DInputs[0],uv+shift-split).b;
    glass=glass*vec3(.77,.88,.94)+vec3(.019,.040,.054);
    if(scan.w>.001){
        vec2 p=pixel-face.xy;
        vec2 local=vec2(dot(p,face.zw),dot(p,vec2(-face.w,face.z)))/max(scan.xy,vec2(.01));
        float tipped=-sin(turn.y)*local.y;
        float x=cos(turn.x)*local.x-sin(turn.x)*tipped;
        float down=cos(turn.y)*local.y;
        float depth=sin(turn.x)*local.x+cos(turn.x)*tipped;
        vec3 voxel=vec3(96.+x,153.+down,scan.z+depth/SLICE_SPACING);
        vec2 border=min(voxel.xy,SOURCE_PLANE-1.-voxel.xy);
        float margin=min(border.x,border.y);
        if(margin>0.){
            vec2 head=(voxel.xy-vec2(96.,102.))/vec2(94.,103.);
            float weight=scan.w*(1.-smoothstep(.78,1.02,dot(head,head)))*smoothstep(0.,9.,margin);
            float value=smoothstep(.047,.91,mri(voxel,int(mode.z)-1));
            glass=mix(glass,vec3(.010+.98*value),weight*.96);
        }
    }
    // Broad light reflects off the pane, with a narrower highlight at the bevel.
    float diagonal=(paneLocal.x*.48+paneLocal.y*.88+60.)/55.;
    float reflection=exp(-diagonal*diagonal);
    glass=mix(glass,vec3(.65,.81,.90),reflection*.13);
    float facing=clamp(dot(inward,vec2(.45,.89)),0.,1.);
    float rim=exp(-abs(edge-1.6)*.9)+.35*exp(-abs(edge-6.)*.7);
    glass+=vec3(.22,.32,.38)*rim*(.38+.62*facing);
    glass+=vec3(.035,.07,.085)*exp(-abs(paneLocal.y)*.24);
    fragColor=TDOutputSwizzle(vec4(clamp(mix(base,glass,pane),0.,1.),mode.x));
}
