out vec4 fragColor;

vec4 state(int x) {
    return texelFetch(sTD2DInputs[1], ivec2(x, 0), 0);
}

float luma(vec3 color) {
    return dot(color, vec3(.2126, .7152, .0722));
}

float sliceValue(vec2 pixel, int layer) {
    vec2 tile = vec2(layer % ATLAS_COLUMNS, layer / ATLAS_COLUMNS);
    vec2 dimensions = vec2(textureSize(sTD2DInputs[2], 0));
    vec2 texel = tile * float(TILE) + 1.5 + pixel * float(SLICE_SIZE - 1) / float(SOURCE_PLANE_SIZE - 1);
    vec2 uv = texel / dimensions;
    return texture(sTD2DInputs[2], vec2(uv.x, 1.0 - uv.y)).r;
}

float mriVolume(vec3 voxel) {
    float layer = clamp((voxel.z - MRI_MIN_Y) / MRI_SPACING, 0.0, float(CORONAL_COUNT - 1));
    int low = int(floor(layer));
    return mix(sliceValue(voxel.xy, low), sliceValue(voxel.xy, min(low + 1, CORONAL_COUNT - 1)), fract(layer));
}

float paneEdge(vec2 pixel, int offset, int corners) {
    float edge = 1e5;
    for (int j = 0; j < corners; ++j) {
        vec2 a = state(offset + j).xy;
        vec2 d = state(offset + (j + 1) % corners).xy - a;
        vec2 p = pixel - a;
        edge = min(edge, (d.x * p.y - d.y * p.x) / max(length(d), .0001));
    }
    return edge;
}

const int digitBits[10] = int[10](119, 36, 93, 109, 46, 107, 123, 37, 127, 111);

float labelDigit(vec2 p, int digit) {
    float d = 1e5;
    int bits = digitBits[digit];
    for (int s = 0; s < 7; ++s) {
        if ((bits & (1 << s)) == 0) continue;
        vec2 q;
        if (s == 0 || s == 3 || s == 6) {
            q = vec2(max(abs(p.x - 2.0) - 1.1, 0.0), p.y - float(s));
        } else {
            float x = s == 1 || s == 4 ? .5 : 3.5;
            float y = s <= 2 ? 1.5 : 4.5;
            q = vec2(p.x - x, max(abs(p.y - y) - 1.0, 0.0));
        }
        d = min(d, length(q));
    }
    return 1.0 - smoothstep(.32, .72, d);
}

vec3 contactFilm(vec2 pixel, vec3 camera) {
    vec4 holder = state(19);
    float side = max(state(20).x, 54.);
    vec2 fromCenter = pixel - holder.xy;
    vec2 aligned = vec2(dot(fromCenter, holder.zw),
                        dot(fromCenter, vec2(-holder.w, holder.z)));
    vec2 grid = aligned / side + vec2(.5, .5);
    vec2 cell = fract(grid) * side;
    vec2 address = floor(grid);
    float page = floor((holder.y - 360.) / 32. + .5);
    int layer = int(mod(32. + address.x + (address.y + page) * 7., float(CORONAL_COUNT)));
    vec2 scan = (cell / side - vec2(.5, .46)) / .87 + .5;
    float anatomy = 0.0;
    if (all(greaterThanEqual(scan, vec2(0.))) && all(lessThanEqual(scan, vec2(1.)))) {
        anatomy = sliceValue(scan * float(SOURCE_PLANE_SIZE - 1), layer);
    }
    vec2 margin = min(cell, side - cell);
    float line = 1.0 - smoothstep(.30, 1.08, min(margin.x, margin.y));
    vec2 numberPos = vec2(cell.x - 5., cell.y - side + 9.);
    int number = layer + 1;
    float label = 0.0;
    if (numberPos.x >= -1. && numberPos.x <= 10. && numberPos.y >= -1. && numberPos.y <= 7.) {
        label = max(labelDigit(numberPos, number / 10),
                    labelDigit(numberPos - vec2(5.4, 0.), number % 10));
    }
    // Let the room remain visible through the dark backing of the film.
    vec3 backing = vec3(.012, .020, .031) + .24 * camera +
                   luma(camera) * vec3(.028, .052, .074);
    vec3 tile = mix(backing * .56, vec3(.94, .96, .97), .76 * smoothstep(.07, .92, anatomy));
    tile = mix(tile, vec3(.245, .318, .373), line * .68);
    return mix(tile, vec3(.74, .80, .82), label * .75);
}

