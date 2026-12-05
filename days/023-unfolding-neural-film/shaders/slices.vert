uniform sampler2D uCage;
uniform sampler2D uSagittal;
uniform sampler2D uSeeds;

out Vertex {
    vec2 grain;
    float density;
    float shimmer;
} v;

const vec2 slots[5] = vec2[5](vec2(-.93,.62),vec2(.24,-.97),vec2(.96,-.34),vec2(.77,.59),vec2(.13,.97));

vec3 control(int i, int endpoint) {
    return texelFetch(uCage,ivec2(i,endpoint),0).xyz;
}

vec3 section(vec2 vw, int end) {
    vec3 p = control(0,end) + vw.x*control(1,end) + vw.y*control(2,end);
    for(int i=0; i<5; ++i) {
        vec2 d = vw - slots[i];
        p += exp(-2.25*dot(d,d))*control(i+3,end);
    }
    return p;
}

float random(uint seed) {
    seed = (seed^(seed>>16u))*0x7feb352du;
    seed = (seed^(seed>>15u))*0x846ca68bu;
    return float(seed^(seed>>16u))*(1./4294967296.);
}

float sagittalDensity(int slice,vec2 uv) {
    vec2 tile = vec2(slice%ATLAS_GRID,slice/ATLAS_GRID);
    vec2 atlasUV = (ATLAS_TILE*tile+1.5+(ATLAS_TILE-3.)*uv)/(ATLAS_TILE*float(ATLAS_GRID));
    return textureLod(uSagittal,atlasUV,0.).r;
}

void main() {
    int instance = TDInstanceID();
    bool reserve = instance>=SEED_COUNT;
    int stratum = instance%SEED_COUNT;
    uint id = uint(instance)+1u;
    float population = 1.;
    if (reserve) {
        float stock = texelFetch(uCage,ivec2(9,0),0).x;
        float threshold = (float(stratum)+.5)/float(SEED_COUNT);
        population = smoothstep(-.035,.035,stock-threshold);
        population *= smoothstep(.0,.04,stock);
        if (population<.002) {
            gl_Position = vec4(2.,2.,0.,1.);
            return;
        }
    }
    vec4 seed = texelFetch(uSeeds,ivec2(stratum%SEED_WIDTH,stratum/SEED_WIDTH),0);
    int slice = int(seed.x);
    vec3 jitter = vec3(random(id),random(id+24317u),random(id+71429u))-.5;
    vec2 uv = (seed.yz+.5+jitter.yz*.82)/float(SAMPLE_GRID);
    vec4 style = texelFetch(uCage,ivec2(8,0),0);
    float opened = texelFetch(uCage,ivec2(8,1),0).x;
    float variation = random(id+12517u);
    float intensity = sagittalDensity(slice,uv);
#ifdef ASSEMBLED_MRI
    vec4 assembly = texelFetch(uCage,ivec2(10,0),0);
    style.x *= texelFetch(uCage,ivec2(slice,2),0).r;
#endif
    if (intensity<.025 || style.x<.002) {
        gl_Position = vec4(2.,2.,0.,1.);
        return;
    }
    float matter = clamp((float(slice)+.70*jitter.x)/float(SLICE_COUNT-1),0.,1.);
    vec3 p = vec3(matter*2.-1.,uv.y*2.-1.,uv.x*2.-1.);
#ifdef ASSEMBLED_MRI
    // The atlas tile is stored AP along its rows and SI along its columns.
    vec3 q = assembly.xyz + p.x*control(11,0) + p.z*control(12,0) + p.y*control(13,0);
    float radius = mix(.90,1.50,variation);
#else
    vec3 q = mix(section(p.yz,0),section(p.yz,1),p.x*.5+.5);
    // Keep the same hand-axis deformation as the tag positions.
    vec3 span = control(0,1)-control(0,0);
    float gap = length(span);
    span /= max(gap,.00001);
    vec3 lift = control(1,0)+control(1,1);
    lift /= max(length(lift),.00001);
    float along = clamp(gap/270.,.25,1.)*(p.z*(28.+64.*opened)*(1.+.20*p.x)+p.y*(9.+10.*opened));
    float across = 14.*p.z*p.x+8.*sin(p.y*3.+p.x*2.5)*(1.-p.z*p.z);
    q += (1.-p.x*p.x)*(along*span+across*lift+p.y*control(14,0)+p.z*control(15,0));
    float oscillation = style.y*(2.4+variation*2.)+float(slice)*.29+variation*23.;
    float drift = style.w*(.27+style.z*.65);
    q.xy += drift*vec2(sin(oscillation),cos(oscillation*1.21+1.3));
    float radius = mix(1.04,1.82,variation)*mix(1.13,1.,opened);
#endif
    float softness = smoothstep(.035,.29,intensity);
    float brainDensity = softness*(.37+.74*intensity);
    float brainTone = intensity*(.86+.14*variation);
    float depth = (880.+q.z)/880.;
    v.grain = TDPos().xy;
    v.density = brainDensity*style.x*population*(reserve ? .76 : 1.);
    v.shimmer = brainTone;
    vec2 pixel = q.xy+v.grain*radius*depth;
    gl_Position = vec4(pixel/vec2(640.,360.),q.z/1200.,depth);
}
