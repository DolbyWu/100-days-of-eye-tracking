float3 Palm;
// The same deformation runs before depth binning and before projection.
float Dissolve,Wind,Ember,Flare;
float4 drift(inout float3 p,uint id){
 if(Dissolve<.0001)return 0;
 float3 q=p-float3(.044,1.32,-.096);
 if(length(q*float3(1,.52,1))>.64)return float4(0,0,0,Ember>.5?-1:1);
 uint h=(id*747796405u+2891336453u);
 h=(h^(h>>16))*2246822519u;
 float a=(h&65535u)/65535.,b=(h>>16)/65535.;
 float ridge=.5+.24*sin(q.x*24+q.y*18)+.16*cos(q.z*34+q.y*17);
 float onset=.025+.30*saturate(.42-q.y*1.9)+.14*ridge+.09*b;
 float t=saturate((Dissolve-onset)/(.96-onset));
 float d=smoothstep(0,.45,t);
 float phase=q.y*22+q.x*11+.52*Wind;
 float3 flow=float3(sin(phase+q.z*12),cos(q.x*29+phase*.5),cos(phase));
 float3 curl=float3(cos(q.z*36+phase*2),sin(q.x*49+phase),sin(q.y*28+q.x*22));
 float3 dust=float3(sin(a*62.83),cos(b*62.83),sin(a*23+b*17));
 if(Ember>.5){
  // Release each recorded splat at its own height and phase before entrainment.
  float progress=saturate(Dissolve/.69);
  float start=.012+.25*saturate(.50-q.y*3.65)+.28*b+.075*ridge;
  float age=saturate((progress-start)/(.98-start));
  float loose=smoothstep(0,.19,age);
  float k=smoothstep(.23,.96,age);
  float lift=smoothstep(.015,.45,age)*(1-k);
  float3 plume=float3(.021*flow.x,.052+.052*a,.02*flow.z)+.014*curl+.022*dust;
  p+=lift*plume;
  float2 v=q.xy+float2(.018*sin(Wind),.014*cos(Wind*.75));
  float r=length(v);
  float heat=exp(-r*r*76);
  float angle=k*(.7+heat*3.7+.55*sin(Wind*1.4+q.z*21));
  float sn,cs;sincos(angle,sn,cs);
  float2 dir=float2(cs*v.x-sn*v.y,sn*v.x+cs*v.y)/max(.0001,r);
  float radius=r*(1+.29*age)+.043*heat;
  float3 eddy=flow*.041+curl*.016+dust*(.006+.05*t*t);
  p.xy+=k*(dir*radius-v);
  p+=k*((.86-.72*heat)*eddy+float3(0,.025*age,.04*flow.z));
  p+=Palm*k*(.77+.26*a);
  return float4(age*.68,loose,a,heat*k);
 }
 float3 spread=float3(tanh(q.x*21)*.39,.55+.17*a,.14*q.z);
 p+=t*(spread+.16*flow+.046*curl+dust*(.017+.09*t*t));
 p+=Palm*d;
 return float4(t,d,a,0);
}