vec3 scanFilter(vec2 pixel, vec3 camera, float time) {
    vec3 window = contactFilm(pixel, camera);
    vec4 face = state(15);
    vec4 scan = state(16);
    vec2 turn = state(17).xy;
    if (scan.w > .001) {
        vec2 p = pixel - face.xy;
        vec2 aligned = vec2(dot(p, face.zw), dot(p, vec2(-face.w, face.z))) / scan.xy;
        vec2 outline = (aligned + vec2(0., 31.)) / vec2(88., 115.);
        float portrait = scan.w * (1. - smoothstep(.71, 1.15, dot(outline, outline)));
        vec3 plate = vec3(.018 + .36 * pow(luma(camera), .85)) * vec3(.87, .95, 1.);
        window = mix(window, plate, portrait);
        // Inverse head rotation, in MRI millimeters with screen-down as the second coordinate.
        float tippedDepth = -sin(turn.y) * aligned.y;
        float x = cos(turn.x) * aligned.x - sin(turn.x) * tippedDepth;
        float down = cos(turn.y) * aligned.y;
        float depth = sin(turn.x) * aligned.x + cos(turn.x) * tippedDepth;
        vec3 voxel = vec3(96. + x, 153. + down, scan.z + depth);
        vec2 margin = min(voxel.xy, vec2(SOURCE_PLANE_SIZE - 1) - voxel.xy);
        float scanMargin = min(margin.x, margin.y);
        if (scanMargin > 0.0) {
            vec2 head = (voxel.xy - vec2(96., 102.)) / vec2(94., 103.);
            float tissue = 1.0 - smoothstep(.78, 1.02, dot(head, head));
            float source = mriVolume(voxel);
            float weight = .93 * scan.w * tissue * smoothstep(0.0, 9.0, scanMargin);
            float developed = smoothstep(.047, .91, source);
            window = mix(window, vec3(.010 + .98 * developed), weight);
        }
    }
    float row = .982 + .018 * cos(pixel.y * 3.14159265);
    float sweep = abs(fract(pixel.y / 720.0 - time * .23 + .5) - .5);
    return window * row + .030 * exp(-sweep * 90.0);
}

float noise(vec2 p) {
    return fract(sin(dot(p, vec2(129.7, 314.5))) * 43758.5453);
}

vec3 particlePortrait(vec2 pixel, vec2 dimensions, vec3 camera, vec2 timing) {
    float cellSize = 3.3;
    vec2 grid = floor(pixel / cellSize);
    float h = noise(grid);
    vec2 delta = vec2(noise(grid + 11.7), noise(grid + 39.2));
    vec2 mobile = .20 + .60 * delta + .13 * sin(vec2(2.9, 3.7) * timing.x + 6.3 * delta);
    float dotShape = 1.0 - smoothstep(.09, .37, length(fract(pixel / cellSize) - mobile));
    vec2 sampleUV = (grid + .5) * cellSize / dimensions;
    sampleUV.y = 1.0 - sampleUV.y;
    vec3 live = texture(sTD2DInputs[0], sampleUV).rgb;
    float matte = smoothstep(.22, .77, texture(sTD2DInputs[4], sampleUV).r) * timing.y;
    float brightness = pow(luma(live), .66);
    vec3 ink = mix(vec3(.29, .73, .64), vec3(.94, 1., .94), brightness);
    float spark = dotShape * (.30 + .70 * brightness) * (.78 + .22 * sin(timing.x * 8. + 32. * h));
    float environment = (1. - matte) * smoothstep(.28, .83, h);
    vec3 roomInk = mix(vec3(.18, .39, .49), .92 * live + vec3(.14, .18, .22), .42);
    return .12 * camera + matte * .075 * vec3(brightness) +
           spark * (matte * ink + environment * .65 * roomInk);
}

vec3 skullEnvironment(vec2 uv, vec2 pixel, vec2 dimensions, vec3 camera) {
    vec2 px = 1.0 / dimensions;
    float a = luma(texture(sTD2DInputs[0], uv + vec2(2. * px.x, 0.)).rgb);
    float b = luma(texture(sTD2DInputs[0], uv + vec2(0., 2. * px.y)).rgb);
    float edges = clamp((abs(a - luma(camera)) + abs(b - luma(camera))) * 1.5, 0.0, .46);
    vec2 gridDistance = abs(fract(pixel / 36. + .5) - .5) * 36.;
    float grid = 1. - smoothstep(.13, .9, min(gridDistance.x, gridDistance.y));
    return vec3(.012, .024, .032) + vec3(.19, .26, .32) * camera +
           vec3(.23, .53, .68) * (edges + grid * .10);
}

void main() {
    vec2 uv = vUV.st;
    vec4 camera = texture(sTD2DInputs[0], uv);
    vec2 dimensions = vec2(textureSize(sTD2DInputs[0], 0));
    vec2 pixel = vec2(uv.x, 1.0 - uv.y) * dimensions;
    vec2 timing = state(18).xy;
    vec3 scene = camera.rgb;

    // Process the scan pane last so open palms default to the MRI in overlapping areas.
    for (int mode = 2; mode >= 0; --mode) {
        int offset = mode * 5;
        vec2 gate = state(offset + 4).xy;
        int corners = int(gate.x);
        if (corners < 3 || gate.y <= 0.0) continue;
        float edge = paneEdge(pixel, offset, corners);
        if (edge <= 0.0) continue;
        vec3 material;
        if (mode == 0) {
            material = scanFilter(pixel, camera.rgb, timing.x);
        } else if (mode == 1) {
            vec4 skull = texture(sTD2DInputs[3], uv);
            material = skullEnvironment(uv, pixel, dimensions, camera.rgb) * (1.0 - skull.a) + skull.rgb;
        } else {
            material = particlePortrait(pixel, dimensions, camera.rgb, timing);
        }
        material = mix(material, vec3(.72, .86, .81), .62 * (1.0 - smoothstep(.25, 1.5, edge)));
        scene = mix(scene, material, gate.y * smoothstep(0.0, 1.0, edge));
    }

    vec4 ink = texture(sTD2DInputs[5], uv);
    scene = scene * (1.0 - ink.a) + ink.rgb;
    vec4 archive = texture(sTD2DInputs[6], uv);
    scene = scene * (1.0 - archive.a) + archive.rgb;
    fragColor = TDOutputSwizzle(vec4(clamp(scene, 0.0, 1.0), camera.a));
}
