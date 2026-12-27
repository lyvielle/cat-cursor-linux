#version 330 core
struct Spark { vec4 ab, color, shape; };
layout(std140) uniform Particles { Spark sparks[256]; };
uniform vec4 view;
uniform vec2 pixels;
flat out vec4 ab, color, shape;

void main() {
    Spark q = sparks[gl_InstanceID];
    ab = q.ab;
    color = q.color;
    shape = q.shape;
    float r = max(shape.x, shape.y);
    float pad = shape.z == 0 ? r * 4 + 3 : r * 1.5 + 2;
    // Match the native renderer's rounded bounding box, including glow tails.
    vec2 lo = (min(ab.xy, ab.zw) - pad - view.xy) * pixels / view.zw;
    vec2 hi = (max(ab.xy, ab.zw) + pad - view.xy) * pixels / view.zw;
    vec2 p = vec2((gl_VertexID & 1) == 0 ? floor(lo.x) : ceil(hi.x),
                  (gl_VertexID & 2) == 0 ? floor(lo.y) : ceil(hi.y));
    gl_Position = vec4((p / pixels * 2 - 1) * vec2(1, -1), 0, 1);
}
