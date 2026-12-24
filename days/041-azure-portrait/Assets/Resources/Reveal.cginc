// Screen coordinates use a common height unit in the two vertex passes.
float4 Brush[6];
float4 Face;
float CursorAmount;
float revealAt(float2 pos,out float2 radial){
 float gate=1-smoothstep(.88,1.1,length((pos-Face.xy)/Face.zw));
 float sum=0;
 radial=0;
 [unroll]for(int k=0;k<6;k++){
  float2 delta=pos-Brush[k].xy;
  float s=Brush[k].w*(1-smoothstep(.46,1.,length(delta)/Brush[k].z));
  if(s>sum){radial=delta;sum=s;}
 }
 return sum*gate*CursorAmount;
}
