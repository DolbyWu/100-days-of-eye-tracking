out vec4 fragColor;
void main() {
    vec2 uv=vUV.st;
    vec3 camera=texture(sTD2DInputs[0],uv).rgb;
    vec4 film=texture(sTD2DInputs[1],uv);
    vec4 marks=texture(sTD2DInputs[2],uv);
    float gray=dot(camera,vec3(.2126,.7152,.0722));
    vec3 base=mix(vec3(gray),camera,.24)*.66;
    vec3 scene=base*(1.-clamp(film.a,0.,1.))+film.rgb;
    scene=scene*(1.-marks.a)+marks.rgb;
    fragColor=TDOutputSwizzle(vec4(clamp(scene,0.,1.),1.));
}
