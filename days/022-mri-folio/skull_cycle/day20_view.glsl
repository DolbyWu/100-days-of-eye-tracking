out vec4 fragColor;
uniform vec4 reveal;
uniform vec4 cursor;

void main() {
    vec2 uv = vUV.st;
    vec3 camera = texture(sTD2DInputs[0],uv).rgb;
    vec4 bones = texture(sTD2DInputs[1],uv);
    vec3 scan = texture(sTD2DInputs[2],uv).rgb;

    // Day20's gesture_mix blends the finished anatomical scan onto the live camera.
    float peak = max(scan.r,max(scan.g,scan.b));
    float coverage = smoothstep(.003,.38,peak)*.86;
    vec3 scene = mix(camera*(1.-bones.a)+bones.rgb,camera*(1.-coverage)+scan,reveal.x);

    if (cursor.z > 0.) {
        vec2 xy = vec2(uv.x,1.-uv.y)*uTD2DInfos[0].res.zw;
        float distanceToGrip = length(xy-cursor.xy);
        float outline = 1.-smoothstep(1.,2.,abs(distanceToGrip-6.5));
        float ring = 1.-smoothstep(.35,1.15,abs(distanceToGrip-6.));
        float dot = cursor.z > 1.5 ? 1.-smoothstep(1.5,2.5,distanceToGrip) : 0.;
        scene = mix(scene,vec3(.078,.071,.055),outline);
        scene = mix(scene,vec3(.957,.843,.647),max(ring,dot));
    }
    fragColor = TDOutputSwizzle(vec4(scene,1.));
}
