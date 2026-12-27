#version 330 core
// Same packed vec4 layout as the Rig block in character.frag.
layout(std140) uniform Bounds { vec4 uniforms[16]; vec4 prims[128 * 5]; };
uniform vec2 offset;
uniform vec2 pixels;
flat out ivec2 origin, limit;

void main() {
    // Match _shader.c's clipped 2x2 antialiasing grid and skip empty margins.
    vec2 lo = vec2(1e9), hi = -lo;
    float pad = uniforms[13].y + 16;
    for (int i = 0; i < int(uniforms[0].z); ++i) {
        vec4 sh = prims[5*i + 2];
        for (int j = 0; j < 2; ++j) {
            vec4 endpoint = prims[5*i + j];
            vec2 ground = j == 0 ? sh.xy : sh.zw;
            float radius = endpoint.w + pad;
            vec2 shadow = radius * vec2(1, .6);
            lo = min(lo, min(endpoint.xy - radius, ground - shadow));
            hi = max(hi, max(endpoint.xy + radius, ground + shadow));
        }
    }
    vec2 low = (lo - offset) * uniforms[0].x;
    vec2 high = (hi - offset) * uniforms[0].x;
    vec2 start = max(vec2(0), floor(vec2(low.x, pixels.y - high.y)));
    vec2 end = min(pixels, ceil(vec2(high.x, pixels.y - low.y)));
    origin = ivec2(start);
    limit = ivec2(end);
    vec2 p = vec2((gl_VertexID & 1) == 0 ? start.x : end.x,
                  (gl_VertexID & 2) == 0 ? start.y : end.y);
    gl_Position = vec4(p / pixels * 2 - 1, 0, 1);
}
