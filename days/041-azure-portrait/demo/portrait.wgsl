// The sorted point buffer is generated once per frame. All coordinates use
// screen height units, with +Y up. Each 256-point block has 28 float bounds.
struct Params { side:vec4f, up:vec4f, fwd:vec4f, screen:vec4f, scan:vec4f, palm:vec4f, center:vec4f, skullSide:vec4f, skullUp:vec4f, skullFront:vec4f }
struct Splat { pos:vec4f, basis:vec4f, color:vec4f }
@group(0) @binding(0) var<uniform> u:Params;
@group(0) @binding(1) var<storage,read> raw:array<u32>;
@group(0) @binding(2) var<storage,read_write> projected:array<Splat>;
@group(0) @binding(3) var<storage,read_write> bins:array<atomic<u32>>;
@group(0) @binding(4) var<storage,read_write> args:array<atomic<u32>>;
@group(0) @binding(5) var<storage,read_write> sorted:array<u32>;
fn scalar(i:u32)->f32{return bitcast<f32>(raw[i]);}
fn triple(i:u32)->vec3f{return vec3f(scalar(i),scalar(i+1),scalar(i+2));}
fn unpack(i:u32,x:u32)->vec3f{
 let a=vec3f(vec3u(x>>21,(x>>11)&1023,x&2047))/vec3f(2047,1023,2047);
 return mix(triple(i),triple(i+3),a);
}
fn rotate(v:vec3f,q:vec4f)->vec3f{return v+2.*cross(q.xyz,cross(q.xyz,v)+q.w*v);}
@compute @workgroup_size(128)
fn project(@builtin(global_invocation_id) gid:vec3u){
 let id=gid.x;
 if(id>=raw[0]){return;}
 let i=raw[1]+id*6u;
 let b=2u+(id*3u)/256u*28u;
 let t=raw[i+5];
 let dt=u.up.w-mix(scalar(b+26),scalar(b+27),f32((t>>11)&1023)/1023.);
 let decay=dt*exp(-mix(scalar(b+24),scalar(b+25),f32(t>>21)/2047.));
 let c=raw[i+3];
 var alpha=f32(c&255)/255.*exp(-.5*decay*decay);
 if(abs(decay)>3.25||alpha<.0043){return;}
 let velocity=unpack(b+18,raw[i+4]);
 var p=unpack(b,raw[i])+dt*velocity-vec3f(.044,1.32,-.096);
 var hash=id*747796405u+2891336453u;
 hash=(hash^(hash>>16))*2246822519u;
 let a=f32(hash&65535u)/65535.;
 let noise=f32(hash>>16)/65535.;
 var age=0.;var core=0.;
 let person=length(p*vec3f(1,.52,1))<.64;
 let skin=1.-smoothstep(.145,.205,length((p-u.center.xyz)*vec3f(1,.78,1)));
 if(u.palm.w>0.&&person){
  let ridge=.5+.24*sin(p.x*24.+p.y*18.)+.16*cos(p.z*34.+p.y*17.);
  let start=.012+.25*saturate(.5-p.y*3.65)+.28*noise+.075*ridge;
  age=saturate((u.palm.w-start)/(.98-start));
  let k=smoothstep(.23,.96,age);
  let phase=p.y*22.+p.x*11.+.52*u.fwd.w;
  let flow=vec3f(sin(phase+p.z*12.),cos(p.x*29.+phase*.5),cos(phase));
  let curl=vec3f(cos(p.z*36.+phase*2.),sin(p.x*49.+phase),sin(p.y*28.+p.x*22.));
  let dust=vec3f(sin(a*62.83),cos(noise*62.83),sin(a*23.+noise*17.));
  let v=p.xy+vec2f(.018*sin(u.fwd.w),.014*cos(u.fwd.w*.75));
  let r=length(v);let heat=exp(-r*r*76.);
  let angle=k*(.7+heat*3.7+.55*sin(u.fwd.w*1.4+p.z*21.));
  let dir=(cos(angle)*v+sin(angle)*vec2f(-v.y,v.x))/max(.0001,r);
  let plume=vec3f(.021*flow.x,.052+.052*a,.02*flow.z)+.014*curl+.022*dust;
  let eddy=flow*.041+curl*.016+dust*(.006+.05*age*age);
  p+=smoothstep(.015,.45,age)*(1.-k)*plume;
  p+=k*(vec3f(dir*(r*(1.+.29*age)+.043*heat)-v,.025*age)+(.86-.72*heat)*eddy+u.palm.xyz*(.77+.26*a));
  core=heat*k;
 }
 let side=u.side.xyz;let up=u.up.xyz;let f=u.fwd.xyz;
 let z=u.side.w+dot(p,f);let focal=u.screen.z;
 let xy=vec2f(dot(p,side),dot(p,up))/z;
 let screen=xy*focal;
 if(z<.05||abs(screen.x)>.5*u.screen.x/u.screen.y+.09||abs(screen.y)>.59){return;}
 let sc=exp(unpack(b+6,raw[i+2]));
 let x=raw[i+1];
 let h=(vec3f(vec3u((x>>20)&1023,(x>>10)&1023,x&1023))/1023.-.5)*1.41421356;
 let l=sqrt(saturate(1.-dot(h,h)));
 var q=vec4f(h,l);
 switch x>>30 {
 case 0u:{q=vec4f(l,h);}
 case 1u:{q=vec4f(h.x,l,h.yz);}
 case 2u:{q=vec4f(h.xy,l,h.z);}
 default:{}
 }
 q=vec4f(-q.yzw,q.x);
 let dx=rotate(side-f*xy.x,q)*sc*focal*u.screen.y/z;
 let dy=rotate(up-f*xy.y,q)*sc*focal*u.screen.y/z;
 let ax=sqrt(dot(dx,dx)+.3);let ay=dot(dx,dy)/ax;
 var basis=vec3f(ax,ay,sqrt(max(.001,dot(dy,dy)+.3-ay*ay)));
 let bytes=vec3f(vec3u(c>>24,(c>>16)&255,(c>>8)&255))/255.;
 var col=mix(triple(b+12),triple(b+15),bytes);
 let pixel=u.screen.y/820.;
 alpha=1.-pow(1.-alpha,2.75);
 if(!person){col*=.52*(1.-.96*smoothstep(0.,.67,u.palm.w));}
 switch select(0u,u32(u.screen.w),person){
 case 1u:{col=vec3f(saturate(alpha*2.8));}
 case 2u:{
  let d=saturate(.5+(u.side.w-z)*2.5);
  col=mix(mix(vec3f(.07,.04,.28),vec3f(.06,.76,.88),d),vec3f(1,.96,.61),smoothstep(.55,.97,d));
 }
 case 3u:{
  var axis=select(vec3f(0,0,1),vec3f(0,1,0),sc.y<sc.z);
  if(sc.x<min(sc.y,sc.z)){axis=vec3f(1,0,0);}
  var n=rotate(axis,vec4f(-q.xyz,q.w));
  if(dot(n,p+f*u.side.w)>0.){n=-n;}
  col=.5+.5*vec3f(dot(n,side),dot(n,up),-dot(n,f));
 }
 case 4u:{basis=vec3f(1,0,1)*(.42+.47*a)*pixel;col=col*1.24+.045;alpha=.21+.58*alpha;}
 case 5u:{
  let speed=saturate(length(velocity)*2.);
  col=mix(mix(vec3f(.055,.11,.21),vec3f(.97,.09,.25),sqrt(speed)),vec3f(1,.88,.27),speed*speed);
 }
 case 6u:{col=mix(vec3f(.025,.06,.105),vec3f(.41,1,.82),1.-smoothstep(.04,.19,abs(fract((z-u.side.w)*46.)-.5)));}
 default:{}
 }
 let w=skin*u.scan.w*(1.-smoothstep(.31,1.08,length(screen-u.scan.xy)/u.scan.z));
 let grain=step(.74,a);
 basis=mix(basis,vec3f(1,0,1)*(.55+.48*a)*pixel,w);
 col*=mix(1.,.21+.36*grain,w);
 alpha=mix(alpha,.035+.11*alpha+.2*grain,w);
 if(age>0.){
  let loose=smoothstep(0.,.19,age);
  let mist=step(.91,a)*smoothstep(.15,.48,age*.68);
  let size=mix(.46+.73*noise,4.+9.*noise,mist);
  basis=mix(basis,vec3f(1,0,1)*size*pixel,loose);
  let fire=mix(mix(vec3f(.025,.08,.32),vec3f(.14,.58,1.48),noise),vec3f(.83,1.27,1.76),saturate(core*core+.07*sin(u.fwd.w*3.)));
  col=mix(col,fire*(1.-.76*w),smoothstep(.028,.34,age*.68));
  alpha=mix(alpha,mix(.23+.44*alpha,.021,mist),loose)*(1.-smoothstep(.54,.84,age*.68));
 }
 let bin=u32(clamp(1024.-(z-u.side.w)*2048.,0.,2047.));
 let at=atomicAdd(&args[1],1u);
 projected[at]=Splat(vec4f(screen,f32(bin),0),vec4f(basis,0),vec4f(col,alpha));
 atomicAdd(&bins[bin],1u);
}
@compute @workgroup_size(1)
fn prefix(){
 var sum=0u;
 for(var i=0u;i<2048u;i++){let n=atomicLoad(&bins[i]);atomicStore(&bins[i],sum);sum+=n;}
 atomicStore(&args[0],6u);
}
@compute @workgroup_size(128)
fn scatter(@builtin(global_invocation_id) gid:vec3u){
 if(gid.x>=atomicLoad(&args[1])){return;}
 let bin=u32(projected[gid.x].pos.z);
 sorted[atomicAdd(&bins[bin],1u)]=gid.x;
}
@group(0) @binding(6) var<storage,read> points:array<Splat>;
@group(0) @binding(7) var<storage,read> order:array<u32>;
struct Out { @builtin(position) pos:vec4f,@location(0) uv:vec2f,@location(1) color:vec4f }
@vertex fn vertex(@builtin(vertex_index) j:u32,@builtin(instance_index) idx:u32)->Out{
 let data=points[order[idx]];
 let uv=vec2f(select(-3.,3.,j==1||j==2||j==4),select(-3.,3.,j==2||j==4||j==5));
 let offset=vec2f(uv.x*data.basis.x,dot(uv,data.basis.yz));
 let p=(data.pos.xy*u.screen.y+offset)*2./u.screen.xy;
 return Out(vec4f(p,0,1),uv,data.color);
}
@fragment fn fragment(o:Out)->@location(0) vec4f{
 return vec4f(o.color.rgb,o.color.a*exp(-.5*dot(o.uv,o.uv)));
}
@group(0) @binding(8) var<storage,read> anatomy:array<vec4f>;
@vertex fn xray(@builtin(vertex_index) j:u32,@builtin(instance_index) idx:u32)->Out{
 var a=anatomy[idx];
 if(a.w>4.5){
  let angle=u.center.w*.245;
  let yz=a.yz-vec2f(-.235,.09);
  a=vec4f(a.x,cos(angle)*yz.x-sin(angle)*yz.y-.235-.02*u.center.w,sin(angle)*yz.x+cos(angle)*yz.y+.09+.052*u.center.w,1.);
 }
 let rel=.142*(a.x*u.skullSide.xyz+a.y*u.skullUp.xyz+a.z*u.skullFront.xyz);
 let p=u.center.xyz+rel;
 let z=max(.1,u.side.w+dot(p,u.fwd.xyz));
 let xy=vec2f(dot(p,u.side.xyz),dot(p,u.up.xyz))*u.screen.z/z;
 let uv=vec2f(select(-3.,3.,j==1||j==2||j==4),select(-3.,3.,j==2||j==4||j==5));
 let gate=u.scan.w*(1.-smoothstep(.44,1.,length(xy-u.scan.xy)/u.scan.z));
 var tint=vec3f(.15,.53,1);var alpha=.165;var rad=.00225;
 if(a.w>1.5){tint=vec3f(1,.65,.12);alpha=.245;rad=.00245;}
 if(a.w>2.5){tint=vec3f(.08,1,.86);alpha=.67;rad=.00295;}
 if(a.w>3.5){tint=vec3f(1,.36,.12);alpha=.5;}
 let depth=saturate(.5-dot(rel,u.fwd.xyz)*5.);
 let pos=(xy+uv*rad*.4/z)*2.*vec2f(u.screen.y/u.screen.x,1);
 return Out(vec4f(pos,0,1),uv,vec4f(tint,alpha*(.4+.6*depth)*gate));
}
