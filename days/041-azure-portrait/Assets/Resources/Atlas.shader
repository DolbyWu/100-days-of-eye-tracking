Shader "Local/Atlas" {
SubShader {Pass {Cull Off ZWrite Off ZTest Always Blend SrcAlpha One
CGPROGRAM
#pragma target 4.5
#pragma vertex vert
#pragma fragment frag
#include "UnityCG.cginc"
#include "Reveal.cginc"
StructuredBuffer<float4> Points;
float3 ViewUp,Origin,Right,Forward,Center,Side,Up,Front;
float4 Scan;
float Jaw,JawMode,Reveal,Zone,TimeNow;
struct Out {float4 pos:SV_POSITION; float2 uv:TEXCOORD0; float4 c:TEXCOORD1;};
Out vert(uint j:SV_VertexID,uint i:SV_InstanceID){
 float4 a=Points[i];
 bool jaw=a.w>4.5;
 if(jaw){
  float angle=Jaw*.245;
  float2 yz=a.yz-float2(-.235,.09);
  a.yz=float2(cos(angle)*yz.x-sin(angle)*yz.y,sin(angle)*yz.x+cos(angle)*yz.y)+float2(-.235-.02*Jaw,.09+.052*Jaw);
  a.w=1;
 }
 float3 v=Center+.142*(a.x*Side+a.y*Up+a.z*Front)-Origin;
 float z=max(.1,dot(v,Forward));
 float2 xy=float2(dot(v,Right),dot(v,ViewUp))*1.75/z;
 Out o;
 o.uv=float2(j==1||j==2||j==4?1:-1,j==2||j==4||j==5?1:-1);
 // Bone keeps one color, including the moving mandible. Focus adjusts brightness only.
 float focus=JawMode>.5?0:1-step(.1,abs(a.w-Zone));
 float bone=1-step(1.5,a.w);
 float cortex=1-step(.1,abs(a.w-2));
 float eye=1-step(.1,abs(a.w-3));
 float radius=(bone>.5?.00225:cortex>.5?.00245:.00295)/z;
 xy+=radius*o.uv;
 o.pos=float4(xy*float2(2*_ScreenParams.y/_ScreenParams.x,-2),.5,1);
 float3 tint=bone>.5?float3(.15,.53,1):cortex>.5?float3(1,.57,.055):eye>.5?float3(.22,1,.90):float3(1,.35,.13);
 float alpha=bone>.5?.165:cortex>.5?.245:eye>.5?.67:.50;
 float depth=saturate(.5-dot(v+Origin-Center,Forward)*5);
 float pulse=.75+.25*sin(a.y*12-a.z*4-TimeNow*4);
 float strength=alpha*(.40+.60*depth)*(1+focus*.7*pulse);
 float2 unused;
 float opening=CursorAmount*(1-smoothstep(.44,1.,length(xy-Scan.xy)/Scan.z));
 o.c=float4(tint,strength*opening);
 return o;
}
float4 frag(Out i):SV_Target{return float4(i.c.rgb,i.c.a*exp(-3*dot(i.uv,i.uv)));}
ENDCG
}}}
