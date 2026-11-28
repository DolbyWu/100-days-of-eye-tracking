in float anatomyHeight;
out vec4 oFragColor;
void main(){TDCheckDiscard();float a=1.-smoothstep(-.34,.40,anatomyHeight);oFragColor=TDOutputSwizzle(vec4(a,a,a,1.));}