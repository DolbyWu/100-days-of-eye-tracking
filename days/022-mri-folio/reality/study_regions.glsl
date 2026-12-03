out vec4 fragColor;

void main() {
    vec3 anatomy = texture(sTD2DInputs[0], vUV.st).rgb;
    vec4 highlight = texture(sTD2DInputs[1], vUV.st);
    vec3 palette = highlight.rgb / max(highlight.a, .001);
    float lightness = .86 + .14 * dot(anatomy, vec3(.2126, .7152, .0722));
    vec3 color = mix(anatomy, palette * lightness, highlight.a * .93);
    fragColor = TDOutputSwizzle(vec4(color, 1.));
}
