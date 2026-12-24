Shader "Local/Four" {
SubShader {Tags {"Queue"="Transparent"}
Pass {Cull Off ZWrite Off ZTest Always Blend SrcAlpha OneMinusSrcAlpha
CGPROGRAM
#pragma target 4.5
#pragma vertex vert
#pragma fragment frag
#include "UnityCG.cginc"
#include "Reveal.cginc"
#include "Drift.cginc"
struct Data { uint p,q,s,c,m,t; };
StructuredBuffer<Data> V;
StructuredBuffer<float> Bounds;
StructuredBuffer<uint> Order;
float Clock,Focal,Look,EyeRange;float4 Scan;
float4 Lens;float4 Mode;float3 Center;float Reveal;
float3 ViewUp,Origin,Right,Forward;
float3 triple(uint p){return float3(p>>21,(p>>11)&1023,p&2047)/float3(2047,1023,2047);}
float3 at3(uint i){return float3(Bounds[i],Bounds[i+1],Bounds[i+2]);}
float3 expand3(uint i,uint p){return lerp(at3(i),at3(i+3),triple(p));}
float3 rot(float3 v,float4 q){return v+2*cross(q.xyz,cross(q.xyz,v)+q.w*v);}
struct Out {float4 pos:SV_POSITION; float2 uv:TEXCOORD0; float4 color:TEXCOORD1;};
Out vert(uint vertex:SV_VertexID,uint inst:SV_InstanceID){
 uint id=Order[inst],b=(id>>8)*28;
 Data v=V[id];
 float dt=Clock-lerp(Bounds[b+26],Bounds[b+27],((v.t>>11)&1023)/1023.);
 float d=dt*exp(-lerp(Bounds[b+24],Bounds[b+25],(v.t>>21)/2047.));
 float3 p=expand3(b,v.p)+dt*expand3(b+18,v.m)-Origin;
 float3 world=p+Origin;
 float4 smoke=drift(world,id);
 p=world-Origin;
 float depth=max(.05,dot(p,Forward));
 float2 xy=float2(dot(p,Right),dot(p,ViewUp))/depth;
 float3 sc=exp(expand3(b+6,v.s));
 uint u=v.q;
 float3 h=(float3((u>>20)&1023,(u>>10)&1023,u&1023)/1023.-.5)*1.41421356;
 float l=sqrt(saturate(1-dot(h,h)));
 uint index=u>>30;
 float4 q=index==0?float4(l,h):index==1?float4(h.x,l,h.yz):index==2?float4(h.xy,l,h.z):float4(h,l);
 q=float4(-q.yzw,q.x);
 float3 dx=rot(Right-Forward*xy.x,q)*sc*(Focal/depth);
 float3 dy=rot(ViewUp-Forward*xy.y,q)*sc*(Focal/depth);
 float xx=dot(dx,dx)+.3,yy=dot(dy,dy)+.3,k=dot(dx,dy);
 float ax=sqrt(xx),ay=k/ax,by=sqrt(max(.001,yy-ay*ay));
 Out o;
 o.uv=float2(vertex==1||vertex==2||vertex==4?3:-3,vertex==2||vertex==4||vertex==5?3:-3);
 float2 delta=float2(ax*o.uv.x,ay*o.uv.x+by*o.uv.y);
 o.pos=float4((xy*Focal+delta)*2/_ScreenParams.xy,0.5,1);
 o.pos.y=-o.pos.y;
 float3 col=lerp(at3(b+12),at3(b+15),float3(v.c>>24,(v.c>>16)&255,(v.c>>8)&255)/255.);
 uint hsh=id*747796405u+2891336453u;
 hsh=(hsh^(hsh>>16))*2246822519u;
 float rnd=float(hsh&65535u)/65535.;
 float alpha=(v.c&255)/255.*exp(-.5*d*d);
 float skin=1-smoothstep(.145,.205,length((world-Center)*float3(1,.78,1)));
 if(Look>.5 && length(world-float3(.044,1.32,-.096))<.7){
  float nearWeight=saturate(.5+(EyeRange-depth)*2.5);
  if(Look<1.5){
   col=saturate(alpha*2.8).xxx;
  }else if(Look<2.5){
   col=lerp(float3(.07,.04,.28),float3(.06,.76,.88),nearWeight);
   col=lerp(col,float3(1,.96,.61),smoothstep(.55,.97,nearWeight));
  }else if(Look<3.5){
   float3 axis=sc.x<sc.y&&sc.x<sc.z?float3(1,0,0):sc.y<sc.z?float3(0,1,0):float3(0,0,1);
   float3 n=rot(axis,float4(-q.xyz,q.w));
   if(dot(n,p)>0)n=-n;
   col=.5+.5*float3(dot(n,Right),dot(n,ViewUp),-dot(n,Forward));
  }else if(Look<4.5){
   delta=o.uv*(.42+.47*rnd)*(_ScreenParams.y/820);
   o.pos.xy=(xy*Focal+delta)*float2(2,-2)/_ScreenParams.xy;
   col=col*1.36+.08;alpha=.42+.52*alpha;
  }else if(Look<5.5){
   float speed=length(expand3(b+18,v.m));
   float heat=saturate(speed*2.0);
   col=lerp(float3(.055,.11,.21),float3(.97,.09,.25),sqrt(heat));
   col=lerp(col,float3(1,.88,.27),heat*heat);
  }else{
   float band=abs(frac((depth-EyeRange)*46)-.5);
   col=lerp(float3(.025,.06,.105),float3(.41,1,.82),1-smoothstep(.04,.19,band));
  }
 }
 else if(Look>3.5&&Look<4.5)col*=.065;
 o.color=float4(saturate(col),alpha);
 float w=0;
 if(Scan.w>.001){
   w=skin*Scan.w*(1-smoothstep(.31,1.08,length(xy*1.75-Scan.xy)/Scan.z));
   float grain=step(.74,rnd);
   float2 fine=o.uv*(.55+.48*rnd)*(_ScreenParams.y/820);
   o.pos.xy+=w*(fine-delta)*float2(2,-2)/_ScreenParams.xy;
   o.color.rgb*=lerp(1.,.21+.36*grain,w);
   o.color.a=lerp(alpha,.035+.11*alpha+.20*grain,w);
 }
 if(Ember>.5) o.color.rgb+=Flare*float3(.15,.51,1.)*exp(-36*dot(xy,xy));
 if(Dissolve>.0001){
   float t=smoke.x;
   float haze=smoke.y;
   float grain=smoke.z;
   if(Ember>.5){
     if(smoke.w<0){o.color.rgb*=1-.97*smoothstep(0,.42,Dissolve);return o;}
     float core=smoke.w;
     float hot=saturate(core*core+.18*Flare+.07*sin(Wind*3));
     float mist=step(.91,grain)*smoothstep(.15,.48,t);
     float size=lerp(.46+.73*rnd,4+9*rnd,mist);
     float2 spot=(xy*Focal+o.uv*size*(_ScreenParams.y/820))*float2(2,-2)/_ScreenParams.xy;
     o.pos.xy=lerp(o.pos.xy,spot,haze);
     float3 fire=lerp(float3(.025,.08,.32),float3(.14,.58,1.48),rnd);
     fire=lerp(fire,float3(.83,1.27,1.76),hot)*(1+.58*Flare);
     o.color.rgb=lerp(o.color.rgb,fire*(1-.76*w),smoothstep(.028,.34,t));
     o.color.a=lerp(o.color.a,lerp(.23+.44*alpha,.021,mist),haze)*(1-smoothstep(.54,.84,t));
     return o;
   }
   float ash=step(.945,grain);
   float size=lerp(1.3+4.6*grain,.62+1.1*rnd,ash);
   float2 cloud=(xy*Focal+o.uv*size*(_ScreenParams.y/820))*float2(2,-2)/_ScreenParams.xy;
   o.pos.xy=lerp(o.pos.xy,cloud,haze);
   float3 fog=lerp(float3(.07,.12,.2),float3(.46,.64,.72),grain);
   float3 glow=lerp(float3(.29,.95,1),float3(.55,.81,1),rnd);
   o.color.rgb=lerp(o.color.rgb,lerp(fog,glow,ash),smoothstep(0,.25,t));
   float density=lerp(.012+.036*alpha,.42,ash);
   o.color.a=lerp(o.color.a,density,haze)*(1-smoothstep(.42,.99,t));
   if(smoke.w>.5) o.color.rgb*=1-.78*smoothstep(0,.6,Dissolve);
 }
 return o;

}
float4 frag(Out i):SV_Target {return float4(i.color.rgb,i.color.a*exp(-.5*dot(i.uv,i.uv)));}
ENDCG
}
}
}
