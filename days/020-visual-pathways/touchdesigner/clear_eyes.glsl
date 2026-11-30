out vec4 fragColor;void main(){
 vec2 uv=vUV.st;
 vec3 base=texture(sTD2DInputs[0],uv).rgb;
 vec4 eyes=texture(sTD2DInputs[1],uv);
 fragColor=TDOutputSwizzle(vec4(base*(1.-clamp(eyes.a,0.,1.))+eyes.rgb,1.));
}