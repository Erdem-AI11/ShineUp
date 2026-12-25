#version 440
layout(location = 0) in vec3 seen;
layout(location = 1) in vec3 facing;
layout(location = 2) in vec2 uv;
layout(location = 3) in vec3 paint;
layout(location = 0) out vec4 result;
layout(std140, binding = 0) uniform View { mat4 project; mat4 turn; vec4 eye; };
layout(std140, binding = 1) uniform Look {
    vec4 colour;
    vec4 glow;      // w: unlit
    vec4 surface;   // metal, rough, bump, shade
    vec4 cut;       // cutoff (below 0: none), blend, bump map there, -
    vec4 move;      // the picture's offset and scale
    vec4 swing;     // cos, sin of its turn
};
layout(binding = 2) uniform sampler2D colourMap;
layout(binding = 3) uniform sampler2D surfaceMap;
layout(binding = 4) uniform sampler2D bumpMap;
layout(binding = 5) uniform sampler2D glowMap;
layout(binding = 6) uniform sampler2D shadeMap;

const float PI = 3.14159265;
vec3 linear(vec3 c) { return pow(c, vec3(2.2)); }

// A quiet photo studio: bright above, a wide soft box to the left, a narrow one to the right.
float box(vec3 d, vec3 at, float wide, float soft) { return smoothstep(wide - soft, wide + soft, dot(d, at)); }
vec3 studio(vec3 d, float rough) {
    float soft = mix(0.04, 0.75, rough);
    vec3 light = mix(vec3(0.26, 0.26, 0.28), vec3(0.95, 0.97, 1.0), smoothstep(-0.9, 1.0, d.y));
    light += vec3(2.6, 2.5, 2.4) * box(d, normalize(vec3(-0.6, 0.75, 0.55)), mix(0.86, 0.55, rough), soft) * mix(1.0, 0.45, rough);
    light += vec3(1.3, 1.4, 1.6) * box(d, normalize(vec3(0.9, 0.25, 0.15)), mix(0.9, 0.6, rough), soft) * mix(1.0, 0.4, rough);
    return light;
}
vec3 lamp(vec3 n, vec3 v, vec3 l, vec3 strength, vec3 base, vec3 f0, float a) {
    vec3 h = normalize(v + l);
    float nl = max(dot(n, l), 0.0), nv = max(dot(n, v), 1e-3), nh = max(dot(n, h), 0.0), vh = max(dot(v, h), 0.0);
    float a2 = a * a, d = nh * nh * (a2 - 1.0) + 1.0;
    float k = (a + 1.0) * (a + 1.0) / 8.0;
    float g = 1.0 / ((nl * (1.0 - k) + k) * (nv * (1.0 - k) + k) * 4.0);
    vec3 f = f0 + (1.0 - f0) * pow(1.0 - vh, 5.0);
    return (base * (1.0 - f) / PI + min(a2 / (PI * d * d) * g, 12.0) * f) * strength * nl;
}
void main() {
    vec2 at = uv * move.zw;
    at = vec2(swing.x * at.x + swing.y * at.y, -swing.y * at.x + swing.x * at.y) + move.xy;
    vec4 base = texture(colourMap, at);
    base = vec4(linear(base.rgb) * colour.rgb * paint, base.a * colour.a);
    if (base.a < cut.x) discard;
    float alpha = cut.y > 0.5 ? base.a : 1.0;
    vec3 light;
    if (glow.w > 0.5) {
        result = vec4(pow(base.rgb, vec3(1.0 / 2.2)) * alpha, alpha);
        return;
    }
    vec3 v = normalize(eye.xyz - seen);
    vec3 px = dFdx(seen), py = dFdy(seen);
    vec3 n = dot(facing, facing) > 1e-8 ? normalize(facing) : normalize(cross(px, py));
    if (dot(n, v) < 0.0 && !gl_FrontFacing) n = -n;
    if (cut.z > 0.5) {
        // The picture's own axes from how it lies on the screen: the file need not bring them.
        vec2 ux = dFdx(at), uy = dFdy(at);
        vec3 a = cross(py, n), b = cross(n, px);
        vec3 t = a * ux.x + b * uy.x, s = a * ux.y + b * uy.y;
        float size = max(dot(t, t), dot(s, s));
        if (size > 0.0) {
            vec3 m = texture(bumpMap, at).xyz * 2.0 - 1.0;
            m.xy *= surface.z;
            float k = inversesqrt(size) * (dot(cross(px, py), n) < 0.0 ? -1.0 : 1.0);
            n = normalize(t * k * m.x - s * k * m.y + n * m.z);
        }
    }
    vec4 kind = texture(surfaceMap, at);
    float metal = clamp(surface.x * kind.b, 0.0, 1.0), rough = clamp(surface.y * kind.g, 0.06, 1.0);
    float shade = mix(1.0, texture(shadeMap, at).r, surface.w);
    vec3 f0 = mix(vec3(0.04), base.rgb, metal), diffuse = base.rgb * (1.0 - metal);
    float nv = max(dot(n, v), 0.0);
    // How much a rough or smooth surface throws back (Karis' fit).
    vec4 r = rough * vec4(-1.0, -0.0275, -0.572, 0.022) + vec4(1.0, 0.0425, 1.04, -0.04);
    float a004 = min(r.x * r.x, exp2(-9.28 * nv)) * r.x + r.y;
    vec2 env = vec2(-1.04, 1.04) * a004 + r.zw;
    vec3 around = mix(vec3(0.34, 0.33, 0.33), vec3(0.72, 0.74, 0.78), n.y * 0.5 + 0.5);
    light = diffuse * around * shade + studio(reflect(-v, n), rough) * (f0 * env.x + env.y) * shade;
    light += lamp(n, v, normalize(vec3(-0.55, 0.8, 0.65)), vec3(2.3, 2.25, 2.15), diffuse, f0, rough * rough);
    light += lamp(n, v, normalize(vec3(0.85, 0.2, 0.35)), vec3(0.55, 0.6, 0.7), diffuse, f0, rough * rough);
    light += linear(texture(glowMap, at).rgb) * glow.rgb;
    // Colours stay as painted up to 0.8 and only the brightest are eased in (Khronos neutral).
    float low = min(light.r, min(light.g, light.b)), off = low < 0.08 ? low - 6.25 * low * low : 0.04;
    light -= off;
    float peak = max(light.r, max(light.g, light.b)), start = 0.76;
    if (peak > start) {
        float d = 1.0 - start, eased = 1.0 - d * d / (peak + d - start);
        light *= eased / peak;
        light = mix(light, vec3(eased), 1.0 - 1.0 / (0.15 * (peak - eased) + 1.0));
    }
    result = vec4(pow(max(light, 0.0), vec3(1.0 / 2.2)) * alpha, alpha);
}
