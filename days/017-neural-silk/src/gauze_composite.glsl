out vec4 fragColor;

void main() {
    vec2 uv = vUV.st;
    vec3 base = texture(sTD2DInputs[0], uv).rgb;
    vec3 threads = texture(sTD2DInputs[1], uv).rgb;
    vec2 pixel = uTD2DInfos[1].res.xy;
    vec3 haze = threads * .16;
    for (int i = 0; i < 8; i++) {
        float angle = float(i) * .785398;
        vec2 stepUV = pixel * vec2(cos(angle), sin(angle));
        haze += texture(sTD2DInputs[1], uv + stepUV * 3.).rgb * .060;
        haze += texture(sTD2DInputs[1], uv + stepUV * 8.).rgb * .045;
    }
    vec3 light = 1. - exp(-threads * 2.4 - haze * 3.4);
    fragColor = TDOutputSwizzle(vec4(mix(base, vec3(1.), clamp(light.r,0.,1.)), 1.));
}
