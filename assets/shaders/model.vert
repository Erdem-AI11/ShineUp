#version 440
layout(location = 0) in vec3 place;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 spot;
layout(location = 3) in vec3 tint;
layout(location = 0) out vec3 seen;
layout(location = 1) out vec3 facing;
layout(location = 2) out vec2 uv;
layout(location = 3) out vec3 paint;
layout(std140, binding = 0) uniform View { mat4 project; mat4 turn; vec4 eye; };
void main() {
    vec4 world = turn * vec4(place, 1.0);
    seen = world.xyz;
    facing = mat3(turn) * normal;
    uv = spot;
    paint = tint;
    gl_Position = project * world;
}
