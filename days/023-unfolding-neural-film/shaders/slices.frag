in Vertex {
    vec2 grain;
    float density;
    float shimmer;
} v;
layout(location=0) out vec4 fragColor;

void main() {
    float dist = dot(v.grain,v.grain);
    if (dist>=1.) discard;
    float mote = exp(-2.45*dist)*(1.-smoothstep(.36,1.,dist));
    float opacity = mote*min(.74,v.density*.32);
    float tone = mix(.17,1.,smoothstep(.12,.96,v.shimmer));
    fragColor = TDOutputSwizzle(vec4(vec3(tone*opacity),opacity));
}
