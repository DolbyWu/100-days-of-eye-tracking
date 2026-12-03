out vec4 fragColor;

void main() {
    vec4 brain = texture(sTD2DInputs[0], vUV.st);
    vec4 regions = texture(sTD2DInputs[1], vUV.st);
    vec3 background = vec3(.036, .053, .072);
    vec3 litBrain = (1. - exp(-2.4 * brain.rgb)) * vec3(.65, .75, .83);
    vec3 base = mix(background, litBrain, brain.a);
    vec3 palette = regions.rgb / max(regions.a, .001);
    float lightness = .88 + .12 * dot(litBrain, vec3(.2126, .7152, .0722));
    vec3 color = mix(base, palette * lightness, regions.a * .95);
    fragColor = TDOutputSwizzle(vec4(color, 1.));
}
