out vec4 fragColor;
void main(){
 vec2 uv=vUV.st;
 vec3 c=texture(sTD2DInputs[0],uv).rgb;
 vec2 q=(uv-vec2(.025,.73))/vec2(.28,.249);
 if(all(greaterThanEqual(q,vec2(0.)))&&all(lessThan(q,vec2(1.)))){
   vec3 eye=texture(sTD2DInputs[1],q).rgb;
   float edge=min(min(q.x,1.-q.x),min(q.y,1.-q.y));
   c=mix(vec3(.48,.83,.88),eye,smoothstep(0.,.009,edge));
 }
 fragColor=TDOutputSwizzle(vec4(c,1.));
}
