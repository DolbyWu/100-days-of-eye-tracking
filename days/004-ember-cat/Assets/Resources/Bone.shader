Shader "Cat/Scan" {
SubShader {Pass {ZWrite Off ZTest Always Cull Off Blend SrcAlpha One
CGPROGRAM
#pragma target 4.5
#pragma vertex vert
#pragma fragment frag
#include "UnityCG.cginc"
StructuredBuffer<float4> Cloud;
StructuredBuffer<float4> Seeds;
float3 Origin,Fwd,Up,Side;
float4 Scan;
struct V{float4 p:SV_POSITION;float2 uv:TEXCOORD0;float2 screen:TEXCOORD1;float lum:TEXCOORD2;};
V vert(uint j:SV_VertexID,uint i:SV_InstanceID){
 V o;
 o.uv=float2(j==1||j==2||j==4?1:-1,j==2||j==4||j==5?1:-1);
 uint start=(i>>5)*4, lane=i&31;
 float4 center=Cloud[start],ax=Cloud[start+1];
 if(lane>=ax.w)return (V)0;
 float3 seed=Seeds[((uint)center.w+lane)&8191].xyz;
 float3 v=center.xyz+seed.x*ax.xyz+seed.y*Cloud[start+2].xyz+seed.z*Cloud[start+3].xyz-Origin;
 float power=dot(seed,seed);
 float z=max(.1,dot(v,Fwd));float2 c=float2(dot(v,Side),dot(v,Up))*1.75/z;
 float mask=Scan.w*(1-smoothstep(.42,1.,length(c-Scan.xy)/Scan.z));
 if(mask<.001)return (V)0;
 float haze=step(.98,power);
 o.screen=c+o.uv*lerp(.002,.009,haze)/z;
 o.lum=lerp(.29,.016,haze)*saturate(1.9-z)*power*mask;
 o.p=float4(o.screen*float2(2*_ScreenParams.y/_ScreenParams.x,-2),.5,1);return o;
}
float4 frag(V i):SV_Target{
 float k=dot(i.uv,i.uv);
 return float4(.035+.17*exp(-k*14),.47,1.55,i.lum*exp(-4*k));
}
ENDCG
}}}
